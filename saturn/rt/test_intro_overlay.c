#include <stdint.h>
typedef uint32_t u32;
typedef uint8_t u8;
#define MVC_TITLE_OVERLAYS 1
#ifndef OVL_NSLOT
#define OVL_NSLOT 12
#endif
#define OVL_NG 240
#if OVL_NSLOT == 12
#define SAT_RGNALLOC
static u32 sat_rx_on;
#endif
#define OVL_HITS
#define R16(a) 123
static u8 RAMB[65536],ovl_gs[OVL_NG];
static u32 sat_ovl_res[OVL_NSLOT],ovl_hits[OVL_NSLOT],active,issued;
static u32 ovl_pend,ovl_pend_s,ovl_pend_ev,ovl_pend_t;
static u32 ovl_act_total(u32 slot){return slot==3?active:1;}
static void ovl_issue(u32 group,u32 slot){
    issued=(slot==3 && group==10 && sat_ovl_res[3]==0xffff && ovl_pend==10 &&
            ovl_pend_s==3 && ovl_pend_ev==20 && ovl_pend_t==123 && !ovl_hits[3])?1:2;
}
#include "intro_overlay.h"
int main(void){
    for (u32 i=0;i<1024;i++){
        sat_ovl_res[3]=(i&1)?21:20; ovl_gs[28]=(i&512)?255:OVL_NSLOT-1;
        sat_ovl_res[OVL_NSLOT-1]=(i&2)?26:28;
        RAMB[0x4008]=(i&4)?0x98:0x99; active=i&8;
#ifdef SAT_RGNALLOC
        sat_rx_on=i&16;
#else
        if (i&16) ovl_gs[28]=OVL_NSLOT;
#endif
        mvc_intro_overlay=!(i&32);ovl_hits[3]=7;issued=0;ovl_pend=0xffff;
        int ok=mvc_intro_admit((i&64)?4:8,(i&128)?2:10,(i&256)?255:3);
        if (ok!=(i==0) || issued!=(i==0))return 1;
        if (i && (ovl_pend!=0xffff || ovl_hits[3]!=7 || sat_ovl_res[3]!=((i&1)?21u:20u)))return 2;
    }
    return 0;
}
