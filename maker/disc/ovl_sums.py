"""ovl_sums.py : sums of the program parts in the directory of OVL.BIN, for MVC_PART_SUM. Needs nothing but Python.
  put OVL.BIN OUT     last step before the image. Directory entry: sector, bytes (32 bits each, both under 65,536); the upper halves take the part's sum: upper half in the first, lower half in the second.
                      Sum: v = rotate left(v, 1) + word, from 0, over the part's bytes as on the disc. A file with right sums comes out unchanged; other contents in the halves stop the script.
                      The directory's last word (byte 4,092) is set so that the sum over its 4,096 bytes is 'OVLE'.
  check IMAGE         reads the finished disc (.iso with 2,048 or .bin with 2,352 bytes a sector) or an OVL.BIN: the directory's seal and every part's sum are right; parts and data sectors in BLK.BIN are the same bytes as in OVL.BIN and ROMD.BIN. Exit 1 when not."""
import sys,struct
M=0xffffffff
def total(b):
    v=0
    for w in struct.unpack('>%dI'%(len(b)//4),b):v=((v<<1|v>>31)+w)&M
    return v
def entries(o):
    if len(o)<4096 or o[:4]!=b'OVLE':raise SystemExit('not an OVL.BIN')
    n=struct.unpack_from('>I',o,4)[0]
    if n>510:raise SystemExit('directory: %d parts'%n)
    for g in range(n):
        hi,sec,lo,nb=struct.unpack_from('>4H',o,8+8*g)
        if nb<16 or nb&3 or not 2<=sec<32768 or sec*2048+nb>len(o):raise SystemExit('part %d: sector %d, %d bytes: not possible'%(g,sec,nb))
        yield g,hi<<16|lo,sec,nb
def seal(d):      # the last word for these 4,096 bytes
    v=total(d[:4092]);return (0x4f564c45-((v<<1|v>>31)&M))&M
def put(o):
    r=bytearray(o)
    if any(o[4088:4092]):raise SystemExit('bytes 4,088 to 4,091 of the directory are in use')
    for g,s,sec,nb in entries(o):
        t=total(o[sec*2048:sec*2048+nb])
        if not t:raise SystemExit('part %d has the sum 0, which means "none"'%g)
        if s and s!=t:raise SystemExit('part %d: the free halves hold %08x, not its sum %08x'%(g,s,t))
        struct.pack_into('>H',r,8+8*g,t>>16);struct.pack_into('>H',r,12+8*g,t&0xffff)
    w=seal(bytes(r[:4096]));old=struct.unpack_from('>I',o,4092)[0]
    if old and old!=w:raise SystemExit('the last word of the directory is in use')
    struct.pack_into('>I',r,4092,w);return bytes(r)
def image(p):
    f=open(p,'rb');raw=f.read(12)==b'\0'+b'\xff'*10+b'\0'
    def sec(x,n):
        if not raw:f.seek(x*2048);return f.read(n*2048)
        r=b''
        for i in range(n):f.seek((x+i)*2352);q=f.read(2352);r+=q[16:2064] if q[15]==1 else q[24:2072]
        return r
    v=sec(16,1)
    if v[1:6]!=b'CD001':return None
    x,n=struct.unpack_from('>I',v,162)[0],struct.unpack_from('>I',v,170)[0];d=sec(x,(n+2047)//2048);i=0;F={}
    while i<n:
        l=d[i]
        if not l:i=(i//2048+1)*2048;continue
        a,s=struct.unpack_from('>I',d,i+6)[0],struct.unpack_from('>I',d,i+14)[0];F[d[i+33:i+33+d[i+32]].decode('latin1').split(';')[0]]=(a,s);i+=l
    return lambda name:sec(F[name][0],(F[name][1]+2047)//2048)[:F[name][1]] if name in F else None
def check(p):
    g=image(p);o=g('OVL.BIN') if g else open(p,'rb').read();b=g('BLK.BIN') if g else None;bad=0;D={}
    if o is None:raise SystemExit('no OVL.BIN on the disc')
    for i,s,sec,nb in entries(o):
        t=total(o[sec*2048:sec*2048+nb]);D[i]=(t,nb)
        if s!=t:bad+=1;print('part %d: %s'%(i,'no sum' if not s else 'sum %08x, its bytes give %08x'%(s,t)))
    print('OVL.BIN: %d parts, %d wrong or without a sum'%(len(D),bad))
    if total(o[:4096])!=0x4f564c45:bad+=1;print('the directory has no seal or a wrong one')
    R=g('ROMD.BIN') if g else None
    if b:      # heads of its pieces: 'magic | piece', entries, 0, 0; entry: group, sector in the piece, words, 0
        m=struct.unpack_from('>I',b)[0];H=[x for x in range(0,len(b),2048) if struct.unpack_from('>I',b,x)[0]&~15==m&~15 and b[x+8:x+16]==bytes(8)];n=m2=w=0
        for x in H:
            for k in range(struct.unpack_from('>I',b,x+4)[0]):
                i,s,q,_=struct.unpack_from('>4H',b,x+16+8*k)
                if i&0x8000:
                    m2+=1;ok=R is not None and b[x+s*2048:x+s*2048+2048]==R[(i&0x7fff)*2048:(i&0x7fff)*2048+2048];w+=not ok
                    if not ok:print('BLK.BIN piece at sector %d: sector %d is not the one in ROMD.BIN'%(x//2048,i&0x7fff))
                    continue
                n+=1;ok=i in D and D[i][1]==q*4 and total(b[x+s*2048:x+s*2048+q*4])==D[i][0];w+=not ok
                if not ok:print('BLK.BIN piece at sector %d: part %d is not the one in OVL.BIN'%(x//2048,i))
        print('BLK.BIN: %d pieces, %d parts, %d data sectors, %d not as in their files'%(len(H),n,m2,w));bad+=w or not n
    print('RIGHT' if not bad else 'WRONG');return bad
if __name__=='__main__':
    a=sys.argv[1:]
    if len(a)==3 and a[0]=='put':open(a[2],'wb').write(put(open(a[1],'rb').read())) if a[1]!=a[2] else sys.exit('IN and OUT must differ')
    elif len(a)==2 and a[0]=='check':sys.exit(1 if check(a[1]) else 0)
    else:sys.exit(__doc__)
