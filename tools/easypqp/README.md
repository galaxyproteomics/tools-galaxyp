# EasyPQP

Galaxy wrappers for [EasyPQP](https://github.com/grosenberger/easypqp), a
simple and fast pipeline to build OpenSWATH-compatible spectral libraries from
search engine results, as used by the
[DIAproteomics](https://www.openms.de/diaproteomics/) pipeline.

## Tools

- **EasyPQP Convert** (`easypqp_convert.xml`): converts PSM identifications
  (OpenMS idXML) together with the matching spectra (mzML, mzXML, MGF) into a
  PSM pickle (`.psmpkl`) and a peak pickle (`.peakpkl`). pepXML results are not
  supported; convert them to idXML first (e.g. with OpenMS IDFileConverter).
- **EasyPQP Library** (`easypqp_library.xml`): builds the spectral library TSV
  (PQP) from one or more pairs of pickles, including PSM/peptide/protein FDR
  re-estimation (or `--nofdr` for pre-filtered input), RT/IM alignment against
  a reference run (or provided reference file), consensus spectra generation,
  and per-run quantification tables.

## Naming convention

EasyPQP routes inputs by file name extension and pairs the pickles of the same
run by their base name. Both wrappers therefore stage inputs under the
sanitized name of the corresponding dataset: keep the default dataset names
produced by EasyPQP Convert when running EasyPQP Library, and name the PSM and
peak pickle of the same run identically.

## Test data

All test data derives from the nf-core test datasets used by the nf-core
`easypqp` modules:

- `HepG2_rep1_small.mzML` from
  <https://raw.githubusercontent.com/nf-core/test-datasets/modules/data/proteomics/msspectra/HepG2_rep1_small.mzML>
  (`modules` branch), trimmed with pyopenms 3.4.1 (biocontainer
  `quay.io/biocontainers/pyopenms:3.4.1--py312h6b06db6_2`) to the first 150 MS2
  spectra with identifications, keeping rank-1 hits only (interleaved MS1
  spectra retained; the trimmed mzML stays below the 1 MiB repository file
  size limit).
- `HepG2_rep1_small.idxml` from
  <https://raw.githubusercontent.com/nf-core/test-datasets/modules/data/proteomics/openms/HepG2_rep1_small.idXML>,
  trimmed to the peptide identifications matching the kept spectra.

The `HepG2_rep1_small_2.*` pickles were produced by running EasyPQP Convert on
the same trimmed inputs staged under the run name `HepG2_rep1_small_2`, i.e.
they are a synthetic replicate of the same run used to exercise multi-run
alignment and consensus generation.

All expected outputs were generated with the pinned container
`quay.io/biocontainers/easypqp:0.1.59--pyhdfd78af_0`. The pickles are pandas
`DataFrame.to_pickle` files: the peak pickles are byte-stable across runs,
while the PSM pickles are not byte-stable (PYTHONHASHSEED-dependent
serialization order) and are therefore compared with size assertions. The
`HepG2_rep1_small_precision4.*` pickles were generated with
`--max_psm_pep 0.4 --precision_digits 4`; they have the same byte size as the
default pickles, so the reduced product m/z precision is asserted on the
content of the rendered library TSV (`expected_precision4.library.tsv`)
instead.
`easypqp library` is run with `--nofdr` in the tests because the Comet `expect`
scores carried by the nf-core idXML are ignored by EasyPQP's idXML route (all
PEPs are 0), which makes the default pi0 bootstrap estimation fail even on the
full-size upstream test data; `--nofdr` is the upstream mode for input that was
already FDR-filtered (as in mhcquant workflows).
