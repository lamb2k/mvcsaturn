"""mvtail.py RUN...: tick length figures of a Ymir run from OUT/mv.log (lane master, RUNTIME 61.1; MODELLED-YMIR): ticks, mean, p50/p90/p99 in frames of 477,273 cycles, the excess over one frame split into short overruns (an interval of 1 to 2.5 frames: the work did not fit) and stalls (more than 2.5 frames: a ROM piece, overlay or disc wait). Window = 300 vblanks into the fight to the end."""
import sys,os,json,statistics
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import mvan
F=477273.0
def tail(run,frm=300,to=None):
    V,_=mvan.parse(run+"/mv.log");V=[v for v in V if v["vb"]>0]
    i8=next((i for i,v in enumerate(V) if v["mode"]==8),None)
    if i8 is None:return None
    W=V[i8+frm:(i8+to if to is not None else None)]
    iv=[(W[i+1]["clkM"]-W[i]["clkM"])/F for i in range(len(W)-1) if W[i+1]["clkM"]>W[i]["clkM"]]
    n=len(iv)
    s=sorted(iv)
    return dict(n=n,mean=sum(iv)/n,p50=s[n//2],p90=s[int(.9*n)],p99=s[int(.99*n)],work_over=sum(x-1 for x in iv if 1<x<=2.5)/n,stall=sum(x-1 for x in iv if x>2.5)/n,n_stall=sum(1 for x in iv if x>2.5),n_gt15=sum(1 for x in iv if x>1.5))
if __name__=="__main__":
    for r in sys.argv[1:]:
        t=tail(r.rstrip('/'))
        if t: print("%-16s ticks %5d mean %.3f (%.1f/s) p50 %.2f p90 %.2f p99 %.2f | excess: work-overrun %.3f, stalls(>2.5f) %.3f in %d intervals; intervals>1.5f: %d"%(os.path.basename(r.rstrip('/')),t['n'],t['mean'],60/t['mean'],t['p50'],t['p90'],t['p99'],t['work_over'],t['stall'],t['n_stall'],t['n_gt15']))
