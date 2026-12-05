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

## Search engine identifications

The tools whose `--idparquet` is repeatable take a `<repeat>` with one bundle per
search engine, and pass one flag per staged bundle. Order does not matter: the
merge priority (Comet, then MS-GF+, then Sage) is read from each bundle's
`search_params.parquet`, and a merged run is marked by renaming the search engine
to `quantms-consensus-rescoring`. Engines are merged; runs are not, so a batch of
independent runs belongs in separate invocations, not in one job.

`sage2feature` is the exception: it takes a single bundle.

## Model weights at rest

Fine-tuned MS2 weights travel through Galaxy as **safetensors**, not as PyTorch
checkpoints: Galaxy has a safetensors datatype and none for `.pth`, and loading a
`.pth` executes a pickle. `model_weights.py` converts at the job boundary,
because AlphaPeptDeep can only load a PyTorch file (`MS2ModelManager` globs
`<model_dir>/*ms2.pth`). Both directions are safe: writing PyTorch means
`torch.save`, which runs nothing from its argument, and reading it goes through
`torch.load(..., weights_only=True)`.

Two things to know about the weights. `ModelInterface.save` writes five files
(`retained_ms2.pth` plus `.txt`, `.model.py`, `.model_const.yaml`,
`.param.yaml`), but the consumer reads only the weights, so the metadata is
dropped. And the load uses `load_state_dict(strict=False)`, so a checkpoint that
does not match the architecture loads partially and only logs a warning.

`msrescore2feature` therefore accepts a fine-tuned model as a safetensors dataset
and stages it as `models/retained_ms2.pth`. `--save_retrain_model` is not
offered: `alphapeptdeep.py:552` calls `model_weights.save_ms2_model()` without the
`save_model_dir` argument that `ms2_model_manager.py:347` requires, so it raises
`TypeError`. Fine-tuned models come from the transfer learning tool.

## Not wrapped: sage2feature

`sage2feature` fails on every real bundle in quantms-rescoring 0.0.25, so there is
no wrapper. Upstream reads the search parameters as if `sp_metavalues` were a
dict, but `ParquetReader` returns a numpy array of metavalue dicts, and the
resulting `IndexError` is not in the `except (KeyError, AttributeError,
RuntimeError)` list:

```sh
rescoring sage2feature --idparquet comet.idparquet --output_dir out \
    --feat_file sage_feature_names.tsv
# IndexError: only integers, slices ... are valid indices
#   at quantmsrescore/sage_feature.py:53
```

`quantmsrescore/snr.py:150-172` has the loop-based version that works, so the fix
is a straight port. Upstream had one (`17a7f9e6 fixed`) and reverted it the same
day (`dc01531c revert`). The command only merges feature names from a TSV into
`search_params.parquet`, so no test data is missing on our side — only a working
upstream implementation.

## Models

Not yet used by the tools in this suite (`msrescore2feature` and
`transfer_learning` are pending), but the provisioning is decided:

| Model | Weights | Data manager |
|---|---|---|
| DeepLC 3.1.13 | inside the wheel (`deeplc/mods/*.keras`) | none needed |
| MS2PIP 4.2.0 | downloaded; digests compiled into `ms2pip.constants.MODELS` | `data_manager_ms2pip_models` (shared with the MS2Rescore wrapper) |
| AlphaPeptDeep 1.4.1 | downloaded; **no published checksum** | `data_manager_alphapeptdeep_models` |

AlphaPeptDeep is the odd one out: the image ships no weights (only IM2Deep ships
`.ckpt` files, and those belong to ms2rescore's ion-mobility generator), and
peptdeep fetches `pretrained_models_v3.zip` from a mutable release tag without
publishing a digest. The data manager therefore checks the archive layout — the
four `generic/*.pth` members that `ModelManager.load_installed_models` loads, of
which `generic/ms2.pth` is also peptdeep's own `is_model_zip` marker — and records
the observed SHA-256 for audit.

The model tools must filter their bundle select on `@PEPTDEEP_VERSION@`, which
the data manager records; keep it equal to the token in
`data_manager_alphapeptdeep_models`.

## The transfer_learning tool

Trains one model for one project and returns `retrained_model.safetensors`. It is
the only tool whose spectra must be named to match: `transfer_learning` picks the
mzML for each bundle by comparing `basename(reference_file_name)` from
`psms.parquet`, which a Galaxy dataset name would never satisfy, so
`idparquet_bundle.py stage-transfer` reads the reference names from the bundles and
stages the spectrum file under that name. All bundles must refer to the same run,
because the tool trains one model; that is checked while staging.

The saved model is the **winner** of the comparison against the pretrained model,
so without `--force_transfer_learning` it can be the pretrained weights.

## Upstream safetensors support

This suite keeps weights at rest as safetensors and converts at the job boundary
because the image ships peptdeep 1.4.1, which only loads PyTorch checkpoints.
`MannLabs/alphapeptdeep#290` adds safetensors loading and saving, safetensors
members in the pretrained zips, `is_model_zip` accepting safetensors archives, and
optional SHA256 verification. Once a release containing it reaches the image, the
`to-pth` staging conversion in `msrescore2feature` becomes unnecessary, the
AlphaPeptDeep data manager can validate a safetensors archive instead of the four
`generic/*.pth` members, and the hash it records can be verified rather than only
observed.

## Tests

The model-dependent options are exercised by tests that are committed commented
out, because the models cannot be committed (MS2PIP TMT is 5.6 MB, AlphaPeptDeep
28.7 MB) and CI must not download them. The instructions are in the comment above
them. Use the **TMT** MS2PIP model for these fixtures: they are TMT labelled, and
HCD2021 correlates at 0.32, which the built-in validation correctly rejects —
leaving a green run with no features added.

That behaviour is worth knowing independently of the tests: a poorly fitting
model is skipped rather than fatal, so a successful job does not prove features
were added. The tool help says so.

Assertions are sizes only, measured against the small fixtures. The Parquet writer compresses with snappy, so a text
assertion such as `has_text` passes or fails by luck, and when it fails Galaxy
dumps the whole binary file into the test report.


The fixtures are a **100-PSM subset** of the upstream TMT *Erwinia* test data:
852 KB in total, of which 716 KB is the mzML, which holds exactly the spectra those
PSMs reference. `test-data/build_fixtures.py` documents how they were derived from
the upstream directories and regenerates them; the subset keeps the PSMs of both
search engines for the same spectra, so the merge tests stay meaningful. Every PSM
must still find its spectrum — otherwise the tools filter it out silently and the
size assertions would pass on empty output. Assertions are structural
(table sizes and presence), because the writer inserts a fresh `uuid` and
`creation_date` into the Parquet footer, which makes byte comparison meaningless.

Three tests: one engine, two engines (asserting the merge marker
`quantms-consensus-rescoring` in `search_params.parquet`), and an incomplete
bundle, which must fail. Row counts were checked against the upstream expected
bundle for the single-engine case (5586 PSMs, 2426 proteins, 0 protein groups, 1
search parameter row — identical) and for the merged case the upstream regression
property holds: 7676 PSMs, no infinite scores.
