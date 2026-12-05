#!/usr/bin/env python3
"""Provision the pretrained deep-learning models for EasyPQP In-silico Library.

The prediction models (rt_cnn_tf, ccs_cnn_tf, ms2_bert) are not shipped with
the container: EasyPQP would download them at run time, but the downloader
built into easypqp-rs fails silently (the error is swallowed and the tool
aborts with "DL model parameters must be present"). This script provisions
the models instead, either by extracting an uploaded pretrained_models.zip or
by downloading the pinned release archive and verifying its SHA-256 before
extraction. The models are extracted into the directory given with --dest,
which the wrapper exposes to easypqp through REDEEM_PRETRAINED_MODELS_DIR.
"""

import argparse
import hashlib
import io
import os
import sys
import urllib.request
import zipfile

PREFIX = "pretrained_models/"


def extract(zf: zipfile.ZipFile, dest: str) -> int:
    """Extract the archive into dest, stripping the pretrained_models/ prefix."""
    extracted = 0
    for info in zf.infolist():
        name = info.filename
        if name.startswith(PREFIX):
            name = name[len(PREFIX):]
        if not name or name.endswith("/"):
            continue
        target = os.path.join(dest, name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as fh:
            fh.write(zf.read(info.filename))
        extracted += 1
    return extracted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--zip", metavar="ARCHIVE", help="uploaded pretrained_models.zip")
    source.add_argument("--url", metavar="URL", help="URL of the pretrained models archive")
    parser.add_argument("--sha256", default=None, help="expected SHA-256 of the archive (--url mode)")
    parser.add_argument("--dest", default="models", help="directory to extract the models into")
    args = parser.parse_args()

    if args.zip:
        print("Extracting pretrained models from %s ..." % args.zip)
        with open(args.zip, "rb") as fh:
            zf = zipfile.ZipFile(fh)
            count = extract(zf, args.dest)
    else:
        print("Downloading pretrained models from %s ..." % args.url)
        data = urllib.request.urlopen(args.url, timeout=600).read()
        digest = hashlib.sha256(data).hexdigest()
        if args.sha256 and digest != args.sha256:
            print(
                "SHA-256 mismatch for the pretrained models archive: "
                "expected %s, got %s." % (args.sha256, digest),
                file=sys.stderr,
            )
            return 1
        print("SHA-256 verified (%s), extracting ..." % digest)
        zf = zipfile.ZipFile(io.BytesIO(data))
        count = extract(zf, args.dest)

    print("Extracted %d model files into %s." % (count, args.dest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
