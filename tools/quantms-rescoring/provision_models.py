#!/usr/bin/env python3
"""Fill the test-data model bundles from upstream - test hook only.

The tests of ``quantmsrescoring_msrescore2feature`` select the rows of
``test-data/ms2pip_models.loc`` and ``test-data/alphapeptdeep_models.loc``, which
are shaped exactly like the rows the two data managers write. The models
themselves are 6.5 MB (MS2PIP TMT) and 28.7 MB (AlphaPeptDeep v3), too large for
test-data, so the hidden ``provision_models`` parameter fetches them here before
the job stages the bundles.

Users are not affected: for them both bundles come from the data managers, and the
tool has no download path.

Destinations are the ``path`` columns of the selected rows. A job that runs in a
container may not be able to write into the tool's test-data tree, so each bundle
falls back to a directory in the job's working directory; the directories actually
used are written to ``--record`` (one per line: MS2PIP first), and the command line
stages from those.
"""

import argparse
import hashlib
import sys
import time
import urllib.request
from pathlib import Path

MS2PIP_MIRRORS = (
    "https://genesis.ugent.be/uvpublicdata/ms2pip/{filename}",
    "https://zenodo.org/records/13270668/files/{filename}",
)
#: Model files and digests of the ms2pip release the wrapper pins; the same values
#: the "MS2PIP models" data manager records (ms2pip's own hash table).
MS2PIP_MODELS = {
    "TMT": {
        "model_20190107_TMT_train_B.xgboost": "352073a591d45a2e3181818f5feef99c22755af7",
        "model_20190107_TMT_train_Y.xgboost": "d9a73bff21ab504bb91eb386f20cd8a86d60c95d",
    },
}
ALPHAPEPTDEEP_URL = (
    "https://github.com/MannLabs/alphapeptdeep/releases/download/"
    "pre-trained-models/pretrained_models_v3.zip"
)
ALPHAPEPTDEEP_NAME = "pretrained_models_v3.zip"
ALPHAPEPTDEEP_SHA256 = "345cb24154843ad320181b6feaeaf6e7a284d88f1b52dfe9648e0aa5d594b958"
#: Alphabetical, because the installer iterates in sorted order; only used to
#: report what is expected, the loaded members are validated by peptdeep itself.
ALPHAPEPTDEEP_MEMBERS = ("generic/charge.pth", "generic/ccs.pth", "generic/ms2.pth", "generic/rt.pth")

DOWNLOAD_ATTEMPTS = 3


def sha1_file(path):
    digest = hashlib.sha1()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(url, target, retries=DOWNLOAD_ATTEMPTS):
    """Download url to target, retrying transient failures."""
    last_error = None
    for attempt in range(1, retries + 1):
        print(f"Downloading {url} (attempt {attempt})", file=sys.stderr)
        tmp = target.with_suffix(target.suffix + ".tmp")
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
            if attempt < retries:
                time.sleep(5 * attempt)
    raise SystemExit(f"Could not download {url}: {last_error}")


def writable_directory(dest, fallback):
    """Return dest if it can be written to, else fallback (creating either)."""
    for candidate in (dest, fallback):
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".writable"
            probe.write_text("")
            probe.unlink()
            return candidate.resolve()
        except OSError as error:
            print(f"Cannot write to {candidate}: {error}", file=sys.stderr)
    raise SystemExit(f"Neither {dest} nor {fallback} is writable")


def provision_ms2pip(model, dest, fallback):
    files = MS2PIP_MODELS[model]
    bundle = writable_directory(dest, fallback)
    for filename, expected_sha1 in files.items():
        target = bundle / filename
        if target.is_file() and sha1_file(target) == expected_sha1:
            print(f"Reusing {filename}", file=sys.stderr)
            continue
        for template in MS2PIP_MIRRORS:
            fetch(template.format(filename=filename), target)
            actual = sha1_file(target)
            if actual == expected_sha1:
                break
            print(f"  digest mismatch ({actual}), trying the next mirror", file=sys.stderr)
            target.unlink()
        else:
            raise SystemExit(f"Could not obtain a verified copy of {filename}")
    print(f"MS2PIP {model} models in {bundle}", file=sys.stderr)
    return bundle


def provision_alphapeptdeep(dest, fallback):
    bundle = writable_directory(dest, fallback)
    target = bundle / ALPHAPEPTDEEP_NAME
    if not (target.is_file() and sha256_file(target) == ALPHAPEPTDEEP_SHA256):
        target.unlink(missing_ok=True)
        fetch(ALPHAPEPTDEEP_URL, target)
        actual = sha256_file(target)
        if actual != ALPHAPEPTDEEP_SHA256:
            target.unlink()
            raise SystemExit(
                f"{ALPHAPEPTDEEP_NAME} does not match the pinned SHA-256 "
                f"(expected {ALPHAPEPTDEEP_SHA256}, got {actual})"
            )
    else:
        print(f"Reusing {ALPHAPEPTDEEP_NAME}", file=sys.stderr)
    print(f"AlphaPeptDeep bundle in {bundle}", file=sys.stderr)
    return bundle


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ms2pip-dest", required=True, help="path column of the MS2PIP row.")
    parser.add_argument("--ms2pip-model", default="TMT", choices=sorted(MS2PIP_MODELS))
    parser.add_argument("--alphapeptdeep-dest", required=True, help="path column of the AlphaPeptDeep row.")
    parser.add_argument("--record", default="model_dirs", help="File receiving the two directories used.")
    parser.add_argument(
        "--fallback-root",
        default=".",
        help="Where bundles go when the test-data paths are not writable (container jobs).",
    )
    args = parser.parse_args()

    root = Path(args.fallback_root)
    ms2pip = provision_ms2pip(args.ms2pip_model, Path(args.ms2pip_dest), root / "models-ms2pip")
    alphapeptdeep = provision_alphapeptdeep(Path(args.alphapeptdeep_dest), root / "models-alphapeptdeep")
    Path(args.record).write_text(f"{ms2pip}\n{alphapeptdeep}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
