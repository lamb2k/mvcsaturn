"""ip.py : the first bytes of the disc. System ID and start program are our own. The two parts that the console wants unchanged (security code, region parts) are not in this tool:
they are read from the user's own Saturn boot ROM, found by checksum.
  python ip.py BOOTROM OUT      writes the 4096 byte IP and prints its parts"""
import hashlib,struct,sys
from pathlib import Path
SIZE=0x1000;BASE=0x06002000;FIRST=0x06004000      # the console loads the IP to BASE and the first file (0.BIN) to FIRST
SEC=(3328,'96b8ea48819cfa589f24c40aa149c224c420dccf38b730f00156efe25c9bbc8f')
AREA=[('J','f2808fce9e8b3f886c274645e084ea596dc63b8f31b1f50ae032f452bb7c288f'),('T','b8c9c42ddd8710ff7f722e3f4f3846b968b3eee7e92ea866fcc3afe240548908'),('U','4d76d4abd3e043b6d31afa18f5c5502700517b46940ece05b5bf7044f7fe4340'),('E','20668aa14200c2a2cc21940e0c56934d18f87e9c24732881523d71a733718b08')]      # 32 bytes each, in the order of the regions in the system ID
PLACES=((0x6200,(0x6f00,0x6f20,0x6f40,0x6fc0)),(0x5880,(0x6580,0x65a0,0x65c0,0x6640)))      # where the known boot ROMs have them; elsewhere is searched too
h=lambda b:hashlib.sha256(b).hexdigest()
def piece(B,n,want,first):
    for a in first:
        if h(B[a:a+n])==want:return B[a:a+n]
    for a in range(0,len(B)-n+1,4):
        if h(B[a:a+n])==want:return B[a:a+n]
def parts(B):
    """security code and the four region parts, or None"""
    if len(B)!=0x80000:return None
    for b in(B,struct.pack('<262144H',*struct.unpack('>262144H',B))):      # as dumped, or with the bytes of every word swapped
        s=piece(b,SEC[0],SEC[1],[p[0] for p in PLACES])
        if s:
            a=[piece(b,32,w,[p[1][i] for p in PLACES]) for i,(_,w) in enumerate(AREA)]
            if all(a):return s,a
def find(p,stop):
    p=Path(p)
    if not p.exists():stop('There is no boot ROM at %s.'%p,'--bios wants the boot ROM of a Saturn (512 KB), or a folder with one in it. Every Saturn emulator that uses a real boot ROM has this file.')
    for q in([p] if p.is_file() else sorted(p.iterdir())):
        if q.is_file() and q.stat().st_size==0x80000:
            r=parts(q.read_bytes())
            if r:return r
    stop('No Saturn boot ROM was recognised in %s.'%p,'It must be a file of 524,288 bytes from a Japanese, American or European Saturn.')
def ident():
    t=lambda s,n:s.encode('ascii').ljust(n) if len(s)<=n else 1/0
    d=(t('SEGA SEGASATURN',16)      # the console looks for this name of the machine
      +t('MVC SATURN PORT',16)+t('MVCSAT-001',10)+t('V0.013',6)+t('20261227',8)+t('CD-1/1',8)
      +t(''.join(a for a,_ in AREA),16)+t('J',16)      # regions; control pad
      +t('MVC SATURN, PRIVATE PRESERVATION BUILD, NOT MADE OR LICENSED BY SEGA OR CAPCOM',112)+bytes(16))
    d+=struct.pack('>8I',SIZE,0,0,0,FIRST,0,0,0);assert len(d)==256;return d      # size, stacks as the console sets them, address of the first file, its whole size
START=bytes.fromhex('df14e000d1149221210642108bfcd113e278210642108bfcd111e278210642108bfcd110e218210642108bfce0092101d00d11057120e00a21017120'
    '90072101d10a90052101d00a402b000957ff800050df000906001ff025e1e00025f0020025f00a0025c00060013f00df25d0000a06004000')      # start.S, compiled
def make(r):
    sec,area=r;return (ident()+sec+b''.join(area)+START).ljust(SIZE,b'\0')
if __name__=='__main__':
    def stop(*l):raise SystemExit('\n'.join(l))
    b=make(find(sys.argv[1],stop));Path(sys.argv[2]).write_bytes(b);print('system ID 256, security code 3328, region parts 128, start program',len(START),'bytes at',hex(BASE+0xe80),'whole',len(b),h(b)[:16])
