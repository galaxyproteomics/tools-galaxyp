"""Validate the composition of identification and spectrum inputs.

MS2Rescore resolves spectrum files by prefix matching the run names recorded in
the identification file against the file names under ``spectrum_path`` (glob,
first supported hit).  This script checks that mapping before rescoring: it
fails when a run cannot be matched to exactly one staged spectrum of the same
name, when a single spectrum file is combined with several runs, or when
selected feature generators require spectra that are not provided.  Staged
spectra that no run references are reported as warnings.
"""

import json
import sys

SPECTRA_GENERATORS = ("ms2pip", "ms2")


def check_run_coverage(runs, staged_names, spectra_used):
    """Check that every run matches exactly one staged spectrum of the same name.

    MS2Rescore looks up ``<spectrum_path>/<run>*`` and uses the first supported
    hit, so a run is only resolved safely when exactly one staged name matches
    and it equals the run name.  Return (errors, warnings).
    """
    errors = []
    warnings = []
    names = sorted(staged_names)
    matched = set()
    for run in sorted(run for run in runs if run is not None):
        hits = [name for name in names if name.startswith(run)]
        if hits == [run]:
            matched.add(run)
            continue
        if not hits:
            message = f"No staged spectrum matches the run {run!r}."
        elif run in hits:
            message = (
                f"The run {run!r} is a prefix of the staged spectra "
                f"{', '.join(sorted(repr(name) for name in hits))}; MS2Rescore would "
                "pick one of them arbitrarily."
            )
        else:
            message = (
                f"No staged spectrum is named {run!r}: through MS2Rescore's prefix "
                f"matching the run would silently use {hits[0]!r}."
            )
        if spectra_used:
            errors.append(message)
        else:
            warnings.append(message)
    if None in runs:
        errors.append(
            "Identification entries without a run name cannot be matched to spectrum "
            "files. Provide a run name, e.g. in the filename column of Sage or TSV "
            "input."
        )
    for name in names:
        if name not in matched:
            warnings.append(f"The staged spectrum {name!r} is not referenced by any run.")
    return errors, warnings


def check_single_spectrum_runs(runs):
    """Check that a single spectrum file is combined with at most one run.

    Return an error message or None.
    """
    runs = {run for run in runs if run is not None}
    if len(runs) <= 1:
        return None
    listed = ", ".join(sorted(repr(run) for run in runs)[:5])
    if len(runs) > 5:
        listed += ", ..."
    return (
        f"A single spectrum file is provided, but the identification input contains "
        f"{len(runs)} runs ({listed}). MS2Rescore would use the same spectra for every "
        "run. Provide one spectrum file per run through a spectrum collection or "
        "manually named files."
    )


def parse_runs_and_retention_times(paths, filetype, reader_kwargs):
    """Read the run names and retention times of the identification files.

    Return (runs, retention_time_missing), mirroring the missing-value logic of
    ms2rescore.parse_spectra.add_precursor_values.
    """
    import numpy as np
    from psm_utils.io import read_file

    runs = set()
    retention_times = []
    for path in paths:
        psm_list = read_file(path, filetype=filetype, **reader_kwargs)
        run_values = psm_list["run"].tolist()
        runs.update(value for value in run_values if isinstance(value, str) and value)
        if any(not (isinstance(value, str) and value) for value in run_values):
            runs.add(None)
        retention_times.extend(
            np.nan if value is None else float(value) for value in psm_list["retention_time"]
        )
    values = np.array(retention_times, dtype=float)
    missing = bool(np.any(np.isnan(values)) or np.all(values == 0))
    return runs, missing


def validate(metadata):
    """Return (errors, warnings) for a parsed composition metadata dict."""

    from resolve_psm_type import resolve

    filetype = resolve(metadata["extensions"], metadata["type"])

    generators = set(metadata["generators"])
    mode = metadata["spectra_mode"]
    reader_kwargs = metadata.get("reader_kwargs") or {}
    errors = []
    warnings = []

    if mode == "none":
        requiring = sorted(generators & set(SPECTRA_GENERATORS))
        if requiring:
            errors.append(
                "The feature generator(s) " + ", ".join(requiring) + " require spectrum "
                "files, but no spectra are provided."
            )
        if "deeplc" in generators:
            _, missing = parse_runs_and_retention_times(
                metadata["psm_files"], filetype, reader_kwargs
            )
            if missing:
                errors.append(
                    "DeepLC requires retention times, but the identification input does "
                    "not contain usable retention times and no spectra are provided to "
                    "read them from."
                )
    else:
        runs, missing = parse_runs_and_retention_times(
            metadata["psm_files"], filetype, reader_kwargs
        )
        spectra_used = bool(generators & set(SPECTRA_GENERATORS)) or (
            "deeplc" in generators and missing
        )
        if mode == "single":
            message = check_single_spectrum_runs(runs)
            if message:
                errors.append(message)
        else:
            coverage_errors, coverage_warnings = check_run_coverage(
                runs, [entry["name"] for entry in metadata["staged"]], spectra_used
            )
            errors.extend(coverage_errors)
            warnings.extend(coverage_warnings)

    return errors, warnings


def main():
    with open(sys.argv[1]) as handle:
        metadata = json.load(handle)
    try:
        errors, warnings = validate(metadata)
    except ValueError as error:
        sys.exit(str(error))
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
