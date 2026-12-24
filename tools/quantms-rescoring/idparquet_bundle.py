#!/usr/bin/env python
"""Stage the Parquet datasets of an OpenMS identification bundle.

An OpenMS `.idparquet` bundle is a directory of four Parquet tables whose names
are fixed (see decision D30 of the OpenMS 3.6 wrapper upgrade: the readers require
those names verbatim). Galaxy has no directory datatype, so a bundle is given as
four `multiple="true"` Parquet datasets under their own file names, and the
quantms-rescoring CLIs, which take a *directory*, get one staged here.

Validation is the point of this script. Without it, a bundle with a missing,
misnamed, extra or duplicated table reaches pyarrow inside the tool, which fails
with a message that says nothing about the input the user supplied.

Commands, grouped by what a run needs:

``stage``
    one bundle, for the tools whose ``--idparquet`` is not repeatable.

``stage-models``
    link the model bundles the tools read into one directory. Both MS2PIP and
    AlphaPeptDeep models go into the single ``--ms2_model_dir`` the CLIs accept,
    and MS2ModelManager looks for ``<dir>/pretrained_models_v3.zip`` beside the
    MS2PIP ``*.xgboost`` files.

``stage-transfer``
    bundles *and* spectra, for the commands that read the spectrum file: the spectra
    have to appear under the file name the bundles refer to, because MS2Rescore
    infers the spectrum format from the file name and matches the run by
    `basename(reference_file_name)`. Galaxy's object-store path ends in ``.dat``,
    which MS2Rescore rejects as an unsupported spectrum extension.

``stage-engines``
    one bundle per search engine, for the tools that merge several engines'
    identifications (``--idparquet`` is repeatable there). Bundles are staged as
    ``engines/0.idparquet``, ``engines/1.idparquet``, ...; the merge priority is
    read from each bundle's ``search_params.parquet``, so the order is immaterial.
    Empty repeat entries (for example a conditional search step that was skipped)
    are ignored; at least one engine must provide a complete bundle.
"""

import argparse
import json
import os
import sys

__version__ = "0.0.25"

TABLES = (
    "psms.parquet",
    "proteins.parquet",
    "protein_groups.parquet",
    "search_params.parquet",
)


def fail(message):
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def identifier(value):
    """The file name a staged table gets. A plain dataset carries its name; a
    collection element carries a list of identifiers along the collection path,
    where the innermost is the file name. The list case is kept because the
    staging is driven by the inputs configfile, not by the tool form."""
    if isinstance(value, list):
        return value[-1]
    return value


def as_list(value):
    """A single dataset arrives as a dict, a multiple dataset or a collection as a
    list of dicts."""
    return [value] if isinstance(value, dict) else list(value)


def stage_bundle(entries, target, label):
    os.makedirs(target, exist_ok=True)
    seen = {}
    for entry in as_list(entries):
        name = identifier(entry["element_identifier"])
        if name not in TABLES:
            fail(
                f"{label}: unexpected bundle element '{name}'. An idparquet bundle "
                f"consists of exactly: {', '.join(TABLES)}"
            )
        if name in seen:
            fail(f"{label}: duplicate bundle element '{name}'")
        seen[name] = True
        os.symlink(entry["source_path"], os.path.join(target, name))

    missing = [table for table in TABLES if table not in seen]
    if missing:
        fail(f"{label}: incomplete bundle, missing: {', '.join(missing)}")


def stage_models(ms2pip_bundle, alphapeptdeep_bundle, target):
    """Link every model file of both bundles into one directory.

    Links, not copies: a bundle can be close to a gigabyte, and the data manager
    guarantees the files are the ones the pinned release validates, which is what
    makes linking safe (MS2PIP repairs a mismatching model in place, which would
    otherwise write through the link).
    """
    os.makedirs(target, exist_ok=True)
    for bundle in (ms2pip_bundle, alphapeptdeep_bundle):
        if not os.path.isdir(bundle):
            fail(f"model bundle '{bundle}' is missing or not a directory")
        names = sorted(os.listdir(bundle))
        if not names:
            fail(f"model bundle '{bundle}' is empty")
        for name in names:
            try:
                os.symlink(os.path.join(bundle, name), os.path.join(target, name))
            except FileExistsError:
                fail(
                    f"model bundle collision: '{name}' exists in both bundles, "
                    f"cannot link both into {target}"
                )


def engine_name(bundle):
    """The search engine a staged bundle came from, from search_params.parquet."""
    import pyarrow.parquet as pq

    params = pq.read_table(os.path.join(bundle, "search_params.parquet"), columns=["search_engine"])
    names = params.column("search_engine").to_pylist()
    return names[0] if names else "unknown"


def reference_file_name(bundle, label):
    """The run name a bundle's PSMs point at, from psms.parquet."""
    import pyarrow.parquet as pq

    psms = pq.read_table(os.path.join(bundle, "psms.parquet"), columns=["reference_file_name"])
    names = {os.path.basename(str(name)) for name in psms.column("reference_file_name").to_pylist()}
    if not names:
        fail(f"{label}: no reference_file_name in psms.parquet")
    if len(names) > 1:
        fail(f"{label}: PSMs refer to several runs ({', '.join(sorted(names))}); one run per job is supported")
    return names.pop()


def stage_transfer(inputs_path, engines_root, spectra_root):
    """Stage the bundles and the spectrum file they are matched against."""
    inputs = read_inputs(inputs_path)
    stage_engines(inputs_path, engines_root)

    labels = {}
    for entry in sorted(os.listdir(engines_root)):
        bundle = os.path.join(engines_root, entry)
        labels[bundle] = reference_file_name(bundle, f"search engine {entry.split('.')[0]}")
    names = set(labels.values())
    if len(names) > 1:
        fail(
            "the bundles refer to different runs "
            f"({', '.join(sorted(names))}); one spectrum file matches one run, so "
            "submit the identifications of a single run"
        )
    run_name = names.pop()

    spectra = inputs["mzml"]
    if isinstance(spectra, list):
        if len(spectra) != 1:
            fail(f"expected one spectrum file, got {len(spectra)}")
        spectra = spectra[0]
    os.makedirs(spectra_root, exist_ok=True)
    os.symlink(spectra["source_path"], os.path.join(spectra_root, run_name))
    print(f"Staged spectra for run '{run_name}'", file=sys.stderr)


def read_inputs(inputs_path):
    with open(inputs_path, encoding="utf-8") as handle:
        return json.load(handle)


def stage(inputs_path, target):
    stage_bundle(read_inputs(inputs_path)["idparquet"], target, "bundle")


def engine_datasets(engine):
    """The dataset entries of one engine repeat entry.

    A repeat entry whose optional data parameter was left unset arrives as an
    empty list (or a missing key), or as a placeholder dataset for the null
    value: Galaxy wraps it as ``NoneDataset`` (element identifier and source
    path ``None``) or, in some paths, as an ``expression.json`` placeholder
    containing ``null``. Such entries have no bundle and are ignored.
    """
    value = engine.get("idparquet")
    if not value:
        return []
    datasets = []
    for entry in as_list(value):
        if entry.get("element_identifier") in (None, "None"):
            continue
        if entry.get("source_path") in (None, "None"):
            continue
        if entry.get("ext") == "expression.json":
            continue
        datasets.append(entry)
    return datasets


def stage_engines(inputs_path, target_root):
    engines = as_list(read_inputs(inputs_path)["engines"])
    if not engines:
        fail("no search engine identification given")
    staged = 0
    for engine in engines:
        datasets = engine_datasets(engine)
        if not datasets:
            continue
        bundle = os.path.join(target_root, f"{staged}.idparquet")
        stage_bundle(datasets, bundle, f"search engine {staged + 1}")
        # The directories are numbered, which is enough for the tools (they read
        # the engine from search_params.parquet), but the log should name it.
        print(f"search engine {staged}: {engine_name(bundle)}", file=sys.stderr)
        staged += 1
    if not staged:
        fail("no search engine identification given")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    stage_parser = sub.add_parser("stage", help="Build one .idparquet directory")
    stage_parser.add_argument("inputs", help="Galaxy inputs configfile (JSON)")
    stage_parser.add_argument("target", help="Directory to create")

    engines_parser = sub.add_parser(
        "stage-engines", help="Build one .idparquet directory per search engine"
    )
    engines_parser.add_argument("inputs", help="Galaxy inputs configfile (JSON)")
    engines_parser.add_argument("target", help="Directory to create the bundles in")

    models_parser = sub.add_parser(
        "stage-models", help="Link the model bundles into one directory"
    )
    models_parser.add_argument("target", help="Directory to create")
    models_parser.add_argument("--ms2pip", required=True, help="MS2PIP bundle directory")
    models_parser.add_argument("--alphapeptdeep", required=True, help="AlphaPeptDeep bundle directory")

    transfer_parser = sub.add_parser(
        "stage-transfer", help="Stage the bundles and the spectra they refer to"
    )
    transfer_parser.add_argument("inputs", help="Galaxy inputs configfile (JSON)")
    transfer_parser.add_argument("engines", help="Directory to create the bundles in")
    transfer_parser.add_argument("spectra", help="Directory to put the spectrum file in")

    args = parser.parse_args()
    if args.command == "stage-transfer":
        stage_transfer(args.inputs, args.engines, args.spectra)
    elif args.command == "stage-models":
        stage_models(args.ms2pip, args.alphapeptdeep, args.target)
    elif args.command == "stage":
        stage(args.inputs, args.target)
    else:
        stage_engines(args.inputs, args.target)


if __name__ == "__main__":
    main()
