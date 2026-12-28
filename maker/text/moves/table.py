"""Every command as data: {(id,form):{move:[...]}} from the game's own routines (extract.py). No command is typed here."""
import re,sys
sys.path.insert(0,'.')
import extract as X
MO={'F D DF':0,'D DF F':1,'D DB B':2,'F DF D DB B':3,'B DB D DF F':4,'B D DB':5,'[40f B] F':6,'[40f D] U':7}
A='cmpi.b #$%x, $%x(a6)'%(4,0xb4)      # the test 'is the fighter in the air', as the listing writes it
def where(flags,paths):
    f=flags&0x3000
    if f==0x1000:return 0
    if f==0x2000:return 2
    g=a=False
    for c in paths:
        p=[q[len(A)+1:] for q in c if q.startswith(A+':')]
        air='beq' in p or '!bne' in p; gnd='bne' in p or '!beq' in p
        if not(air and gnd):
            a|=not gnd;g|=not air
    if flags&0x20:g=False
    if flags&0x10:a=a  # tap flags: see AIR paths
    return 1 if g and a else 2 if a else 0
def exact(c):   # the two exact-press routines keep the mask in d0
    t='\n'.join(l.rstrip() for l in open('all.dis') if l.strip() and c<=int(l.split()[0],16)<c+0x18)      # was: rng.sh through bash
    return int(re.search(r'move.w #\$([0-9a-f]+), d0',t)[1],16)
def rows(i,mode):
    out=[];calls=[];wh={};seq=[]
    for x in X.run(X.T[mode*23+i//2],i,'routine'):
        if x[0]=='CALL':
            if x[1] not in calls:calls.append(x[1])
            wh.setdefault(x[1],[]).append(','.join(x[2]))
            for z in re.findall(r'form(\d)',','.join(x[2])) or ['0']:
                if (int(z),x[1]) not in seq:seq.append((int(z),x[1]))
    for c in calls:
        if c in X.COMMON or c in(0x18dba,0x18ebe):continue
        o=X.run(c,i,'move');rec=[x for x in o if x[0]=='REC']
        e6=sorted({x[1] for x in o if x[0]=='E6'});paths=[x[-1] for x in o if x[0]=='OK']
        lv=[int(m[1]) for p in paths for q in p for m in[re.match(r'cmpi.b #\$(\d), \$274',q)] if m]
        r=dict(at=c,level=max(lv,default=0));forms=sorted({int(f[4:]) for w in wh[c] for f in re.findall(r'form\d',w)}) or [0]
        if rec:
            s=X.show(rec[-1][1] if c==0x5c9be and 0 else rec[0][1],rec[0][2]);t=rec[0][2]
            if c==0x5c9be:   # the byte at 0xc9 picks the record; it is 0 in this program
                assert X.P[0xc9]==0 if hasattr(X,'P') else True
                t=0x601e4;s='SEQM'
            m=re.match(r'(.*?) \+ (.*?)( x2)? f([0-9a-f]{4}) id([0-9a-f]+)$',s) if s not in('SEQM',) else None
            fl=X.w(t+2);rid=X.w(t+4)
            if s=='SEQM':r.update(mo=13,bt='',raw='LP MK B MP HK')
            elif s.startswith('now'):r.update(mo='now',bt=s.split()[1],raw=s)
            elif s.startswith('multi'):r.update(mo=14,bt='K2',raw=s)
            elif s.startswith('SEQ'):r.update(mo=12,bt='',raw=s)
            else:
                a,b,two=m[1],m[2],bool(m[3])
                mo=MO[a] if a in MO else 'tap' if re.fullmatch(r'\dx',a) else 8 if a.startswith('360') else 11
                if a.startswith('hold'):assert a=='hold58'
                if mo=='tap' and b=='K' and fl==0xa:mo=10
                r.update(n=X.w(t),mo=mo,bt=b+('2' if two else ''),raw=s)
            r['where']=where(fl,paths)
            k=e6[0] if len(e6)==1 else rid
        else:
            assert len(e6)==1;k=e6[0];r.update(mo=9,bt=X.but(exact(c)),raw='exact',where=where(0,paths))
        if any(x[0]=='REC' for x in o) and re.search('19ed6',' '.join(' '.join(p) for p in paths)):r['bt']='PK3'
        for f in forms:out.append((f,k,r))
    out.sort(key=lambda t:seq.index((t[0],t[2]['at'])))   # each form has its own order of checks
    return out
GROUND={(0x10,0xc),(0x20,0xc)}   # 3fa58, 60756: a new item needs the ground; the second route is the item already out
BOTH={(8,2)}                      # 329d0..329f8: own air column in the direction table
def whr(i,k,r):return 0 if(i,k) in GROUND else 1 if(i,k) in BOTH else r['where']
def shadow(i,l):
    """EASY: the first check that takes a button wins. Leave each shortcut only the buttons that reach it."""
    for f in sorted({x[0] for x in l}):
        used={(kind,s):set() for kind in('tap','now') for s in(0,1)}
        for g,k,r in l:
            if g!=f or r['mo'] not in used_k:continue
            parts=r['bt'].split('/') if r['mo']=='now' else ['LK','MK','HK'] if r['bt']=='K' else r['bt'].split('+')
            w=whr(i,k,r);st=[0] if w==0 else [1] if w==2 else [0,1]
            eff=[q for q in parts if all(q not in used[(r['mo'],s)] for s in st)]
            for s in st:used[(r['mo'],s)]|=set(parts)
            if eff!=parts:r.setdefault('eff',{})[f]=('/' if r['mo']=='now' else '+').join(eff)
used_k=('tap','now')
def table():
    T={}
    for i in[2*i for i in range(1,23) if i!=17]:
        for mode in(0,1):
            l=rows(i,mode)
            if mode:shadow(i,l)
            for f,k,r in l:
                if f in r.get('eff',{}):r=dict(r,full=r['bt'],bt=r['eff'][f])
                d=T.setdefault((i,f),{}).setdefault(k,{})
                d.setdefault('EM'[mode==0],[]).append(r)
    return T
if __name__=='__main__':
    for(i,f),d in table().items():
        print(f'## {i:02x} form{f}')
        for k,v in d.items():
            print(f'  {k:2x}',' | '.join(f"{q}:{r['mo']} {r['bt']} w{r['where']} L{r['level']}" for q in'ME' for r in v.get(q,[])))
