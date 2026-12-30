"""romd_blk.py ROMD.BIN LIST [HEADER] : puts the blocks of game data behind ROMD.BIN's own sectors, in place. A block (4 sectors) holds one 2 KB sector and the ones that usually follow it, packed, so that one read brings them all.
LIST has numbers only, a line for each block: its sector, then the followers; the contents come from the file that was just made from the ROM set. HEADER: the program's map of the sectors that have a block; it must fit the list.
block: u32 sum over the 2,047 words behind it | u16 n, u16 0 | n x (u16 key, u16 place of the data / 4) | data, each on 4 bytes | zeros. key: sector + 1 | (units of 256 bytes - 1) << 12 | 0x8000 not packed"""
import sys,re,struct
def pack(b):      # one sector: LZ, best parse. Token t < 0x80: t + 1 plain bytes follow; else length ((t >> 3) & 15) + 3 (18: one more byte is added), distance ((t & 7) << 8 | next byte) + 1
    N=len(b);INF=1<<30;best=[None]*N;H={}
    for i in range(N-2):
        m=0;d=0
        for j in reversed(H.get(b[i:i+3],())):
            k=3
            while i+k<N and k<273 and b[j+k]==b[i+k]:k+=1
            if k>m:m=k;d=i-j
            if m>=273:break
        if m>=3:best[i]=(m,d)
        H.setdefault(b[i:i+3],[]).append(i)
    C=[INF]*(N+1);C[N]=0;A=[None]*N
    for i in range(N-1,-1,-1):
        e=INF;a=None
        for r in range(1,min(128,N-i)+1):
            v=C[i+r]+1+r
            if v<e:e=v;a=(0,r)
        if best[i]:
            m,d=best[i]
            for l in range(3,m+1):
                v=C[i+l]+(2 if l<18 else 3)
                if v<e:e=v;a=(d,l)
        C[i]=e;A[i]=a
    o=bytearray();i=0
    while i<N:
        d,l=A[i]
        if d==0:o.append(l-1);o+=b[i:i+l]
        else:
            x=min(l-3,15);o+=bytes([0x80|x<<3|(d-1)>>8,(d-1)&255])
            if x==15:o.append(l-18)
        i+=l
    return bytes(o)
def total(b):
    s=0x524f4d44
    for w in struct.unpack('>%dI'%(len(b)//4),b):s=(((s<<1)|(s>>31))+w)&0xffffffff
    return s
OWN=3840      # sectors of ROMD.BIN itself
if __name__=='__main__':
    f=sys.argv[1];D=open(f,'rb').read();L=[[int(x) for x in l.split()] for l in open(sys.argv[2]) if l.strip() and l[0]!='#']
    if len(D)!=OWN*2048:raise SystemExit('STOP: ROMD.BIN has %d bytes, not %d'%(len(D),OWN*2048))
    if [q[0] for q in L]!=sorted({q[0] for q in L}):raise SystemExit('STOP: the list is not in order')
    if len(sys.argv)>3:
        m=0
        for q in L:m|=1<<q[0]
        w=[int(x,16) for x in re.findall(r'0x([0-9a-f]+)u',re.search(r'RB_MAP \{([^}]*)\}',open(sys.argv[3]).read())[1])]
        if sum(v<<32*i for i,v in enumerate(w))!=m:raise SystemExit('STOP: the list of blocks and the map in the program do not fit')
    P={}
    W=sorted({s for q in L for s in q})
    for i,s in enumerate(W):
        if i and i%100==0:print('  %4d of %d'%(i,len(W)),flush=True)
        b=D[s*2048:s*2048+2048];p=pack(b);raw=len(p)>2044;d=b if raw else p+bytes(-len(p)%4);P[s]=((s+1)|((len(d)+255)//256-1)<<12|(0x8000 if raw else 0),d)
    O=bytearray(D)
    for q in L:
        h=b'';b=b'';o=8+4*len(q)
        for s in q:k,d=P[s];h+=struct.pack('>HH',k,(o+len(b))//4);b+=d
        z=struct.pack('>HH',len(q),0)+h+b
        if len(z)>8188:raise SystemExit('STOP: block of sector %d is too long'%q[0])
        z+=bytes(8188-len(z));O+=struct.pack('>I',total(z))+z
    open(f,'wb').write(O);print('ROMD.BIN',len(O),'bytes,',len(L),'blocks,',len(P),'sectors packed')
