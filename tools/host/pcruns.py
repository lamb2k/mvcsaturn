# First differing code run between a host write trace and a MAME write trace of one golden IRQ segment (pcs below 0x1000 dropped, repeats collapsed).
# usage: pcruns.py HOST_TRACE MAME_TRACE SEGMENT   (tools/host/route_wtap.sh makes the MAME trace, the runner env WTR_FROM/WTR_TO/WTR_OUT the host one)
import sys
def runs(p,start,stop=None):
    out=[];f=False
    for l in open(p):
        t=l.split()
        if not t: continue
        if t[0]=='I':
            f = (t[1]==start)
            if stop and t[1]==stop: break
            continue
        if f and len(t)>=5:
            pc=int(t[1],16)
            if pc<0x1000: continue
            if not out or out[-1][0]!=pc: out.append((pc,t[2:]))
    return out
seg=sys.argv[3]; nxt=str(int(seg)+1)
m=runs(sys.argv[2],seg,nxt); h=runs(sys.argv[1],seg)
print(len(m),len(h))
for i,(a,b) in enumerate(zip(m,h)):
    if a[0]!=b[0]:
        print(i,'MAME',[hex(x[0]) for x in m[max(0,i-5):i+6]],'\nHOST',[hex(x[0]) for x in h[max(0,i-5):i+6]]);break
else: print('no pc divergence in the common prefix; mame tail',[hex(x[0]) for x in m[-4:]],'host next',[hex(x[0]) for x in h[len(m):len(m)+4]])
