"""data11.py OUT [--compare DIR]: ROMG.BIN, ROMD.BIN and OPX.BIN from the program ROM's two views, the piece lists and step one's translated sources.
Everything that belongs to M6 stands in INPUTS."""
import sys,re,json,struct,hashlib,bisect
from pathlib import Path
HERE=Path(__file__).resolve().parent

# ============================================================ INPUTS (M6) ============================================================
VIEWS=HERE/'../prog/dumps'              # prog.bin, ops.bin (../dumps.py)
CODE=HERE/'../prog/r1/code'             # translated sources as the tool wrote them. Not r1/final: its later units hide one function start (0x95274) behind an attribute
LISTS=HERE/'lists'                      # all measured, game derived:
KEPT='rom_granules.bin'                 #   which 64 byte pieces stay in the cart (pack_a). ORIGIN OPEN: measured, not made again
PIECES='granules'                       #   fighter_NN, stage_N, common: pieces a fighter or stage reads (pages/lists_final2_d25). ORIGIN OPEN: measured, not made again
KEYS={61:'keys_61.txt',62:'keys_62.txt'}#   later parts: stage 5, and the match of the h runs; made by trace_keys.py from the recorded runs of 14 Dec
TITLE=dict(entry=60,sectors=(16,1347,1422,1836,1867,1869,1875,1890,1891,1893,2484,2602),bridge=449*64+3)   # sectors of ROMD the title reads: measured, 15 is in memory already, 16 added by hand; the bridge serves one read over an edge
LATER=[62,61,60]                        # order behind the listed entries
STAGE_ENTRY=48;COMMON_ENTRY=63
PROMPT=(30,b'   PRESS START@ ')        # ROMD only: one text of the program, changed for our title (build.py --classic-prompt)
PROMPT_AT=0x5500                        # the 64 byte piece it stands in
OPS_PIECES=256                          # ROMD: 4 KB pieces of the opcode view behind the 1024 of the data view
CENSUS=['opx.op','opx_holes.op']        # opcode view bytes the measured routes read (24 Nov). ORIGIN OPEN: measured, not made again
PAD=128;HOLE=1024;WINDOW=512;REACH=640  # OPX: room around a read byte; longest hole filled; window at a site no route read; reach of a site
OPX_ROOM=0x2c1e0                        # bytes between the place of OPX.BIN and the first code slot (link step, OVL_SLOTS)
# ========================================================== END OF INPUTS ==========================================================

OUT=Path(sys.argv[1]);OUT.mkdir();files={}
prog,ops=(VIEWS/'prog.bin').read_bytes(),(VIEWS/'ops.bin').read_bytes()
def need(x,why):
    if not x:raise SystemExit('STOP: '+str(why))
need(len(prog)==0x400000,'program size')

# ---- ROMG: per entry the pieces that are not in the cart: count, 0, place of the data, numbers, data
kept=(LISTS/KEPT).read_bytes();part={}
for f in sorted((LISTS/PIECES).glob('*.txt')):
    m=re.fullmatch(r'(fighter|stage)_(\d+)',f.stem)
    if not m and f.stem!='common':continue
    e=COMMON_ENTRY if not m else int(m[2])+STAGE_ENTRY*(m[1]=='stage');k=part.setdefault(e,set())
    for l in f.read_text().splitlines():
        if l.strip() and l[0]!='#':p,mask=l.split();k|={int(p)*64+i for i in range(64) if int(mask,16)>>i&1 and not kept[(int(p)*64+i)*8]&1}
order=sorted(part)+LATER
for e,n in KEYS.items():part[e]={int(x) for x in (LISTS/n).read_text().split()}
b=TITLE['bridge'];need(kept[b*8]&1,'bridge is not in the cart')
part[TITLE['entry']]={k for s in TITLE['sectors'] for f in [s//3*64+s%3*32] for k in range(f,f+32) if not kept[k*8]&1}|{b}
g=bytearray();where={}
for e in order:
    k=sorted(part[e]);at=(8+2*len(k)+63)&~63;x=struct.pack('>HHI%dH'%len(k),len(k),0,at,*k).ljust(at,b'\0')+b''.join(prog[i*64:i*64+64] for i in k)
    where[e]=(len(g)//2048,len(x));g+=x+bytes(-len(x)%2048)
files['ROMG.BIN']=bytes(g);(OUT/'romg_dir.txt').write_text(''.join('%d: %s\n'%(e,where[e]) for e in sorted(where)))      # link_m6.py's ROMG_DIR

# ---- ROMD: 4 KB pieces, each with the next piece's first 64 bytes, in 3 sectors
cut=lambda v,n:b''.join((v[i*4096:i*4096+4096]+(v[i*4096+4096:i*4096+4160] if i<n-1 else b'')).ljust(6144,b'\0') for i in range(n))
old=prog[PROMPT_AT:PROMPT_AT+64];need(not kept[PROMPT_AT//8]&1 and not any(PROMPT_AT//64 in k for k in part.values()),'title text')
view=prog[:PROMPT_AT]+old[:PROMPT[0]]+PROMPT[1]+old[PROMPT[0]+len(PROMPT[1]):]+prog[PROMPT_AT+64:]
files['ROMD.BIN']=cut(view,1024)+cut(ops,OPS_PIECES)

# ---- OPX: jump tables and constants in the opcode view that resident code reads
def order_(d):return sorted((CODE/d).glob('c*/lifted_mem.c'),key=lambda q:int(q.parent.name[1:]))
def look(p):
    t=p.read_text();return {int(x,16) for x in re.findall(r'OP(?:8|16|32)\(\(0x([0-9a-f]+)u\+',t)},{int(x,16) for x in re.findall(r'(?m)^(?:__attribute__\(\(weak\)\) )?void f_([0-9a-f]+)\(void\)\{',t)},{int(x,16) for x in re.findall(r'P\(0x([0-9a-f]+)u\)',t)}
res=[look(p) for p in order_('sh2')];grp=[look(p) for p in order_('ovl/g')];need(res and grp,'sources')
sites=[set().union(*[r[0] for r in res])]+[g_[0] for g_ in grp];starts=sorted(set().union(*[x[1] for x in res+grp]));instr=sorted(set().union(*[x[2] for x in res+grp]))
def merge(r):
    m=[]
    for a,e in sorted(r):
        if m and a<=m[-1][1]:m[-1][1]=max(m[-1][1],e)
        else:m.append([a,e])
    return m
seen=0
for f in CENSUS:seen|=int.from_bytes((LISTS/f).read_bytes(),'little')
runs=[m.span() for m in re.finditer('1+',bin(seen)[2:][::-1])];ends=[e for _,e in runs]
rng=[(int(k,16),int(k,16)+2*len(v)+16) for k,v in json.loads((CODE/'cfg_dyn.json').read_text())['tables'].items()]+[(max(0,a-PAD),e+PAD) for a,e in runs]
for b in set().union(*sites):       # no read seen near the site: a window
    i=bisect.bisect_left(ends,b-WINDOW)
    if not(i<len(runs) and runs[i][0]<b+WINDOW):rng.append((b,b+WINDOW))
m=merge(rng);first=[a for a,_ in m]
for b in set().union(*sites):       # table start in no range: the hole up to the next instruction
    i=bisect.bisect_right(first,b)-1
    if i<0 or b>=m[i][1]:j=bisect.bisect_right(instr,b);rng.append((b,b+min(HOLE,max(32,instr[j]-b if j<len(instr) else HOLE))))
piece=[]                            # cut at function starts, so that each piece has one function
for a,e in rng:
    i=bisect.bisect_right(starts,a)-1
    while a<e:n=min(e,starts[i+1] if i+1<len(starts) else e);piece.append((a,n,starts[i] if i>=0 else -1));a=n;i+=1
def claims(st,fn):st=sorted(st);return {k for k,(a,e,f) in enumerate(piece) if f in fn or (lambda i:i<len(st) and st[i]<e)(bisect.bisect_left(st,a-REACH))}
mine=claims(sites[0],set().union(*[r[1] for r in res]));theirs=set().union(*[claims(x[0],x[1]) for x in grp])
keep=merge([piece[k][:2] for k in range(len(piece)) if k in mine or k not in theirs]);head=struct.pack('>I',len(keep));body=b'';o=4+12*len(keep)
for a,e in keep:body+=bytes((o+len(body)^a)&1);head+=struct.pack('>III',a,e-a,o+len(body));body+=ops[a:e]       # data keeps the parity of its address
# a range must not end inside an entry that the program can read: the runtime looks only for an entry's first byte
sys.path.insert(0,str(HERE.parent));import opxgate
files['OPX.BIN'],longer=opxgate.complete(opxgate.Program(CODE,ops),head+body);print('OPX.BIN: entries made whole',[hex(a) for a,_ in longer]);need(len(files['OPX.BIN'])<=OPX_ROOM,'OPX.BIN is too large')

for k,b in files.items():(OUT/k).write_bytes(b);print(k,len(b),hashlib.sha256(b).hexdigest()[:16])
if '--compare' in sys.argv:
    R=Path(sys.argv[sys.argv.index('--compare')+1]);bad=0
    for k,b in files.items():
        r=(R/k).read_bytes()
        if b==r:print(k,'EQUAL')
        else:d=[i for i in range(min(len(b),len(r))) if b[i]!=r[i]];bad+=1;print(k,'DIFFERENT:',len(d),'bytes, sizes',len(b),len(r),'first at',[hex(i) for i in d[:4]])
    print('FAIL' if bad else 'PASS');sys.exit(bool(bad))
