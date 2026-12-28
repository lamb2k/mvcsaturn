"""stage2.py OUT: M6's later changes on top of OUT/code (made by run.py): 1 longer cold read list, 2 the 17 call marks, 3 group 53 and HOME's five units as text edits. Result OUT/final and OUT/home."""
import sys,os,re,json,subprocess,shutil,time,concurrent.futures as cf
from pathlib import Path
P=Path(__file__).resolve().parent;sys.path.insert(0,str(P));import guard
O=P/sys.argv[1];C=O/'code';IN=P/'in';S2=P/'src2';F=O/'final';HM=O/'home';HM.mkdir()
env={k:v for k,v in os.environ.items() if not k.startswith(('LIFT_','MVC_','SAT_','CFG_','ROM'))}
env.update(TEMP=str(O/'tmp'),TMP=str(O/'tmp'),PYTHONDONTWRITEBYTECODE='1',MVC_CODE_OUT=str(C),MVC_DUMPS=str(P/'dumps'),LIFT_NATIVE='1',LIFT_RET='1',LIFT_CFG='dyn',LIFT_ISLANDS='1',LIFT_FAST='a6,a7',LIFT_CCMASK='1',LIFT_BGD=str(IN/'bgsites.txt'),LIFT_PAL=str(IN/'palsites_all.txt'),LIFT_PALHOT=str(IN/'palsites_hot.txt'),LIFT_PALCALL='1',LIFT_PALSPAN='1',LIFT_ROMSITES=str(IN/'romsites.txt'),LIFT_ROMCOLD=str(IN/'romcold.txt'),SAT_PALTRAP='1')
G=[sys.executable,'-B',str(P/'guard.py')]
src=(P/'src/tools/build/lift_sh2.py').read_text();ns={'sys':sys,'re':re,'pathlib':__import__('pathlib')}
i=src.index('PATCH');j=src.index('def main(');exec(src[src.rindex('\n',0,i)+1:j],ns);pf=ns['patch']
gr=json.load(open(C/'ovl/groups.json'))['groups']
allu={p.name:(p,(C/'sh2'/('list'+p.name[1:]+'.txt')).read_text()) for p in (C/'sh2').glob('c*') if p.is_dir()}
allu.update({'g%d'%n:(C/'ovl/g'/('c%d'%n),' '.join('%x'%x for x in g['funcs'])) for n,g in enumerate(gr)})
def lift(name,tool,extra,units):
    out=O/name;out.mkdir()
    def one(u):
        p,l=allu[u];d=out/u;d.mkdir();(d/'list.txt').write_text(l)
        r=subprocess.run(G+[str(tool),str(d),'mem','@'+str(d/'list.txt')],env=dict(env,**extra),capture_output=True,text=True)
        if r.returncode:raise SystemExit(u+' '+r.stderr[-500:])
        pf(d/'lifted_mem.c');return u,'same' if (d/'lifted_mem.c').read_text()==(p/'lifted_mem.c').read_text() else 'changed'
    with cf.ThreadPoolExecutor(6) as ex:R=dict(ex.map(one,units))
    json.dump(R,open(out/'result.json','w'));print(name,sum(v!='same' for v in R.values()),'of',len(R),'texts changed',flush=True)
def go(n,*c):
    t=time.time();r=subprocess.run(G+[str(x) for x in c],env=env,capture_output=True,text=True);print(n,'exit',r.returncode,'%.0f s'%(time.time()-t),r.stdout.strip()[-500:],r.stderr[-500:],flush=True)
    if r.returncode:raise SystemExit(1)
t=time.time();lift('L0',P/'src/tools/code/lift68k.py',{},list(allu))
lift('L4',P/'src/tools/code/lift68k.py',{'LIFT_ROMCOLD':str(P/'in2/cold_n4.txt')},list(allu))
go('mkfix2',S2/'mkfix2.py','L4','R6',O)
lift('L17',S2/'tools17/code/lift68k.py',{'LIFT_BGDCALL':str(P/'in2/calls17.txt')},['c40','c41','c54','g66','g91','g115'])
go('marks',S2/'build17.py',O)
shutil.copytree(C,F)
rel=lambda u:Path('sh2')/u if u[0]=='c' else Path('ovl/g/c'+u[1:])
for z in json.load(open(O/'R6/units.json')):
    assert 'o' in z,z
    for f in('o.o','lifted_mem.c')+(('g.o',) if z['unit'][0]=='g' else ()):shutil.copyfile(O/'R6'/z['unit']/f,F/rel(z['unit'])/f)
for u in('c40','c41','c54','g66','g91','g115'):
    for f in('o.o','lifted_mem.c')+(('g.o',) if u[0]=='g' else ()):shutil.copyfile(O/'units'/u/f,F/rel(u)/f)
g=json.load(open(F/'ovl/groups.json'))      # sizes of the groups whose object grew
for z in json.load(open(O/'units.json')):
    if z['unit'][0]=='g':g['groups'][int(z['unit'][1:])]['obj']=z['new']
json.dump(g,open(F/'ovl/groups.json','w'))
# text edits: (unit, call text, called function, new name)
sys.path.insert(0,str(S2));sys.argv=['x','L4','R6x',str(O)];import cc
CW=P/'src/saturn/rt';exec(next(l for l in (S2/'mkfix2.py').read_text().splitlines() if l.startswith('OPT=')))
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
EDIT=[l.split() for l in (P/'in2/edits.txt').read_text().splitlines() if l and l[0]!='#']      # numbers only: where our own functions are called instead of the game's
def call(back,fn):return 'WRR32(a7,0x%su);%s();'%(back,fn)      # how our translator writes a call: return address, function
def redirect(s,fn,mac,new,sites):
    for a in sites:s=once(s,call(a,fn),call(a,mac))
    e='extern void %s(void);'%fn;return once(s,e,e+'\n#ifdef MVC_HOME_LIVE\nextern void %s(void);\n#define %s %s\n#else\n#define %s %s\n#endif'%(new,mac,new,mac,fn))
def text(u):
    s=(F/rel(u)/'lifted_mem.c').read_text();C=[q for q in EDIT if q[0]==u and q[1]=='call'];n=0
    for k in dict.fromkeys(tuple(q[3:]) for q in C):s=redirect(s,'f_'+k[0],k[1],k[2],[q[2] for q in C if tuple(q[3:])==k]);n+=1
    for _,kind,fn,at,adr,mac,new in [q for q in EDIT if q[0]==u and q[1]=='byte']:      # one read of a ROM byte goes through our function
        h='void f_%s(void){'%fn;l=[x for x in s.split('\n') if 'P(0x%su);'%at in x and 'ROM8(0x%s)'%adr in x];assert len(l)==1,(u,len(l));i=l[0].index('P(0x%su);'%at)
        s=once(s,l[0],l[0][:i]+l[0][i:].replace('ROM8(0x%s)'%adr,mac,1));n+=1
        s=once(s,h,'#ifdef MVC_HOME_LIVE\nextern u8 *%s(u32,u32);\n#define %s (*(const u8*)%s(0x%s,1))\n#else\n#define %s ROM8(0x%s)\n#endif\n'%(new,mac,new,adr,mac,adr)+h)
    assert n;return s
def funcs(o):return {w[2]:int(w[0],16) for w in (l.split() for l in cc.run('nm',o).splitlines()) if len(w)==3 and w[1] in 'Tt'}
for u in('g53','c13','c36','c49','c65','c18'):
    d=HM/u;d.mkdir();(d/'lifted_mem.c').write_text(text(u));old=F/rel(u)/'o.o'
    for sw,o in(([],'off.o'),(['-DMVC_HOME_LIVE'],'o.o')):
        if u!='c18':cc.run('gcc',*OPT,*sw,'-c','lifted_mem.c','-o',o,cwd=d)
        else:
            Q=funcs(old);cc.run('gcc',*OPT,*sw,'-S','lifted_mem.c','-o','n.s',cwd=d);w=[]
            for l in (d/'n.s').read_text().split('\n'):
                m=re.match(r'^(_f_[0-9a-f]+):',l)
                if m and Q.get(m[1]):
                    j=len(w)
                    while re.match(r'\s*\.(align|global|type)\b',w[j-1]):j-=1
                    w.insert(j,f'\t.org 0x{Q[m[1]]:x},0')
                w.append(l)
            tx=int(re.search(r'\s\.text\s+(\w+)',cc.run('objdump','-h',old))[1],16);(d/'p.s').write_text('\n'.join(w)+f'\n\t.text\n\t.org 0x{tx:x},0\n');cc.run('gcc',*OPT,'-c','p.s','-o',o,cwd=d)
    print(u,'switch off equals the unedited object:',(d/'off.o').read_bytes()==old.read_bytes(),flush=True)
    if u=='g53':
        cc.run('objcopy',f"--redefine-syms={F/rel(u)/'ren.txt'}",'o.o','g.o',cwd=d);shutil.copyfile(d/'g.o',F/rel(u)/'g.o');shutil.copyfile(d/'lifted_mem.c',F/rel(u)/'lifted_mem.c')
R=os.environ.get('MK_CHECKS')      # makers only: compare with older objects
if R:
    for u in('c13','c36','c49','c65','c18'):
        a,b=(HM/u/'o.o').read_bytes(),(Path(R)/(u+'.o')).read_bytes();print('HOME unit',u,'EQUAL' if a==b else 'DIFFERENT')
print('done %.0f s'%(time.time()-t))
