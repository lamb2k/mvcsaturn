"""iso.py: art.iso from the files, the layout list (disc/layout.txt: name, sector, size in M7, date) and the header (ip.py). ISO 9660 level as ECMA-119 describes it."""
import struct
def both(v):return struct.pack('<I',v)+struct.pack('>I',v)
def rec(name,lba,size,date,flag=0):
    n=33+len(name);n+=n&1;return (bytes([n,0])+both(lba)+both(size)+date+bytes([flag,0,0])+b'\1\0\0\1'+bytes([len(name)])+name).ljust(n,b'\0')
def make(files,layout,ip,out):
    L=[l.split() for l in open(layout)];root=bytes.fromhex(L[0][2]);made=L[0][4];made=made[:16].encode()+bytes.fromhex(made[16:]);N=int(L[1][1]);E=[(l[0],int(l[1]),bytes.fromhex(l[3])) for l in L[2:]]
    assert {e[0] for e in E}==set(files),(set(files)^{e[0] for e in E})
    I=bytearray(N*2048);I[:len(ip)]=ip;end=0
    for n,a,_ in sorted(E,key=lambda e:e[1]):b=files[n];assert a>=end,(n,'overlaps');I[a*2048:a*2048+len(b)]=b;end=a+(len(b)+2047)//2048
    assert end<=N and len(I)==N*2048
    R=[rec(b'\0',23,8192,root,2),rec(b'\1',23,8192,root,2)]+[rec((n+';1').encode(),a,len(files[n]),d) for n,a,d in E];d=b''
    for r in R:
        if len(d)%2048+len(r)>2048:d+=bytes(-len(d)%2048)
        d+=r
    assert len(d)<=8192;I[23*2048:23*2048+len(d)]=d
    S=lambda s,n:s.encode().ljust(n)
    p=b'\1CD001\1\0'+S('SEGA SATURN',32)+S('MVC_PLATFORM',32)+bytes(8)+both(N)+bytes(32)+(b'\1\0\0\1')*2+b'\0\x08\x08\0'+both(10)+struct.pack('<II',19,0)+struct.pack('>II',21,0)+R[0]+S('',128)+S('',128)+S('',128)+S('',128)+S('CPY.TXT',37)+S('ABS.TXT',37)+S('BIB.TXT',37)+made+made+b'0'*16+b'\0'+made+b'\1\0'+b' '*512
    I[16*2048:16*2048+len(p)]=p;I[17*2048:17*2048+7]=b'\xffCD001\1';I[19*2048:19*2048+10]=b'\1\0'+struct.pack('<I',23)+b'\1\0\0\0';I[21*2048:21*2048+10]=b'\1\0'+struct.pack('>I',23)+b'\0\1\0\0';open(out,'wb').write(I);return I
