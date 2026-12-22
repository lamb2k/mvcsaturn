#!/usr/bin/env python3
"""decodeahead lane: the tiles of the first N entries of every animation list of every character (HOST: read from the program ROM with the formats of tools/gfx/artwalk.py).
Output: a flag file with one byte per tile key (2^18 bytes: 1 = in the first-frames set) and a per character count. These are the tiles a move needs on its first pictures, when decode ahead has no lead time.
usage: fastset.py prog.bin N out.flags [cat,cat,...]   (categories as the category number, the struct byte / 2; default all)"""
import sys, struct, collections
sys.path.insert(0, __file__.rsplit('/', 2)[0] + '/gfx') if '/' in __file__ else None
import importlib.util
spec = importlib.util.spec_from_file_location('artwalk', sys.argv[0].replace('decodeahead/fastset.py', 'gfx/artwalk.py').replace('decodeahead\fastset.py', 'gfx\artwalk.py'))
aw = importlib.util.module_from_spec(spec); spec.loader.exec_module(aw)
rom = aw.Rom(sys.argv[1]); N = int(sys.argv[2]); CATS = set(int(x) for x in sys.argv[4].split(",")) if len(sys.argv) > 4 else None
flags = bytearray(1 << 18)
per = {}
for ci in range(23):
    B = rom.l(aw.ROOT + 4 * ci)
    if not 0x100 < B < 0x400000: continue
    bank = (rom.w(0xe5580 + 2 * ci) & 0xff) >> 1 & 3
    first = rom.w(B); ncat = first // 2
    starts = [B + rom.sw(B + 2 * c) for c in range(ncat)]
    for c in range(1, ncat):
        if starts[c] < starts[c - 1]: starts = starts[:c]; break
    ncat = len(starts); lists = set(); lowest = 1 << 30
    for c in range(ncat):
        C = starts[c]; end = starts[c + 1] if c + 1 < ncat else lowest; k = 0
        while C + 2 * k < end and k < 4096:
            off = rom.w(C + 2 * k)
            if off and off < 2 * (k + 1): break
            if off:
                A = C + off; lowest = min(lowest, A)
                if c + 1 == ncat: end = lowest
                if not A & 1 and (CATS is None or c in CATS): lists.add(A)
            k += 1
    keys = set()
    for A in lists:
        E = A
        for j in range(N):
            if E & 1 or E < 0x100 or E + 20 > 0x400000: break
            d0 = rom.w(E + 2); fp = rom.l(E + 4) & 0xffffff
            if fp:
                fi = aw.frame_info(rom, fp)
                if fi:
                    for code16, attr in fi[1]:
                        for t in aw.expand(code16, attr, bank << 16): keys.add(t & 0x3ffff)
            if d0 & 0x8000: break
            E += 16
    for t in keys: flags[t] = 1
    per[ci] = (len(lists), len(keys))
open(sys.argv[3], 'wb').write(flags)
print('N', N, 'distinct first-frame tiles', sum(flags), 'per char (lists, tiles):', per)
