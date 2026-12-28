"""dumps.py ROMZIP KEYFILE OUTDIR [flipkeybit]: program data view and opcode view from the ROM set and its key, no MAME. Method and tables: MAME cps2crypt.cpp (BSD-3-Clause), read from ref/cps2crypt.cpp."""
import sys,re,zipfile,time,hashlib,numpy as np
from pathlib import Path
Z,K,O=sys.argv[1:4];O=Path(O);O.mkdir(parents=True);t0=time.time();src=(Path(__file__).parent/'ref/cps2crypt.cpp').read_text()
z=zipfile.ZipFile(Z);sw=lambda n:np.frombuffer(z.read(n),'<u2').byteswap().tobytes()
prog=b''.join(sw(n) for n in('mvcu.03','mvcu.04','mvcu.05','mvcu.06','mvcu.07','mvc.08','mvc.09','mvcu.10'));(O/'prog.bin').write_bytes(prog)
ints=lambda s:[int(x) for x in re.findall(r'-?\d+',s)]
grp={n:ints(re.search(r'const int '+n+r'\[8\] = \{(.*?)\}',src)[1]) for n in('fn1_groupA','fn1_groupB','fn2_groupA','fn2_groupB')}
def boxes(n):
    b=re.search(r'const sbox '+n+r'_boxes\[4\] =\s*\{(.*?)\n\};',src,re.S)[1];b=re.sub(r'//.*','',b);v=ints(b);assert len(v)==4*72,len(v)
    r=[]
    for k in range(4):
        q=v[72*k:72*k+72];tb,inp,out=q[:64],q[64:70],q[70:]
        lk=np.array([sum(((x>>p)&1)<<i for i,p in enumerate(inp) if p>=0) for x in range(256)],np.uint32)
        ot=np.array([((o&1)<<out[0])|((o>>1&1)<<out[1]) for o in tb],np.uint32);r.append((lk,ot))
    return r
B={(f,r):boxes('fn%d_r%d'%(f,r)) for f in(1,2) for r in(1,2,3,4)}
perm=lambda fn,size:ints(re.sub(r'//.*','',re.search(fn+r'\(.*?static const int bits\['+str(size)+r'\] =\s*\{(.*?)\};',src,re.S)[1]))
P1,P2,PS=perm('void expand_1st_key',96),perm('void expand_2nd_key',96),perm('void expand_subkey',64);assert(len(P1),len(P2),len(PS))==(96,96,64)
def expand(p,s):     # s: two arrays of 32 bits
    k=[np.zeros_like(s[0]) for _ in range(4)]
    for i,b in enumerate(p):k[i//24]|=((s[b//32]>>(b%32))&1)<<(i%24)
    return k
def fn(v,bx,k):
    r=0
    for i,(lk,ot) in enumerate(bx):r=r|ot[lk[v]^((k>>(6*i))&63)]
    return r
def feistel(v,A,Bb,f,k):
    pick=lambda g:sum(((v>>g[i])&1)<<i for i in range(8))
    l,r=pick(Bb),pick(A)
    l=l^fn(r,B[f,1],k[0]);r=r^fn(l,B[f,2],k[1]);l=l^fn(r,B[f,3],k[2]);r=r^fn(l,B[f,4],k[3])
    return sum((((l>>i)&1)<<A[i])|(((r>>i)&1)<<Bb[i]) for i in range(8))
raw=bytearray(Path(K).read_bytes());assert len(raw)==20
if len(sys.argv)>4:raw[0]^=1<<int(sys.argv[4])
dec=[0]*10
for b in range(160):
    bit=(317-b)%160
    if raw[bit//8]>>((bit^7)%8)&1:dec[b//16]|=0x8000>>(b%16)
key=[dec[0]<<16|dec[1],dec[2]<<16|dec[3]];upper=(((~dec[9]&0x3ff)<<14)|0x3fff)+1;print('encrypted up to',hex(upper))
bit=lambda v,n:(v>>n)&1
u=lambda x:np.array([x],np.uint32);k1=expand(P1,[u(key[0]),u(key[1])])
for a,b,c in((0,1,4),(0,2,5),(0,8,11),(1,0,5),(1,8,11),(2,1,5),(2,8,11)):k1[a]=k1[a]^(bit(k1[a],b)<<c)
i=np.arange(65536,dtype=np.uint32);seed=feistel(i,grp['fn1_groupA'],grp['fn1_groupB'],1,k1).astype(np.uint32)
s=[np.full(65536,key[0],np.uint32),np.full(65536,key[1],np.uint32)]
for n,b in enumerate(PS):s[n//32]=s[n//32]^(((seed>>b)&1)<<(n%32)).astype(np.uint32)
k2=expand(P2,s)
for a,b,c in((0,0,5),(0,6,11),(1,0,5),(1,1,4),(2,2,5),(2,3,4),(2,7,11),(3,1,5)):k2[a]=k2[a]^(bit(k2[a],b)<<c)
w=np.frombuffer(prog,'>u2').astype(np.uint32).copy()
lim=upper//2        # MAME's rule takes the word AT the limit too (a <= upper_limit)
for a in range(0,lim,65536):w[a:a+65536]=feistel(w[a:a+65536],grp['fn2_groupA'],grp['fn2_groupB'],2,k2)
w[lim]=feistel(w[lim:lim+1],grp['fn2_groupA'],grp['fn2_groupB'],2,[k[:1] for k in k2])[0]
(O/'ops.bin').write_bytes(w.astype('>u2').tobytes());print('%.1f s'%(time.time()-t0))
C=__import__('os').environ.get('MK_CHECKS')      # makers only: compare with MAME's own dumps
if C:
    for n in('prog.bin','ops.bin'):
        a,b=(O/n).read_bytes(),(Path(C)/n).read_bytes();print(n,'EQUAL to MAME dump' if a==b else 'DIFFERENT from MAME dump')
