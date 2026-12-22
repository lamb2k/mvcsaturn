# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,os,json,pickle,collections
import numpy as np
own,kind=pickle.load(open('own_struct.pkl','rb'))
rmask,routes,cm=pickle.load(open('own_rmask.pkl','rb'))
R=len(routes); allr=(1<<R)-1
read=rmask!=0
uniq=np.unique(rmask[read])
# candidate mask per byte
cand=np.zeros(0x400000,dtype=np.uint32)
for u in uniq.tolist():
    m=(1<<23)-1
    for i in range(R):
        if u>>i&1: m&=cm[i]
    cand[rmask==u]=m
nread=np.array([bin(int(x)).count('1') for x in range(0)]) 
cnt=np.zeros(0x400000,dtype=np.uint8)
for i in range(R): cnt+=((rmask>>np.uint32(i))&1).astype(np.uint8)
G=64
def gran(mask): 
    n=mask.reshape(-1,G).any(axis=1).sum(); return int(n)
struct=(own!=0)
unowned=read&~struct
common_all=unowned&(cnt==R)
inf=unowned&(cnt<R)&(cand!=0)
other=unowned&(cnt<R)&(cand==0)
print('census bytes',int(read.sum()),'structural-owned',int((read&struct).sum()),'unowned',int(unowned.sum()))
print(' unowned read by all 25 routes',int(common_all.sum()),'gran pages(64B)',gran(common_all)*64/4096)
print(' unowned char-inferable',int(inf.sum()),'gran pages',gran(inf)*64/4096)
print(' unowned route-specific no char fits',int(other.sum()),'gran pages',gran(other)*64/4096)
# whole census granule pages
print('census total pages(64B)',gran(read)*64/4096)
pickle.dump(dict(cand=cand,cnt=cnt,common_all=common_all,inf=inf,other=other),open('own_cls.pkl','wb'))
