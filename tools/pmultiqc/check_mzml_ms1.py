#!/usr/bin/env python3
"""Reject mzML without MS1 scans, which the pinned PMultiQC cannot process."""
import sys
import xml.etree.ElementTree as ET


def has_ms1(path):
    for _, element in ET.iterparse(path, events=("end",)):
        if element.tag.rsplit("}", 1)[-1] == "cvParam" and element.get("accession") == "MS:1000511" and element.get("value") == "1":
            return True
        element.clear()
    return False


if __name__ == "__main__":
    try:
        if not has_ms1(sys.argv[1]):
            sys.exit("PMultiQC mzIdentML requires mzML files containing MS1 spectra.")
    except (OSError, ET.ParseError) as error:
        sys.exit(f"Could not read mzML file: {error}")
