"""art_box.py freeze ISO | make OUT [--compare ISO] : the sprite boxes MX78 and MX79 (52 and 27 small sprite files in one). Lists: lists/box_NAME.txt. Same content = same place; an entry may be empty. HOST."""
import sys,struct,time
from pathlib import Path
import art_mx as A
def parse(b):k,h=struct.unpack_from('>HH',b,4);return h,[struct.unpack_from('>HH',b,8+4*i) for i in range(k)]
def body(T,line):
    y=A.make(T,{},line)[1];return y
def pack(h,E,order,unit):
    head=[None]*len(E);out=bytearray();at=h;seen={}
    for i in order:
        e=E[i]
        if e not in seen:seen[e]=at;out+=e;at+=len(e)//2048
        head[i]=(seen[e],len(e)//2048)
    return head,bytes(out)
def build(T,name):
    L=(A.H/('lists/box_%s.txt'%name)).read_text().splitlines();h,unit=map(int,L[0].split()[1:3]);E=[];S=[]
    for l in L[1:]:
        w=l.split(' ',2);s,a,c=w[0],w[1],w[2]
        E.append(b'' if c=='-' else body(T,c));S.append(int(a))
    order=range(len(E)) if L[0].endswith('list') else sorted(range(len(E)),key=lambda i:(S[i],i));head,out=pack(h,E,order,unit)
    t=b'MVBO'+struct.pack('>HH',len(E),h)+b''.join(struct.pack('>HH',*x) for x in head);return t+bytes(h*2048-len(t))+out
def freeze(iso):
    D=A.isofile.files(iso);T=A.tiles()
    for name in('MX78','MX79'):
        b=D[name+'.BIN'];h,G=parse(b);places=sorted({a for a,c in G if c});out=['box %d 4096'%h+(' list' if name=='MX79' else '')];miss=[];t0=time.time()
        for i,(a,c) in enumerate(G):
            e=b[a*2048:(a+c)*2048]
            if not e:out.append('%d 0 -'%i);miss+=[] if (a,c)==(0,0) else [(i,'empty',a,c)];continue
            L=A.mx.lengths(e);x=[t for t,l in L.items() if l>1];z=[t for t,l in L.items() if l==0];nd,K=struct.unpack_from('>II',e,48);fid,=struct.unpack_from('>I',e,4);hit=None
            for bl in(z and(1,0) or(0,)):
                for s,cl,d in dict.fromkeys([('compact',K,nd),('plain',K,nd)]+[(q,k2,d2) for q in('compact',) for k2 in(K,2,4,8,16) for d2 in(nd,64)]):
                    l='%s.%d %d %s %d %d tiles=%s'%(name,i,fid,s,cl,d,A.runs(x))+(' blank='+A.runs(z) if bl else '')
                    try:y=body(T,l)
                    except Exception:continue
                    if y==e:hit=l;break
                if hit:break
            if not hit:miss.append((i,fid,nd,K,len(x),len(z)))
            out.append('%d %d %s'%(i,places.index(a),hit or '-'))
        (A.H/('lists/box_%s.txt'%name)).write_text('\n'.join(out)+'\n');print(name,'entries',len(G),'without a setting',miss,'%.0f s'%(time.time()-t0),flush=True)
def main():
    if sys.argv[1]=='freeze':return freeze(sys.argv[2])
    o=Path(sys.argv[2]);o.mkdir(parents=True,exist_ok=True);T=A.tiles();D=A.isofile.files(sys.argv[4]) if len(sys.argv)>4 else {}
    for name in('MX78','MX79'):
        y=build(T,name);(o/(name+'.BIN')).write_bytes(y);r=D.get(name+'.BIN');print(name,len(y),'EQUAL' if y==r else 'DIFFERS at %s of %d'%(next((i for i in range(min(len(y),len(r))) if y[i]!=r[i]),'end'),len(r)) if r else '')
if __name__=='__main__':main()
