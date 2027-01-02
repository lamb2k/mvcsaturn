/* Host and SH-2 feasibility probe. Resident, aligned, immutable P024 block.
   Revoke the affected pages before any owner or content change. All output is scratch
   until the whole request succeeds. The normal reader remains the fallback. */
#ifdef _MSC_VER
#define API __declspec(dllexport)
#else
#define API
#endif
typedef unsigned char U8;
typedef unsigned int U;
static U rd(const U8 *p) { return ((U)p[0]<<8)|p[1]; }
static U big(const U8 *p) { return (rd(p)<<16)|rd(p+2); }
static U crc(const U8 *p,U len) {
    U a=~0u;
    while(len--) {
        U n=8;
        a^=*p++;
        do { a=(a>>1)^((0u-(a&1))&0xedb88320u); } while(--n);
    }
    return ~a;
}
API U verify25(const U8 *p,U size) {
    U i,n,end,key=0;
    if(!p || size<16 || big(p)!=0x50303234u || big(p+8)!=size-16) return 0;
    n=big(p+4);
    if(!n || n>3840 || (end=16+12*n)>size || crc(p+16,size-16)!=big(p+12)) return 0;
    for(i=0;i<n;i++) {
        const U8 *q=p+16+i*12;
        U k=rd(q),lo=rd(q+2),hi=rd(q+4),len=rd(q+6),pos=big(q+8);
        if(k>=3840 || (i && k<=key) || hi>2048 || lo>=hi || !len || len>hi-lo ||
           end!=pos || len>size-end) return 0;
        key=k;
        end+=len;
        while(end&3) { if(end>=size || p[end]) return 0; end++; }
    }
    return end==size?n:0;
}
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
/* count returned by verify25. Zero revokes. live has 35 byte flags. buf[2048], staging[len]. */
API U fetchbank(const U8 *p,U size,U count,const U8 *live,U key,U off,U len,U8 *staging,U8 *buf) {
    if(!live || !live[0] || !count || count>340 || size>35u*4096u || size<16+12*count || key>=3840 || off>=2048 ||
       !len || len>4160 || !p || !staging || !buf) return 0;
    while(len) {
        U a=0,b=count,lo,hi,n,pos,copy=2048-off,j;
        const U8 *q;
        if(copy>len) copy=len;
        while(a<b){
            U mid=(a+b)>>1;
            if(rd(p+16+12*mid)<key)a=mid+1;else b=mid;
        }
        if(a==count)return 0;
        q=p+16+12*a;
        lo=rd(q+2);hi=rd(q+4);n=rd(q+6);pos=big(q+8);
        if(rd(q)!=key || lo>off || hi>2048 || off+copy>hi || pos>size || !n ||
           n>size-pos || n>hi-lo || pos<16+12*count)return 0;
        /* Directory stays in page zero. Verify every backing page before touching it.
           The owner can revoke pages only between calls on this serialized path. */
        for(j=pos>>12;j<=((pos+n-1)>>12);j++) {
            if(!live[j])return 0;
        }
        if(!unpack25(p+pos,n,buf,hi-lo))return 0;
        for(j=0;j<copy;j++)staging[j]=buf[off-lo+j];
        staging+=copy;len-=copy;off=0;key++;
    }
    return 1;
}
