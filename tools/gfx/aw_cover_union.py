# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,os,pickle,collections; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np, artwalk as A
nb,sets=A.load_gfx(__import__('os').environ['AW_TILES'],__import__('os').environ['AW_SETS'])
regs={k:tuple(v) for k,v in sets['regions'].items()}
S=sets['sets']; obs={k[:-4]:set(v) for k,v in S.items() if k.endswith(':obs')}
tree,sc=pickle.load(open('tree_scan_sets.pkl','rb'))
for name,(lo,hi) in regs.items():
    if name in('pool','rare'): continue
    u=tree[name]|sc[name]
    miss=obs[name]-u
    inreg=sum(1 for x in u if lo<=x<=hi)
    print('%-17s union-in-region %5d / region %5d  obs %5d miss %4d'%(name,inreg,sum(1 for x in range(lo,hi+1) if nb[x]),len(obs[name]),len(miss)), sorted(miss)[:6])
