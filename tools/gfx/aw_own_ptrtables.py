# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,os,json,pickle,collections,re; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np, artwalk as A
rom=A.Rom(__import__('os').environ['AW_PROG'])
own,kind=pickle.load(open('own_struct.pkl','rb'))
rmask,routes,cm=pickle.load(open('own_rmask.pkl','rb'))
read=rmask!=0
L=open('sweep.txt').read().split('\n')
tabs={}
for i,l in enumerate(L):
    m=re.match(r'([0-9a-f]+) (?:movea\.l|lea\.l) #?\$?([0-9a-f]+)(?:\.l)?, (a\d)',l)
    if not m: continue
    T=int(m.group(2),16)
    if T<0x1000 or T>0x400000: continue
    if any(re.search(r'move\.w \$52\(a\d\), d\d',w) for w in L[i+1:i+6]): tabs.setdefault(T,[]).append(m.group(1))
ptr={}
for T in sorted(tabs):
    l=[rom.l(T+4*i) for i in range(23)]
    if all(0x1000<=x<0x400000 for x in l) and len(set(l))>6: ptr[T]=l
print('ptr tables',[hex(t) for t in ptr])
skip={0xe5524,0xe560a}   # already walked
own2=own.copy(); kind2=kind.copy()
blocks=[]
for T,l in ptr.items():
    if T in skip: continue
    us=sorted(set(l))
    for ci in range(23):
        p=l[ci]
        nxt=[u for u in us if u>p]
        end=nxt[0] if nxt else None
        if end is None:
            # last block: extend over the census run that starts in it (contiguous read bytes)
            e=p
            while e<0x400000 and (read[e] or read[e+64 if e+64<0x400000 else e]) and e-p<0x10000: e+=64
            end=e
        blocks.append((T,ci,p,end))
        own2[p:end]|=np.uint32(1<<ci); kind2[p:end]=np.where(kind2[p:end]==0,6,kind2[p:end])
pickle.dump((own2,kind2),open('own_struct2.pkl','wb'))
print('struct owned now',int((own2!=0).sum()),'census read & owned',int((read&(own2!=0)).sum()))
# size of each table block set
for T,l in ptr.items():
    tot=sum((min([u for u in sorted(set(l)) if u>p] or [p])-p) for p in set(l))
    print(hex(T),'blocks',len(set(l)),'total',tot)
