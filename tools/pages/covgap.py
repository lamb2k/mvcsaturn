#!/usr/bin/env python3
"""lane pages (RUNTIME 68): the coverage gap per fighter: census pieces (chars.bin of tools/build/matchpack.py) that no recorded fight or coverage script read (second tier: loaded at select or between rounds, never mid-fight).
usage: covgap.py CHARS_BIN ALLOW F8_DIR [F8_DIR ...]   Label HOST. Pieces counted as 4 KB frames (1.02 pages each); the fight read granules of those census pieces are listed too."""
import sys, glob, os, collections
cb = open(sys.argv[1], "rb").read(); AL = open(sys.argv[2], "rb").read()
core = [sum(1 << g for g in range(64) if AL[(p * 64 + g) * 8] & 1) for p in range(1024)]
read = collections.defaultdict(int); nf = collections.Counter(); fights = 0; byc = collections.defaultdict(set)
for d in sys.argv[3:]:
    for f in sorted(glob.glob(d + "/*.f8") + glob.glob(d + "/*/*.f8")):
        cur = None
        for l in open(f):
            w = l.split()
            if not w: continue
            if w[0] == "fight":
                cur = [int(x) for x in w[5:9]]; fights += 1
                for c in set(cur): nf[c] += 1
            else:
                m = int(w[3], 16) & ~core[int(w[0])]
                if m:
                    read[int(w[0])] |= m
                    for c in set(cur): byc[c].add(int(w[0]))
print("fights %d; pieces read by any fight %d (granules %d)" % (fights, len(read), sum(bin(m).count("1") for m in read.values())))
print("fighter | fights | census pieces | read by a fight with the fighter on the field | read by any fight at all | never read by any fight (second tier) pieces / pages")
tot = 0
for c in range(64):
    off = int.from_bytes(cb[c*4:c*4+2], "little"); cnt = int.from_bytes(cb[c*4+2:c*4+4], "little")
    if not cnt: continue
    L = [int.from_bytes(cb[256+2*(off+k):258+2*(off+k)], "little") for k in range(cnt)]
    own = sum(1 for p in L if p in byc[c]); anyr = sum(1 for p in L if p in read); never = [p for p in L if p not in read]
    print("%2d | %3d | %3d | %3d | %3d | %3d / %.0f" % (c, nf[c], len(L), own, anyr, len(never), len(never) * 4160 / 4096)); tot += len(never)
print("census pieces never read in %d fights, summed over fighters: %d" % (fights, tot))
