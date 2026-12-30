"""blk.py OVL.BIN ROMD.BIN LIST OUT : BLK.BIN, copies of the program parts and data sectors that an ending asks for, side by side in the order they are asked for. LIST has numbers only; the contents come from the two files that were just made from the ROM set."""
import sys,struct
O,R=open(sys.argv[1],'rb').read(),open(sys.argv[2],'rb').read();n,=struct.unpack_from('>I',O,4);PART=[tuple(v&0xffff for v in struct.unpack_from('>2I',O,8+8*i)) for i in range(n)];P={};SECS=44
for l in open(sys.argv[3]):
    if l.strip() and l[0]!='#':p,i,s,w=(int(x,0) for x in l.split());P.setdefault(p,[]).append((i,s,w))
B=b''
for c in sorted(P):
    e=P[c];m=bytearray(SECS*2048);h=struct.pack('>4I',0x424c4b00|c,len(e),0,0)+b''.join(struct.pack('>4H',i,s,w,0) for i,s,w in e);m[:len(h)]=h
    for i,s,w in e:
        d=R[(i&0x7fff)*2048:(i&0x7fff)*2048+2048] if i&0x8000 else O[PART[i][0]*2048:PART[i][0]*2048+-(-4*w//2048)*2048]
        if len(d)!=-(-4*w//2048)*2048 or s*2048+len(d)>len(m):raise SystemExit('STOP: part 0x%x does not fit'%i)
        m[s*2048:s*2048+len(d)]=d
    B+=bytes(m)
open(sys.argv[4],'wb').write(B);print('BLK.BIN',len(B),'bytes,',len(P),'pieces')
