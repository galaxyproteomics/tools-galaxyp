"""Reject ambiguous run names before MS2Rescore's prefix-based file discovery."""


def check(names):
    """Raise ValueError if any name is a prefix of another."""
    names = sorted(names)
    for first, second in zip(names, names[1:]):
        if second.startswith(first):
            raise ValueError(
                f"Ambiguous spectrum run names: {first!r} and {second!r}. "
                "MS2Rescore matches spectrum filenames by prefix. Use unique run names "
                "that are not prefixes of each other, updating the PSM run names too."
            )


def main():
    import json
    import sys

    with open(sys.argv[1]) as handle:
        names = json.load(handle)
    try:
        check(names)
    except ValueError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
