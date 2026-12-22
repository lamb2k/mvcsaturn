import sys,struct
def sections(p):
    b=open(p,'rb').read(); assert b[:4]==b'\x7fELF'
    shoff=struct.unpack_from('>I',b,32)[0]; shent,shnum,shstr=struct.unpack_from('>HHH',b,46)
    secs=[]
    for i in range(shnum):
        nm,ty,fl,ad,of,sz=struct.unpack_from('>6I',b,shoff+i*shent); secs.append((nm,ty,fl,sz,of))
    so=secs[shstr][4]
    out={}
    for nm,ty,fl,sz,of in secs:
        e=b.index(b'\0',so+nm); n=b[so+nm:e].decode()
        if sz and (fl&2): out[n]=sz
    return out
for p in sys.argv[1:]:
    s=sections(p); print(p, s, 'total', sum(s.values()))
