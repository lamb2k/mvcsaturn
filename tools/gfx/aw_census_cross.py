# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,os,json,glob,pickle,collections; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np
own,kind=pickle.load(open('own_struct.pkl','rb'))
rc=json.load(open('route_chars.json'))
routes=sorted(rc)
bits={}
for r in routes:
    b=np.frombuffer(open(__import__('os').environ['AW_CENSUS']+f'/{r}.c3.bin','rb').read(),dtype=np.uint8)
    bits[r]=np.unpackbits(b,bitorder='little').astype(bool)
rmask=np.zeros(0x400000,dtype=np.uint32)
for i,r in enumerate(routes): rmask|=bits[r].astype(np.uint32)<<np.uint32(i)
chars={r:set(rc[r]['ids'].keys()) for r in routes}
cm={}
for i,r in enumerate(routes):
    m=0
    for c in chars[r]: m|=1<<int(c)
    cm[i]=m
read=rmask!=0
print('read bytes',int(read.sum()))
allr=(1<<len(routes))-1
# per byte: allowed chars = AND over routes reading it of route chars mask (computed by route bit groups)
# do by unique rmask values
uniq=np.unique(rmask[read])
print('unique route patterns',len(uniq))
cand={}
for u in uniq.tolist():
    m=(1<<23)-1
    for i in range(len(routes)):
        if u>>i&1: m&=cm[i]
    cand[u]=m
viol=0; owned_ok=0; unowned=0; own_bytes=0
cls=np.zeros(0x400000,dtype=np.uint8)  # 1 common(all routes) 2 char-owned structural 3 inferred-char 4 other-route-specific
for u in uniq.tolist():
    sel=(rmask==u)
    o=own[sel]
    allmask=cand[u]
    structural=(o!=0)
    # violation: structural owner bits none inside allowed
    ok=(o&np.uint32(allmask))!=0
    nv=int((structural&~ok).sum()); viol+=nv
    owned_ok+=int((structural&ok).sum())
    unowned+=int((~structural).sum())
print('structurally owned & consistent',owned_ok,'owned but violating',viol,'unowned',unowned)
pickle.dump((rmask,routes,cm),open('own_rmask.pkl','wb'))
