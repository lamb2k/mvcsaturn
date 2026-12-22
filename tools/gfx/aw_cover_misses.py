# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,os,pickle,collections; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np, artwalk as A
nb,sets=A.load_gfx(__import__('os').environ['AW_TILES'],__import__('os').environ['AW_SETS'])
miss=pickle.load(open('globalmiss.pkl','rb'))
scan=pickle.load(open('scan_frames.pkl','rb'))
rom=A.Rom(__import__('os').environ['AW_PROG'])
regs={k:tuple(v) for k,v in sets['regions'].items() if k not in('pool','rare')}
found=collections.defaultdict(list)
for a,fi in scan:
    ents=fi[1]
    for b in range(4):
        tl=set()
        for c,at in ents:
            for x in A.expand(c,at,b<<16): tl.add(x)
        h=tl&miss
        if h: found[a].append((b,len(h),len(tl),len(ents)))
print(len(found))
for a,v in list(found.items())[:12]:
    print(hex(a),v)
