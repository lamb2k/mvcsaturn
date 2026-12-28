"""Walk each fighter's own move routine (table 0x18c1c manual, 0x18c78 easy) with its id, as the 68000 would when
nothing has matched yet, and list every command check it reaches with its record and the tests between match and success."""
import os,re,struct,json,sys
from routines import L,order,idx,P,T
ENT={0x19524:'motion',0x1982e:'press',0x19902:'tap3',0x19a2a:'charge',0x19b1a:'multi',0x19d26:'seq',0x19e1c:'release',0x1a034:'circle'}
TB={int(k,16):v for k,v in json.load(open(os.environ['CFG']))['tables'].items()}
COMMON={0x192f2,0x194a0,0x1921c,0x19462,0x19130,0x1935e,0x19396,0x18fcc,0x19f64,0x18cd4,0x18ef8}
w=lambda o:struct.unpack('>H',P[o:o+2])[0]
def tgt(o):
    m=re.match(r'\$([0-9a-f]+)(\(pc\)|\.l)?$',o);return int(m[1],16) if m else None
def nxt(a):return order[idx[a]+1]
def run(fn,id_,kind):
    """kind 'routine': calls return 0. returns list of (call,conds); kind 'move': explore paths after the match"""
    out=[];seen=set();work=[(fn,(),None,None)]   # addr, conds, lastcmp, a2
    while work:
        a,c,cmp_,tab=work.pop()
        while True:
            if (a,c) in seen:break
            seen.add((a,c))
            if a not in L:out.append(('UNMAPPED',hex(a),c));break
            m,o=L[a];b=m.split('.')[0];n=nxt(a) if a in idx and idx[a]+1<len(order) else None
            if b=='lea' and o.endswith(', a2') and tgt(o[:-4]):tab=tgt(o[:-4])
            if b=='rts':
                break
            if b in('jmp',) or (b in('jsr','bsr')):
                t=tgt(o)
                if t is None:
                    g=re.match(r'\$([0-9a-f]+)\(pc, d\d\.w\)',o)
                    if g and int(g[1],16) in TB:
                        for k,q in enumerate(TB[int(g[1],16)]):work.append((q,c+(f'form{k}',),None,tab))
                    else:out.append(('INDIRECT',a,c))
                    break
                if kind=='routine':
                    out.append(('CALL',t,c));
                    if b=='jmp':break
                    cmp_='zero';a=n;continue
                if t in ENT:
                    out.append(('REC',ENT[t],tab,c));c=c+('M',);cmp_='one';a=n;continue
                out.append(('SUB',t,c));cmp_='carry0' if t in(0x173fa,0x1742e) else ('sub',hex(t));
                if b=='jmp':break
                a=n;continue
            if b.startswith('cmp') or b.startswith('tst') or b=='btst':
                cmp_=(m,o);a=n;continue
            if b in('bra',):a=tgt(o);continue
            if b[0]=='b' and b[1:] in('eq','ne','cc','cs','lt','ge','le','gt','hi','ls','pl','mi'):
                t=tgt(o);dec=None
                if cmp_=='zero':dec=b=='beq'
                elif cmp_=='one':dec=b=='bne'
                elif cmp_=='carry0':dec=b=='bcc'
                elif isinstance(cmp_,tuple):
                    mm=re.match(r'#\$([0-9a-f]+), \$52\(a6\)$',cmp_[1])
                    if mm and cmp_[0].startswith('cmpi'):
                        v=int(mm[1],16);dec={'beq':id_==v,'bne':id_!=v}[b]
                if dec is None:
                    lab=' '.join(cmp_) if isinstance(cmp_,tuple) else str(cmp_)
                    work.append((t,c+(f'{lab}:{b}',),cmp_,tab));c=c+(f'{lab}:!{b}',);a=n;continue
                a=t if dec else n;continue
            if b=='move' and re.match(r'#\$[0-9a-f]+, \$e6\(a6\)',o):out.append(('E6',int(re.match(r'#\$([0-9a-f]+)',o)[1],16),c))
            if b=='move' and o.startswith('#') and re.search(r', \$b0\(a6\)$',o):out.append(('OK',int(re.match(r'#\$([0-9a-f]+)',o)[1],16),c))
            if b=='moveq' or b=='clr':pass
            a=n
            if a is None:break
    return out
D={1:'B',2:'F',4:'D',8:'U',5:'DB',6:'DF',9:'UB',10:'UF',3:'BF'}
BT={0x10:'LP',0x20:'MP',0x40:'HP',0x100:'LK',0x200:'MK',0x400:'HK',0x70:'P',0x700:'K',0x770:'PK'}
def but(x):return BT.get(x) or '+'.join(n for b,n in BT.items() if b in(0x10,0x20,0x40,0x100,0x200,0x400) and x&b)
def show(k,t):
    n,f=w(t),w(t+2)
    if k in('motion','seq'):
        s=' '.join(D.get(w(t+8+2*i),hex(w(t+8+2*i))) for i in range(n)) if k=='motion' else 'SEQ'+' '.join(but(w(t+8+2*i)) or hex(w(t+8+2*i)) for i in range(n+1))
        b=w(t+8+2*n)
    elif k=='tap3':s=f'{n}x';b=w(t+8)
    elif k=='press':s='now';return f"{s} {'/'.join(but(w(t+8+2*i)) for i in range(n+1))} f{f:04x} id{w(t+4):x}"
    elif k=='charge':s=f'[{w(t)&255}f {D[w(t+8)]}] {D[w(t+10)]}';b=w(t+12)
    elif k=='circle':s=f'360x{n}';b=w(t+8)
    elif k=='release':s=f'hold{n:x}';b=w(t+8)
    else:s='multi '+' '.join(f'{w(t+2*i):x}' for i in range(10));b=0
    return f"{s} + {but(b)}{' x2' if f&0x8000 else ''} f{f:04x} id{w(t+4):x}"
if __name__=='__main__':
    ids=[i*2 for i in range(1,23) if i!=17]
    for mode in(0,1):
        for i in ids:
            r=run(T[mode*23+i//2],i,'routine')
            calls=[];wh={}
            for x in r:
                if x[0]=='CALL':
                    if x[1] not in calls:calls.append(x[1])
                    wh.setdefault(x[1],[]).append(','.join(x[2]))
                else:print('   ??',x)
            print('\n##','EASY' if mode else 'MANUAL',hex(i))
            print('   shared',' '.join(hex(c) for c in calls if c in COMMON))
            for c in calls:
                if c in COMMON:continue
                o=run(c,i,'move')
                recs=[x for x in o if x[0]=='REC']
                e6=sorted({x[1] for x in o if x[0]=='E6'})
                ok=sorted({x[1] for x in o if x[0]=='OK'})
                cond=set()
                for x in o:
                    for q in x[-1]:
                        if q!='M' and not re.search(r'\$(b0|b1|3|2)\(a6\)|2b9|-\$3fc8',q):cond.add(q.replace('!',''))
                print(f'   {c:x}',(wh[c] if any(wh[c]) else ''),' | '.join(show(x[1],x[2])+(' PRE:'+';'.join(q for q in x[3]) if x[3] else '') for x in recs) or 'NOREC','-> e6',[hex(e) for e in e6],[hex(e) for e in ok],'::',' ; '.join(sorted(cond))[:260])
