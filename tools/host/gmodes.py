#!/usr/bin/env python3
"""Game mode timeline of a golden (lane screens2): the IRQ index where the mode byte (0xff4105) changes, with the stage byte (0xff4113) and the four pick bytes (0xff40b1, b3, b5, b7).
Modes: 0 title and attract, 4 select and VS, 8 fight, 12 round end and win quote, 16 continue, 20 game over, 24 score table and attract pages.
usage: gmodes.py golden.bin   (prints one line; as a module: modes(path) -> ([(irq, mode, stage, picks)], irqs))"""
import struct, sys


def modes(path):
    f = open(path, "rb"); st = bytearray(0x12000); last = None; out = []; k = 0
    while True:
        h = f.read(72); n = f.read(4)
        if len(h) < 72:
            break
        for _ in range(struct.unpack(">I", n)[0]):
            w, c = struct.unpack(">HH", f.read(4)); st[w * 4:w * 4 + c * 4] = f.read(c * 4)
        if st[0x4105] != last:
            out.append((k, st[0x4105], st[0x4113], [st[0x40b1], st[0x40b3], st[0x40b5], st[0x40b7]])); last = st[0x4105]
        k += 1
    return out, k


if __name__ == "__main__":
    o, n = modes(sys.argv[1])
    print(sys.argv[1], "irqs", n, " ".join("%d:m%d" % (k, m) for k, m, s, p in o))
