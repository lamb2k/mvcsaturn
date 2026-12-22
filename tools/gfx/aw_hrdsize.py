# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,time,pickle; sys.path.insert(0,__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'..','codec')); sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np, codec, artwalk as A
tiles=np.load(__import__('os').environ['AW_TILES'],mmap_mode='r')
nb,sets=A.load_gfx(__import__('os').environ['AW_TILES'],__import__('os').environ['AW_SETS'])
regs={k:tuple(v) for k,v in sets['regions'].items()}
out={}
for name,(lo,hi) in regs.items():
    t0=time.time()
    codes=[c for c in range(lo,hi+1) if nb[c]]
    ts=[bytes(np.asarray(tiles[c])) for c in codes]
    e=codec.encode_set(ts,'hrd',N=4096)
    out[name]=dict(zip(codes,[len(b) for b in e['blobs']]))
    print(name,len(codes),sum(out[name].values()),round(time.time()-t0,1),flush=True)
pickle.dump(out,open('hrd_blob_sizes.pkl','wb'))
