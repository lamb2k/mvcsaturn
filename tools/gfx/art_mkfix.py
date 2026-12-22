"""lane artload (100): art_mkfix.py CI EXTRAS.txt OUTDIR: full size fighter art file MX<CI>.BIN (MVT5 la, as tools/gfx/artq_full.py, which reproduces the shipped file byte for byte after mvt5_to6 and mvt6_vlc2) with the tile codes of EXTRAS.txt (hex, one a line) added to the fighter's tile set (then tools/gfx/mvt5_to6.py and mvt6_vlc2.py, as the disc pack folder was made: the file of this lane's baseline run is byte for byte the shipped MX16). env as artq_full.py."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, mixed_plan as P, art75_build as B
ci = int(sys.argv[1]); extras = {int(l.split()[0], 16) for l in open(sys.argv[2]) if l.strip()}; out = sys.argv[3]
E = P.env()
base = set(E["files"][ci]["tiles"])
nb = E["tiles"]
add = {c for c in extras if c < len(nb) and c not in base}
E["files"][ci]["tiles"] = set(base) | add
print("ci", ci, "tiles", len(base), "+", len(add), "new (", len(extras) - len(add), "already in the file or out of range)")
p = P.plan(ci, dict(P.RULES["tiers"]["T0_full"]))
assert not p["shrunk"]
blob, r = B.build(ci, p, "la", 256)
os.makedirs(out, exist_ok=True)
open(os.path.join(out, "MX%02d.BIN" % ci), "wb").write(blob + bytes(-len(blob) % 4096))
print("MX%02d.BIN" % ci, "pages", (len(blob) + 4095) // 4096, "file_bytes", r["file_bytes"])
