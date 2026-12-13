#!/usr/bin/env python3
"""Fill an EasyPQP model bundle from the pinned release archive - test hook only.

This script exists for one reason: the job tests of ``easypqp_insilico`` need the
real prediction models, 25 MB that test-data cannot hold, so a test points the
``easypqp_models`` table at an empty directory and sets the hidden
``provision_models`` parameter. The job then downloads the archive that the
EasyPQP models data manager installs and unpacks it where that table row says the
bundle is.

Users are not affected: for them the models come from the data manager, and the
tool neither downloads nor accepts an uploaded archive.

``--dest`` is the bundle directory named by the selected table row. If it already
holds the six files the loader opens - the round trip case, where the row comes
from the data manager - nothing is downloaded and nothing is written there. A job
that runs in a container may not be able to write into it (the tool's test-data
tree is mounted read-only), so on failure the models go to ``--fallback`` instead;
the directory actually used is written to ``--record``, and the command line
symlinks that one.
"""

import argparse
import hashlib
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

PREFIX = "pretrained_models/"
ARCHIVE_NAME = "pretrained_models.zip"
DOWNLOAD_ATTEMPTS = 3

#: What ``easypqp-cli/src/input.rs`` opens when no model is configured explicitly.
LOADER_FILES = (
    "redeem/20251205_100_epochs_min_max_rt_cnn_tf.safetensors",
    "redeem/20251205_500_epochs_early_stopped_100_min_max_ccs_cnn_tf.safetensors",
    "alphapeptdeep/generic/ms2.pth",
    "alphapeptdeep/generic/ms2.pth.model_const.yaml",
    "alphapeptdeep/generic/rt.pth.model_const.yaml",
    "alphapeptdeep/generic/ccs.pth.model_const.yaml",
)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url, target, expected_sha256):
    """Return a verified archive at target, downloading it once if needed."""
    if target.is_file() and sha256_file(target) == expected_sha256:
        print(f"Reusing {target.name}", file=sys.stderr)
        return target
    target.unlink(missing_ok=True)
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
            break
        except Exception as error:  # noqa: BLE001 - retried below
            last_error = error
            tmp.unlink(missing_ok=True)
            if attempt < DOWNLOAD_ATTEMPTS:
                time.sleep(5 * attempt)
    else:
        raise SystemExit(f"Could not download {url}: {last_error}")
    actual = sha256_file(target)
    if actual != expected_sha256:
        target.unlink()
        raise SystemExit(
            f"{target.name} does not match the pinned SHA-256 (expected "
            f"{expected_sha256}, got {actual})"
        )
    return target


def extract(archive, dest):
    """Unpack archive into dest, stripping the pretrained_models/ prefix."""
    count = 0
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            if not info.filename.startswith(PREFIX) or info.is_dir():
                continue
            relative = info.filename[len(PREFIX):]
            if not relative:
                continue
            target = dest / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                dst.write(src.read())
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True, help="Pinned model archive.")
    parser.add_argument("--sha256", required=True, help="SHA-256 of that archive.")
    parser.add_argument("--dest", required=True, help="Bundle directory of the table row.")
    parser.add_argument(
        "--fallback",
        default="provisioned_models",
        help="Directory to use when --dest is not writable (container jobs). Must "
        "not be the name the job symlinks to the models.",
    )
    parser.add_argument(
        "--record",
        default="models_dir",
        help="File that receives the directory the models were unpacked into.",
    )
    args = parser.parse_args()

    dest = Path(args.dest)
    # Round trip: when the selected row is a bundle the data manager installed, the
    # models are already there - and a container job may not even be able to write
    # into that directory - so leave it alone and only report it.
    if all((dest / name).is_file() for name in LOADER_FILES):
        print(f"{dest} already holds the models, nothing to do", file=sys.stderr)
        Path(args.record).write_text(f"{dest.resolve()}\n", encoding="utf-8")
        return

    archive = download(args.url, Path(ARCHIVE_NAME), args.sha256)

    for candidate in (dest, Path(args.fallback)):
        try:
            count = extract(archive, candidate)
        except OSError as error:
            print(f"Cannot unpack into {candidate}: {error}", file=sys.stderr)
            continue
        print(f"Unpacked {count} model files into {candidate}", file=sys.stderr)
        used = candidate.resolve()
        break
    else:
        raise SystemExit("Could not unpack the models into any writable directory")

    missing = [name for name in LOADER_FILES if not (used / name).is_file()]
    if missing:
        raise SystemExit("The unpacked models are incomplete, missing: " + ", ".join(missing))

    Path(args.record).write_text(f"{used}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
