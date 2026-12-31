"""laycheck.py ISO : build check. The sprite decoder in RT.BIN and EVERY sprite set (MVT6) on the disc must have the same table layout. Exit 0 = fits, 1 = REFUSED. Own reader, no lane tools needed beside sig.json
Refused as well: a decoder it does not know, or one half old and one half new; a set whose tables do not hold for the layout its mark says; a container entry that is no set; no sets at all."""
import sys,struct,json,os
SIG={k:bytes.fromhex(v) for k,v in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'sig.json'))).items()}
def files(iso):
    with open(iso,'rb') as d:
        d.seek(16*2048);v=d.read(2048);r,l=struct.unpack('<I',v[158:162])[0],struct.unpack('<I',v[166:170])[0];d.seek(r*2048);q=d.read(l);i=0;o={}
        while i<l:
            n=q[i]
            if not n:i=(i//2048+1)*2048;continue
            m=q[i+33:i+33+q[i+32]].split(b';')[0].decode('latin1');a,=struct.unpack('<I',q[i+2:i+6]);z,=struct.unpack('<I',q[i+10:i+14]);i+=n
            if len(m)>1:d.seek(a*2048);o[m]=d.read(z)
    return o
def decoder(rt):
    h=[[l for l in(1,2) if SIG['%s %d'%(n,l)] in rt] for n in('_mvt6_open','_mvt6_rows_v2')]
    return h[0][0] if h[0]==h[1] and len(h[0])==1 else None
def tables_ok(b,lay):
    """the rules of the decoder's own mvt6_open for the first level and its groups"""
    tab,=struct.unpack_from('>I',b,32);head,=struct.unpack_from('>I',b,36);r,d,pa,ac,ma,_=struct.unpack_from('>6I',b,64);ok=lambda f:f&3==0 and 4<=f<=60
    B={ma+256+x for x in struct.unpack_from('>256h',b,tab+ma)}
    for a,w,row in [(tab+r+i*64,5,1) for i in range(16)]+[(tab+d,6,0)]+[(tab+x,6,0) for x in B]:
        n=1<<w
        if a+2*n>head:return False
        for i in range(n):
            f,s=(b[a+2*i],b[a+2*i+1]) if lay==2 else (b[a+n+i],b[a+i])
            if row:
                if not ok(f) or s&3 or s>60:return False
            elif f<64:
                if not ok(f):return False
            else:
                x=(f-64)>>2;p=a+4*s
                if f&3 or x<1 or w+x>15 or p<a+2*n or p+(2<<x)>head:return False
                if not all(ok(b[p+2*j+(lay==1)]) for j in range(1<<x)):return False
    return True
def sets(F):
    """(name, bytes) of every set; a name with '!' is a fault"""
    for n,b in F.items():
        if b[:4]==b'MVBO':
            k,=struct.unpack_from('>H',b,4);e=sorted({struct.unpack_from('>HH',b,8+4*i) for i in range(k)}-{(0,0)});e=[x for x in e if x[1]]
            t=[b[p*2048:(p+c)*2048] for p,c in e]
            if n[:2]=='MX' or any(x[:4]==b'MVT6' for x in t):
                for (p,c),x in zip(e,t):yield '%s+%d'%(n,p),x
        elif n[:2]=='MX' or b[:4]==b'MVT6':yield n,b
        elif n!='RT.BIN':      # a set in some other kind of file
            p=b.find(b'MVT6')
            while p>=0:
                if p%2048==0:yield '%s+%d'%(n,p//2048),b[p:]
                p=b.find(b'MVT6',p+1)
def check(F):
    bad=[];L=decoder(F.get('RT.BIN',b''));n=0
    if L is None:bad.append('decoder unknown or mixed')
    for m,b in sets(F):
        n+=1
        if b[:4]!=b'MVT6':bad.append(m+': no sprite set')
        elif b[56] not in(1,2):bad.append(m+': layout mark %d'%b[56])
        elif L and b[56]!=L:bad.append(m+': layout %d, decoder reads %d'%(b[56],L))
        else:
            try:k=tables_ok(b,b[56])
            except (struct.error,IndexError):k=False
            if not k:bad.append(m+': tables do not hold for layout %d'%b[56])
    if not n:bad.append('no sprite sets')
    return L,n,bad
if __name__=='__main__':
    L,n,bad=check(files(sys.argv[1]));print('laycheck: decoder layout',L,'| sprite sets',n,'|','REFUSED' if bad else 'PASS')
    for x in bad[:20]:print('  ',x)
    sys.exit(bool(bad))
