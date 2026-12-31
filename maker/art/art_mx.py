"""art_mx.py OUT [--compare ISO] : the 72 sprite files (MVT6) from the ROM set's pictures and the frozen lists. HOST. Lists: art/lists/mx.txt (numbers only).
Line of mx.txt: NAME FID SETTING CLUSTERS DICT tiles=runs [blank=runs]   SETTING plain | compact"""
import sys,io,contextlib,os,struct,time,hashlib,numpy as np
from pathlib import Path
H=Path(__file__).resolve().parent;sys.dont_write_bytecode=True
for p in(os.environ['MK_TOOLS']+'/codec',os.environ['MK_TOOLS']+'/gfx',str(H.parent)):sys.path.insert(0,p)
import mvt6_extend as mx,isofile,lay2
def runs(c):
    c=sorted(c);r=[]
    for x in c:
        if r and x==r[-1][1]+1:r[-1][1]=x
        else:r.append([x,x])
    return ','.join('%x'%a if a==b else '%x-%x'%(a,b) for a,b in r)
def unruns(s):return [x for q in s.split(',') if q for a,_,b in [q.partition('-')] for x in range(int(a,16),int(b or a,16)+1)]
def tiles():
    g=os.environ['ART_TILES'];return np.load(g,mmap_mode='r')
def make(T,own,line):
    n,fid,s,cl,d,*q=line.split();q=dict(x.split('=') for x in q);t={c:own[c] if c in own else T[c].tobytes() for c in unruns(q['tiles'])};t.update({c:None for c in unruns(q.get('blank',''))})
    kw={} if s=='plain' else dict(compact=True,compact_tables=(int(cl),int(d)))
    with contextlib.redirect_stdout(io.StringIO()):y=mx.encode_checked(dict(sorted(t.items())),int(fid),int(cl),999,**kw)
    lay,short=lay2.setting();y=bytes(y)+bytes(-len(y)%4096)
    if n[:-4] in short:y=bytes(mx.recode_payload_trial(y))      # every tile is checked in there
    return n,(lay2.convert(y) if lay==2 else y)
def prompt(T,text='PRESS START',first=0x16c57,letters=0x16800):      # six tiles that the arcade does not have: its own small letters, every line twice, 8 dots apart, 4 dots in
    a=np.zeros((16,96+16),np.uint8)
    for i,c in enumerate(text):
        t=np.asarray(T[letters+ord(c)]);p=np.stack([t>>4,t&15],1).reshape(16,16);x=4+8*i;a[:,x:x+16]=np.maximum(a[:,x:x+16],np.repeat(p[:8],2,0))
    return {first+i:(a[:,16*i:16*i+16:2]<<4|a[:,16*i+1:16*i+17:2]).tobytes() for i in range(6)}
def main():
    o=Path(sys.argv[1]);o.mkdir(parents=True);T=tiles();own=prompt(T)
    D=isofile.files(sys.argv[3]) if len(sys.argv)>3 else {};bad=0;t0=time.time();k=0
    for l in (H/'lists/mx.txt').read_text().splitlines():
        if not l or l[0]=='#':continue
        n,y=make(T,own,l);(o/n).write_bytes(y);k+=1
        if D and D[n]!=y:bad+=1;print('DIFFERS',n,len(y),len(D[n]))
    print('sprite files made',k,'different',bad if D else 'not compared','%.0f s'%(time.time()-t0));sys.exit(bool(bad))
if __name__=='__main__':main()
