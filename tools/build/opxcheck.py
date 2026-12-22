#!/usr/bin/env python3
"""OPX coverage check (lane screens 3, extended by lane fit2, HOST). The runtime reads the 68000 opcode view (PC relative tables, jump tables) through OPX ranges (rt.c opx_find); a byte outside every range falls back
to the plain data view, which is the encrypted ROM, so the game reads garbage (RUNTIME 49: the score table scramble). This lists the bytes of the given censuses (host_kernel.c BYTECENSUS .op files, one bit a
byte of the 4 MB ROM, little endian) that no range list holds.
Since lane matchcode OPX.BIN holds only the resident part; every overlay group of OVL.BIN carries its own list (footer of the group: u32 offset of the list from the group start, blob format of OPX.BIN) and the
runtime registers it when the group is loaded (rt.c opx_find). With --ovl the check takes the union of OPX.BIN and every group's list: a census byte is covered when the resident list or some group's list has it
(a group is loaded when its code runs, so a byte that only group g's list holds is read only by code that runs after g was loaded; the check does not prove that order, it proves the byte exists in some list).
usage: opxcheck.py OPX.BIN [--ovl OVL.BIN] [--lose-only-report] CENSUS.op [CENSUS.op ...]   exit 1 when any byte is uncovered. Prints per source: resident bytes, group bytes, and the census bytes only a group covers."""
import sys, pathlib

def ranges_of(blob, base=0):
    n = int.from_bytes(blob[base:base + 4], "big")
    return [(int.from_bytes(blob[base + 4 + 12 * i:base + 8 + 12 * i], "big"), int.from_bytes(blob[base + 8 + 12 * i:base + 12 + 12 * i], "big")) for i in range(n)]

def mask_of(rng):
    m = 0
    for st, ln in rng: m |= ((1 << ln) - 1) << st
    return m

def group_ranges(ovl):
    """-> list of (group, ranges) of an OVL.BIN v2: sectors 0 and 1 hold 'OVLE', n, n x (first sector, bytes); the group's footer is its last 8 bytes (u16 code bytes, u16 relocations, u32 list offset, 0 none)"""
    assert ovl[:4] == b"OVLE", "not an OVL.BIN"
    n = int.from_bytes(ovl[4:8], "big"); out = []
    for g in range(n):
        sec = int.from_bytes(ovl[8 + 8 * g:12 + 8 * g], "big"); nb = int.from_bytes(ovl[12 + 8 * g:16 + 8 * g], "big"); o = sec * 2048
        oo = int.from_bytes(ovl[o + nb - 4:o + nb], "big")
        out.append((g, ranges_of(ovl, o + oo) if oo else []))
        if oo: assert oo < nb, "group %d: list offset past the group" % g
    return out

if __name__ == "__main__":
    args = sys.argv[1:]; ovl = None
    if "--ovl" in args: i = args.index("--ovl"); ovl = pathlib.Path(args[i + 1]).read_bytes(); del args[i:i + 2]
    ob = pathlib.Path(args[0]).read_bytes(); rng = ranges_of(ob)
    bits = 0
    for f in args[1:]: bits |= int.from_bytes(pathlib.Path(f).read_bytes(), "little")
    res = mask_of(rng); grp = 0; ng = 0; gb = 0
    if ovl is not None:
        for g, r in group_ranges(ovl):
            if r: ng += 1; gb += sum(l for _, l in r); grp |= mask_of(r)
    miss = bits & ~(res | grp); nm = bin(miss).count("1"); only_g = bin(bits & grp & ~res).count("1")
    print("OPX.BIN %d ranges, %d bytes; %d groups with a list, %d bytes (union %d bytes); census %d bytes; covered by the resident list %d, only by a group list %d; not covered %d"
          % (len(rng), sum(l for _, l in rng), ng, gb, bin(res | grp).count("1"), bin(bits).count("1"), bin(bits & res).count("1"), only_g, nm))
    if nm:
        firsts = [i for i in range(0x400000) if (miss >> i) & 1][:8]
        print("first uncovered:", " ".join(hex(i) for i in firsts))
    sys.exit(1 if nm else 0)
