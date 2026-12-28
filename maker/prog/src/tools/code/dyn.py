"""Close the code map over a MAME execution trace. Executed word addresses that the static map does not cover become roots
(run starts only, jump-table spans excluded), the map is rebuilt in CFG_MODE=dyn, repeat until nothing new.
usage: dyn.py COUNTS.tsv [MAXITER]     Needs MVC_CODE_OUT/cfg_full.json first. Output: dynroots.txt, cfg_dyn.json."""
import json, os, pathlib, subprocess, sys
OUT = pathlib.Path(os.environ["MVC_CODE_OUT"])
HERE = pathlib.Path(__file__).parent
C = {}
for l in open(sys.argv[1]):
    a, n = l.split()
    C[int(a, 16)] = int(n)
ex = sorted(a for a in C if a < 0x100000)
roots = set()
if (OUT / "dynroots.txt").exists():
    roots = {int(x, 16) for x in (OUT / "dynroots.txt").read_text().split()}
cfgf = OUT / "cfg_full.json"
for it in range(int(sys.argv[2]) if len(sys.argv) > 2 else 5):
    d = json.load(open(cfgf))
    seen = {int(k, 16): v for k, v in d["seen"].items()}
    cover = set()
    for a, n in seen.items():
        cover.update(range(a, a + n, 2))
    for t, tg in d["tables"].items():
        t = int(t, 16)
        cover.update(range(t, t + 4 * len(tg) + 4, 2))
    out = [a for a in ex if a not in cover]
    new, prev = set(), None
    for a in out:
        if prev is None or a - prev > 6:
            new.add(a)
        prev = a
    new -= roots
    print(f"iter {it}: executed words {len(ex)}, uncovered {len(out)}, new run-start roots {len(new)}")
    if not new:
        break
    roots |= new
    (OUT / "dynroots.txt").write_text(" ".join(f"{x:x}" for x in sorted(roots)))
    subprocess.run([sys.executable, "-I", str(HERE / "cfg68k.py"), "build"], env=dict(os.environ, CFG_MODE="dyn"), check=True,
                   stdout=subprocess.DEVNULL)
    cfgf = OUT / "cfg_dyn.json"
print("final map:", cfgf)
