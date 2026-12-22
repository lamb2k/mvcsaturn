#!/usr/bin/env python3
"""Sound command map from a sweep.lua log (sw.txt): command (class, id) -> key-on segments (bank, start, end, loop, pitch).
A key-on = the Z80 writes a voice's end-address register (5) after its bank (0) and start (1), as tools/fit/qs_parse.py.
Segment byte address in the 8 MB sample ROM = bank<<16 | start (bank masked 0x7fff -> 128 banks of 64 KB, ROM is 8 MB).
Host tool. Tier: MAME (Z80 register tap). Register meanings are inferred from the writes and checked against the audio
(see AUDIO.md), not from the DSP source."""
import sys, os, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def parse(path):
    """-> (msgs [(frame, class, cmd)], keys [(frame, ch, bank, start, loop, end, pitch, vol)]).
    audio3: the bank register of channel c is written at block c-1 (see qsparse.py); the earlier version read the same block, which is the
    previous channel's bank, and gave neighbouring-channel banks."""
    import qsparse
    msgs = []
    for l in open(path):
        p = l.split()
        if p and p[0] == "S": msgs.append((int(p[1]), int(p[2]), int(p[3])))
    return msgs, qsparse.keyons(path)

def table(path):
    msgs, keys = parse(path)
    out = {}
    ki = 0
    for n, (f, cls, cmd) in enumerate(msgs):
        end = msgs[n + 1][0] if n + 1 < len(msgs) else f + 40
        ks = [k for k in keys if f <= k[0] < end]
        out[(cls, cmd)] = ks
    return out

if __name__ == "__main__":
    t = table(sys.argv[1])
    n = 0
    for (c, i), ks in sorted(t.items()):
        if ks:
            n += 1
            print(c, hex(i), [(k[0] - 0, k[1], hex(k[2]), hex(k[3]), hex(k[5])) for k in ks[:4]], len(ks))
    print(n, "commands with key-ons of", len(t))

def dump_json(swg, prefix, out):
    """cmdtable.json (work folder, not git): class 0 from the boot sweep; classes 1..7 per match setup n.
    entry = [[bank, start, end, loop_reg, pitch, vol], ...] for the key-ons the command produced."""
    import json
    def rows(t, cls):
        return {f"{i:02x}": [[k[2], k[3], k[5], k[4], k[6], k[7]] for k in ks] for (c, i), ks in sorted(t.items()) if c == cls and ks}
    tg = table(swg)
    res = {"class0": rows(tg, 0), "setups": {}}
    for n in range(15):
        t = table(f"{prefix}{n}/sw.txt")
        res["setups"][n] = {str(c): rows(t, c) for c in range(1, 8)}
    json.dump(res, open(out, "w"))
    return {c: len(v) for c, v in res["class0"].items()} and (len(res["class0"]), {n: {c: len(v) for c, v in s.items()} for n, s in res["setups"].items()})
