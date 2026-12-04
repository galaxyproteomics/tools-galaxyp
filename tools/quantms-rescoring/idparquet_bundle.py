#!/usr/bin/env python
"""Stage Galaxy Parquet collections as OpenMS identification bundles.

Galaxy represents an OpenMS `.idparquet` bundle as a list collection of Parquet
datasets whose element identifiers are the inner file names (see decision D30 of
the OpenMS 3.6 wrapper upgrade: the readers require those names verbatim). The
quantms-rescoring CLIs take a *directory*, so the collection is staged into one.

Validation is the point of this script. Without it, a collection with a missing,
misnamed, extra or duplicated table reaches pyarrow inside the tool, which fails
with a message that says nothing about the input the user supplied.

Two commands, because a run has two shapes:

``stage``
    one bundle, for the tools whose ``--idparquet`` is not repeatable.

``stage-engines``
    one bundle per search engine, for the tools that merge several engines'
    identifications (``--idparquet`` is repeatable there). Bundles are staged as
    ``engines/0.idparquet``, ``engines/1.idparquet``, ...; the merge priority is
    read from each bundle's ``search_params.parquet``, so the order is immaterial.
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
    """Collection element identifiers arrive as a list of identifiers along the
    collection path; the file name is the innermost one."""
    if isinstance(value, list):
        return value[-1]
    return value


def as_list(value):
    """A single dataset arrives as a dict, a collection as a list of dicts."""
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


def read_inputs(inputs_path):
    with open(inputs_path, encoding="utf-8") as handle:
        return json.load(handle)


def stage(inputs_path, target):
    stage_bundle(read_inputs(inputs_path)["idparquet"], target, "bundle")


def stage_engines(inputs_path, target_root):
    engines = as_list(read_inputs(inputs_path)["engines"])
    if not engines:
        fail("no search engine identification given")
    for index, engine in enumerate(engines):
        stage_bundle(
            engine["idparquet"],
            os.path.join(target_root, f"{index}.idparquet"),
            f"search engine {index + 1}",
        )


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

    args = parser.parse_args()
    if args.command == "stage":
        stage(args.inputs, args.target)
    else:
        stage_engines(args.inputs, args.target)


if __name__ == "__main__":
    main()
