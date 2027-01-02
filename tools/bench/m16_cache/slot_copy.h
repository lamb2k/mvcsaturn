/* Trial 4 benchmark. Include after keep_copy and ovl_fix in the art unit.
   Slot bases are fixed. Only the slave can replace a program.
   Save on a failed ordinary placement. Try the original lookup first.
   A failed restore may have written scratch bytes into the destination.
   The caller must use the disc path before executing that group. */
#if defined(MVC_DATA_RIGHT) || defined(SAT_RGNALLOC) || !MVC_PART_ROOM || !MVC_BOSS_GIVE
#error Shadow requires the fixed-slot trial 4 profile and spare keep_seen words.
#endif
#ifndef SH_HOST
#include "ovl_cfg.h"
static const u32 sh_base[4] __attribute__((section(".shdata")))={0x22c1e0u,0x2391e0u,0x243cf0u,0x24e8e0u};
static const u32 sh_size[4] __attribute__((section(".shdata")))={53248u,43792u,42992u,40544u};
#if OVL_NG != 240 || OVL_NSLOT != 12
#error Check shadow storage and slot profile.
#endif
extern u16 sat_ovl_res[];
extern u32 ovl_sbase[];
extern const u16 mvc_ovl_gneed16[];
#define LIVE16(a) (*(volatile u16 *)((u32)&(a)|0x20000000u))
#define SH_ADDR(a) ((volatile u32 *)((a)|0x20000000u))
#define FIGHT_BYTE (*(volatile u8 *)((u32)&RAMB[0x4105]|0x20000000u))
#endif
#define SH_ID keep_seen[8]
#define SH_BYTES keep_seen[9]
#define SH_DST keep_seen[10]
#define SH_SUM keep_seen[11]
#define SH_TAG keep_seen[12]
static __attribute__((noinline,optimize("Os"),section(".shadow"))) u32 shadow(u32 g,u32 dst,u32 sz,u32 save)
{
    u32 i,n,nb,tag=0,sum=0,match=0;
    u32 start[4],len[4];
    if (FIGHT_BYTE!=8u || g>=240u) return 0;
    if(save) {
        nb=sz;
    } else {
        nb=SH_BYTES;
        if (SH_ID!=g+1u || dst!=SH_DST || nb>sz) return 0;
    }
    if (!nb || (nb&3u)) return 0;
    n=nb;
    for(i=0;i<4;i++){
        u32 base=sh_base[i],bytes=sh_size[i],id,used,l;
        len[i]=0;
        if(UNCACHED(ovl_sbase[i])!=base) return 0;
        if(base==dst) { if(bytes<nb)return 0; match=1; tag=(tag<<8)|255; continue; }
        id=LIVE16(sat_ovl_res[i]);
        if(id>=240u)return 0;
        tag=(tag<<8)|id;
        used=(u32)mvc_ovl_gneed16[id]*16u;
        if(!used || used>bytes)return 0;
        l=bytes-used;
        if(l>n)l=n;
        len[i]=l;start[i]=base+used;n-=l;
    }
    if(n || (save ? 0 : tag!=SH_TAG)) return 0;
    /* A non-slot destination cannot use the copy. */
    if(!match)return 0;
    /* Slave is the only reader and writer, and publishes at the end. */
    n=dst;
    for(i=0;i<4;i++)if(len[i]){
        volatile u32 *p=SH_ADDR(start[i]),*q=SH_ADDR(n);
        sum=(sum<<5 | sum>>27) ^ keep_copy(save?p:q,save?q:p,len[i]>>2);
        n+=len[i];
    }
    if(save){SH_BYTES=nb;SH_DST=dst;SH_SUM=sum;SH_TAG=tag;SH_ID=g+1u;return 0;}
    if(sum==SH_SUM && ovl_fix(dst,nb,0)){keep_ctr[0]++;return 1;}
    SH_ID=0;keep_ctr[3]++;return 0;
}
