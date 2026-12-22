# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,pickle,json,collections,math; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__))); sys.path.insert(0,__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'..','codec'))
import numpy as np, artwalk as A, codec
nb,sets=A.load_gfx(__import__('os').environ['AW_TILES'],__import__('os').environ['AW_SETS'])
tiles=np.load(__import__('os').environ['AW_TILES'],mmap_mode='r')
S=sets['sets']; pool=set(S['pool']); rare=set(S['rare'])
regs={k:tuple(v) for k,v in sets['regions'].items() if k not in('pool','rare')}
scan=pickle.load(open('scan_frames.pkl','rb'))
own,kind=pickle.load(open('own_struct3.pkl','rb'))
tl=set(); nfr=0
for a,fi in scan:
    ents=fi[1]
    if not ents: continue
    for b in range(4):
        t=set()
        for c,at in ents:
            for x in A.expand(c,at,b<<16):
                if x<len(nb) and nb[x]: t.add(x)
        if not t: continue
        if len(t&rare)>=0.6*len(t):
            tl|=t; nfr+=1; break
print('rare observed',len(rare),'frames with >=60% rare tiles',nfr,'static partner-candidate tiles',len(tl),'of which observed rare',len(tl&rare),'outside rare/pool/regions',len([x for x in tl if x not in rare and x not in pool and not any(l<=x<=h for l,h in regs.values())]))
def clusters(s,gap=512):
    m=sorted(s); out=[]
    for x in m:
        if out and x-out[-1][1]<=gap: out[-1][1]=x
        else: out.append([x,x])
    return out
cl=clusters(tl)
print('clusters (gap 512 tiles)',len(cl),'observed rare clusters',len(clusters(rare)))
ts=[bytes(np.asarray(tiles[c])) for c in sorted(tl)]
e=codec.encode_set(ts,'hrd',N=4096)
b=sum(len(x) for x in e['blobs'])
print('hrd blob KB (one dictionary, shared)',round(b/1024),' rare observed KB',round(sum(len(x) for x in codec.encode_set([bytes(np.asarray(tiles[c])) for c in sorted(rare) if nb[c]],'hrd',N=4096)['blobs'])/1024))
