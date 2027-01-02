/* Shared by the preload reader and the private overlay restore probe. */
static U unpack25(const U8 *p,U n,U8 *d,U bytes) {
    U a=0,b=0;
    if(n==bytes){ while(a<n){d[a]=p[a];a++;}return 1; }
    while(a<n) {
        U op=p[a++],len;
        if(op<128) {
            len=op+1;
            if(len>n-a || len>bytes-b) return 0;
            do { d[b++]=p[a++]; }while(--len);
        } else {
            U dist;
            if(a>=n) return 0;
            dist=((op&7)<<8)+p[a++]+1;
            len=((op>>3)&15)+3;
            if(len==18){ if(a>=n)return 0;len+=p[a++]; }
            if(dist>b || len>bytes-b) return 0;
            do {d[b]=d[b-dist];b++;}while(--len);
        }
    }
    return b==bytes;
}
