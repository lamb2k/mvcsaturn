"""mkfix.py LIFTOUT OUTDIR : compile every unit whose lifted text changed (relift.py output), keep every function at its pinned offset (.org), object same section sizes. gcc -> .s -> pinned .s -> .o. Control: the pinned text must give the pinned object."""
import sys,os,re,subprocess,json,hashlib,shutil,collections,concurrent.futures as cf
from pathlib import Path
H=Path(sys.argv[3]);D=H/'code'
L=H/sys.argv[1];O=H/sys.argv[2];O.mkdir()
J=Path(os.environ['MK_COMPILER']);ENV=dict(os.environ,PATH=f"{J/'bin'};{J/'sh-elf/bin'};"+os.environ['PATH'])
GCC=str(J/'bin/sh-elf-gcc.exe');NM=str(J/'sh-elf/bin/nm.exe');RE=str(J/'sh-elf/bin/readelf.exe');OC=str(J/'bin/sh-elf-objcopy.exe')
if not Path(OC).exists():OC=str(J/'sh-elf/bin/objcopy.exe')
CW=Path(__file__).resolve().parent.parent/'src/saturn/rt'

OPT=['-m2','-mb','-Os','-ffixed-r14','-fno-strict-aliasing','-w','-I',str(CW),'-I',str(CW.parent/'game'),'-DDISPATCH_LOG','-DSAT_BGDIRTY','-DSAT_PALDIRTY','-DSAT_PALTRAP','-DROMFINE','-DROMDEMAND','-DMVC_RFP_EXT','-DSAT_OVL']
def run(*c,cwd=None):
    r=subprocess.run([str(x) for x in c],env=ENV,capture_output=True,text=True,cwd=cwd)
    return r.returncode,r.stdout,r.stderr
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def funcs(o):
    d={}
    for l in run(NM,'-S',o)[1].splitlines():
        w=l.split()
        if len(w)==4 and w[2] in 'Tt':d[w[3]]=(int(w[0],16),int(w[1],16))
    return d
def secs(o):
    return {m[1]:int(m[2],16) for l in run(RE,'-SW',o)[1].splitlines() for m in [re.search(r'\]\s+(\.(?:text|rodata|data|bss)\S*)\s+\w+\s+\w+\s+\w+\s+(\w+)',l)] if m}
# The new read: helper keeps every register but r0 (and the T bit); the call saves its own return address, so a leaf function stays a leaf
RDZ='''#define RDZ_(n,a) ({register u32 z_ __asm__("r0")=(u32)(a);register s32 n_ __asm__("r1")=-(n);__asm__ volatile("trapa #34":"+r"(z_):"r"(n_):"macl","mach");z_;})
#define RDZ8(a) ((u8)RDZ_(1,a))
#define RDZ16(a) ((u16)RDZ_(2,a))
#define RDZ32(a) (RDZ_(4,a))
'''
# called by the trap stub of ctx.S (#34) in place of sat_pald_markn: r4 address, r5 run length, or -1 -2 -4 for a ROM aware read whose value goes to the saved r0 (28 bytes above the stub's stack pointer)
HELP='''	.align 2
	.global _mvc_rdtrap
_mvc_rdtrap:
	cmp/pz r5
	bf .Lrt1
	mov.l .Lrtm,r0
	jmp @r0
	nop
.Lrt1:
	mov r5,r0
	cmp/eq #-2,r0
	bt.s .Lrtg
	mov.l .Lrt16,r1
	cmp/eq #-1,r0
	bt.s .Lrtg
	mov.l .Lrt8,r1
	mov.l .Lrt32,r1
.Lrtg:
	sts.l pr,@-r15
	jsr @r1
	nop
	lds.l @r15+,pr
	rts
	mov.l r0,@(28,r15)
	.align 2
.Lrtm:	.long _sat_pald_markn
.Lrt8:	.long _mvc_rdc8
.Lrt16:	.long _mvc_rdc16
.Lrt32:	.long _mvc_rdc32
'''
HELPSIZE=56
HOST=os.environ.get('RDZ_HOST','')     # the resident unit that carries the helper in freed space
P_=re.compile(r"P\(0x([0-9a-f]+)u\);")
def rdz(new,old):
    if os.environ.get('RDC_ONLY'):return new
    out=[]
    for a,b in zip(new.split('\n'),old.split('\n')):
        if a!=b:
            assert re.sub(r'RDC(8|16|32)\(',r'RD\1(',a)==re.sub(r'RDC(8|16|32)\(',r'RD\1(',b)
            # only the reads that are new in this line
            i=0;r=''
            for m in re.finditer(r'RDC(8|16|32)\(',a):
                pre=re.sub(r'RDC(8|16|32)\(',r'RD\1(',a[:m.start()])
                was=any(re.sub(r'RDC(8|16|32)\(',r'RD\1(',b[:q.start()])==pre for q in re.finditer(r'RDC(8|16|32)\(',b))
                r+=a[i:m.start()]+('RDC' if was else 'RDZ')+m[1]+'(';i=m.end()
            a=r+a[i:]
        out.append(a)
    t='\n'.join(out);k=t.index('void f_');k=t.rindex('\n',0,k)+1
    return t[:k]+RDZ+t[k:]
VAR=['','Os,no-schedule-insns2','Os,no-gcse','Os,no-tree-pre','Os,no-ivopts','Os,no-if-conversion,no-if-conversion2','Os,no-cse-follow-jumps','Os,no-tree-ter','Os,no-tree-fre','Os,no-caller-saves','Os,no-tree-sra','Os,no-forward-propagate','Os,no-reorder-blocks','Os,no-crossjumping','Os,no-tree-copy-prop','Os,no-delayed-branch','Os,no-tree-loop-optimize','Os,no-ira-share-save-slots','Os,no-omit-frame-pointer','Os,no-split-wide-types','Os,no-peephole2','Os,no-optimize-sibling-calls','O1','O2','Os,no-tree-dominator-opts','Os,no-regmove','Os,no-tree-coalesce-vars','Os,no-schedule-insns2,no-gcse','Os,no-tree-pre,no-gcse','Os,no-tree-ter,no-gcse']
MUST={int(x,16) for x in '4c96 195f0 19654 19ae6 19bec 19e42 24b06 24b10 24b7c 7ac46 b1828 d2fba 885d4 8860a 88612 8861a 90818 90842 a7e88'.split()}
def layout(o,size):
    N=funcs(o);k=sorted(N,key=lambda x:N[x][0]);return k,{f:(N[k[i+1]][0] if i+1<len(k) else size)-N[f][0] for i,f in enumerate(k)}
def body(t,f):
    i=t.index('void '+f[1:]+'(void){');j=t.find('\nvoid f_',i);return i,(j if j>0 else len(t))
def one(u):
    p=D/'sh2'/u if u[0]=='c' else D/'ovl/g'/('c'+u[1:]);d=O/u;d.mkdir();z=dict(unit=u,variant={},reverted=[])
    old=(p/'lifted_mem.c').read_text();new=(L/u/'lifted_mem.c').read_text()
    (d/'lifted_mem.c').write_text(old)
    e=run(GCC,*OPT,'-c','lifted_mem.c','-o','pin.o',cwd=d)
    if e[0] or sha(d/'pin.o')!=sha(p/'o.o'):return dict(z,bad='control: pinned text does not give the pinned object '+e[2][:200])
    S=secs(p/'o.o');order,slot=layout(p/'o.o',S['.text']);F=funcs(p/'o.o')
    def sizes(t):
        (d/'t.c').write_text(t);e=run(GCC,*OPT,'-c','t.c','-o','t.o',cwd=d)
        if e[0]:return None
        k,s=layout(d/'t.o',secs(d/'t.o')['.text']);return s if k==order else None
    n=sizes(new);over={f:n[f]-slot[f] for f in order if n[f]>slot[f]};z['over']=over
    for f in over:
        best=(n[f],'')
        for v in VAR[1:]:
            i,_=body(new,f);t=new[:i]+'__attribute__((optimize("'+'","'.join(v.split(','))+'"))) '+new[i:]
            s=sizes(t)
            if s and s[f]<best[0]:best=(s[f],v)
            if s and s[f]<=slot[f]:break
        if best[0]<=slot[f]:
            v=best[1];i,_=body(new,f);new=new[:i]+'__attribute__((optimize("'+'","'.join(v.split(','))+'"))) '+new[i:];z['variant'][f]=v
        else:
            i,j=body(new,f);a,b=body(old,f);q=[int(x[1],16) for x,y in zip([re.match(r'.*?P\(0x([0-9a-f]+)u\)',l) for l in new[i:j].split('\n')],zip(new[i:j].split('\n'),old[a:b].split('\n'))) if x and y[0]!=y[1]]
            new=new[:i]+old[a:b]+new[j:];z['reverted'].append([f,best[0]-slot[f],['%x'%x for x in q]])
    if new==old:return dict(z,same=True)
    (d/'lifted_mem.c').write_text(new);e=run(GCC,*OPT,'-S','lifted_mem.c','-o','n.s',cwd=d)
    t=(d/'n.s').read_text();out=[]
    for l in t.split('\n'):
        m=re.match(r'^(_f_[0-9a-f]+):',l)
        if m and m[1] in F and F[m[1]][0]:
            j=len(out)
            while re.match(r'\s*\.(align|global|type)\b',out[j-1]):j-=1
            out.insert(j,f'\t.org 0x{F[m[1]][0]:x},0')
        out.append(l)
    (d/'p.s').write_text('\n'.join(out)+f'\n\t.text\n\t.org 0x{S[".text"]:x},0\n')
    e=run(GCC,*OPT,'-c','p.s','-o','o.o',cwd=d)
    if e[0]:return dict(z,bad='as '+e[2][:300])
    a,b=funcs(d/'o.o'),secs(d/'o.o')
    if set(a)!=set(F) or any(a[k][0]!=F[k][0] for k in F) or b!=S:return dict(z,bad='moved %s %s'%(S,b))
    if u[0]=='g':run(OC,f'--redefine-syms={p/"ren.txt"}','o.o','g.o',cwd=d);z['g']=sha(d/'g.o')
    z['o']=sha(d/'o.o');return z
if __name__=='__main__':
    R=json.load(open(L/'result.json'));U=[k for k,v in R.items() if v!='same']
    with cf.ThreadPoolExecutor(6) as ex:Z=list(ex.map(one,U))
    json.dump(Z,open(O/'units.json','w'),indent=0)
    print(len(U),'units; bad',sum('bad' in z for z in Z),'made',sum('o' in z for z in Z),'too long at first',sum(len(z.get('over',{})) for z in Z),'fitted by a variant',sum(len(z['variant']) for z in Z),'functions reverted',sum(len(z['reverted']) for z in Z))
    for z in Z:
        if z['variant'] or z['reverted'] or 'bad' in z:print(z['unit'],z['variant'],z['reverted'],z.get('bad',''))
    lost=[x for z in Z for r in z['reverted'] for x in r[2] if int(x,16) in MUST];print('must sites lost:',lost)
