/* Host model of the shared CD handshake. The SH-2 owns the real index. */
#include <stdint.h>
#include <string.h>
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
typedef uint32_t u32;
typedef uint16_t u16;
typedef uint8_t u8;
#ifndef OVL_NSLOT
#define OVL_NSLOT 12
#endif
#define OVL_NG 240
#define ROMG_FILL_U 16
#define ROMG_FILL_N 24
#define ROMG_NT 320
#define ROMG_ARENA_BYTES 278528
#define SAT_ROMG_TAIL_TABLES 1
#define MVC_TITLE_COLD
#define UNCACHED(x) (x)
static u16 arena[288];
#define ROMG_ARENA ((uintptr_t)arena)
static uintptr_t sat_ovl_dst;
static u32 gl_state, gl_rst, gl_done[64], gl_n, gl_base, gl_dof, gl_k, gl_ent;
static u32 sat_ovl_req, sat_ovl_ok, sat_ovl_g, sat_ovl_cap, sat_gran[16];
static u32 gl_tail_count, rom_q_req, gt_n, ga_top, entered;
static u32 rf_pend=65535, ovl_pend=65535, fl_init=1;
static u32 rom_gdir[64][2];
static u16 sat_ovl_res[OVL_NSLOT], fl_own[24], sat_gt_idx[1024], gt_tab[64*ROMG_NT];
#if MVC_TITLE_OVERLAYS
#define OVL_NS_ OVL_NSLOT
#define R16(x) 7
static u32 ovl_pend_s, ovl_pend_t, ovl_pend_ev, active, issued;
static u32 ovl_ssz[OVL_NS_], ovl_skind[OVL_NS_], mvc_ovl_gneed16[240], mvc_ovl_gkind[240];
static u32 ovl_act_total(u32 slot) { return active && slot==2; }
static void ovl_issue(u32 g, u32 v) { issued=g; sat_ovl_req=1; sat_ovl_res[v]=(u16)g; }
#endif
static void gl_finish_read(void)
{
    sat_ovl_req=0;
    gl_state=sat_ovl_ok ? 2 : 0;
    gl_n=271;
    gl_dof=576;
}
static void gl_enter(void) { ++entered; gl_state=0; }
#include "title_preload.h"

int main(void)
{
    rom_gdir[60][0]=1021; rom_gdir[60][1]=17920;
    sat_ovl_res[3]=20; sat_ovl_res[10]=27;
    fl_own[2]=320; fl_own[3]=336;
    for (unsigned i=0;i<271;++i) arena[4+i]=(u16)(64*(i/25+5)+32+i%25);
    for (unsigned i=0;i<14;++i) {
        gl_done[60]=0;
        mvc_title_tick(0,0);
        CHECK(gl_state==1 && sat_ovl_req==1 && sat_ovl_g==17405 &&
              sat_ovl_cap==17920 && ga_top==18432 && sat_ovl_dst==ROMG_ARENA);
        mvc_title_tick(4,1);
        CHECK(gl_state==1 && sat_ovl_req==1 && !entered);
        sat_ovl_req=2; sat_ovl_ok=i!=0;
        if (i==1) gl_rst=1;
        if (i==2) fl_own[3]=65535;
        if (i==3) gt_n=310;
        if (i==4) { sat_gt_idx[15]=1; gt_tab[52]=42; }
        if (i==5) arena[274]=arena[273];
        if (i==6) rom_q_req=1;
        if (i==7) sat_ovl_res[10]=65535;
        if (i==8) { gl_finish_read(); gl_n=272; }
        if (i==9) { gl_finish_read(); gl_dof=512; }
        if (i==10) { gl_finish_read(); gl_k=1; }
        mvc_title_tick(i==11 ? 4 : i==12 ? 8 : 0,i==13);
        CHECK(!entered && !gl_state && !sat_ovl_req && !ga_top && gl_done[60]==1);
        if (i==4) CHECK(gt_tab[52]==42);
        sat_gt_idx[15]=0; gt_tab[52]=0; gt_n=gl_rst=gl_k=rom_q_req=0;
        fl_own[3]=336; sat_ovl_res[10]=27; arena[274]=64*15+52;
    }
    gl_done[60]=0;
    u32 *guards[]={&rf_pend,&ovl_pend,&sat_ovl_req,&sat_gran[9],&gl_tail_count,&ga_top};
    for (unsigned i=0;i<sizeof guards/sizeof guards[0];++i) {
        u32 save=*guards[i];
        *guards[i]=1;
        mvc_title_tick(0,0);
        CHECK(!gl_state && *guards[i]==1);
        *guards[i]=save;
    }
    mvc_title_tick(0,0);
    sat_ovl_req=2; sat_ovl_ok=1;
    gl_finish_read(); /* collected by a demand read */
    mvc_title_tick(0,0);
    CHECK(entered==1 && gl_done[60]==2 && ga_top==18432);
#if MVC_TITLE_OVERLAYS
    mvc_ovl_gneed16[21]=100;
    ovl_ssz[2]=1600;
    sat_ovl_res[2]=7;
    mvc_title_tick(0,0);
    CHECK(!issued);
    sat_ovl_res[2]=65535;
    active=1;
    mvc_title_tick(0,0);
    CHECK(!issued);
    active=0;
    sat_ovl_res[OVL_NS_-1]=21;
    mvc_title_tick(0,0);
    CHECK(!issued);
    sat_ovl_res[OVL_NS_-1]=65535;
    mvc_title_overlays=0;
    mvc_title_tick(0,0);
    CHECK(!issued);
    mvc_title_overlays=1;
    mvc_title_tick(0,0);
    CHECK(issued==21 && ovl_pend==21 && ovl_pend_s==2 && gl_done[60]==3);
    sat_ovl_res[11]=65535;
    mvc_title_tick(0,0);
    CHECK(issued==21);
    ovl_pend=65535; sat_ovl_req=0;
    mvc_title_tick(0,0);
    CHECK(issued==69 && ovl_pend==69 && ovl_pend_s==11 && gl_done[60]==4);
#endif
    mvc_title_tick(4,0);
    CHECK(!gl_rst && entered==1);
    mvc_title_tick(4,1);
    CHECK(gl_rst && ga_top==18432);
    gl_rst=0;
    mvc_title_tick(8,0);
    CHECK(gl_rst && entered==1);
    return 0;
}
