#!/usr/bin/env python
"""Convert MS2 model weights between PyTorch and safetensors.

Galaxy has a safetensors datatype but none for PyTorch checkpoints, so the tools
keep model weights at rest as safetensors and convert at the job boundary.
AlphaPeptDeep can only *load* a PyTorch file (`MS2ModelManager` globs
`<model_dir>/*ms2.pth` and `ModelInterface._load_model_from_pytorchfile` calls
`torch.load`), hence both directions.

Neither direction can execute code from the file being converted: writing
PyTorch means `torch.save`, which serialises its argument and runs nothing from
it, and reading PyTorch goes through `torch.load(..., weights_only=True)`, which
refuses anything that is not a tensor or a primitive.

Both conversions become obsolete once the image ships a peptdeep release that
contains MannLabs/alphapeptdeep#290: it makes ModelInterface.load and save accept
.safetensors (the format is chosen by suffix), resolves a safetensors member when
a .pth path is asked for inside a zip, and lets is_model_zip accept safetensors
archives. Dropping this script then needs two changes in quantms-rescoring, not
only a newer image: MS2ModelManager discovers external models with
glob("<model_dir>/*ms2.pth"), which silently ignores a .safetensors file and falls
back to the pretrained archive, and save_ms2_model hardcodes "retained_ms2.pth", so
the output format stays PyTorch even though the writer would honour the suffix.
"""

import argparse
import sys

import torch
from safetensors.torch import load_file, save_file

__version__ = "0.0.25"


def fail(message):
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def tensors_only(state):
    """Keep tensor entries, detached and contiguous.

    safetensors refuses tensors that share storage, and a state_dict saved by
    `torch.save` can contain them; cloning is the cheap way to be rid of both
    problems. It costs one copy in memory, which is fine for the MS2 model
    (~16 MB) this is used for.
    """
    if not isinstance(state, dict):
        fail(f"expected a state_dict, got {type(state).__name__}")
    tensors = {}
    for key, value in state.items():
        if isinstance(value, torch.Tensor):
            tensors[key] = value.detach().cpu().contiguous().clone()
    if not tensors:
        fail("the checkpoint contains no tensors")
    dropped = len(state) - len(tensors)
    if dropped:
        print(f"WARNING: dropped {dropped} non-tensor entries", file=sys.stderr)
    return tensors


def to_safetensors(source, target):
    state = tensors_only(torch.load(source, map_location="cpu", weights_only=True))
    save_file(state, target, metadata={"format": "pt"})
    print(f"Wrote {len(state)} tensors to {target}", file=sys.stderr)


def to_pytorch(source, target):
    state = tensors_only(load_file(source))
    torch.save(state, target)
    print(f"Wrote {len(state)} tensors to {target}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    safetensors_parser = sub.add_parser(
        "to-safetensors", help="PyTorch checkpoint to safetensors"
    )
    safetensors_parser.add_argument("source", help="Input .pth file")
    safetensors_parser.add_argument("target", help="Output .safetensors file")

    pytorch_parser = sub.add_parser(
        "to-pth", help="safetensors to PyTorch checkpoint"
    )
    pytorch_parser.add_argument("source", help="Input .safetensors file")
    pytorch_parser.add_argument("target", help="Output .pth file")

    args = parser.parse_args()
    if args.command == "to-safetensors":
        to_safetensors(args.source, args.target)
    else:
        to_pytorch(args.source, args.target)


if __name__ == "__main__":
    main()
