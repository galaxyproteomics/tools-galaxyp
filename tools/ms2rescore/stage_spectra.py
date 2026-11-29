"""Stage a spectrum collection using its run identifiers."""
import json
import os
import re
import sys
from itertools import pairwise


def main():
    with open(sys.argv[1]) as handle:
        entries = json.load(handle)
    names = sorted(entry["name"] for entry in entries)
    for name in names:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
            sys.exit(f"Invalid spectrum run name {name!r}: use letters, digits, dots, underscores and hyphens; start with a letter or digit.")
    for first, second in pairwise(names):
        if second.startswith(first):
            sys.exit(f"Ambiguous spectrum run names: {first!r} and {second!r}.")
    for entry in entries:
        extension = entry["extension"].lower()
        if extension not in ("mgf", "mzml"):
            sys.exit(f"Unsupported spectrum datatype: {extension!r}.")
        os.symlink(entry["path"], os.path.join("spectra", f"{entry['name']}.{extension}"))


if __name__ == "__main__":
    main()
