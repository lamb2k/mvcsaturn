# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,os,json,glob,pickle,collections; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np, artwalk as A
rom=A.Rom(__import__('os').environ['AW_PROG'])
N=23
own=np.zeros(0x400000,dtype=np.uint32)   # structural owner bitmask per byte
kind=np.zeros(0x400000,dtype=np.uint8)   # 1 root/cat tables, 2 lists, 3 frames, 4 offset tables, 5 hit table, 6 ptr-table blocks
trees={}
for ci in range(N):
    r=A.walk_char(rom,ci); trees[ci]=r
    bit=np.uint32(1<<ci)
    for lo,hi in r['ranges']:
        own[lo:hi]|=bit; kind[lo:hi]=np.where(kind[lo:hi]==0,2,kind[lo:hi])
    for fp,fi in r['frames'].items():
        if not fi: continue
        for j,(lo,hi) in enumerate(fi[2]):
            own[lo:hi]|=bit; kind[lo:hi]=np.where(kind[lo:hi]==0,3+j,kind[lo:hi])
# hit tables: base from 0xe560a, extent by next greater base or max index used
hb=[rom.l(0xe560a+4*i) for i in range(N)]
for ci in range(N):
    r=trees[ci]
    mx=max(rom.w(e+14) for e in r['entmap']) if r['entmap'] else 0
    lo=hb[ci]; hi=lo+16*(mx+1)
    nxt=[b for b in sorted(set(hb)) if b>lo]
    if nxt: hi=min(hi,nxt[0])
    own[lo:hi]|=np.uint32(1<<ci); kind[lo:hi]=np.where(kind[lo:hi]==0,5,kind[lo:hi])
pickle.dump((own,kind),open('own_struct.pkl','wb'))
print('struct owned bytes',int((own!=0).sum()))
for ci in range(N):
    m=(own&np.uint32(1<<ci))!=0
    print(ci,int(m.sum()),'bytes', 'lists',int(((kind==2)&m).sum()),'frames',int(((kind==3)&m).sum()),'offs',int(((kind==4)&m).sum()),'hit',int(((kind==5)&m).sum()))
