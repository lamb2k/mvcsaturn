"""lay2.py : the table layout of the sprite files (MVT6). Layout 2, for the decoder that reads a table entry as one word: flag first, then symbol. Same places, sizes and values. lists/sprites.txt says which layout this disc has, and which files are coded again the shortest way."""
import struct
from pathlib import Path
def tables(b):
    """[(place in the file, w)] of all first levels"""
    tab,=struct.unpack_from('>I',b,32);p,=struct.unpack_from('>I',b,56);r,d,pa,ac,ma,_=struct.unpack_from('>6I',b,64);assert p&0xffffff==0x060506
    B=sorted({ma+256+x for x in struct.unpack_from('>256h',b,tab+ma)})
    return [(tab+r+i*64,5) for i in range(16)]+[(tab+d,6)]+[(tab+x,6) for x in B]
def convert(b,back=False):
    assert b[:4]==b'MVT6' and b[56]==(2 if back else 1);o=bytearray(b);use=[]
    for a,w in tables(b):
        assert a%2==0,'odd table';n=1<<w;t=b[a:a+2*n];use.append((a,a+2*n))
        F,S=(t[0::2],t[1::2]) if back else (t[n:],t[:n]);assert max(F)<128
        if back:o[a:a+n],o[a+n:a+2*n]=S,F
        else:o[a:a+2*n:2],o[a+1:a+2*n:2]=F,S
        for f,s in zip(F,S):
            if f>=64:
                g=a+4*s;e=g+(2<<((f-64)>>2));use.append((g,e));u=b[g:e];o[g:e:2],o[g+1:e:2]=u[1::2],u[0::2];assert max((u if back else u[1:])[0::2])<64
    use.sort();assert all(x[1]<=y[0] for x,y in zip(use,use[1:])),'tables or groups overlap';tab,=struct.unpack_from('>I',b,32);n,=struct.unpack_from('>I',b,60);assert use[0][0]>=tab and use[-1][1]<=tab+n
    o[56]=1 if back else 2;return bytes(o)
def setting():
    """(layout, names of the files that are coded again)"""
    L=[l.split() for l in (Path(__file__).resolve().parent/'lists/sprites.txt').read_text().splitlines() if l and l[0]!='#'];q={l[0]:l[1:] for l in L};assert set(q)=={'layout','short'} and q['layout'] in(['1'],['2']),'sprites.txt'
    return int(q['layout'][0]),set(q['short'])
