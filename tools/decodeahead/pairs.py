#!/usr/bin/env python3
"""decodeahead lane: labelled side by side stills, MAME next to the Saturn image on Yaba, paired by game mode and game frame counter (not wall clock). Stills stay outside git (game derived).
MAME stills: tools/gfx/cap.lua with GC_LITE=1 (full_<frame>.png and regs_<frame>.txt whose last line has "mode %04x stage %02x/%02x gamef %04x").
Yaba stills: ys.py (index.json with mode and gf per still).
usage: pairs.py MAME_DIR YABA_DIR OUT_DIR "label"        writes OUT_DIR/pair_<n>.png for every Yaba still that has a MAME still of the same mode within 12 game frames"""
import sys, json, re, pathlib
from PIL import Image, ImageDraw


def yaba(p):
    im = Image.open(p).convert("RGB").crop((0, 52, 800, 560))
    return im.resize((int(im.width * 360 / im.height), 360))


def mame(p):
    im = Image.open(p).convert("RGB")
    return im.resize((int(im.width * 360 / im.height), 360))


def main():
    md, yd, od, label = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), sys.argv[4]
    od.mkdir(parents=True, exist_ok=True)
    ms = []
    for f in sorted(md.glob("regs_*.txt")):
        t = f.read_text().strip().splitlines()[-1]
        m = re.search(r"mode ([0-9a-f]+) stage ([0-9a-f]+)/([0-9a-f]+) gamef ([0-9a-f]+)", t)
        if m:
            ms.append((int(m.group(1), 16), int(m.group(4), 16), (md / "snap" if (md / "snap").exists() else md) / f.name.replace("regs_", "full_").replace(".txt", ".png")))
    idx = json.loads((yd / "index.json").read_text())
    made = []
    for r in idx:
        best = None
        for mode, gf, p in ms:
            if mode == r["mode"] and abs(gf - r["gf"]) <= 12 and p.exists() and (best is None or abs(gf - r["gf"]) < abs(best[0] - r["gf"])):
                best = (gf, p)
        if not best:
            continue
        a, b = mame(best[1]), yaba(yd / f"sat_{r['n']:04d}.png")
        W = Image.new("RGB", (a.width + b.width + 10, 380), (40, 40, 40)); W.paste(a, (0, 20)); W.paste(b, (a.width + 10, 20))
        d = ImageDraw.Draw(W)
        d.text((4, 4), "MAME 0.289 (384 wide), game frame %d mode %x" % (best[0], r["mode"]), fill=(255, 255, 255))
        d.text((a.width + 14, 4), "Yaba EMULATOR (352 wide) %s, game frame %d" % (label, r["gf"]), fill=(255, 255, 255))
        out = od / f"pair_{r['n']:04d}.png"; W.save(out); made.append(str(out))
    print(len(made), "pairs", *made[:3])


if __name__ == "__main__":
    main()
