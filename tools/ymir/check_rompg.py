"""Verify resident program data before any on-demand page replaces ROMPG.

The observer writes each bus word as a little-endian host uint32. The pack
table uses signed little-endian offsets. Compare the linked bases and live
pointers independently because startup can contain compiler-folded bases.
"""
import argparse
from pathlib import Path
import struct


def check(table, bases, pointers, marks, packed, cart):
    """Require the 4 MiB, 1024-piece layout with every ROM page represented.

    The dump spans the marked cart prefix. Ignore art or code in unmarked
    pages. Run at a quiet boot boundary before piece replacement.
    """
    if any(len(b) != 4096 for b in (table, bases, pointers)):
        raise ValueError("expected 1024 words in each table")
    if len(marks) != 1024 or max(marks) != 1:
        raise ValueError("expected a nonempty binary page map")
    if len(packed) != 4194304 or len(cart) != (marks.rindex(1) + 1) * 4096:
        raise ValueError("wrong cart or program pack length")
    expected = struct.unpack("<1024i", table)
    linked = struct.unpack("<1024i", bases)
    live = struct.unpack("<1024I", pointers)
    for page, offset in enumerate(expected):
        if offset % 64 or not -4032 <= offset < len(cart):
            raise ValueError(f"missing or invalid base at page {page}")
        if linked[page] != offset:
            raise ValueError(f"linked base differs at page {page}")
        if live[page] != 0x02400000 + offset:
            raise ValueError(f"live ROMPG differs at page {page}")
    for page, used in enumerate(marks):
        if used:
            start = page * 4096
            words = struct.unpack_from("<1024I", cart, start)
            if struct.pack(">1024I", *words) != packed[start:start+4096]:
                raise ValueError(f"packed bytes differ on cart page {page}")
    return sum(marks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("field", type=int)
    args = parser.parse_args()

    def sample(name):
        return (args.capture / f"{name}{args.field}.bin").read_bytes()

    n = check((args.pack / "rompack.tab").read_bytes(), sample("base"), sample("ptr"),
              (args.pack / "rompack_marks.bin").read_bytes(),
              (args.pack / "rompack.bin").read_bytes(), sample("cart"))
    print(f"field {args.field} matched 1024 bases, 1024 pointers and {n} packed cart pages")
