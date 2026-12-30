"""art_scr.py make OUT [--compare ISO] : stage and screen packs (ST00-11, SC01-03, boxes SC04 and SU00) from the ROM's pictures and number lists (lists/scr.txt).
Line: NAME ID w=weight layer:codes(hex runs):groups ... ; HOST. Converter and packer are the project's own (tools/stages/convert.py, tools/gfx/pack_cd.py), called with an explicit tile region."""
import sys,struct,os,time,numpy as np
from pathlib import Path
sys.dont_write_bytecode=True;sys.path[:0]=[str(Path(__file__).resolve().parent.parent),str(Path(__file__).resolve().parent),os.environ['MK_TOOLS']+'/stages',os.environ['MK_TOOLS']+'/gfx']
import convert as V,cps2layers as C,pack_cd as P,isofile
from art_mx import runs,unruns
H=Path(__file__).resolve().parent
def gfx():return C.Gfx(np.memmap(os.environ['STG_GFX'],np.uint8,'r'))
def numbers(raw):
    """codes and colour groups of each layer, from a finished pack"""
    ram,=struct.unpack_from('>I',raw,0x10);o=[]
    for L in range(3):
        q=0x20+L*0x58;fmt=raw[q+4];t,n,_,_,lo,hi,cnt=struct.unpack_from('>7I',raw,q+8);b=raw[t:t+n];per=1 if L<2 else 4
        if fmt==0:codes=[lo+i for i in range(n//(2*per)) if b[2*per*i:2*per*(i+1)]!=b'\xff'*(2*per)]
        else:codes=[struct.unpack_from('>H',b,i)[0] for i in range(0,n,2+2*per)]
        o.append((codes,[g for g in range(32) if raw[ram+32*L+g]!=0xff],cnt))
    return o
def order(g,L,raw,body):
    """for each character the tile part (code*parts+part) with its picture; characters without one; exceptions of the code table (part -> entry)"""
    q=0x20+L*0x58;fmt=raw[q+4];chars=struct.unpack_from('>H',raw,q+6)[0];t,n,co,_,lo,hi,cnt=struct.unpack_from('>7I',raw,q+8);b=raw[t:t+n];per=1 if L<2 else 4;E={};cb=32 if L==0 else 128
    o=sum((struct.unpack_from('>I',raw,0x20+l*0x58+0x14)[0]+3)&~3 for l in range(L));B=[body[o+cb*i:o+cb*i+cb] for i in range(chars)]
    for i in range(0,n,2*per+2*(fmt==1)):
        w=struct.unpack_from('>%dH'%(per+(fmt==1)),b,i)
        if fmt==0 and w==(0xffff,)*per:continue
        c=w[0] if fmt==1 else lo+i//(2*per)
        for k,x in enumerate(w[-per:]):E[c*per+k]=x
    S={};F={}
    for v in sorted(E):
        t=g.tile(L,v//per);k=v%per;t=t if L<2 else t[16*(k>>1):16*(k>>1)+16,16*(k&1):16*(k&1)+16];key,f=V.canon(t);z=V.saturn_cells(np.ascontiguousarray(V.flip_variants(t)[f]));S.setdefault(z,v);F[v]=(z,f)
    at={x:i for i,x in reversed(list(enumerate(B)))};ex={}
    for v,x in E.items():
        z,f=F[v]
        if at.get(z,-1)!=x&0x3fff or (f!=x>>14 and x&0x3fff):ex[v]=x
        elif not x&0x3fff and x>>14 and x>>14!=f:ex[v]=x
    return [S.get(B[i]) for i in range(1,chars)],[i for i in range(1,chars) if B[i] not in S],ex
def oruns(v):
    r=[]
    for x in v:
        if r and x==r[-1][1]+1:r[-1][1]=x
        else:r.append([x,x])
    return ','.join('%x'%a if a==b else '%x-%x'%(a,b) for a,b in r)
def make(g,line,zipped=True):
    n,i,*q=line.split();pools=[V.LayerPool(L,g) for L in range(3)];places=None;vram=None;lay3=0;exc=[{},{},{}];bank=[{},{},{}];words={}
    for x in q:
        if x.startswith('at='):places=[[tuple(int(v,16) for v in p.split('+')) for p in l.split(',')] for l in x[3:].split('/')];continue
        if x.startswith('vram='):vram=int(x[5:],16);continue
        if x[0]=='o':      # oLAYER=parts in order
            L=int(x[1])-1;per=1 if L<2 else 4
            for v in unruns(x[3:]):
                t=g.tile(L,v//per);k=v%per;t=t if L<2 else t[16*(k>>1):16*(k>>1)+16,16*(k&1):16*(k&1)+16];n0=len(pools[L].blobs);j,_=pools[L].add_char(t)
                if j<n0:pools[L].blobs.append(pools[L].blobs[j])      # the list says twice: stored twice
            continue
        if x.startswith('r='):words={int(a,16):int(b,16) for a,b in (y.split('.') for y in x[2:].split(','))};continue
        if x[0]=='x':      # xLAYER=part.entry: this part takes another character
            for y in x[3:].split(','):v,e=y.split('.');exc[int(x[1])-1][int(v,16)]=int(e,16)
            continue
        L=lay3;lay3+=1;c,gr=x.split(':')
        for k in unruns('' if c=='-' else c):
            per=1 if L<2 else 4;m={j:exc[L][k*per+j] for j in range(per) if k*per+j in exc[L]}
            if not m:pools[L].add_code(k);continue
            t=g.tile(L,k);pools[L].table[k]=tuple((m[j]&0x3fff,m[j]>>14) if j in m else pools[L].add_char(t if L<2 else t[16*(j>>1):16*(j>>1)+16,16*(j&1):16*(j&1)+16]) for j in range(per))
        for v in gr.split(','):
            if v:a,_,bk=v.partition('=');pools[L].used_groups.add(int(a,16));bank[L][int(a,16)]=int(bk,16) if bk else None
    if places:
        lay=V.plan([V.LayerPool(L,g) for L in range(3)]);lay['chars']=dict(enumerate(places));lay['vram_used']=vram
    else:lay=V.plan(pools)
    cram,_=V.cram_plan(pools)
    for L in range(3):
        for gr,b in bank[L].items():
            if b is not None:cram[L][gr]=b
    y=P.repack(V.write_pack(int(i,16),pools,lay,cram,{**V.recipe(lay),**words}))
    return n,(P.zipbody(y) if zipped else y)
def title(g,body_pack,lines):
    """SC00: the normal pack's head and body, body and animation as 26 + 41 checked blocks (kind MXT2)"""
    import zlib
    h=min(struct.unpack_from('>I',body_pack,0x20+L*0x58+0x10)[0] for L in range(3));head=bytearray(body_pack[:h]);body=body_pack[h:]
    r=b''
    for l in lines:
        a,t,p=l.split();L,co,k,f=(int(v,16) for v in p.split('.'));z=g.tile(L,co);z=z if L==1 else z[16*(k>>1):16*(k>>1)+16,16*(k&1):16*(k&1)+16]
        r+=bytes.fromhex(a+t)+V.saturn_cells(np.ascontiguousarray(V.flip_variants(z)[f]))
    B=[body[i:i+16384] for i in range(0,len(body),16384)];n0=len(B);B+=[r[i:i+4020] for i in range(0,len(r),4020)];d=struct.pack('>4sHHII',b'MXT2',n0,len(B),len(body),len(r));o=b''
    for x in B:
        q=zlib.compressobj(9,zlib.DEFLATED,-15);z=q.compress(x)+q.flush();d+=struct.pack('>HHI',len(z),len(x),zlib.crc32(z));o+=z+bytes(len(z)&1)
    struct.pack_into('>I',head,0x1c,0x80000006);y=bytes(head)+d+bytes(2048-len(d))+o;return y+bytes(-len(y)%2048)
def main():
    import art_box
    o=Path(sys.argv[2]);o.mkdir(parents=True,exist_ok=True);g=gfx();D=isofile.files(sys.argv[4]) if len(sys.argv)>4 else {};R={};t0=time.time()
    for l in (H/'lists/scr.txt').read_text().splitlines():
        if l and l[0]!='#':
            n,y=make(g,l,not l.startswith('SC00'));R[n]=title(g,y,(H/'lists/title_anim.txt').read_text().splitlines()) if n=='SC00.BIN' else y
    for n in ('SC04','SU00'):       # boxes: head sectors, then for each entry the first sector of the place (equal numbers = same content)
        L=(H/('lists/place_%s.txt'%n)).read_text().split();h,k=int(L[0]),int(L[1]);P_=[tuple(map(int,x.split('+'))) for x in L[2:]];E=[R.pop('%s.%d'%(n,i),b'') for i in range(k)]
        z=bytearray(max(a+c for a,c in P_)*2048);z[:8+4*k]=b'MVBO'+struct.pack('>HH',k,h)+b''.join(struct.pack('>HH',*p) for p in P_)
        for (a,c),e in zip(P_,E):
            assert len(e)<=c*2048,(n,a,c,len(e));z[a*2048:a*2048+len(e)]=e
        if 'SU00.old0' in R and n=='SU00':q=R.pop('SU00.old0');z[2048:2048+len(q)]=q
        R[n+'.BIN']=bytes(z)
    bad=0
    for n,y in sorted(R.items()):
        r=D.get(n)
        if r is not None and len(y)<len(r):y+=bytes(len(r)-len(y)) if len(r)-len(y)<=2048 else b''
        (o/n).write_bytes(y);bad+=r is not None and y!=r
        if r is not None and y!=r:print('DIFFERS',n,len(y),len(r))
    print('stage and screen files made',len(R),'different',bad if D else 'not compared','%.0f s'%(time.time()-t0));sys.exit(bool(bad))
if __name__=='__main__':main()
