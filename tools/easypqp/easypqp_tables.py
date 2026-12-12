#!/usr/bin/env python
"""Convert between the parquet tables these wrappers exchange and EasyPQP pickles.

EasyPQP reads and writes its intermediate tables as pandas pickles. Galaxy has no
datatype for a pickle and should not have one - unpickling executes code - so the
wrappers exchange the same tables as parquet and keep the pickle form inside the
job: Convert writes pickles and turns them into parquet, Library turns the parquet
it is given back into pickles under the names EasyPQP expects.

Parquet preserves the dtypes of these tables exactly (bool, int64, float32/float64,
strings) and the index, so the round trip is lossless; this script is the only
place that touches the format.

Upstream has the same request: https://github.com/grosenberger/easypqp/issues/167
(avoid pickle for data transfer). Once EasyPQP writes and reads parquet itself,
this script and both calls to it can go, and the two wrappers pass the tables on
unchanged.
"""

import argparse
import sys

import pandas as pd


def to_parquet(source, target):
    """Write the pickle at source as parquet at target."""
    pd.read_pickle(source).to_parquet(target)


def to_pickle(source, target):
    """Write the parquet at source back as the pickle at target.

    The index is kept: EasyPQP's own pickles carry the row index it built from the
    identification file, and Library does not care where it starts.
    """
    pd.read_parquet(source).to_pickle(target)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("to-parquet", "to-pickle"))
    parser.add_argument("source")
    parser.add_argument("target")
    args = parser.parse_args()
    {"to-parquet": to_parquet, "to-pickle": to_pickle}[args.action](args.source, args.target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
