"""Host harness for the actual ROMG state machine. Emit C to stdout.

Compile the emitted source with saturn/rt on the include path. The disc
handshake and memory regions are host fixtures. No ROM data is needed.
"""
from pathlib import Path

def emit():
    src = (Path(__file__).resolve().parents[2] / "saturn/rt/rt.c").read_text()
    print(r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
typedef uint32_t u32;
typedef uint16_t u16;
typedef uint8_t u8;
#define MVC_ASSIST_ROM 1
#define MVC_STAGE_RESERVE 1
#include "stage_ready.h"
#define ROMG_NT 320
#define ROMG_ARENA_BYTES 286720
#ifdef SAT_ROMG_TAIL_TABLES
#define ROMG_BASE 0
#define ROMG_ARENA (ROMG_NT * 128)
#define ROMG_FILL_N 16
static void fl_reset(void) {}
#endif
#define UNCACHED(x) (x)
#define R8(x) purge
static u8 RAMB[65536], purge;
static u16 sat_gt_idx[1024], gt_tab[ROMG_NT*64 + ROMG_ARENA_BYTES/2];
#define arena ((u8 *)(gt_tab + ROMG_NT*64))
static u32 sat_ovl_req, sat_ovl_g, sat_ovl_cap, sat_ovl_ok, sat_ovl_rd, rom_q_req;
static uintptr_t sat_ovl_dst;
static u32 rf_pend = 0xffff, rom_gdir[64][2], sat_gran[16];
''')
    print(src[src.index("static u32 gt_n, ga_top"):src.index("/* ---- lane align2 (RUNTIME 73): the granule fill")].rsplit("#ifdef ROMG_FILL_N", 1)[0])
    print("#undef ROMG_ARENA\n#define ROMG_ARENA ((uintptr_t)arena)")
    begin = src.index("#ifdef SAT_ROMG_TAIL_TABLES\n/* Called with interrupts masked")
    print(src[begin:src.index("#ifdef DK_EDGE", begin)])
    print(src[src.index("static void gl_finish_read(void)     /*"):src.index("static u32 gl_busy(void) {")])
    start = src.index("/* one step a vblank (mvc_rom_tick)")
    print(src[start:src.index("\n#else\nu8 *mvc_romy", start)])
    print(r'''
static const u8 picks[6] = {12,18,24,14,56,63};
static void start(void) {
    gl_reset();
    for (unsigned i=0; i<6; ++i) gl_done[picks[i]]=1;
    gl_done[56]=0;
    rom_gdir[56][1]=128;
    rom_gdir[62][1]=3072;
    rom_gdir[62][0]=997;
    RAMB[0x4105]=8;
    RAMB[0x4008]=0x99;
    u16 arthur=32;
    memcpy(RAMB+0x40d8,&arthur,2);
}
static void finish(int ok) {
    assert(gl_state==1 && sat_ovl_req==1);
    sat_ovl_ok=ok;
    sat_ovl_req=2;
    assert(gl_want(picks)==1 && sat_ovl_req==0);
    if (ok) assert(gl_state==2 && gl_want(picks)==1);
    assert(!gl_state);
}
static void stage_case(unsigned used, unsigned defer) {
    const u8 pk[6]={4,12,10,2,48,63};
    const u8 final[6]={4,12,10,2,54,63};
    gl_reset();
    for(unsigned i=0; i<6; ++i) gl_done[pk[i]]=1;
    gl_done[48]=0;
    ga_top=used;
    rom_gdir[48][1]=35264;
    rom_gdir[54][1]=41664;
    RAMB[0x4105]=4; RAMB[0x4160]=1; RAMB[0x4180]=11; RAMB[0x41b0]=9;
    if(defer){
        assert(!gl_want(pk) && !gl_done[48] && !sat_ovl_req && ga_top==used);
        RAMB[0x4160]=3; RAMB[0x41b0]=11;
        assert(gl_want(final) && gl_ent==54 && ga_top==used+41664);
    }else{
        assert(gl_want(pk) && gl_ent==48 && ga_top==used+35264);
    }
    finish(1);
    assert(!sat_gran[1]);
}
int main(void) {
    stage_case(162560,0);
    stage_case(228288,1);
    start();
    assert(gl_want(picks)==1 && gl_ent==56);
    finish(0);
    assert(sat_gran[1]==1 && gl_want(picks)==0);
    start();
    assert(gl_want(picks)==1 && gl_ent==56);
    arena[1]=1; arena[7]=64;
    gt_n=ROMG_NT;
    finish(1);
    assert(sat_gran[5]==1 && gl_want(picks)==0);
    start();
    assert(gl_want(picks)==1 && gl_ent==56);
    finish(1);
    assert(gt_tab[0]==2);
    sat_ovl_req=1; sat_ovl_g=76;
    assert(gl_want(picks)==1 && sat_ovl_g==76 && ga_top==128);
    sat_ovl_req=0; rf_pend=7;
    assert(gl_want(picks)==1 && !sat_ovl_req && ga_top==128);
    rf_pend=0xffff;
    assert(gl_want(picks)==1 && gl_ent==62 && sat_ovl_cap==3072);
    assert(sat_ovl_g==(0x4000|997) && sat_ovl_dst==ROMG_ARENA+128);
    assert(gl_want(picks)==1 && ga_top==3200 && !gl_done[62]);
    arena[129]=46; arena[135]=128;
    for (unsigned j=0; j<46; ++j) arena[137+2*j]=(u8)j;
    finish(1);
    assert(gt_tab[0]==2 && gt_tab[1]==6 && gt_tab[45]==50);
    assert(gl_done[62] && gl_want(picks)==0 && sat_gran[2]==46);
    assert(sat_gran[1]==1 && sat_gran[5]==1);
    start();
    assert(gl_want(picks)==1);
    finish(1);
    assert(gl_want(picks)==1 && gl_ent==62);
    gl_rst=1;
    assert(gl_want(picks)==1 && !rom_q_req);
    sat_ovl_req=2; sat_ovl_ok=1;
    assert(gl_want(picks)==1 && !sat_ovl_req && gl_state==2);
    assert(gl_want(picks)==1 && rom_q_req==2 && !gl_done[62]);
    gl_reset();
    assert(!gt_n && !ga_top && !gl_state && !gl_done[62]);
#if MVC_JIN_ROM
    gl_rst=0; rom_q_req=0;
    rom_gdir[61][1]=9216; rom_gdir[61][0]=999;
    start();
    assert(gl_want(picks) && gl_ent==56);
    finish(0);
    assert(gl_done[61] && gl_done[62] && !gl_want(picks));
    start();
    assert(gl_want(picks) && gl_ent==56);
    finish(1);
    assert(gl_want(picks) && gl_ent==62);
    finish(1);
    assert(gl_want(picks) && gl_ent==61 && ga_top==12416);
    assert(sat_ovl_g==(0x4000|999) && sat_ovl_cap==9216);
    arena[3201]=2; arena[3206]=1; arena[3207]=64;
    arena[3209]=1; arena[3211]=46;
    finish(1);
    assert(gt_tab[1]==6 && gt_tab[46]==57 && !gl_want(picks));
    start(); gl_done[56]=1;
    memset(RAMB+0x40d8,0,4);
    const u8 other[6]={12,18,14,36,56,63};
    const u8 both[6]={12,36,24,14,56,63};
    const u8 bench1[6]={12,24,14,18,56,63};
    const u8 bench2[6]={12,18,14,24,56,63};
    const u8 starter[6]={24,18,14,12,56,63};
    assert(!gl_want(bench1) && !gl_want(bench2));
    assert(mvc_jin_room(starter,8,0x99,13824,92,9216));
    gl_done[36]=1;
    assert(!gl_want(other) && !gl_want(both));
    gt_n=ROMG_NT-91;
    assert(!gl_want(picks));
    gt_n--; ga_top=ROMG_ARENA_BYTES-13823;
    assert(!gl_want(picks));
    ga_top--;
    RAMB[0x4008]=0x98;
    assert(!gl_want(picks));
    RAMB[0x4008]=0x99;
    assert(gl_want(picks) && gl_ent==61);
    gl_rst=1;
    assert(gl_want(picks) && !rom_q_req);
    sat_ovl_req=2; sat_ovl_ok=1;
    assert(gl_want(picks) && gl_state==2 && !sat_ovl_req);
    assert(gl_want(picks) && rom_q_req==2 && !gl_done[61]);
    gl_reset();
    assert(!ga_top && !gt_n && !gl_done[61] && !gl_done[62]);
#endif
#ifdef SAT_ROMG_TAIL_TABLES
    gl_rst=0; rom_q_req=0;
    start();
    gt_n=ROMG_NT-1;
    assert(gl_demand_table(0)==ROMG_NT);
    sat_romg_tail_on=0;
    assert(!gl_demand_table(1));
    sat_romg_tail_on=1;
    RAMB[0x4105]=4;
    assert(!gl_demand_table(1));
    RAMB[0x4105]=8;
    assert(!gl_demand_table(1));
    ga_top=ROMG_ARENA_BYTES-576;
    assert(!gl_demand_table(1));
    ga_top-=64;
    assert(gl_demand_table(1)==ROMG_NT+ROMG_ARENA_BYTES/128);
    gt_tab[(sat_gt_idx[1]-1)*64]=137;
    rom_gdir[56][1]=576;
    assert(!gl_want(picks) && !sat_ovl_req && gl_done[56]);
    assert(gt_tab[(sat_gt_idx[1]-1)*64]==137);
    gl_reset();
    assert(!gl_tail_count && !sat_gt_idx[1] && !gl_recent_next);
    gt_n=ROMG_NT;
    for (unsigned i=1; i<=24; i++) {
        assert(!gl_demand_table(i));
        assert(gl_demand_table(i)==ROMG_NT+ROMG_ARENA_BYTES/128+1-i);
        assert(!gt_tab[(sat_gt_idx[i]-1)*64]);
    }
    assert(!gl_demand_table(25) && !gl_demand_table(25) && gl_tail_count==24);
#endif
    return 0;
}
''')


if __name__ == "__main__":
    emit()
