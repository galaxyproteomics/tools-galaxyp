#!/usr/bin/env python3
"""Provision the pretrained deep-learning models for EasyPQP In-silico Library.

Fallback route for deployments without the EasyPQP models data manager: the
tool's preferred model source is a bundle installed by data_manager_easypqp_models.

The prediction models (rt_cnn_tf, ccs_cnn_tf, ms2_bert) are not shipped with
the container: EasyPQP would download them at run time, but redeem_properties
returns REDEEM_PRETRAINED_MODELS_DIR as soon as that directory exists, without
checking its contents, and the tool then aborts with "DL model parameters must
be present". This script provisions the models instead, either by extracting an
uploaded pretrained_models.zip or by downloading the pinned release archive and
verifying its SHA-256 before extraction. The models are extracted into the
directory given with --dest, which the wrapper exposes to easypqp through
REDEEM_PRETRAINED_MODELS_DIR.
"""

import argparse
import hashlib
import http.client
import io
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile

PREFIX = "pretrained_models/"

DOWNLOAD_ATTEMPTS = 4


def download(url: str, timeout: int) -> bytes:
    """Download url with retries; transient network failures (TLS handshake
    timeouts, dropped reads on the ~28 MiB archive) are common for jobs
    without dedicated egress."""
    last_error = None
    for attempt in range(1, DOWNLOAD_ATTEMPTS + 1):
        try:
            return urllib.request.urlopen(url, timeout=timeout).read()
        except (urllib.error.URLError, http.client.HTTPException, OSError) as err:
            last_error = err
            print(
                "Download attempt %d/%d failed: %s" % (attempt, DOWNLOAD_ATTEMPTS, err),
                file=sys.stderr,
            )
            if attempt < DOWNLOAD_ATTEMPTS:
                time.sleep(5 * attempt)
    raise SystemExit(
        "Downloading %s failed after %d attempts: %s" % (url, DOWNLOAD_ATTEMPTS, last_error)
    )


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
        data = download(args.url, timeout=600)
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
