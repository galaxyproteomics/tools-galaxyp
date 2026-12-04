#!/usr/bin/env python
"""Stage a Galaxy Parquet collection as an OpenMS identification bundle.

Galaxy represents an OpenMS `.idparquet` bundle as a list collection of Parquet
datasets whose element identifiers are the inner file names (see decision D30 of
the OpenMS 3.6 wrapper upgrade: the readers require those names verbatim). The
quantms-rescoring CLIs take a *directory*, so the collection is staged into one.

Validation is the point of this script. Without it, a collection with a missing,
misnamed, extra or duplicated table reaches pyarrow inside the tool, which fails
with a message that says nothing about the input the user supplied.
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


def stage(inputs_path, target):
    with open(inputs_path, encoding="utf-8") as handle:
        inputs = json.load(handle)

    entries = inputs["idparquet"]
    if isinstance(entries, dict):
        entries = [entries]

    os.makedirs(target, exist_ok=True)
    seen = {}
    for entry in entries:
        name = identifier(entry["element_identifier"])
        if name not in TABLES:
            fail(
                f"unexpected bundle element '{name}'. An idparquet bundle consists "
                f"of exactly: {', '.join(TABLES)}"
            )
        if name in seen:
            fail(f"duplicate bundle element '{name}'")
        seen[name] = True
        os.symlink(entry["source_path"], os.path.join(target, name))

    missing = [table for table in TABLES if table not in seen]
    if missing:
        fail(f"incomplete bundle, missing: {', '.join(missing)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    stage_parser = sub.add_parser("stage", help="Build an .idparquet directory from a collection")
    stage_parser.add_argument("inputs", help="Galaxy inputs configfile (JSON)")
    stage_parser.add_argument("target", help="Directory to create")
    args = parser.parse_args()

    if args.command == "stage":
        stage(args.inputs, args.target)


if __name__ == "__main__":
    main()
