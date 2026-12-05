#!/usr/bin/env python
"""Derive the small test fixtures from the upstream quantms-rescoring test data.

The upstream fixtures are 78 MB of mzML and ~1.5 MB of Parquet, which is far over
the budget for a tool repository. This script keeps a deterministic subset of the
PSMs of each search engine and writes an mzML containing only the spectra those
PSMs reference, so the pair stays consistent: every PSM must still find its
spectrum, otherwise the tools silently filter it out and the tests would assert
nothing.

Run it with pyopenms, pyarrow and pandas available:

    python build_fixtures.py <upstream test_data dir> <output test-data dir>

It is not part of the tool and not needed by the tests; it documents where the
fixtures come from and how to regenerate them.
"""

import re
import shutil
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pyopenms as oms

PREFIX = "TMT_Erwinia_1uLSike_Top10HCD_isol2_45stepped_60min_01"
TABLES = ("psms", "proteins", "protein_groups", "search_params")
PSMS = 100
SCAN = re.compile(r"scan=(\d+)")


def select_rows(psms, count):
    """Evenly spaced rows, so the subset is not one retention-time window."""
    step = max(1, len(psms) // count)
    return list(range(0, len(psms), step))[:count]


def subset_bundle(source, target, keep_scans=None, count=PSMS):
    """Copy a bundle, keeping only the PSMs of the wanted spectra."""
    target.mkdir(parents=True, exist_ok=True)
    psms = pq.read_table(source / "psms.parquet")
    frame = psms.to_pandas()[["spectrum_reference"]]
    if keep_scans is None:
        rows = select_rows(frame, count)
        keep_scans = {int(SCAN.search(ref).group(1)) for ref in frame.iloc[rows]["spectrum_reference"]}
    else:
        rows = [
            index
            for index, ref in enumerate(frame["spectrum_reference"])
            if int(SCAN.search(ref).group(1)) in keep_scans
        ][:count]
    pq.write_table(psms.take(pa.array(rows)), target / "psms.parquet")
    for table in TABLES[1:]:
        shutil.copy(source / f"{table}.parquet", target / f"{table}.parquet")
    print(f"{target.name}: {len(rows)} PSMs, {len(keep_scans)} spectra")
    return keep_scans


def subset_mzml(source, target, keep_scans):
    """Write an mzML holding only the spectra with the given scan numbers."""
    experiment = oms.MSExperiment()
    oms.MzMLFile().load(str(source), experiment)
    subset = oms.MSExperiment()
    kept = 0
    for spectrum in experiment.getSpectra():
        match = SCAN.search(spectrum.getNativeID() or "")
        if match and int(match.group(1)) in keep_scans:
            subset.addSpectrum(spectrum)
            kept += 1
    oms.MzMLFile().store(str(target), subset)
    print(f"{target.name}: {kept} spectra, {target.stat().st_size} bytes")
    missing = keep_scans - {
        int(SCAN.search(s.getNativeID()).group(1)) for s in subset.getSpectra()
    }
    if missing:
        raise SystemExit(f"spectra missing from the mzML for scans: {sorted(missing)[:10]}")


def main():
    source = Path(sys.argv[1])
    target = Path(sys.argv[2])
    target.mkdir(parents=True, exist_ok=True)

    scans = subset_bundle(source / f"{PREFIX}_comet.idparquet", target / "comet.idparquet")
    subset_bundle(
        source / f"{PREFIX}_msgf.idparquet", target / "msgf.idparquet", keep_scans=scans
    )
    subset_mzml(
        source / f"{PREFIX}.mzML", target / f"{PREFIX}.mzML", scans
    )


if __name__ == "__main__":
    main()
