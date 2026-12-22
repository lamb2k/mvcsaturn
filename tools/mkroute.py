#!/usr/bin/env python3
"""Turn a named-edge sequence into a golden.lua route file.

usage: mkroute.py --config CFG SEQ OUT [--last N]
SEQ lines: "frame field value" (value 0 or 1), same format tools/probe.lua reads; '#' starts a comment.
OUT lines: "frame word" (bit i is entry i of inputs.route_bits) and "last N". Real ports only, no memory pokes.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kit" / "tools"))
import cfg  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("seq")
    ap.add_argument("out")
    ap.add_argument("--last", type=int, required=True)
    a = ap.parse_args()
    bits = [f for _, f in cfg.get(cfg.load(a.config), "inputs.route_bits")]
    edges = {}
    for line in pathlib.Path(a.seq).read_text().splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        frame, rest = line.split(None, 1)
        name, val = rest.rsplit(None, 1)
        if name not in bits:
            sys.exit(f"unknown field {name!r}")
        edges.setdefault(int(frame), []).append((bits.index(name), int(val)))
    word, out = 0, []
    for frame in sorted(edges):
        for i, v in edges[frame]:
            word = (word | 1 << i) if v else (word & ~(1 << i))
        out.append(f"{frame} {word}")
    out.append(f"last {a.last}")
    pathlib.Path(a.out).write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
