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

Runs inside the ms2rescore environment (pyopenms and ms2rescore are available
there).
"""

import sys
from pathlib import Path

import pyopenms as oms
from ms2rescore.utils import infer_spectrum_path


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        sys.exit("Usage: stage_spectra.py <idXML> <target directory> <mzML files...>")
    idxml_path, target_dir = args[:2]
    mzml_paths = args[2:]
    if not mzml_paths:
        sys.exit("No mzML files provided.")

    protein_ids, peptide_ids = [], []
    oms.IdXMLFile().load(idxml_path, protein_ids, peptide_ids)
    spectra_data = []
    if protein_ids and protein_ids[0].metaValueExists("spectra_data"):
        spectra_data = [Path(p.decode()) for p in protein_ids[0].getMetaValue("spectra_data")]

    target = Path(target_dir)
    for source in mzml_paths:
        if not Path(source).is_file():
            sys.exit(f"The mzML file '{source}' does not exist.")

    if not spectra_data:
        # Single-run idXML without spectra_data: serve the one mzML file directly.
        if len(mzml_paths) != 1:
            sys.exit(
                "The idXML does not record source spectrum files (no spectra_data), so its "
                f"PSMs cannot be matched to multiple mzML files. {len(mzml_paths)} mzML "
                "files were provided; please provide exactly one."
            )
        target.mkdir(parents=True, exist_ok=True)
        link = target / ("spectrum" + Path(mzml_paths[0]).suffix)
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
    for source, reference in zip(mzml_paths, spectra_data):
        stem = reference.stem
        if stem in used_stems:
            sys.exit(
                f"Duplicate run name '{stem}' in the idXML's spectra_data; the spectrum files "
                "cannot be staged unambiguously."
            )
        used_stems.add(stem)
        link = target / (stem + Path(source).suffix)
        link.symlink_to(Path(source).resolve())
    # MS2Rescore matches runs against files in a spectrum directory by file
    # name stem, so pass the staging directory itself. Verify every run
    # resolves with MS2Rescore's own path resolution logic, so staging
    # problems fail early with a clear error instead of deep inside
    # MS2Rescore.
    for stem in sorted(used_stems):
        try:
            infer_spectrum_path(str(target), stem)
        except Exception as e:
            sys.exit(
                f"Could not stage the spectrum file for run '{stem}': {e}. The staged files "
                f"in '{target}' do not match the run names recorded in the idXML's "
                "spectra_data list."
            )
    print(target)


if __name__ == "__main__":
    main()
