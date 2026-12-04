# quantms-rescoring for Galaxy

Wrappers for the command line tools of
[quantms-rescoring](https://github.com/bigbio/quantms-rescoring), the feature
annotation and rescoring step of the quantms pipeline.

## Container

The wrappers use the upstream container
`ghcr.io/bigbio/quantms-rescoring:0.0.25` and declare no Conda requirement:
Bioconda carries 0.0.10 only, while 0.0.25 is the current release. The image is
`linux/amd64` only, about 5.8 GB compressed, and runs as root.

Tool and library versions inside the image (measured with `importlib.metadata`,
not assumed):

| Package | Version |
|---|---|
| quantms-rescoring | 0.0.25 |
| ms2pip | 4.2.0 |
| peptdeep (AlphaPeptDeep) | 1.4.1 |
| ms2rescore | 3.2.1 |
| pyopenms | 3.4.0 |
| DeepLC | 3.1.13 |
| psm-utils | 1.5.5 |

The image sets `HOME=/app` and `PEPTDEEP_HOME=/app`. Both are node-global and
root-owned, so every wrapper points them at its own working directory.

## Identification bundles

An OpenMS identification bundle (`.idparquet`) is a directory of four Parquet
tables. Galaxy represents it as a **list collection whose element identifiers are
the inner file names** (`psms.parquet`, `proteins.parquet`,
`protein_groups.parquet`, `search_params.parquet`), the same shape the OpenMS 3.6
wrappers use for their bundle outputs. The quantms-rescoring CLIs take a
directory, so `idparquet_bundle.py stage` rebuilds one from the collection and
rejects collections that are incomplete, misnamed, oversized or duplicated.

## Models

Model provisioning is not wired up yet. The tools that need models
(`msrescore2feature`, `transfer_learning`) are not in this suite at the time of
writing; the plan is to reuse the `ms2pip_models` data manager and add one for
AlphaPeptDeep models, as done for the MS2Rescore wrapper. DeepLC ships its
weights inside the package, so it needs no data manager.

## Tests

`psm_feature_clean` is tested with the upstream fixtures: the Comet bundle of the
TMT *Erwinia* test data and its 78 MB mzML. Those are large for a Galaxy test
directory; shrinking them is pending work. Assertions are structural (table sizes
and presence), because the writer inserts a fresh `uuid` and `creation_date` into
the Parquet footer, which makes byte comparison meaningless.
