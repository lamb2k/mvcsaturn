"""opxgate.py : does every table entry that the program can read stand whole in the lists of the disc?

  python opxgate.py CODE OPS DISC [--elf TEST.ELF] [--room BYTES] [--say]

CODE   folder of the translated sources (sh2/c*/lifted_mem.c, ovl/g/c*/lifted_mem.c)
OPS    the program's opcode view (ops.bin)
DISC   an image (.iso) or a folder with OPX.BIN, OVL.BIN and, if there, ROMD.BIN
--elf  the linked program: every function that reads through the lists must be known in CODE, and the other way round
--room bytes that OPX.BIN may have (180704: the first code slot stands behind it)
Exit code 0: whole. 1: an entry is cut, or a list is wrong. 2: the check itself is not right (its control was not found, or input is missing).

The program reads jump tables and constants of the arcade's opcode view through lists of ranges: OPX.BIN and one list in each part of OVL.BIN. The runtime looks only for the FIRST byte of an entry, main list first.
So a range that ends inside an entry gives a wrong value. An entry that is in no list at all comes whole from ROMD.BIN and is right.
Which entries count: table start + n steps of the index register, as far as the code before the read shows step and largest value; the end of a table where the code does not show it stands in table_ends.txt.
Control, in every run: one range is cut inside an entry of a table, in memory, and this must be found.
complete() is for the makers of the lists (ROM pieces, link)."""
import struct,sys,re,bisect
from pathlib import Path
CALL=re.compile(r'(?<![A-Za-z_])OP(8|16|32)\(');PC=re.compile(r'(?<![A-Za-z_])P\(0x([0-9a-f]+)u\)');HEAD=re.compile(r'(?m)^(?:__attribute__\(\([^\n]*?\)\)\s*)?void f_([0-9a-f]+)\(void\)\s*\{')
FIGHTER='RDR16((a6+(82)))'      # the fighter's number: 0, 2 .. 44; the tables read by it have at most 23 entries
CODEW={b'\x4e\x75',b'\x4e\xb9',b'\x4e\xf9',b'\x60\x00',b'\x61\x00'}
CONTROL=(0x13442,7)             # table by fighter number with 4 bytes an entry, in the main list; its entry 7 is cut
def index(t,s0,pos,reg):        # (zero bits at the bottom, largest value) of the low half of the index register, from the lines before the read
    st=(0,65535);zero=False;R=re.escape(reg);at=s0
    for l in t[s0:pos].split('\n'):
        here=at;at+=len(l)+1
        if re.match(r'L[0-9a-f]+:',l) or ';a7+=4' in l or 'DISPATCH' in l:st=(0,65535);zero=False
        if not re.search(r'[{;}]'+R+'=',l):continue
        z,m=st;zero=False
        a=re.search(R+r'=\(u32\)\(0x([0-9a-f]+)u\)',l)
        if a:v=int(a[1],16)&65535;st=((v&-v).bit_length()-1 if v else 16,v);continue
        if re.search(r'u8 v=(RDR8|RAM8|RDC8|RDF8|RD8|OP8)\(',l) and '&0xffffff00u' in l:st=(0,255) if m<256 else (0,65535);continue
        if 'u16 v='+FIGHTER+';' in l:st=(1,44);continue
        if re.search(r'u16 v=(RDR16|RAM16|RDC16|RDF16|RD16|OP16)\(',l):st=(0,65535);continue
        if re.search(r'u16 s=\(\(u16\)'+R+r'\),o=\(\(u16\)'+R+r'\),v=\(u16\)\(o\+s\)',l):st=(min(z+1,16),min(m*2,65535));continue
        a=re.search(r'u16 o=\(\(u16\)'+R+r'\);int n=(\d+);u16 v=SH([LR])16',l)
        if a:n=int(a[1]);st=(min(z+n,16),min(m<<n,65535)) if a[2]=='L' else (max(z-n,0),m>>n);continue
        a=re.search(r'u16 s=\(\(u16\)0x([0-9a-f]+)u\);u16 v=\(\(u16\)'+R+r'\)&s',l)
        if a:c=int(a[1],16);st=(max(z,(c&-c).bit_length()-1 if c else 16),min(m,c));continue
        a=re.search(r'\bu16 v=\(\(u16\)(d[0-7])\);',l)
        st=index(t,s0,here,a[1]) if a and a[1]!=reg else (0,65535)
    return st
class Program:
    def __init__(s,code,ops):
        code=Path(code);s.ops=ops;s.places=[];P=set();fs=sorted(code.glob('sh2/c*/lifted_mem.c'))+sorted(code.glob('ovl/g/c*/lifted_mem.c'))
        if not fs:raise ValueError('no translated sources in %s'%code)
        for f in fs:
            own='main' if 'ovl' not in f.parts else int(f.parent.name[1:]);t=f.read_text();pc=[(m.start(),int(m[1],16)) for m in PC.finditer(t)];P|={a for _,a in pc};heads=[(m.start(),m[1]) for m in HEAD.finditer(t)];H=[x for x,_ in heads];Q=[x for x,_ in pc]
            for m in CALL.finditer(t):
                if t[t.rfind('\n',0,m.start())+1]=='#':continue
                i=m.end();d=1
                while d:d+=(t[i]=='(')-(t[i]==')');i+=1
                e=t[m.end():i-1];b=int(re.search(r'0x([0-9a-f]+)u',e)[1],16);r=re.search(r'\b([da][0-7])\b',e);h=heads[bisect.bisect_right(H,m.start())-1];k=pc[bisect.bisect_right(Q,m.start())-1]
                z,x=(16,0) if not r else (0,65535) if r[1][0]=='a' or '(s16)' not in e else index(t,h[0],k[0],r[1])
                s.places.append((own,h[1],k[1],b,int(m[1])//8,z,x))
        s.P=sorted(P);s.bases=sorted({p[3] for p in s.places});s.memo={}
        s.ends={int(l.split()[0],16):int(l.split()[1],16) for l in Path(__file__).with_name('table_ends.txt').read_text().splitlines() if l.strip() and l[0]!='#'}
    def incode(s,a):j=bisect.bisect_right(s.P,a)-1;return j>=0 and j+1<len(s.P) and s.P[j+1]-s.P[j]<=10
    def hole(s,b):j=bisect.bisect_right(s.P,b);return s.P[j] if j<len(s.P) else 0x100000
    def reads(s,a,w):           # the places that can read an entry of w bytes at a
        if (a,w) in s.memo:return s.memo[a,w]
        o=s.memo[a,w]=[]
        for p in s.places:
            own,f,pc,b,n,z,m=p;d=a-b
            if n!=w or d<0 or d>m or d&((1<<min(z,16))-1) or a+w>s.ends.get(b,1<<24):continue
            if a>=s.hole(b):        # behind the first stretch without code: some tables were translated as code, so look on, up to a return, call or jump, or the fifth next table
                if bisect.bisect_right(s.bases,a)-bisect.bisect_right(s.bases,b+16)>3:continue
                chain=s.ops[a-2:a]==s.ops[b-2:b] and s.ops[a-2:a] in CODEW
                if not chain and any(s.ops[q:q+2] in CODEW for q in range(b,a+w,2)):continue
            o.append(p)
        return o
def ranges(b):return [struct.unpack_from('>III',b,4+12*i) for i in range(struct.unpack_from('>I',b)[0])]
def pack(R,ops):                # the list's format: count, (start, length, place) each, then the bytes; a byte keeps the parity of its address
    o=4+12*len(R);h=struct.pack('>I',len(R));y=b''
    for a,n in R:y+=bytes((o+len(y)^a)&1);h+=struct.pack('>III',a,n,o+len(y));y+=ops[a:a+n]
    return h+y
def holds(R,a):i=bisect.bisect_right(R,(a,1<<30,0))-1;return i>=0 and a<R[i][0]+R[i][1]
def cuts(prog,R,main=None):     # entries that a place can read and that end behind their range. main: the list that answers first
    o=[]
    for s,n,*_ in R:
        for w in(2,4):
            for a in range(max(s,s+n-w+1),s+n):
                if a&1 or main is not None and holds(main,a):continue
                q=prog.reads(a,w)
                if q:o.append((a,w,q))
    return o
def readable(prog,a,n):         # can a place read any of the n bytes at a?
    return any(prog.reads(x,w) for w in(1,2,4) for x in range(a-w+1,a+n) if w==1 or not x&1)
def complete(prog,blob,main=None):      # for the makers of the lists: the same list, every range that ends inside a readable entry made longer up to the entry's end. -> list, [(entry, how)]
    """Main list: it grows. A part's list (main given: the finished main list): the bytes come from the end of the range before it, when that one lies directly before it and nothing needs them there (they stand in the main list, or no place reads them), so that no size changes; otherwise it grows too."""
    M=ranges(main) if main else None;done=[]
    while c:=cuts(prog,ranges(blob),M):
        a,w,_=c[0];R=ranges(blob);k=next(i for i,(s,n,_) in enumerate(R) if s<=a<s+n);s,n,o=R[k];g=a+w-s-n
        if k+1<len(R) and R[k+1][0]<=a+w:raise ValueError('entry %x reaches into the next range'%a)
        if main and k:
            t,l,p=R[k-1];q=t+l-g
            if p+l==o and l>g and not g&1 and (all(holds(M,q+i) for i in range(g)) or not readable(prog,q,g)):
                b=bytearray(blob);struct.pack_into('>III',b,4+12*k-12,t,l-g,p);struct.pack_into('>III',b,4+12*k,s,n+g,o-g);b[o-g:o+n]=prog.ops[s:s+n+g];blob=bytes(b);done.append((a,'from %x'%q));continue
        blob=pack([(x,y+g*(i==k)) for i,(x,y,_) in enumerate(R)],prog.ops);done.append((a,'longer'))
    return blob,done
def lists(opx,ovl):
    L={'main':opx};n,=struct.unpack_from('>I',ovl,4)
    for g in range(n):
        s,z=(v&0xffff for v in struct.unpack_from('>II',ovl,8+8*g));b=ovl[s*2048:s*2048+z];at,=struct.unpack_from('>I',b,z-4)
        if at:L[g]=b[at:z-8]
    return L
def check(prog,L,room=0):
    bad=[];ops=prog.ops;M=ranges(L['main'])
    if room and len(L['main'])>room:bad.append('main list: %d bytes, there is room for %d'%(len(L['main']),room))
    for k,b in L.items():
        R=ranges(b)
        if any(b[q:q+n]!=ops[s:s+n] for s,n,q in R):bad.append('list %s: other bytes than the program'%k)
        if any(x[0]+x[1]>y[0] for x,y in zip(R,R[1:])):bad.append('list %s: ranges out of order'%k)
        for a,w,e in cuts(prog,R,None if k=='main' else M):
            i=next(r for r in R if r[0]<=a<r[0]+r[1]);x=b[i[2]+a-i[0]:][:w]
            bad.append('CUT list %s entry %x: gets %s, program %s; read by '%(k,a,x.hex(),ops[a:a+w].hex())+', '.join('%x (table %x + %d)'%(p[2],p[3],a-p[3]) for p in e[:4]))
    return bad
def program_functions(elf):     # {width: functions whose constants hold the address of the reading function}
    b=Path(elf).read_bytes();h=struct.unpack_from('>HHIIIIIHHHHHH',b,16);S=[struct.unpack_from('>10I',b,h[5]+i*40) for i in range(h[11])];Y=[]
    for s in S:
        if s[1]==2:
            for i in range(s[5]//16):n,v,z,f,_,x=struct.unpack_from('>IIIBBH',b,s[4]+16*i);q=S[s[6]][4]+n;Y.append((v,b[q:b.index(b'\0',q)].decode(),f&15,x))
    T={v:int(n[8:])//8 for v,n,_,_ in Y if n in('_mvc_opx8','_mvc_opx16','_mvc_opx32')};F=sorted((v,n) for v,n,f,x in Y if f in(0,2) and 0<x<0xff00 and S[x][2]&4 and n.startswith('_'));K=[v for v,_ in F];U={1:set(),2:set(),4:set()}
    for s in S:
        if s[1]==1 and s[2]&4:
            for o in range(0,s[5]-3,4):
                v,=struct.unpack_from('>I',b,s[4]+o)
                if v in T:U[T[v]].add(F[bisect.bisect_right(K,s[3]+o)-1][1][1:])
    return U
def main(a):
    from isofile import files
    code,ops,disc=a[:3];ops=Path(ops).read_bytes();D=Path(disc);opt=lambda n:a[a.index(n)+1] if n in a else None
    F=files(D) if D.is_file() else {p.name:p.read_bytes() for p in D.glob('*.BIN') if p.name in('OPX.BIN','OVL.BIN','ROMD.BIN')}
    if 'OPX.BIN' not in F or 'OVL.BIN' not in F:print('CHECK NOT RIGHT: no OPX.BIN or OVL.BIN');return 2
    P=Program(code,ops);L=lists(F['OPX.BIN'],F['OVL.BIN']);bad=check(P,L,int(opt('--room') or 0))
    if 'ROMD.BIN' in F:
        r=F['ROMD.BIN'];w=[i for i in range(256) if r[(1024+i)*6144:][:4160]!=ops[i*4096:][:4096]+(ops[i*4096+4096:][:64] if i<255 else bytes(64))]
        if w:bad.append('ROMD.BIN: pieces of the opcode view that differ: %s'%w[:8])
    if opt('--elf'):
        U=program_functions(opt('--elf'))
        for w in U:
            have={'f_'+p[1] for p in P.places if p[0]=='main' and p[4]==w}
            if U[w]^have or not have:bad.append('reads of %d bits: functions only in the source %s, only in the program %s'%(8*w,sorted(have-U[w])[:6],sorted(U[w]-have)[:6]))
    x=CONTROL[0]+4*CONTROL[1];R=[list(r[:2]) for r in ranges(L['main'])];hit=[r for r in R if r[0]<=x and x+4<=r[0]+r[1]]
    if not hit:print('CHECK NOT RIGHT: the control entry %x is not in the main list'%x);return 2
    hit[0][1]=x+2-hit[0][0];c=[q for q in check(P,{'main':pack(R,ops)}) if 'CUT list main entry %x:'%x in q]
    if not c or any('entry %x:'%x in q for q in bad):print('CHECK NOT RIGHT: the control (entry %x cut on purpose) was not found, or was there before'%x);return 2
    if '--say' in a:print('control found:',c[0])
    for q in bad:print(q)
    print('%s: %d reading places, %d lists, main list %d bytes: %s'%(D.name,len(P.places),len(L),len(L['main']),'FAIL, %d'%len(bad) if bad else 'every entry that can be read is whole. PASS'));return 1 if bad else 0
if __name__=='__main__':
    if len(sys.argv)<4:print(__doc__);sys.exit(2)
    try:e=main(sys.argv[1:])
    except Exception as x:print('CHECK NOT RIGHT:',type(x).__name__,x);e=2
    sys.exit(e)
