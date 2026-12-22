#!/usr/bin/env python3
"""Cart page gate (lane gfx 2): the art pack, the stage staging buffer and the cold code chunks may only sit in 4 KB pages of the program ROM image that the game never reads.
The page census is a 1,024 byte file of 0/1 marks (host_kernel.c env ROMCENSUS: 1 = the lifted code read that page). A page whose bytes differ from the program ROM and whose mark is 1
is a page the game reads that we overwrote: the first art pack (gfx lane 1) did that to 56 to 129 pages on the runtime lane's census.
usage: art_check.py CART.BIN PROG.BIN MARKS.BIN   exit 0 = no marked page changed, 1 = at least one (the pages are listed)
Also importable: check(cart, prog, marks) -> (changed_pages, bad_pages)."""
import sys


def check(cart: bytes, prog: bytes, marks: bytes):
    changed = [p for p in range(min(len(cart), len(prog)) // 4096) if cart[p * 4096:(p + 1) * 4096] != prog[p * 4096:(p + 1) * 4096]]
    bad = [p for p in changed if p < len(marks) and marks[p]]
    return changed, bad


if __name__ == "__main__":
    cart, prog, marks = (open(f, "rb").read() for f in sys.argv[1:4])
    changed, bad = check(cart, prog, marks)
    print(f"pages changed {len(changed)}, marked as read by the game {len(bad)}", ("; first: " + " ".join(map(str, bad[:20]))) if bad else "")
    sys.exit(1 if bad else 0)
