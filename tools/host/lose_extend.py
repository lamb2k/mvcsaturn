#!/usr/bin/env python3
"""Lose chain routes (lane screens2). For each pair route (the picks and the select path of tools/routes) write a copy that goes on to 11,000 frames with no input after the fight script:
the player stands still, the CPU wins, and the game goes through the round end, the win quote, the continue screen, game over, the score table and the attract loop. These routes are not on the
golden list of docs/notes/ROUTES.md (they are census inputs for tools/build/endpack.py, not regression routes).
usage: lose_extend.py OUTDIR [last=11000]   reads routes/pair_*.route next to this repo, writes OUTDIR/L_pair_xx_yy.route"""
import glob, os, pathlib, sys

out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
last = sys.argv[2] if len(sys.argv) > 2 else "11000"
root = pathlib.Path(__file__).resolve().parents[2] / "routes"
for f in sorted(glob.glob(str(root / "pair_*.route"))):
    n = os.path.basename(f)[:-6]
    lines = [l for l in pathlib.Path(f).read_text().splitlines() if l and not l.startswith("last")]
    (out / f"L_{n}.route").write_text(chr(10).join(lines + [f"last {last}"]) + chr(10))
    print(n)
