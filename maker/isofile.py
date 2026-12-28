"""isofile.py: read files of an ISO9660 image (2048 byte sectors)."""
import struct,hashlib,sys
from pathlib import Path
def files(p):
    b=Path(p).read_bytes();o=16*2048+156;x,=struct.unpack_from('<I',b,o+2);n,=struct.unpack_from('<I',b,o+10);q=x*2048;e=q+n;D={}
    while q<e:
        k=b[q]
        if not k:q+=2048-q%2048;continue
        m=b[q+33:q+33+b[q+32]].split(b';')[0].decode('latin1')
        if len(m)>1:a,=struct.unpack_from('<I',b,q+2);z,=struct.unpack_from('<I',b,q+10);D[m]=b[a*2048:a*2048+z]
        q+=k
    return D
if __name__=='__main__':
    R={}
    for p in sys.argv[1:]:
        for k,v in files(p).items():R.setdefault(k,[]).append('%d:%s'%(len(v),hashlib.sha256(v).hexdigest()[:8]))
    for k,v in R.items():
        if k.split('.')[0] in('RT','LW','CART','OVL','0','OPX','ROMD','ROMG') or len(set(v))>1:print(k,*v)
