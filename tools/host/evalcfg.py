#!/usr/bin/env python3
"""lane fit3: loads of a configuration (pinned functions, demoted groups) over the traces of the p2 runner. usage: evalcfg.py CFG.json [routes...]"""
import sys, json, glob, os, collections
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
import ovl_sim as S
W=__import__('os').environ['FIT_WORK'].rstrip('/') + '/'
base_g=S.read_ginfo(W+'ginfo_g.txt')
cand=set(json.load(open(W+'cand_p2.json')))
G=json.load(open(W+'groups_m.json'))['groups']
gof={f:i for i,g in enumerate(G) for f in g['funcs']}
slotd=[tuple(int(x) for x in t.split(":")) for t in open(W+'slotd_g.txt').read().split(",")]
def build(cfg):
    pin={int(x,16) for x in cfg['pin']}
    gi=list(base_g); rm={}
    for f in pin: rm[f]=-1
    inD=set()
    for grp in cfg.get('groups',[]):
        gi.append((1,cfg.get('need',16384),0,-1)); k=len(gi)-1
        for x in grp:
            f=int(x,16); rm[f]=k; inD.add(f)
    for f in cand:
        if f not in inD and f not in pin: rm[f]=-1
    return gi,rm
def traces():
    out={}
    for p in glob.glob(W+'gen/res/*.hkuifc_p2.t2*.trace')+glob.glob(W+'gen/res/*.hkuifc_p2.t2l.trace'):
        n=os.path.basename(p).split('.hkuifc')[0]; out[n]=p
    return out
if __name__=='__main__':
    cfg=json.load(open(sys.argv[1])); gi,rm=build(cfg)
    T=traces(); sel=sys.argv[2:] or sorted(T)
    tot=0; ticks=0; rows=[]
    for n in sel:
        tr=S.read_trace(T[n])
        r=S.sim(tr,gi,slotd,remap=rm)
        irq=r['last']+1; rows.append((n,r['loads'],irq,r['loads']/irq,r['fight'])); 
        print('%-18s loads %6d irq %7d  per tick %.4f  in-fight %d'%(n,r['loads'],irq,r['loads']/irq,r['fight']),flush=True)
        if n!='full1p_boss': tot+=r['loads']; ticks+=irq
    print('other routes: loads',tot,'irq',ticks,'per tick %.4f'%(tot/max(ticks,1)))
