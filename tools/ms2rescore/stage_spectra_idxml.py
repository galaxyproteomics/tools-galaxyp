"""Stage mzML inputs under the run names recorded in the idXML's spectra_data.

MS2Rescore matches spectrum files to PSM runs by file name: for a spectrum
directory, the stem of every ``spectra_data`` entry of the idXML must be the
stem of a file in that directory. Galaxy stages inputs under opaque names, so
this helper reads the ``spectra_data`` list from the idXML and symlinks the
provided mzML datasets under the matching stems. It prints the spectrum path
to pass to MS2Rescore: the staging directory for merged idXML files (the
directory form is what MS2Rescore resolves per run), or the single staged
file for idXML files without ``spectra_data``. After staging, every run is
resolved with MS2Rescore's own path resolution logic, so that staging
problems fail early with a clear error instead of deep inside MS2Rescore.

Spectrum files are optional: only the MS2PIP feature generator reads them.
When none are provided, an empty staging directory is printed, which
MS2Rescore never resolves unless MS2PIP runs (the wrapper refuses to run
MS2PIP without spectra before this script is reached).

Runs inside the ms2rescore environment (pyopenms and ms2rescore are available
there).
"""

import sys
from pathlib import Path

import pyopenms as oms
from ms2rescore.utils import infer_spectrum_path

import check_spectrum_names


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        sys.exit("Usage: stage_spectra_idxml.py <idXML> <target directory> [<mzML files...>]")
    idxml_path, target_dir = args[:2]
    mzml_paths = args[2:]

    protein_ids, peptide_ids = [], []
    oms.IdXMLFile().load(idxml_path, protein_ids, peptide_ids)
    spectra_data = []
    if protein_ids and protein_ids[0].metaValueExists("spectra_data"):
        spectra_data = [Path(p.decode()) for p in protein_ids[0].getMetaValue("spectra_data")]

    target = Path(target_dir)
    for source in mzml_paths:
        if not Path(source).is_file():
            sys.exit(f"The mzML file '{source}' does not exist.")

    if not mzml_paths:
        # Spectra are only read by the MS2PIP feature generator; without them,
        # serve an empty staging directory so MS2Rescore gets a valid path.
        target.mkdir(parents=True, exist_ok=True)
        print(target)
        return

    if not spectra_data:
        # Single-run idXML without spectra_data: serve the one mzML file directly.
        if len(mzml_paths) != 1:
            sys.exit(
                "The idXML does not record source spectrum files (no spectra_data), so its "
                f"PSMs cannot be matched to multiple mzML files. {len(mzml_paths)} mzML "
                "files were provided; please provide exactly one."
            )
        target.mkdir(parents=True, exist_ok=True)
        link = target / "spectrum.mzml"
        link.symlink_to(Path(mzml_paths[0]).resolve())
        print(link)
        return

    if len(mzml_paths) != len(spectra_data):
        sys.exit(
            f"The idXML references {len(spectra_data)} spectrum file(s) "
            f"({', '.join(str(p) for p in spectra_data)}), but {len(mzml_paths)} mzML file(s) "
            "were provided. Provide one mzML file per entry of the idXML's spectra_data list, "
            "in the same order."
        )

    target.mkdir(parents=True, exist_ok=True)
    used_stems = set()
    stems = []
    for reference in spectra_data:
        stem = reference.stem
        if stem in used_stems:
            sys.exit(
                f"Duplicate run name '{stem}' in the idXML's spectra_data; the spectrum files "
                "cannot be staged unambiguously."
            )
        if set(stem) & set("*?[]"):
            sys.exit(
                f"Run name '{stem}' in the idXML's spectra_data contains glob metacharacters "
                "(*?[]); the spectrum files cannot be staged unambiguously."
            )
        used_stems.add(stem)
        stems.append(stem)
    # Reject prefix collisions before linking, using the same check as the
    # identifier-based staging helper of the ms2rescore 4 wrapper.
    try:
        check_spectrum_names.check(stems)
    except ValueError as error:
        sys.exit(str(error))
    for source, stem in zip(mzml_paths, stems):
        # The staged copy must carry the run stem and a proper mzML extension:
        # MS2Rescore resolves a run against the directory by globbing
        # '<stem>*', and its extension check would even accept the opaque
        # '.dat' name Galaxy stages inputs under (its '\.d' alternative is not
        # anchored). The content is guaranteed to be mzML by the input
        # parameter, so the suffix is fixed here instead of inherited from the
        # staged source file.
        link = target / (stem + ".mzml")
        link.symlink_to(Path(source).resolve())
    # MS2Rescore matches runs against files in a spectrum directory by file
    # name stem, so pass the staging directory itself. Verify every run
    # resolves, with MS2Rescore's own resolution logic, to exactly the file
    # staged for it: the glob could otherwise pick a different file when one
    # run name is a prefix of another (e.g. 'rep1' and 'rep10').
    for stem in sorted(used_stems):
        try:
            resolved = infer_spectrum_path(str(target), stem)
        except Exception as e:
            sys.exit(
                f"Could not stage the spectrum file for run '{stem}': {e}. The staged files "
                f"in '{target}' do not match the run names recorded in the idXML's "
                "spectra_data list."
            )
        if Path(resolved).stem != stem:
            sys.exit(
                f"Run '{stem}' resolves to '{resolved}' in the staging directory instead of the "
                f"file staged for it ('{stem}.mzml'); the run names in the idXML's spectra_data "
                "list are ambiguous (e.g. one is a prefix of another)."
            )
    print(target)


if __name__ == "__main__":
    main()
