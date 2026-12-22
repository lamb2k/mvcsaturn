#!/usr/bin/env python3
"""lane pages (RUNTIME 68): per fight ROM pieces from the host runner's ROMFIGHT logs (tools/host/host_kernel.c, env ROMFIGHT) against the census lists of the four fighters (chars.bin of tools/build/matchpack.py).
usage: rfan.py CHARS_BIN RF_FILE...   Label HOST. A piece counts as read by a fight when the fight asked for it with the frame cache emptied at the fight start (core pack pieces never load, so they are not in the count)."""
import sys, collections
cb = open(sys.argv[1], "rb").read()
def lst(c):
    off = int.from_bytes(cb[c*4:c*4+2], "little"); cnt = int.from_bytes(cb[c*4+2:c*4+4], "little")
    return [int.from_bytes(cb[256+2*(off+k):258+2*(off+k)], "little") for k in range(cnt)]
def parse(p):
    fights, loads = {}, collections.defaultdict(list)
    for l in open(p):
        w = l.split()
        if not w: continue
        if w[0] == "F": fights[int(w[1])] = (int(w[2]), [int(x) for x in w[3:7]])
        elif w[0] == "L": loads[int(w[1])].append((int(w[2]), int(w[3]), int(w[4])))
    return fights, loads
if __name__ == "__main__":
    print("route fight ids | census pieces of the four | fight read | read and in a list | read, in no list | listed, not read | fraction read of census | pre fight loads (not in fight) | first 400 vblanks")
    for p in sys.argv[2:]:
        fights, loads = parse(p)
        pre = {x[0] for x in loads.get(0, [])}
        for n, (irq, ids) in sorted(fights.items()):
            U = set()
            for c in set(ids):
                if c < 64: U |= set(lst(c))
            R = {x[0] for x in loads.get(n, [])}
            early = len({x[0] for x in loads.get(n, []) if x[1] - irq < 400})
            print("%s %d %s | %d | %d | %d | %d | %d | %.2f | %d | %d" % (p.split("/")[-1][:-3], n, ids, len(U), len(R), len(R & U), len(R - U), len(U - R), (len(R & U) / len(U)) if U else 0, len(pre), early))
