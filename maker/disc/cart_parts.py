"""cart_parts.py CART.BIN OUT : the list that lets the loader read only the filled parts of CART.BIN. Stretches of 64 or more sectors that hold one repeated value are written by the Saturn itself, everything else is read. Stops unless the list gives back the file byte for byte."""
import sys
LEAST=64      # a read command costs as much time as about 26 sectors
def parts(b):
    if not b or len(b)%2048:raise SystemExit('STOP: CART.BIN is not made of whole sectors')
    n=len(b)//2048;v=[b[i*2048] if b[i*2048:i*2048+2048]==b[i*2048:i*2048+1]*2048 else None for i in range(n)];R=[];i=0
    while i<n:
        j=i+1
        while j<n and v[j]==v[i]:j+=1
        k=v[i] if v[i] is not None and j-i>=LEAST else None
        if R and R[-1][2] is None and k is None:R[-1][1]+=j-i
        else:R.append([i,j-i,k])
        i=j
    return [tuple(x) for x in R]
def rebuild(R,read):return b''.join(read(a,n) if v is None else bytes([v])*2048*n for a,n,v in R)
def header(b):
    R=parts(b)
    if rebuild(R,lambda a,n:b[a*2048:(a+n)*2048])!=b or [a for a,_,_ in R]!=[sum(n for _,n,_ in R[:i]) for i in range(len(R))]:raise SystemExit('STOP: the list does not give back CART.BIN')
    if max(n for _,n,_ in R)>32767 or len(R)>32:raise SystemExit('STOP: the list of CART.BIN does not fit the loader')
    return '/* made by cart_parts.py from this disc\'s CART.BIN: first sector, sectors (0x8000: not read, written with the value), value */\n#define CART_SECS %d\n#define CART_NPARTS %d\n#define CART_LIST %s\n'%(len(b)//2048,len(R),', '.join('{ %d, 0x%x, 0x%08xu }'%(a,n|(0 if v is None else 0x8000),(v or 0)*0x01010101) for a,n,v in R)),R
if __name__=='__main__':
    t,R=header(open(sys.argv[1],'rb').read());open(sys.argv[2],'w',newline='\n').write(t);print('CART.BIN: read',sum(n for _,n,v in R if v is None),'sectors in',sum(v is None for _,_,v in R),'parts, written by the Saturn',sum(n for _,n,v in R if v is not None))
