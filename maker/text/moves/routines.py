import os,struct
L={}
order=[]
for l in open('all.dis'):
    if l.strip():
        a,m,*r=l.split(None,2);a=int(a,16);L[a]=(m,r[0].strip() if r else '');order.append(a)
idx={a:i for i,a in enumerate(order)}
P=open(os.environ['PROG'],'rb').read()
import json
T=json.load(open(os.environ['CFG']))['tables']['18c1c']
def body(a):
    out=[];i=idx[a]
    while True:
        a=order[i];m,o=L[a];out.append((a,m,o));i+=1
        if m.startswith(('rts','jmp')) :
            # stop unless a later in-body branch target continues
            tg=[int(x[2].split('$')[-1],16) for x in out if x[1][0]=='b' and x[2].startswith('$')]
            if not any(t>a and t-a<0x200 and t in idx for t in tg) : break
        if len(out)>400:break
    return out
if __name__=='__main__':
    seen=set()
    for mode in(0,1):
        for id2 in range(1,23):
            a=T[mode*23+id2]
            if id2==17 :continue
            key=(a)
            print('\n##','EASY' if mode else 'MANUAL','id',hex(id2*2),hex(a),'(same)' if key in seen else '')
            if key in seen:continue
            seen.add(key)
            s=[]
            for x,m,o in body(a):
                if m=='nop' or (m.startswith('bne') and o.endswith(('9c','9c'))and 0):continue
                s.append(f'{x:x} {m} {o}')
            print('\n'.join(s))
