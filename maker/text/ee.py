"""ee.py OUT ROW PROG : EE.BIN, 2,048 bytes: the arcade's settings memory (128 bytes: the program's own defaults, 48 bytes at 0x8766, our choice free play, stored twice with swapped byte pairs, rest zero),
then the code row from the link step (ROW = EEROW.BIN), zeros (bytes 2,028 to 2,043 take the sums of the start files, disc/boot_sums.py), and in the last word the sum that the loader checks. HOST"""
import sys,struct
from pathlib import Path
P=Path(sys.argv[3]).read_bytes()
SET={0:0x12}      # offset: our choice against the defaults (0x09): free play
def settings():
    d=bytearray(P[0x8766:0x8796])
    for k,v in SET.items():d[k]=v
    s=b''.join(bytes(d[i:i+2])[::-1] for i in range(0,48,2));return s+s+bytes(32)
def total(b):      # the loader's rule (loader/ee_check.h)
    v=0x484d454e
    for q in struct.unpack('>511I',b[:2044]):v=((v<<1|v>>31)+q)&0xffffffff
    return v
def make(row):
    if len(row)>0x76c:raise SystemExit('the code row is too long: %d bytes'%len(row))
    b=(settings()+row).ljust(2044,b'\0');return b+struct.pack('>I',total(b))
if __name__=='__main__':
    Path(sys.argv[1]).write_bytes(make(Path(sys.argv[2]).read_bytes()))
