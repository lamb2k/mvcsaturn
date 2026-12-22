#!/usr/bin/env python3
"""mvplay.py RUN [RUN ...] [--cmp]: the game modes a Ymir run went through (the mode byte 0xff4105 of the V lines of mv.log), with the game frame each mode began at, how long it lasted in game frames and in elapsed 60 Hz
frames (lane irqtime, docs/notes/lanes/83-irqtime.md). MODELLED-YMIR. `--cmp` compares the mode sequences of the runs given (equal = the same modes in the same order) and prints the set of modes each one reached.
A run that stops inside a mode (--fight-frames) ends with that mode open: the last segment is marked with a star and is not compared for length."""
import sys, os, re, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvan

F = 477273.0


def timeline(run):
    V, _ = mvan.parse(run.rstrip("/\\") + "/mv.log")
    V = [v for v in V if v["vb"] > 0]
    seg = []
    for v in V:
        if not seg or seg[-1]["mode"] != v["mode"]:
            seg.append(dict(mode=v["mode"], gf0=v["gf"], vb0=v["vb"], clk0=v["clkM"], gf1=v["gf"], clk1=v["clkM"], n=0))
        s = seg[-1]; s["gf1"] = v["gf"]; s["clk1"] = v["clkM"]; s["n"] += 1
    return seg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+"); ap.add_argument("--cmp", action="store_true")
    a = ap.parse_args()
    seqs = {}
    for r in a.runs:
        seg = timeline(r)
        name = os.path.basename(r.rstrip("/\\"))
        seqs[name] = [s["mode"] for s in seg]
        print(name, "modes:", " ".join("%d" % s["mode"] for s in seg))
        for i, s in enumerate(seg):
            print("   mode %2d from game frame %5d, %5d game frames, %6.0f elapsed frames, %d interrupts%s" % (s["mode"], s["gf0"], s["gf1"] - s["gf0"], (s["clk1"] - s["clk0"]) / F, s["n"], " *" if i == len(seg) - 1 else ""))
    def game(seq):
        """the modes up to the first return to mode 0 after mode 24 (the attract loop that follows starts demo fights): the part of the run that is the game's own"""
        if 24 in seq:
            i = seq.index(24)
            if 0 in seq[i:]: return seq[:i + seq[i:].index(0) + 1]
        return seq
    if a.cmp and len(seqs) > 1:
        ks = list(seqs)
        print("sets:", {k: sorted(set(v)) for k, v in seqs.items()})
        ref = game(seqs[ks[0]])
        for k in ks[1:]:
            g = game(seqs[k])
            print("%s against %s: %s (%s against %s)" % (k, ks[0], "same game mode sequence" if g == ref else "DIFFERENT sequence (%s)" % ("same set" if set(g) == set(ref) else "different set"), " ".join(map(str, g)), " ".join(map(str, ref))))


if __name__ == "__main__":
    main()
