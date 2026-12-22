# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,pickle,json,collections,math; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__))); sys.path.insert(0,__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'..','codec'))
import numpy as np, artwalk as A, codec
nb,sets=A.load_gfx(__import__('os').environ['AW_TILES'],__import__('os').environ['AW_SETS'])
tiles=np.load(__import__('os').environ['AW_TILES'],mmap_mode='r')
regs={k:tuple(v) for k,v in sets['regions'].items() if k not in('pool','rare')}
S=sets['sets']; pool=set(S['pool']); rare=set(S['rare']); allobs=set()
for k,v in S.items(): allobs|=set(v)
rom=A.Rom(__import__('os').environ['AW_PROG'])
bank=[rom.w(0xe5580+2*i)//2 for i in range(23)]
def runs(s):
    m=sorted(s); out=[]
    for x in m:
        if out and x-out[-1][1]<=64: out[-1][1]=x
        else: out.append([x,x])
    return out
def enc_kb(tset,lo,hi):
    codes=sorted(tset); ts=[bytes(np.asarray(tiles[c])) for c in codes]
    e=codec.encode_set(ts,'hrd',N=4096)
    b=sum(len(x) for x in e['blobs'])
    return (b+16384+4*(hi-lo+1))/1024
out={}
for ci in (0,8,16,17,18,19,20,21,22):
    r=A.walk_char(rom,ci)
    t=set()
    for fp,fi in r['frames'].items():
        if not fi: continue
        for c,a in fi[1]:
            for x in A.expand(c,a,bank[ci]<<16):
                if x<len(nb) and nb[x]: t.add(x)
    inreg=collections.Counter()
    for x in t:
        n=[k for k,(lo,hi) in regs.items() if lo<=x<=hi]
        inreg[n[0] if n else ('pool' if x in pool else 'rare' if x in rare else 'outside all sets')]+=1
    outside={x for x in t if not any(lo<=x<=hi for lo,hi in regs.values())}
    rr=runs(outside) if outside else []
    kb=enc_kb(outside,min(outside),max(outside)) if len(outside)>10 else 0
    out[ci]=dict(tiles=len(t),regions=dict(inreg),outside=len(outside),outside_runs=[(hex(a),hex(b)) for a,b in rr[:8]],outside_kb=round(kb,1))
    print(ci,'bank',bank[ci],'tiles',len(t),dict(inreg.most_common(4)),'outside regions',len(outside),'KB(hrd est)',round(kb,1),[(hex(a),hex(b)) for a,b in rr[:4]])
json.dump(out,open('t3.json','w'),indent=1)
