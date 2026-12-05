# EasyPQP In-silico Library

Galaxy wrapper for the `insilico-library` subcommand of
[EasyPQP](https://github.com/grosenberger/easypqp): predicts a DIA-ready
spectral library directly from a protein FASTA with pretrained deep-learning
models (RT, ion mobility/CCS, MS2 intensities), without any DDA search. It
complements the [EasyPQP Convert / EasyPQP Library](../easypqp/) wrappers,
which build libraries from DDA search results.

## Why a Docker-Hub container instead of a biocontainer

The in-silico feature needs the `easypqp_rs` Rust backend (`easypqp[rust]`).
The bioconda `easypqp` recipe does not include it (and `easypqp-rs` is not
packaged on any conda channel), so no biocontainer can provide this tool. The
wrapper therefore pins the official upstream image
`grosenberger/easypqp:0.1.62`, which installs `easypqp[all]` including the
Rust backend, with pinned version tags on Docker Hub (precedent in this
repository: `diann`, `msconvert`). Requirements are container-only.

When upstream publishes a new easypqp release, bump `@TOOL_VERSION@` and the
container tag together.

## Pretrained models

The prediction models are not shipped with the container. EasyPQP would
auto-download them at run time, but the downloader built into easypqp-rs
0.1.13 fails silently (the error is swallowed and the tool aborts with
"DL model parameters must be present"), so the wrapper provisions the models
itself before every run:

- **download** (default): fetches the pinned models archive
  <https://github.com/singjc/redeem/releases/download/v0.1.0-alpha/pretrained_models.zip>
  (~28 MiB) and verifies its SHA-256
  (`15383eb3893814ae46f82b8b21877b54f3b89ca9bab211c419e32aff199aee64`) before
  extraction. Requires internet access from the job.
- **zip**: extracts an uploaded copy of the same archive (SHA-256 also
  verified), for deployments without job egress.

The models come from the `singjc/redeem` v0.1.0-alpha release referenced by
easypqp-rs; they are extracted into the job directory and located through the
`REDEEM_PRETRAINED_MODELS_DIR` environment variable.

## Test data

Both test datasets are the upstream fixtures of
[easypqp-rs](https://github.com/singjc/easypqp-rs)
(commit `8532591a3a7569082e6fd68b854adccdea9cd0d2`):

- `Q99536.fasta`: the 512-byte test proteome (human VAT-1 homolog).
- `Q99536_config.json`: the upstream test configuration (trypsin/P with
  length limits, QE instrument) used for the JSON-configuration test.

Test outputs are asserted structurally (line/column counts, peptide and decoy
markers) rather than by byte-exact fixtures: the deep-learning predictions are
deterministic for a given container build (verified byte-identical across
repeated runs), but floating-point results could in principle differ across
CPU feature sets, and the models archive is downloaded at test time.
