"""mvblk.py RUN: game ticks per block between the gtick readings of one Ymir run (mvy.py --gtick-every N), with the stalls of the block (lane preload, RUNTIME 67)."""
import sys, re, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvan
run=sys.argv[1]
V,_=mvan.parse(run+'/mv.log'); V=[v for v in V if v['vb']>0]
g=[]
for l in open(run+'/run.log'):
    m=re.search(r'gtick (\w+) vblanks (\d+) gtick (\d+)',l)
    if m: g.append((m.group(1),int(m.group(2)),int(m.group(3))))
F=477273.0
for (a,va,ta),(b,vb_,tb) in zip(g,g[1:]):
    if vb_<=va: continue
    seg=[v for v in V if va<=v['vb']<=vb_]
    iv=[(seg[i+1]['clkM']-seg[i]['clkM'])/F for i in range(len(seg)-1)]
    frames=sum(iv); st=sum(x-1 for x in iv if x>2.5); nst=sum(1 for x in iv if x>2.5)
    ok=max(frames-st,1)
    print('%s..%s IRQ %d ticks %d frames %.0f stall-lost %.0f nst %d | ticks/IRQ %.2f ticks/frame %.2f per non-stall frame %.2f'%(a,b,vb_-va,tb-ta,frames,st,nst,(tb-ta)/(vb_-va),(tb-ta)/frames,(tb-ta)/ok))
