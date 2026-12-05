# epicore

Galaxy wrapper for [epicore](https://github.com/AG-Walz/epicore) 0.1.7, which maps
immunopeptidomics peptide identifications back to a reference proteome to identify
shared consensus epitope regions ("epicores"). The wrapper mirrors the epicore call
of the [nf-core/mhcquant](https://github.com/nf-core/mhcquant) EPICORE module
(`generate-epicore-csv` with `--html`); the module's MultiQC general statistics
merging is pipeline glue and is intentionally excluded — run QC with
[pmultiqc](https://github.com/galaxyproteomics/tools-galaxyp/tree/master/tools/pmultiqc)
instead.

## Test data

Generated with `quay.io/biocontainers/epicore:0.1.7--pyhdfd78af_0`:

- `epicore_reference_proteome.fasta`: four human proteins (HSP90AB1, SH3BP4, O4C45,
  OR4B1) extracted from the nf-core test dataset
  `UP000005640_9606_500prot.fasta` (nf-core/test-datasets, commit `a777f567`).
- `epicore_evidence_small.tsv`: ten peptide identifications for these proteins in the
  column layout of the mhcquant TextExporter output (`sequence`, `accessions`,
  `unique_accessions`, `intensity_cf`, `mz`, `rt`, `score`, `COMET:xcorr`):
  a nested HLA ligand set around `HLKEDQTEY` in HSP90AB1, the `KASEQAKVV` set in
  SH3BP4, a two-protein shared olfactory receptor peptide, and one peptide whose
  protein is absent from the subset proteome (exercises epicore's documented
  peptide-removal path). Intensities and mz/rt/score values are representative
  placeholders.
- `epicore_evidence_small.xlsx`: the same table as `epicore_evidence_small.tsv`,
  converted cell-for-cell with openpyxl inside the pinned container; exercises the
  xlsx evidence route (epicore selects the reader by file name extension). Verified
  to produce a byte-identical mapping output to the tsv route.
- `epicore_evidence_mismatch.tsv`: single peptide claimed for a protein that does not
  contain it (expected-failure test).
- `pep_cores_mapping_default.tsv` / `pep_cores_mapping_nointensity.tsv`: pinned
  pep-cores mapping outputs (with/without intensity column). The mapping output is
  byte-identical across runs and Python hash seeds; the HTML reports embed a
  matplotlib timestamp and are therefore asserted structurally, not compared.
