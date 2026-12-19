#!/usr/bin/env python
"""Single entry point for the MS2Rescore wrapper.

Reads the inputs configfile written by Galaxy (data_style=staging_path_and_source_path),
stages the model bundle and spectra, validates the input composition, writes the
MS2Rescore configuration, and then runs MS2Rescore itself so that the resolved
identification file type never has to travel back through the shell.
"""

import argparse
import json
import logging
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


def _setup_logging(output_path):
    """Configure the log file expected from the ms2rescore CLI."""
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    formatter = logging.Formatter("%(name)s // %(message)s")
    file_handler = logging.FileHandler(output_path + ".log.txt", mode="w", encoding="utf-8")
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setFormatter(formatter)
    root.addHandler(stream_handler)


def _write_feature_names(feature_names, output_path):
    with open(output_path + ".feature_names.tsv", "w", encoding="utf-8") as handle:
        handle.write("feature_generator\tfeature_name\n")
        for generator, names in feature_names.items():
            handle.writelines(f"{generator}\t{name}\n" for name in sorted(names))


def _sequence_key(psm):
    if psm.provenance_data:
        key = psm.provenance_data.get(str(psm.peptidoform))
        if key is not None:
            return key
        if len(psm.provenance_data) == 1:
            return next(iter(psm.provenance_data.values()))
    return None


def _run_for_peptide_id(protein_ids, peptide_id):
    from pathlib import Path

    def as_text(value):
        return value.decode() if isinstance(value, bytes) else str(value)

    if not protein_ids or not protein_ids[0].metaValueExists("spectra_data"):
        return None
    runs = [Path(as_text(run)).stem for run in protein_ids[0].getMetaValue("spectra_data")]
    if len(runs) > 1:
        return runs[int(peptide_id.getMetaValue("id_merge_index"))]
    return runs[0] if runs else None


def _prune_peptide_ids(reader, psm_list):
    keep = {
        (psm.run, str(psm.spectrum_id), _sequence_key(psm))
        for psm in psm_list
        if _sequence_key(psm) is not None
    }
    pruned = []
    for peptide_id in reader.peptide_ids:
        run = _run_for_peptide_id(reader.protein_ids, peptide_id)
        spectrum_reference = str(peptide_id.getMetaValue("spectrum_reference"))
        hits = []
        for hit in peptide_id.getHits():
            key = (run, spectrum_reference, hit.getSequence().toString())
            if key in keep:
                hits.append(hit)
        if hits:
            peptide_id.setHits(hits)
            pruned.append(peptide_id)
    return pruned


def _write_idxml(reader, psm_list, output_path):
    from psm_utils.io.idxml import IdXMLWriter

    if reader.protein_ids and reader.protein_ids[0].metaValueExists("spectra_data"):
        peptide_ids = _prune_peptide_ids(reader, psm_list)
        writer = IdXMLWriter(
            output_path, protein_ids=reader.protein_ids, peptide_ids=peptide_ids
        )
    else:
        writer = IdXMLWriter(output_path)
    writer.write_file(psm_list)


def _feature_only(psm_list, config, output_path):
    """Run MS2Rescore feature generation without rescoring."""
    import ms2rescore._utils as ms2rescore_utils
    from ms2rescore.feature_generators import FEATURE_GENERATORS
    from ms2rescore.parse_psms import parse_psms
    from ms2rescore.parse_spectra import MSDataType, add_precursor_values, annotate_spectra

    logger = logging.getLogger(__name__)
    psm_list = parse_psms(config, psm_list)

    feature_names = {}
    psm_list_feature_names = {
        feature_name
        for features in psm_list["rescoring_features"]
        for feature_name in features
    }
    feature_names["psm_file"] = psm_list_feature_names
    skip_fgens = set()
    for fgen_name in config["feature_generators"]:
        fgen_features = FEATURE_GENERATORS[fgen_name]().feature_names
        if set(fgen_features).issubset(psm_list_feature_names):
            feature_names[fgen_name] = set(fgen_features)
            feature_names["psm_file"] = psm_list_feature_names - set(fgen_features)
            skip_fgens.add(fgen_name)

    required_ms_data = {
        ms_data
        for fgen_name in config["feature_generators"]
        if fgen_name not in skip_fgens
        for ms_data in FEATURE_GENERATORS[fgen_name].required_ms_data
    }
    available_ms_data = add_precursor_values(
        psm_list,
        required_ms_data,
        spectrum_path=config["spectrum_path"],
        spectrum_id_pattern=config["spectrum_id_pattern"],
    )
    if MSDataType.ms2_spectra in available_ms_data:
        annotate_spectra(
            psm_list,
            fragmentation_model=config.get("fragmentation_model", "cidhcd"),
            ms2_tolerance=config.get("tolerance_value", 0.02),
            ms2_tolerance_mode=config.get("tolerance_mode", "Da"),
        )

    for fgen_name, fgen_config in config["feature_generators"].items():
        if fgen_name in skip_fgens:
            continue
        conf = config.copy()
        conf.update(fgen_config)
        fgen = FEATURE_GENERATORS[fgen_name](**conf)
        missing_ms_data = fgen.required_ms_data - available_ms_data
        if missing_ms_data:
            logger.warning(
                f"Skipping feature generator {fgen_name} because required MS data is missing: "
                f"{missing_ms_data}."
            )
            continue
        fgen.add_features(psm_list)
        feature_names[fgen_name] = set(fgen.feature_names)
        overlap = feature_names.get("psm_file", set()) & feature_names[fgen_name]
        if overlap:
            feature_names["psm_file"] = feature_names["psm_file"] - overlap

    psm_list["spectrum"] = [None] * len(psm_list)
    all_feature_names = {f for names in feature_names.values() for f in names}
    keep = [set(psm.rescoring_features.keys()) == all_feature_names for psm in psm_list]
    if keep.count(False) > 0:
        logger.warning(f"Removed {keep.count(False)} PSMs missing rescoring features.")
    psm_list = psm_list[keep]
    if "mumble" in config["psm_generator"]:
        psm_list = ms2rescore_utils.filter_mumble_psms(psm_list, threshold=0.50)

    with open(output_path + ".full-config.json", "w", encoding="utf-8") as handle:
        json.dump({"ms2rescore": config}, handle, indent=4)
    _write_feature_names(feature_names, output_path)
    import psm_utils

    psm_utils.io.write_file(psm_list, output_path + ".tsv", filetype="tsv")
    return psm_list


def _run_idxml_mode(inputs, args, psm_files, filetype):
    """Run MS2Rescore through its Python API and write the idXML result."""
    import ms2rescore.core as ms2rescore_core
    import ms2rescore.rescoring as ms2rescore_rescoring
    from ms2rescore.config_parser import parse_configurations
    from psm_utils.io.idxml import IdXMLReader

    engine = inputs["rescoring"]["rescoring_engine"]
    write_idxml = bool(inputs["write_idxml"])
    if engine == "features_only" or write_idxml:
        if inputs["psm_input"]["mode"] != "single" or len(psm_files) != 1 or filetype != "idxml":
            fail(
                "Writing idXML or feature-only mode requires a single idXML identification "
                "input."
            )

    _setup_logging(args.output_path)
    configuration = build_config(inputs, args.model, filetype, inputs["spectra"]["mode"])
    configuration["ms2rescore"].update(
        {
            "psm_file": [path for path, _ in psm_files],
            "psm_file_type": filetype,
            "output_path": args.output_path,
            "processes": int(args.processes),
        }
    )
    resolved = parse_configurations([configuration])

    reader = IdXMLReader(psm_files[0][0])
    psm_list = reader.read_file()

    if engine == "features_only":
        original = {
            id(psm): (psm.score, psm.rank, psm.qvalue, psm.pep, dict(psm.rescoring_features))
            for psm in psm_list
        }
        psm_list = _feature_only(psm_list, resolved["ms2rescore"], args.output_path)
        for psm in psm_list:
            score, rank, qvalue, pep, _ = original[id(psm)]
            psm.score, psm.rank, psm.qvalue, psm.pep = score, rank, qvalue, pep
    else:
        captured = {}
        original_rescore = ms2rescore_rescoring.rescore

        def capturing_rescore(psm_list_, config_, output_root_):
            result = original_rescore(psm_list_, config_, output_root_)
            captured["psm_list"] = result[0]
            return result

        ms2rescore_rescoring.rescore = capturing_rescore
        try:
            ms2rescore_core.rescore(resolved, psm_list)
        finally:
            ms2rescore_rescoring.rescore = original_rescore
        psm_list = captured.get("psm_list")
        if psm_list is None:
            fail("MS2Rescore did not return a rescorable PSM list.")

    if write_idxml:
        _write_idxml(reader, psm_list, args.output_path + ".idXML")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", help="Galaxy inputs configfile (JSON)")
    parser.add_argument("--bundle-path", required=True,
                        help="Directory holding the selected model bundle")
    parser.add_argument("--model", required=True,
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

    stage_models(args.bundle_path)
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

    engine = inputs["rescoring"]["rescoring_engine"]
    write_idxml = bool(inputs["write_idxml"])
    if engine != "ristretto" or write_idxml:
        return _run_idxml_mode(inputs, args, psm_files, filetype)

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
    sys.exit(main())
