"""Lane liftgap (RUNTIME 77): union of OP view byte censuses (host runner BYTECENSUS=file writes file and file.op; the .op is the OP view bitmap, 0x80000 bytes little endian).
usage: opxunion.py OUT BASE.op CENSUS.bin.op.op...    prints the bits before and after. OUT is the input of build.py --opx-census."""
import sys
base=int.from_bytes(open(sys.argv[2],'rb').read(),'little'); n0=bin(base).count('1'); ob=base
for f in sys.argv[3:]:
    b=int.from_bytes(open(f,'rb').read(),'little'); ob|=b
open(sys.argv[1],'wb').write(ob.to_bytes(0x80000,'little'))
print('base',n0,'union',bin(ob).count('1'),'files',len(sys.argv)-3)
