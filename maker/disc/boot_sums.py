"""boot_sums.py EE.BIN RT.BIN OPX.BIN LW.BIN CART.BIN OUT : HOST, last step before the image. Puts the sums of the four start files into bytes 2028 to 2043 of EE.BIN (they must be free) and seals it again as ee_sum.py does (last word). The new loaders (boot_sums.h) stop with 0407, 0607, 0107 or 0207 if a file in memory differs."""
import sys,struct
from pathlib import Path
M=0xffffffff
def fsum(b):
    v=0;n=len(b)//4
    for w in struct.unpack('>%dI'%n,b[:4*n]):v=(v*0x9e3779b1+w)&M
    for x in b[4*n:]:v=(v*0x9e3779b1+x)&M
    return v
def total(b):
    v=0x484d454e
    for q in struct.unpack('>511I',b[:2044]):v=((v<<1|v>>31)+q)&M
    return v
def seal(ee,files):
    if len(ee)!=2048 or total(ee)!=struct.unpack('>I',ee[2044:])[0]:raise SystemExit('EE.BIN is not a sealed 2,048 byte file')
    if any(ee[2028:2044]):raise SystemExit('bytes 2028 to 2043 of EE.BIN are in use: the code row is too long for the sums')
    b=ee[:2028]+struct.pack('>4I',*map(fsum,files));return b+struct.pack('>I',total(b))
NAMES='RT.BIN','OPX.BIN','LW.BIN','CART.BIN'
def wrong(F):      # F: files as read back from the finished disc; the names that do not fit
    e=F['EE.BIN'];w=struct.unpack('>4I',e[2028:2044]);return ['EE.BIN']*(len(e)!=2048 or total(e)!=struct.unpack('>I',e[2044:])[0])+[n for n,s in zip(NAMES,w) if fsum(F[n])!=s]
if __name__=='__main__':
    a=sys.argv[1:];r=seal(Path(a[0]).read_bytes(),[Path(x).read_bytes() for x in a[1:5]]);Path(a[5]).write_bytes(r);print('sums',r[2028:2044].hex(' ',4),'seal',r[2044:].hex())
