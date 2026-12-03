"""Stage a spectrum collection using its run identifiers."""
import json
import os
import re
import sys
from itertools import pairwise

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


def stage(entries, target="spectra"):
    """Validate run names and symlink each entry into target.

    entries: [{"name": ..., "path": ..., "extension": ...}]
    Raises ValueError with a user-facing message on invalid input.
    """
    names = sorted(entry["name"] for entry in entries)
    for name in names:
        if not NAME.fullmatch(name):
            raise ValueError(
                f"Invalid spectrum run name {name!r}: use letters, digits, dots, "
                "underscores and hyphens; start with a letter or digit."
            )
    for first, second in pairwise(names):
        if second.startswith(first):
            raise ValueError(f"Ambiguous spectrum run names: {first!r} and {second!r}.")
    for entry in entries:
        extension = entry["extension"].lower()
        if extension not in ("mgf", "mzml"):
            raise ValueError(f"Unsupported spectrum datatype: {extension!r}.")
        os.symlink(entry["path"], os.path.join(target, f"{entry['name']}.{extension}"))


def main():
    with open(sys.argv[1]) as handle:
        entries = json.load(handle)
    try:
        stage(entries)
    except ValueError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
