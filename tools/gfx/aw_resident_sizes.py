# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,glob,os,collections,pickle; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__))); sys.path.insert(0,__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'..','codec'))
import numpy as np, artwalk as A, codec
nb,sets=A.load_gfx(__import__('os').environ['AW_TILES'],__import__('os').environ['AW_SETS'])
regs={k:tuple(v) for k,v in sets['regions'].items() if k not in('pool','rare')}
tiles=np.load(__import__('os').environ['AW_TILES'],mmap_mode='r')
srcs={}
codes=set()
for f in ('census_dumps','census_dumps_ui','census_found','census_m1pw','census_stills'):
    s=set()
    for l in open(__import__('os').environ['AW_ARTCENSUS']+f'/{f}.txt'):
        if l.split():
            c=int(l.split()[0],16)
            if c<len(tiles): s.add(c)
    srcs[f]=s; codes|=s
res={c for c in codes if not any(lo<=c<=hi for lo,hi in regs.values())}
solid=sorted(c for c in res if nb[c])
print('resident codes',len(res),'solid',len(solid))
ts=[bytes(np.asarray(tiles[c])) for c in solid]
e=codec.encode_set(ts,'hrd',N=4096)
sz=dict(zip(solid,[len(b) for b in e['blobs']]))
print('blob bytes',sum(sz.values()),'-> pages',sum(sz.values())/4096,'dict 16K = 4 pages')
pickle.dump(dict(solid=solid,sz=sz,srcs={k:sorted(v) for k,v in srcs.items()}),open('resident.pkl','wb'))
