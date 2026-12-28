"""snd_mk.py make OUT [--compare ISO] : the 18 sound banks and SNDTAB.BIN from the arcade's sample ROM and number lists. HOST.
lists/clips.txt: number, bank, start, end, pitch, stored rate, loop start (or -) | five menu sounds: ui ID (cut from a MAME recording, as SPEED's mkui.py does).
lists/table.txt: commands, order of the clips in each file, densities, music entries: numbers only."""
import sys,struct,json,os,time,wave,numpy as np
from pathlib import Path
sys.dont_write_bytecode=True;sys.path[:0]=[str(Path(__file__).resolve().parent.parent),os.environ['MK_TOOLS']+'/audio']
import isofile,soundclips as SC
H=Path(__file__).resolve().parent;ROM=os.environ['SND_ROM'];UI=os.environ['SND_UI'];RATES={round(r,2):r for r in SC.RATES}
def conv(rom,b,s,e,pitch,rate):
    x=rom[(b<<16)+s:(b<<16)+e].astype(np.float64);nat=SC.native_hz(pitch);rate=nat if abs(rate-nat)<.01 else rate;y=SC.resample(x,nat,min(rate,nat)) if len(x)>=2 else x
    return np.clip(np.round(y),-128,127).astype(np.int8).tobytes()
_u={}
def ui(i):
    if not _u:
        w=wave.open(UI+'/ref.wav');_u['x']=np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,2).astype(float).mean(1);_u['L']=[l.split() for l in open(UI+'/sw.txt') if l[0] in 'SE']
    x,L=_u['x'],_u['L'];fps=59.6374;R=12019.23;a,b=[(int(s[1]),int(e[1])) for s,e in zip(L[::2],L[1::2]) if int(s[3])==i][0];y=x[int(a/fps*44100):int(b/fps*44100)];on=np.where(abs(y)>12)[0];y=y[on[0]:on[-1]+1]
    n=int(len(y)*R/44100);F=np.fft.rfft(y,2*len(y));f=np.fft.rfftfreq(2*len(y),1/44100);F[f>5700]=0;z=np.fft.irfft(F,2*len(y));q=np.interp(np.arange(n)*44100/R,np.arange(len(y)),z[:len(y)]);b=np.round(q*(126/abs(q).max())).astype('i1').tobytes();return b+bytes(len(b)&1)
def clip(rom,w):return ui(int(w[1],16)) if w[0]=='ui' else conv(rom,int(w[0]),int(w[1]),int(w[2]),int(w[3],16),RATES.get(float(w[4]),float(w[4])))
def make(clips=None,rom=None):
    rom=np.fromfile(ROM,np.int8) if rom is None else rom;W=clips or [l.split() for l in (H/'lists/clips.txt').read_text().splitlines()];P=[clip(rom,w) for w in W];K=[];F=[];M=[];loop={}
    for l in (H/'lists/table.txt').read_text().splitlines():
        a=l.split()
        if a[0]=='tl':tl=int(a[1])
        elif a[0]=='resident':res=[int(v) for v in a[1:]]
        elif a[0]=='key':K.append((int(a[1],16),int(a[2],16),int(a[3]),[(int(c),int(t),int(d),int(p,16)) for c,t,d,p in (q.split(',') for q in a[4:])]))
        elif a[0]=='file':F.append((a[1],[int(v) for v in a[2:]]))
        elif a[0]=='dens':dens=[int(v) for v in a[1:]]
        elif a[0]=='loop':loop={int(i):int(v) for i,v in (q.split(':') for q in a[1:])}
        elif a[0]=='chars':cm=bytes(int(v) for v in a[1:])
        elif a[0]=='music':M.append(bytes.fromhex(a[1]))
    R={};at={}
    for n,(name,o) in enumerate(F):
        b=bytearray();ui=0
        for c in o:
            if W[c][0]=='ui' or (n==0 and c==606):ui=1          # the menu sounds stand at the head, up to a sector
            elif ui:b+=bytes(-len(b)%2048);ui=0
            at[c]=(n,len(b));b+=P[c];b+=bytes(len(b)&1)
        R[name+'.BIN']=bytes(b)
    kb=b'';sb=b'';p0=32+6*len(K)
    for s,i,p,g in K:kb+=struct.pack('>BBBBH',s,i,p,len(g),p0+len(sb));sb+=b''.join(struct.pack('>HBBH',*q) for q in g)
    cb=b''.join(struct.pack('>IHHH',at[c][0]<<24|at[c][1],len(P[c]),(c in loop)<<15|loop.get(c,0),dens[c]) for c in range(len(P)));fb=b'';n=0
    for name,o in F:fb+=struct.pack('>8sHHI',name.ljust(8).encode(),n,len(o),len(R[name+'.BIN']));n+=len(o)
    body=kb+sb+cb+fb+b''.join(struct.pack('>H',c) for _,o in F for c in o)+cm+b''.join(M);h=b'MVA4'+struct.pack('>8HIHHI',len(K),len(P),len(M),len(F),n,tl,p0+len(sb),res[0],TOTAL(P),32+len(body),res[1]+1,0)
    R['SNDTAB.BIN']=h+body+b''.join(P[c]+bytes(len(P[c])&1) for c in res);return R
TOTAL=lambda P:sum(len(p) for p in P[:601])      # as the first table counted it: without the later clips; the game does not read it
def main():
    o=Path(sys.argv[2]);o.mkdir(parents=True);D=isofile.files(sys.argv[4]) if len(sys.argv)>4 else {};t0=time.time();R=make();bad=0
    for n,b in sorted(R.items()):
        (o/n).write_bytes(b)
        if D and D[n]!=b:bad+=1;print('DIFFERS',n,len(b),len(D[n]),next((hex(i) for i in range(min(len(b),len(D[n]))) if b[i]!=D[n][i]),'-'))
    print('sound files made',len(R),'different',bad if D else 'not compared','%.1f s'%(time.time()-t0));sys.exit(bool(bad))
if __name__=='__main__':main()
