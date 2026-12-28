/* 68000 arithmetic helpers the lifted code calls (host build). The divide overflow convention and the BCD N and V flags follow MAME 0.289's
   68000 core, the project reference; tools/host/audit proves them against it. Not a copy of any ROM data. */
u32 f_divu(u32 n,u32 d,int*ov){ d&=0xffff; if(!d) return n; u32 q=n/d; if(q>0xffff){*ov=1;return n;} return ((n%d)<<16)|q; }
u32 f_divs(u32 n,u32 d,int*ov){ int dv=(short)d; if(!dv) return n; long long nn=(int)n; long long q=nn/dv; if(q>32767||q<-32768){*ov=1;return n;} return ((u32)((nn%dv)&0xffff)<<16)|(u32)(q&0xffff); }
u32 f_roxl(u32 o,int n,int w,int*x){ int left=w>0; if(!left)w=-w; u32 m=w==32?0xffffffffu:(1u<<w)-1; n%=(w+1); for(;n>0;n--){ if(left){int c=(o>>(w-1))&1;o=((o<<1)|*x)&m;*x=c;} else {int c=o&1;o=(o>>1)|((u32)*x<<(w-1));*x=c;} } return o&m; }
/* BCD: fitted to and then proven equal with MAME 0.289 over every byte pair and X (262,656 cases, tools/host/audit/gen_bcd.py), including the officially undefined N and V. */
u32 f_abcd(u32 d,u32 s,int*x,int*n,int*v){ int s0=(int)(s&15)+(int)(d&15)+*x; int t=(int)(s&0xf0)+(int)(d&0xf0)+s0; int r=t+(s0>9?6:0); int c=t>0x99; if(c) r-=0xa0; *v=((~t&r)>>7)&1; *n=(r>>7)&1; *x=c; return (u32)r&0xff; }
u32 f_sbcd(u32 d,u32 s,int*x,int*n,int*v){ int s0=(int)(d&15)-(int)(s&15)-*x; int t=(int)(d&0xf0)-(int)(s&0xf0)+s0; int r=t-(s0<0?6:0); int c=r<0; if(t<0) r+=0xa0; *v=((t&~r)>>7)&1; r&=0xff; *n=(r>>7)&1; *x=c; return (u32)r; }
u32 f_nbcd(u32 d,int*x,int*n,int*v){ return f_sbcd(0,d,x,n,v); }
