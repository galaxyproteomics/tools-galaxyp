#!/usr/bin/env python
"""Install the AlphaPeptDeep pretrained models as a Galaxy data manager bundle.

Unlike MS2PIP, AlphaPeptDeep publishes no checksums, and the archive is served from
a mutable release tag. This data manager therefore pins the digest of the archive it
was written against and refuses anything else, so an installed bundle is always the
bytes whose layout was validated: peptdeep's own ``is_model_zip`` accepts a zip that
contains ``generic/ms2.pth``, and ``ModelManager.load_installed_models`` loads
exactly ``generic/ms2.pth``, ``generic/rt.pth``, ``generic/ccs.pth`` and
``generic/charge.pth``. The verified digest is also recorded in the data table.

The archive is installed under the output's extra files, and the path recorded in
the table is relative to it: data_manager_conf.xml moves the directory to
``<managed data path>/alphapeptdeep/<value>``.

There is no reuse logic: --install-dir is the output's extra files directory, which
belongs to this job alone, so nothing can already be there. The archive is
downloaded once, checked for the members above, hashed and recorded; Galaxy moves
the directory away when it processes the JSON.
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

#: Digest of the archive this data manager was written against, as served on
#: 2026-12-04 (28715854 bytes). AlphaPeptDeep publishes no checksum and serves the
#: archive from a mutable release tag, so this is the only way to tell a verified
#: install from one of different bytes: it is the identity of the weight set whose
#: layout was validated against what peptdeep 1.4.1 loads. Verification is
#: deliberately strict - if upstream republishes the tag, this manager refuses to
#: install, and the version suffix is bumped once the new archive has been reviewed.
MODEL_SHA256 = "345cb24154843ad320181b6feaeaf6e7a284d88f1b52dfe9648e0aa5d594b958"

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


def download(target):
    """Fetch the archive and verify it is the one this data manager was built for."""
    print(f"Downloading {MODEL_URL}", file=sys.stderr)
    with urllib.request.urlopen(MODEL_URL, timeout=300) as response, open(target, "wb") as out:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    actual = sha256(target)
    if actual != MODEL_SHA256:
        raise SystemExit(
            "The archive served at "
            f"{MODEL_URL} is not the one this data manager was written against:\n"
            f"  expected sha256 {MODEL_SHA256}\n"
            f"  got      sha256 {actual}\n"
            "The release tag is mutable. Review the new archive, then update "
            "MODEL_SHA256 and bump the version suffix of this data manager."
        )
    # Implied by the digest, but it fails with a clearer message when someone bumps
    # MODEL_SHA256 for an archive whose layout does not match what the wrapper expects.
    missing = missing_members(target)
    if missing:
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
                        help="Directory holding the bundle: the output's extra_files_path, "
                        "which Galaxy moves or bundles. The recorded path is relative to it.")
    parser.add_argument("--out", required=True, help="data_manager_json output.")
    args = parser.parse_args()

    version = args.peptdeep_version
    value = f"alphapeptdeep_{MODEL_VERSION}_generic_{version}"
    bundle = Path(args.install_dir) / value
    bundle.mkdir(parents=True, exist_ok=True)
    target = bundle / ZIP_NAME
    download(target)

    payload = {
        "data_tables": {
            "alphapeptdeep_models": [
                {
                    "value": value,
                    "name": f"AlphaPeptDeep generic models {MODEL_VERSION} (peptdeep {version})",
                    "model_version": MODEL_VERSION,
                    "peptdeep_version": version,
                    "files": ",".join(MODEL_FILES),
                    "sha256": sha256(target),
                    "url": MODEL_URL,
                    # Relative to --install-dir, like the MS2PIP data manager:
                    # data_manager_conf.xml resolves it against the output's
                    # extra_files_path and moves the directory from there.
                    "path": value,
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
