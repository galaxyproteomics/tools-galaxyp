#!/usr/bin/env python
"""Resolve an MS2Rescore reader from Galaxy datatypes and validate mixed inputs."""
import json
import sys


FORMATS = {"mzid": "mzid", "pepxml": "pepxml", "tandem": "xtandem", "idxml": "idxml"}
TABULAR_READERS = {"tsv", "percolator", "msms", "sage"}


def resolve(extensions, reader):
    inferred = [FORMATS.get(extension.lower()) for extension in extensions]
    if not inferred:
        raise ValueError("At least one identification file is required.")
    if reader == "auto":
        if any(value is None for value in inferred):
            raise ValueError("Cannot infer the identification format from a tabular datatype; select its format explicitly.")
        if len(set(inferred)) != 1:
            raise ValueError("Identification files must have the same format.")
        return inferred[0]
    if reader in TABULAR_READERS:
        if any(value is not None for value in inferred):
            raise ValueError("The selected tabular format does not match the identification file datatype.")
    elif any(value != reader for value in inferred):
        raise ValueError("The selected format does not match all identification file datatypes.")
    return reader


def main():
    with open(sys.argv[1]) as metadata_file:
        metadata = json.load(metadata_file)
    try:
        print(resolve(metadata["extensions"], metadata["type"]))
    except ValueError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
