"""build.py : the six units with the 17 call marks (L17), f_3b94 (c54) with its own compiler setting. Output units/."""
import re,json,shutil,hashlib
from pathlib import Path
from cc import run
import sys;H=Path(sys.argv[1]);D=H/'code';RF=D
CW=Path(__file__).resolve().parent.parent/'src/saturn/rt'
exec(next(l for l in (Path(__file__).parent/'mkfix2.py').read_text().splitlines() if l.startswith('OPT=')))
A='"Os","no-strict-aliasing","no-move-loop-invariants"';B=A+',"rename-registers"'
SET={'c40':{'f_38a0':A},'c41':{'f_34dc':B},'c54':{'f_3b94':B},'g66':{'f_367e':A,'f_3746':A}}      # the changed functions fit their old room, so every function of these units stays where it is
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def funcs(o):
    return {w[2]:int(w[0],16) for w in (l.split() for l in run('nm',o).splitlines()) if len(w)==3 and w[1] in 'Tt'}
def tsize(o):return int(re.search(r'\s\.text\s+(\w+)',run('objdump','-h',o))[1],16)
def layout(o):
    F=sorted(funcs(o).items(),key=lambda t:t[1]);z=tsize(o);return {f:(F[i+1][1] if i+1<len(F) else z)-a for i,(f,a) in enumerate(F)}
if __name__=='__main__':
    O=H/'units';shutil.rmtree(O,ignore_errors=True);O.mkdir();out=[]
    for u in ('c40','c41','c54','g66','g91','g115'):
        rel=('sh2/'+u) if u[0]=='c' else 'ovl/g/c'+u[1:];d=O/u;d.mkdir()
        assert sha(RF/rel/'o.o')==sha(D/rel/'o.o')
        (d/'lifted_mem.c').write_text((D/rel/'lifted_mem.c').read_text());run('gcc',*OPT,'-c','lifted_mem.c','-o','old.o',cwd=d);assert sha(d/'old.o')==sha(D/rel/'o.o'),'control '+u
        t=(H/'L17'/u/'lifted_mem.c').read_text()
        if u in SET:
            (d/'lifted_mem.c').write_text(t);run('gcc',*OPT,'-c','lifted_mem.c','-o','plain.o',cwd=d)      # the call marks without the setting: for the comparison only
            for f,v in SET[u].items():
                k=f'void {f}(void){{';assert t.count(k)==1;t=t.replace(k,f'/* lane completion: setting of this function alone, so that it fits its old room */ __attribute__((optimize({v}))) '+k)
        (d/'lifted_mem.c').write_text(t);run('gcc',*OPT,'-c','lifted_mem.c','-o','o.o',cwd=d)
        if u in SET:                                     # keep every function at its old place (.org)
            P0=funcs(d/'old.o');n=layout(d/'o.o');q=layout(d/'old.o');assert all(n[f]<=q[f] for f in q),(u,{f:(q[f],n[f]) for f in q if n[f]>q[f]})
            run('gcc',*OPT,'-S','lifted_mem.c','-o','n.s',cwd=d);o=[]
            for l in (d/'n.s').read_text().split('\n'):
                m=re.match(r'^(_f_[0-9a-f]+):',l)
                if m and P0[m[1]]:
                    j=len(o)
                    while re.match(r'\s*\.(align|global|type)\b',o[j-1]):j-=1
                    o.insert(j,f'\t.org 0x{P0[m[1]]:x},0')
                o.append(l)
            (d/'p.s').write_text('\n'.join(o)+f"\n\t.text\n\t.org 0x{tsize(d/'old.o'):x},0\n");run('gcc',*OPT,'-c','p.s','-o','o.o',cwd=d)
            w=funcs(d/'o.o');assert w==P0 and tsize(d/'o.o')==tsize(d/'old.o'),'moved'
        if u[0]=='g':run('objcopy',f'--redefine-syms={D/rel/"ren.txt"}','o.o','g.o',cwd=d)
        a,b=layout(d/'old.o'),layout(d/'o.o');assert list(a)==list(b)
        out.append(dict(unit=u,old=tsize(d/'old.o'),new=tsize(d/'o.o'),f={f:[a[f],b[f]] for f in a if a[f]!=b[f]},o=sha(d/'o.o'),g=sha(d/'g.o') if u[0]=='g' else None));print(out[-1])
    json.dump(out,open(H/'units.json','w'),indent=1)
