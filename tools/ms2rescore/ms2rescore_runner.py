#!/usr/bin/env python
"""Single entry point for the MS2Rescore wrapper.

Reads the inputs configfile written by Galaxy (data_style=staging_path_and_source_path),
stages the model bundle and spectra, validates the input composition, writes the
MS2Rescore configuration, and then runs MS2Rescore itself so that the resolved
identification file type never has to travel back through the shell.
"""

import argparse
import json
import os
import sys

import check_spectrum_names
import resolve_psm_type
import stage_spectra
import validate_composition

__version__ = "4.0.2"

SPECTRA_MODES = ("single", "collection", "multiple")


def fail(message):
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def identifier(value):
    """Collection element identifiers arrive as a list of identifiers along the
    collection path; the run name is the innermost one."""
    if isinstance(value, list):
        return value[-1]
    return value


def dataset(entry):
    """A dataset entry from the inputs configfile.

    ``source_path`` is the path the job sees (compute-environment rewritten);
    ``staging_path`` is only a sanitized file name and is not usable as a path.
    """
    return {"path": entry["source_path"], "extension": entry["ext"]}


def stage_models(bundle_path):
    os.makedirs("models", exist_ok=True)
    entries = sorted(os.listdir(bundle_path)) if os.path.isdir(bundle_path) else []
    if not entries:
        fail(f"MS2PIP model bundle '{bundle_path}' is empty or missing")
    for name in entries:
        os.symlink(os.path.join(bundle_path, name), os.path.join("models", name))


def stage_spectra_inputs(inputs):
    spectra = inputs["spectra"]
    mode = spectra["mode"]
    os.makedirs("spectra", exist_ok=True)
    if mode == "single":
        entry = dataset(spectra["spectrum"])
        os.symlink(entry["path"], f"spectra/input.{entry['extension']}")
        return [{"name": "input", "extension": entry["extension"]}]
    if mode == "collection":
        stage_spectra.stage(
            [
                {
                    "name": identifier(item["element_identifier"]),
                    "path": item["source_path"],
                    "extension": item["ext"],
                }
                for item in spectra["collection"]
            ]
        )
        return [
            {"name": identifier(item["element_identifier"]), "extension": item["ext"]}
            for item in spectra["collection"]
        ]
    if mode == "multiple":
        # run names come from the user, so reject prefix collisions before linking
        try:
            check_spectrum_names.check([run["run_name"] for run in spectra["runs"]])
        except ValueError as error:
            fail(error)
        staged = []
        for run in spectra["runs"]:
            entry = dataset(run["spectrum"])
            os.symlink(
                entry["path"],
                os.path.join("spectra", f"{run['run_name']}.{entry['extension']}"),
            )
            staged.append({"name": run["run_name"], "extension": entry["extension"]})
        return staged
    if mode == "none":
        return []
    fail(f"Unknown spectrum mode {mode!r}")
    return []


def psm_inputs(inputs):
    """Return [(path, extension)] for the identification file(s)."""
    psm_input = inputs["psm_input"]
    if psm_input["mode"] == "single":
        entries = [psm_input["psm_file"]]
    else:
        entries = psm_input["psm_files"]
    return [(entry["source_path"], entry["ext"]) for entry in entries]


def reader_kwargs(inputs):
    psm_type = inputs["psm_type"]
    if psm_type["type"] != "percolator":
        return {}
    pin = psm_type.get("pin_reader") or {}
    return {
        column: pin[column]
        for column in ("score_column", "retention_time_column", "mz_column")
        if pin.get(column)
    }


def build_config(inputs, model, filetype, spectra_mode):
    prediction = inputs["prediction"]
    advanced = inputs["advanced"]
    generators = {name: {} for name in inputs["feature_generators"]}
    if "ms2pip" in generators:
        generators["ms2pip"].update({"model": model, "model_dir": "models"})
    if "deeplc" in generators:
        generators["deeplc"].update(
            {
                "calibration_set_size": float(prediction["calibration_fraction"]),
                "finetune": bool(prediction["finetune"]),
            }
        )
    settings = {
        "feature_generators": generators,
        "rescoring": {
            "train_fdr": float(inputs["rescoring"]["train_fdr"]),
            "model": inputs["rescoring"]["model"],
        },
        "max_psm_rank_input": int(advanced["max_psm_rank_input"]),
        "max_psm_rank_output": 1,
        "report_fdr": float(advanced["report_fdr"]),
        "write_report": bool(inputs["write_report"]),
        "write_flashlfq": bool(inputs["write_flashlfq"]),
        "rename_to_usi": bool(advanced["rename_to_usi"]),
        "fragmentation_model": prediction["fragmentation_model"],
        "tolerance_value": float(prediction["tolerance_value"]),
        "tolerance_mode": prediction["tolerance_mode"],
    }
    if spectra_mode == "single":
        spectrum = inputs["spectra"]["spectrum"]
        settings["spectrum_path"] = f"spectra/input.{spectrum['ext']}"
    elif spectra_mode in ("collection", "multiple"):
        settings["spectrum_path"] = "spectra"
    for key in ("id_decoy_pattern", "psm_id_pattern", "spectrum_id_pattern"):
        if advanced.get(key):
            settings[key] = advanced[key]
    kwargs = reader_kwargs(inputs)
    if kwargs:
        settings["psm_reader_kwargs"] = kwargs
    settings["modification_mapping"] = {
        item["original"]: item["replacement"]
        for item in advanced.get("modification_mapping") or []
    }
    settings["fixed_modifications"] = {
        item["modification"]: [site.strip() for site in item["sites"].split(",")]
        for item in advanced.get("fixed_modifications") or []
    }
    return {"ms2rescore": settings}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", help="Galaxy inputs configfile (JSON)")
    parser.add_argument("--bundle-path", default=None,
                        help="Directory holding the selected model bundle")
    parser.add_argument("--model", default=None,
                        help="MS2PIP model name provided by the bundle")
    parser.add_argument("--output-path", default="result")
    parser.add_argument("--processes", default="1")
    args = parser.parse_args()

    with open(args.inputs) as handle:
        inputs = json.load(handle)

    psm_files = psm_inputs(inputs)
    spectra_mode = inputs["spectra"]["mode"]

    try:
        filetype = resolve_psm_type.resolve(
            [extension for _, extension in psm_files], inputs["psm_type"]["type"]
        )
    except ValueError as error:
        fail(error)

    composition = {
        "psm_files": [path for path, _ in psm_files],
        "extensions": [extension for _, extension in psm_files],
        "type": inputs["psm_type"]["type"],
        "spectra_mode": spectra_mode,
        "generators": list(inputs["feature_generators"]),
        "reader_kwargs": reader_kwargs(inputs),
    }

    # The model bundle is only needed by the MS2PIP feature generator; the
    # wrapper allows leaving it empty when MS2PIP is deselected.
    if args.bundle_path:
        stage_models(args.bundle_path)
    elif "ms2pip" in inputs["feature_generators"]:
        fail("The MS2PIP feature generator is selected but no MS2PIP model bundle is "
             "selected. An administrator installs bundles with the 'MS2PIP models' data "
             "manager; select one or deselect the MS2PIP feature generator.")
    composition["staged"] = stage_spectra_inputs(inputs)

    try:
        errors, warnings = validate_composition.validate(composition)
    except ValueError as error:
        fail(error)
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)

    config = build_config(inputs, args.model, filetype, spectra_mode)
    with open("ms2rescore.json", "w", encoding="utf-8") as handle:
        json.dump(config, handle)

    command = [
        "ms2rescore",
        "--config-file", "ms2rescore.json",
        "--psm-file", *[path for path, _ in psm_files],
        "--psm-file-type", filetype,
        "--output-path", args.output_path,
        "--processes", str(args.processes),
        "--disable-update-check",
    ]
    # exec so MS2Rescore's exit code and streams are the job's own
    try:
        os.execvp(command[0], command)
    except FileNotFoundError:
        fail("ms2rescore executable not found on PATH")


if __name__ == "__main__":
    main()
