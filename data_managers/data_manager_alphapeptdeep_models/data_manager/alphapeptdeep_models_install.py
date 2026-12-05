#!/usr/bin/env python
"""Install the AlphaPeptDeep pretrained models as a Galaxy data manager bundle.

Unlike MS2PIP, AlphaPeptDeep publishes no checksums and the model zip is served
from a mutable release tag, so a bundle cannot be verified against an upstream
truth. What can be checked is the layout the consumer relies on: peptdeep's own
``is_model_zip`` accepts a zip that contains ``generic/ms2.pth``, and
``ModelManager.load_installed_models`` loads exactly ``generic/ms2.pth``,
``generic/rt.pth``, ``generic/ccs.pth`` and ``generic/charge.pth``. Those four
members are therefore required, and the observed SHA-256 of the zip is recorded
in the data table so a bundle stays auditable after the tag moves.
"""

import argparse
import hashlib
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

__version__ = "1.0.0"

# peptdeep's default, from constants/default_settings.yaml ("model_url").
MODEL_URL = "https://github.com/MannLabs/alphapeptdeep/releases/download/pre-trained-models/pretrained_models_v3.zip"
ZIP_NAME = "pretrained_models_v3.zip"
#: The weight set has its own version (v3 above), independent of the peptdeep
#: release that loads it. Consumers key on this one: a new archive may change the
#: layout, a peptdeep patch release does not.
MODEL_VERSION = re.search(r"pretrained_models_(.+)\.zip", ZIP_NAME).group(1)

# The four members ModelManager.load_installed_models loads; generic/ms2.pth is
# also the marker peptdeep's is_model_zip() tests for.
MODEL_FILES = (
    "generic/ms2.pth",
    "generic/rt.pth",
    "generic/ccs.pth",
    "generic/charge.pth",
)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(16 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def missing_members(path):
    """Return the required members that path lacks, or raise if it is not a zip."""
    try:
        with zipfile.ZipFile(path) as archive:
            present = set(archive.namelist())
    except zipfile.BadZipFile:
        return list(MODEL_FILES)
    return [name for name in MODEL_FILES if name not in present]


def fetch(target, force=False):
    """Download the model zip unless a structurally valid copy is already there.

    Reuse is decided by layout, not by checksum: there is no published digest to
    compare against. force re-downloads, which is what an administrator wants
    after the mutable upstream tag has moved.
    """
    if force and target.is_file():
        print(f"Discarding {target.name}: forced re-download", file=sys.stderr)
        target.unlink()
    if target.is_file() and not missing_members(target):
        print(f"Reusing {target.name} (layout is complete)", file=sys.stderr)
        return
    if target.is_file():
        print(f"Discarding {target.name}: layout is incomplete", file=sys.stderr)
        target.unlink()
    print(f"Downloading {MODEL_URL}", file=sys.stderr)
    with urllib.request.urlopen(MODEL_URL, timeout=300) as response, open(target, "wb") as out:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    missing = missing_members(target)
    if missing:
        target.unlink()
        raise SystemExit(
            "Downloaded archive does not contain the expected AlphaPeptDeep models, "
            f"missing: {', '.join(missing)}. The upstream release tag is mutable; "
            "check whether the model layout changed."
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--peptdeep-version", required=True,
                        help="peptdeep release this bundle is installed for; recorded in the table.")
    parser.add_argument("--install-dir", required=True,
                        help="Directory holding the model bundle.")
    parser.add_argument("--out", required=True, help="data_manager_json output.")
    parser.add_argument("--force", action="store_true",
                        help="Re-download even if a structurally valid archive is present.")
    args = parser.parse_args()

    bundle = Path(args.install_dir)
    bundle.mkdir(parents=True, exist_ok=True)
    target = bundle / ZIP_NAME
    fetch(target, force=args.force)

    version = args.peptdeep_version
    payload = {
        "data_tables": {
            "alphapeptdeep_models": [
                {
                    "value": f"alphapeptdeep_{MODEL_VERSION}_generic_{version}",
                    "name": f"AlphaPeptDeep generic models {MODEL_VERSION} (peptdeep {version})",
                    "model_version": MODEL_VERSION,
                    "peptdeep_version": version,
                    "files": ",".join(MODEL_FILES),
                    "sha256": sha256(target),
                    "url": MODEL_URL,
                    "path": str(bundle),
                }
            ]
        }
    }
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
    print(f"Installed {target.name} ({target.stat().st_size} bytes) in {bundle}", file=sys.stderr)


if __name__ == "__main__":
    main()
