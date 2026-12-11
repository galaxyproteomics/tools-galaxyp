#!/usr/bin/env python
"""Install the EasyPQP in-silico (ReDeeM + AlphaPeptDeep) models as a Galaxy bundle.

``easypqp insilico-library`` does not ship its prediction models, and the
downloader built into ``redeem_properties`` returns early whenever
``REDEEM_PRETRAINED_MODELS_DIR`` already exists, so a job cannot provision them
itself. This data manager installs them once, into the layout
``easypqp-cli/src/input.rs`` hard-codes (the output's extra files, and from there
into the managed data path):

    redeem/20251205_100_epochs_min_max_rt_cnn_tf.safetensors      RT model
    redeem/20251205_500_epochs_early_stopped_100_min_max_ccs_cnn_tf.safetensors
                                                                 CCS model
    alphapeptdeep/generic/ms2.pth                                 MS2 model
    alphapeptdeep/generic/{rt,ccs,ms2}.pth.model_const.yaml       architecture constants

Two model families, one directory, hence one bundle:

* the RT and CCS checkpoints are ReDeeM's own (candle, architectures
  ``rt_cnn_tf`` / ``ccs_cnn_tf``) and exist nowhere else;
* the MS2 checkpoint and, more importantly, the ``.model_const.yaml`` files the
  loader passes as ``constants_path`` for RT, CCS *and* MS2 are AlphaPeptDeep's
  generic set (a checkpoint and its constants file are one loadable unit).

The archive itself is deleted once its files are extracted; it is only the
transport, and keeping it would double the size of an installed bundle.

The pinned archive is a superset of AlphaPeptDeep's ``pretrained_models_v3.zip``:
its whole ``alphapeptdeep/`` subtree (the 20 files of ``generic/``) is byte-identical
to the v3 archive, which is why ``MODEL_VERSION`` is v3. The pinned SHA-256 is what
keeps that honest - a rebase onto a newer AlphaPeptDeep weight set would change
the archive hash and fail here instead of silently pairing new constants with
checkpoints trained against the old ones. Installing the whole archive also means a
bundle needs no other data manager.
"""

import argparse
import hashlib
import json
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

__version__ = "1.0.0"

#: ReDeeM release the archive is taken from; it also names the archive itself.
REDEEM_VERSION = "0.1.0-alpha"
MODEL_URL = (
    "https://github.com/singjc/redeem/releases/download/"
    f"v{REDEEM_VERSION}/pretrained_models.zip"
)
ARCHIVE_NAME = "pretrained_models.zip"
#: SHA-256 of the released archive, verified on every install. Unlike the
#: AlphaPeptDeep release tag this asset is versioned, so a digest exists.
ARCHIVE_SHA256 = "15383eb3893814ae46f82b8b21877b54f3b89ca9bab211c419e32aff199aee64"
ARCHIVE_PREFIX = "pretrained_models/"
#: AlphaPeptDeep weight set vendored in the archive, identified by comparing the
#: 20 members of its alphapeptdeep/ subtree against pretrained_models_v3.zip
#: (all byte-identical). The loader passes these constants to the ReDeeM
#: checkpoints, so the pair must not be mixed across weight sets.
MODEL_VERSION = "v3"

#: What ``easypqp-cli/src/input.rs`` opens when no model is configured
#: explicitly. charge.pth is part of the archive but not referenced by 0.1.59.
LOADER_FILES = (
    "redeem/20251205_100_epochs_min_max_rt_cnn_tf.safetensors",
    "redeem/20251205_500_epochs_early_stopped_100_min_max_ccs_cnn_tf.safetensors",
    "alphapeptdeep/generic/ms2.pth",
    "alphapeptdeep/generic/ms2.pth.model_const.yaml",
    "alphapeptdeep/generic/rt.pth.model_const.yaml",
    "alphapeptdeep/generic/ccs.pth.model_const.yaml",
)

DOWNLOAD_ATTEMPTS = 3


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(target, url):
    """Download the archive from url to target, retrying transient failures."""
    last_error = None
    for attempt in range(1, DOWNLOAD_ATTEMPTS + 1):
        print(f"Downloading {url} (attempt {attempt})", file=sys.stderr)
        tmp = target.with_suffix(".zip.tmp")
        try:
            with urllib.request.urlopen(url, timeout=600) as response, open(tmp, "wb") as out:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            tmp.replace(target)
            return
        except Exception as error:  # noqa: BLE001 - retried below
            last_error = error
            tmp.unlink(missing_ok=True)
            if attempt < DOWNLOAD_ATTEMPTS:
                time.sleep(5 * attempt)
    raise SystemExit(f"Could not download {url}: {last_error}")


def get_archive(install_dir, url):
    """Return the verified archive inside install_dir, downloading it if needed."""
    archive = install_dir / ARCHIVE_NAME
    if archive.is_file() and sha256_file(archive) == ARCHIVE_SHA256:
        print(f"Reusing {archive.name} (digest matches)", file=sys.stderr)
        return archive
    if archive.is_file():
        print(f"Discarding {archive.name}: digest does not match", file=sys.stderr)
        archive.unlink()
    download(archive, url)
    actual = sha256_file(archive)
    if actual != ARCHIVE_SHA256:
        archive.unlink()
        raise SystemExit(
            f"The downloaded {ARCHIVE_NAME} does not match the pinned SHA-256 "
            f"(expected {ARCHIVE_SHA256}, got {actual}). The release asset of "
            f"v{REDEEM_VERSION} was replaced; check whether the model set changed "
            "before updating ARCHIVE_SHA256."
        )
    return archive


def strip_prefix(name):
    """Archive member name relative to the model directory, or None."""
    if not name.startswith(ARCHIVE_PREFIX):
        return None
    relative = name[len(ARCHIVE_PREFIX):]
    return relative or None


def extract(archive, bundle, only=None):
    """Extract archive into bundle, stripping ARCHIVE_PREFIX; return file count.

    ``only`` restricts extraction to members whose relative path starts with one
    of the given prefixes (used when the AlphaPeptDeep files are linked instead).
    """
    count = 0
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            relative = strip_prefix(info.filename)
            if relative is None or info.is_dir():
                continue
            if only is not None and not relative.startswith(tuple(only)):
                continue
            target = bundle / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                dst.write(src.read())
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--install-dir",
        required=True,
        help="Directory holding the model bundle: the output's extra_files_path, which "
        "Galaxy moves or bundles. The recorded path is relative to it.",
    )
    parser.add_argument("--out", required=True, help="data_manager_json output.")
    parser.add_argument(
        "--url",
        default=MODEL_URL,
        help="Where the archive is fetched from; the pinned URL by default, or a "
        "mirror of the same file. Its SHA-256 is always verified.",
    )
    args = parser.parse_args()

    bundle = Path(args.install_dir)
    bundle.mkdir(parents=True, exist_ok=True)
    archive = get_archive(bundle, args.url)

    extracted = extract(archive, bundle)
    print(f"Extracted {extracted} model files", file=sys.stderr)

    # The archive is only the transport: the loader reads the extracted files, so
    # do not keep a second 28 MB copy of them next to it in the data path.
    archive.unlink(missing_ok=True)
    print(f"Removed {ARCHIVE_NAME} after extraction", file=sys.stderr)

    missing = [name for name in LOADER_FILES if not (bundle / name).is_file()]
    if missing:
        raise SystemExit(
            "The installed bundle is incomplete, the loader would not find: "
            + ", ".join(missing)
        )

    value = f"easypqp_redeem_{REDEEM_VERSION}_{MODEL_VERSION}"
    payload = {
        "data_tables": {
            "easypqp_models": [
                {
                    "value": value,
                    "name": f"EasyPQP in-silico models (ReDeeM {REDEEM_VERSION}, AlphaPeptDeep {MODEL_VERSION})",
                    "redeem_version": REDEEM_VERSION,
                    "alphapeptdeep_model_version": MODEL_VERSION,
                    "files": ",".join(LOADER_FILES),
                    "sha256": ARCHIVE_SHA256,
                    "url": args.url,
                    # Relative to --install-dir, like the MS2PIP data manager:
                    # data_manager_conf.xml resolves it against the output's
                    # extra_files_path and moves the directory from there.
                    "path": bundle.name,
                }
            ]
        }
    }
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
    print(f"Installed {value} in {bundle}", file=sys.stderr)


if __name__ == "__main__":
    main()
