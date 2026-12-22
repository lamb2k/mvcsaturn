# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,os,pickle,collections; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np, artwalk as A
rom=A.Rom(__import__('os').environ['AW_PROG'])
b=np.frombuffer(rom.b,dtype='>u2')
N=len(b)
cand=[]
idx=np.arange(0x100000//2,N-8)
ty=b[idx]; n1=b[idx+2].astype(np.int64)+1
a2=(b[idx+3].astype(np.int64)<<16)|b[idx+4]
m=((ty==2)|(ty==0))&(a2>=0x100000)&(a2<0x400000)&((a2&1)==0)&(n1>=1)&(n1<=100)
# type0: count is word at +2
m2=m&((ty==2)|((ty==0)&(b[idx+1]>=1)&(b[idx+1]<=100)))
print(m2.sum())
cand=(idx[m2]*2).tolist()
ok=[]
for a in cand:
    fi=A.frame_info(rom,a)
    if fi: ok.append((a,fi))
print(len(ok))
pickle.dump(ok,open('scan_frames.pkl','wb'))
