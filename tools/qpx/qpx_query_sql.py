#!/usr/bin/env python3
"""Run an SQL query against a QPX dataset.

The parameters are read from the inputs config file of Galaxy (a JSON file) instead of
being interpolated into the shell command, i.e. no user supplied value is ever parsed by
a shell.

The dataset elements are copied (not linked) into the working directory, such that a
query can not modify the datasets of the history.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

DATASET_DIR = "qpx_dataset"


def safe_name(element_identifier):
    """Restrict a (user controlled) element identifier to a safe character set."""
    return re.sub(r"[^\w.\-]", "_", element_identifier)


def dataset_file_name(element_identifier):
    """File name of a dataset element: its (safe) identifier with the parquet suffix.

    The discovered datasets of the conversion tools are named without the extension.
    """
    name = safe_name(element_identifier)
    return name if name.endswith(".parquet") else f"{name}.parquet"


def stage_dataset(elements, dataset_dir=DATASET_DIR):
    os.makedirs(dataset_dir, exist_ok=True)
    staged = set()
    for element in elements:
        # element_identifier is the path of the element within the collection
        name = dataset_file_name(os.path.join(*element["element_identifier"]))
        if name in staged:
            raise ValueError(f"two dataset elements map to the same file name: {name}")
        staged.add(name)
        shutil.copyfile(element["source_path"], os.path.join(dataset_dir, name))


def build_command(config, output, dataset_dir=DATASET_DIR):
    command = [
        "qpxc",
        "query",
        "sql",
        "--dataset-path",
        dataset_dir,
        "--sql",
        config["sql"],
        "--output-format",
        config["output_format"],
        "--output",
        output,
        "--duckdb-threads",
        os.environ.get("GALAXY_SLOTS", "1"),
    ]
    structures = config.get("structures") or []
    if structures:
        command += ["--structures", ",".join(structures)]
    return command


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs_json", help="JSON file with the tool parameters")
    args = parser.parse_args(argv)

    with open(args.inputs_json) as handle:
        config = json.load(handle)

    stage_dataset(config["input_dataset"])
    output = f"results.{config['output_format']}"
    returncode = subprocess.run(build_command(config, output)).returncode
    if returncode == 0:
        os.replace(output, "results.dat")
    return returncode


if __name__ == "__main__":
    sys.exit(main())
