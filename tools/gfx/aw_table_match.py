# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,pickle,json,collections
import numpy as np
own,kind=pickle.load(open('own_struct3.pkl','rb'))
rmask,routes,cm=pickle.load(open('own_rmask.pkl','rb'))
read=rmask!=0; G=64
def pages(m): return int(m.reshape(-1,G).any(axis=1).sum())*G/4096
unowned=read&(own==0)
def match(ids):
    m=np.zeros(0x400000,dtype=bool)
    for ci in ids: m|=(own&np.uint32(1<<ci))!=0
    return dict(char_pages=pages(m),char_bytes=int(m.sum()),total_pages=pages(m|unowned))
print('common',pages(unowned),int(unowned.sum()))
for nm,ids in (('typical Jin CC Hulk Spider-Man',[12,10,3,7]),('worst Venom CapAm Gambit WarMachine',[6,2,5,1]),('typical2 Chun-Li Ryu Zangief Strider',[11,9,13,14])):
    print(nm,match(ids))
# each char alone and the pairwise sharing
sh=0
# common split: firm common (read by all 25 routes) vs route specific
cnt=np.zeros(0x400000,dtype=np.uint8)
for i in range(len(routes)): cnt+=((rmask>>np.uint32(i))&1).astype(np.uint8)
print('unowned read by all routes',pages(unowned&(cnt==25)),'read by 13-24',pages(unowned&(cnt>=13)&(cnt<25)),'read by 2-12',pages(unowned&(cnt>=2)&(cnt<13)),'read by 1 route',pages(unowned&(cnt==1)))
# attract-only / fight-less: bytes read in attract but no pair route
# census min set: attract + versus? 
