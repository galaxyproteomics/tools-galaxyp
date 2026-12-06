#!/usr/bin/env python
"""Install one MS2PIP fragmentation model as a Galaxy data manager bundle.

The model definition (file names and SHA-1 digests) is read from the installed
``ms2pip`` package rather than duplicated here, so the bundle is always validated
against the hashes of the ms2pip release that produced it. MS2PIP itself checks
those same digests at run time; see ``ms2pip._utils.xgb_models``.
"""

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

__version__ = "1.0.0"

GENESIS_URL = "https://genesis.ugent.be/uvpublicdata/ms2pip/{filename}"
ZENODO_URL = "https://zenodo.org/records/13270668/files/{filename}"


def sha1(path):
    digest = hashlib.sha1()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(16 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(filename, target, expected_sha1):
    """Download filename to target and verify its digest."""
    if target.is_file() and sha1(target) == expected_sha1:
        print(f"Reusing {target.name} (digest matches)", file=sys.stderr)
        return
    if target.is_file():
        print(f"Discarding {target.name}: digest does not match", file=sys.stderr)
        target.unlink()
    for template in (GENESIS_URL, ZENODO_URL):
        url = template.format(filename=filename)
        print(f"Downloading {url}", file=sys.stderr)
        try:
            with urllib.request.urlopen(url, timeout=300) as response, open(target, "wb") as out:
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    out.write(chunk)
        except Exception as error:  # noqa: BLE001 - try the next mirror
            print(f"  failed: {error}", file=sys.stderr)
            continue
        actual = sha1(target)
        if actual == expected_sha1:
            return
        print(f"  digest mismatch ({actual}), trying next mirror", file=sys.stderr)
        target.unlink()
    raise SystemExit(f"Could not obtain a verified copy of {filename}")


def resolve_models(only):
    """Return the MS2PIP MODELS dict, restricted to the requested model names."""
    from ms2pip.constants import MODELS

    # "HCD" is an alias defined after the dict literal; both are real keys.
    if not only:
        names = sorted(MODELS)
    else:
        names = []
        for name in only:
            if name not in MODELS:
                raise SystemExit(
                    f"Unknown MS2PIP model {name!r}. "
                    f"Available: {', '.join(sorted(MODELS))}"
                )
            names.append(name)
    return {name: MODELS[name] for name in names}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", action="append", default=[],
                        help="MS2PIP model name to install; repeatable. Default: all.")
    parser.add_argument("--ms2pip-version", default=None,
                        help="Only used for the record; default: installed version.")
    parser.add_argument("--install-dir", required=True,
                        help="Directory holding one model bundle per model name: "
                        "the output's extra_files_path, which Galaxy moves or bundles.")
    parser.add_argument("--out", required=True, help="data_manager_json output.")
    args = parser.parse_args()

    if args.ms2pip_version:
        ms2pip_version = args.ms2pip_version
    else:
        from importlib.metadata import version
        ms2pip_version = version("ms2pip")

    models = resolve_models(args.model)
    install_root = Path(args.install_dir)
    install_root.mkdir(parents=True, exist_ok=True)

    # name -> list of files, for the data manager record
    entries = []
    for name, definition in models.items():
        bundle = install_root / name
        bundle.mkdir(parents=True, exist_ok=True)
        filenames = list(definition["xgboost_model_files"].values())
        digests = []
        for filename in filenames:
            target = bundle / filename
            expected = definition["model_hash"][filename]
            fetch(filename, target, expected)
            digests.append(expected)
        entries.append(
            {
                "value": f"ms2pip_{ms2pip_version}_{name}",
                "name": f"MS2PIP {name} (ms2pip {ms2pip_version})",
                "version": ms2pip_version,
                "models": name,
                "files": ",".join(filenames),
                "sha1": ",".join(digests),
                # Relative to --install-dir; data_manager_conf.xml resolves it against
                # the output's extra_files_path.
                "path": name,
            }
        )
        print(f"Installed {name}: {len(filenames)} file(s) in {bundle}", file=sys.stderr)

    payload = {"data_tables": {"ms2pip_models": entries}}
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
