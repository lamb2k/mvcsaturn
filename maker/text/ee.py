"""ee.py OUT [PROG] : EE.BIN, the arcade's settings memory: the program's own defaults (48 bytes at 0x8766), our choice free play, stored twice with swapped byte pairs, rest zero. HOST"""
import sys,os
from pathlib import Path
P=Path(sys.argv[2]).read_bytes()
SET={0:0x12}      # offset: our choice against the defaults (0x09): free play
def make():
    d=bytearray(P[0x8766:0x8796])
    for k,v in SET.items():d[k]=v
    s=b''.join(bytes(d[i:i+2])[::-1] for i in range(0,48,2));return s+s+bytes(32)
if __name__=='__main__':
    b=make();open(sys.argv[1],'wb').write(b)
