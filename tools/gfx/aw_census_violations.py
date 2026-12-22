# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,pickle,json,collections
import numpy as np
own,kind=pickle.load(open('own_struct3.pkl','rb'))
rmask,routes,cm=pickle.load(open('own_rmask.pkl','rb'))
rc=json.load(open('route_chars.json'))
cmask=[]
for r in routes:
    m=0
    for k in rc[r]['ids']: m|=1<<int(k)
    cmask.append(m)
R=len(routes)
cnt=np.zeros(0x400000,dtype=np.uint8)
for i in range(R): cnt+=((rmask>>np.uint32(i))&1).astype(np.uint8)
read=rmask!=0
uniq=np.unique(rmask[read])
viol=np.zeros(0x400000,dtype=bool); ok=np.zeros(0x400000,dtype=bool)
for u in uniq.tolist():
    # a byte owned by char set O read in routes U: consistent if for EVERY route in U, chars(route) & O != 0
    sel=np.nonzero(rmask==u)[0]; o=own[sel]
    good=np.ones(len(sel),dtype=bool)
    for i in range(R):
        if u>>i&1: good&=((o&np.uint32(cmask[i]))!=0)
    st=o!=0
    viol[sel[st&~good]]=True; ok[sel[st&good]]=True
print('owned & consistent',int(ok.sum()),'owned & violating',int(viol.sum()))
h=collections.Counter(int(c) for c in cnt[viol])
print('violating bytes by number of routes reading them',sorted(h.items())[:30])
# violating in how many routes does an owner appear? is the byte read in attract / versus only?
for name in ('attract','versus2p'):
    i=routes.index(name)
    print(name,'violating bytes read there',int((viol&(((rmask>>np.uint32(i))&1)==1)).sum()))
# bytes violating but read in >=20 routes (select screen-like)
print('viol read by >=20 routes',int((viol&(cnt>=20)).sum()))
pickle.dump(viol,open('viol.pkl','wb'))
