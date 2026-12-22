#!/usr/bin/env python3
"""lane fit3: second pass. The traces come from the runner of the current configuration (trall.sh hkuifc_p3 t3), so a replay without remap equals the host run; pins can only be added. usage: greedy2.py TAG KB OUT.json"""
import sys, json, collections, glob, os, time
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
import ovl_sim as S
W=__import__('os').environ['FIT_WORK'].rstrip('/') + '/'
tag=sys.argv[1]; budget=float(sys.argv[2])*1024; out=sys.argv[3]
gi=S.read_ginfo(W+'ginfo_%s.txt'%tag)
slotd=[tuple(int(x) for x in t.split(":")) for t in open(W+'slotd_g.txt').read().split(",")]
size={int(k,16):v[1] for k,v in json.load(open(W+'sizeU.json')).items()}
T={}
for p in glob.glob(W+'gen/res/*.hkuifc_%s.t3*.trace'%tag.replace('p','p')): T[os.path.basename(p).split('.hkuifc')[0]]=p
names=sorted(n for n in T if not (n.startswith('L_') or n.startswith('lose_')))
TR={n:S.read_trace(T[n]) for n in names}
H=json.load(open(W+'groups_%s.json'%tag))['groups']
ND=len(json.load(open(W+'groups_m.json'))['groups'])
unit={}
for gi_,g in enumerate(H):
    if gi_>=ND:
        for f in g['funcs']: unit[f]=set(g['funcs'])
def run(pin):
    rm={f:-1 for f in pin}
    return {n:S.sim(TR[n],gi,slotd,remap=rm) for n in names}
pin=set(); kb=0
for it in range(40):
    res=run(pin)
    b=res['full1p_boss']; bl=b['loads']; irq=b['last']+1
    oth=sum(r['loads'] for n,r in res.items() if n!='full1p_boss'); oirq=sum(r['last']+1 for n,r in res.items() if n!='full1p_boss')
    print(it,'pinned',len(pin),'%.1f KB'%(kb/1024),'boss',bl,'%.4f'%(bl/irq),'others',oth,'%.4f'%(oth/oirq),flush=True)
    json.dump([hex(f) for f in pin],open(out,'w'))
    if bl/irq<0.0095 and oth/oirq<=0.0035: break
    cause=collections.Counter()
    for r in res.values():
        for f,c in r['cause'].items(): cause[f]+=c
    rank=sorted(((c/max(size.get(f,64),64),f) for f,c in cause.items() if f not in pin),reverse=True)
    added=0
    for _,f in rank:
        u=unit.get(f,{f})-pin
        s=sum(size.get(x,64) for x in u)
        if kb+s>budget: continue
        pin|=u; kb+=s; added+=1
        if added>=6: break
    if not added: break
