# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,os,pickle,collections; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np, artwalk as A
nb,sets=A.load_gfx(__import__('os').environ['AW_TILES'],__import__('os').environ['AW_SETS'])
regs={k:tuple(v) for k,v in sets['regions'].items() if k not in('pool','rare')}
S=sets['sets']; obs={k[:-4]:set(v) for k,v in S.items() if k.endswith(':obs')}
tree,sc=pickle.load(open('tree_scan_sets.pkl','rb'))
U=set()
for n in regs: U|=tree[n]|sc[n]
allobs=set().union(*obs.values())
miss=allobs-U
print('obs total',len(allobs),'global miss',len(miss))
# group misses into runs
m=sorted(miss); runs=[]; 
for x in m:
    if runs and x==runs[-1][1]+1: runs[-1][1]=x
    else: runs.append([x,x])
print(len(runs),'runs; sizes',collections.Counter(min(b-a+1,20) for a,b in runs).most_common(6))
print([(hex(a),b-a+1) for a,b in runs[:40]])
pickle.dump(miss,open('globalmiss.pkl','wb'))
