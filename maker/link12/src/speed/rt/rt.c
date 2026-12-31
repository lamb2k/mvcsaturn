#include "stage_ready.h"
/* MvC Saturn runtime (lane platform, 2026-11-15). The lifted 68000 game runs on the master SH-2.
   Kernel: native replacement of the board's task scheduler (0x318..0x50a), derived from tools/host/host_kernel.c (the host runner's kernel, proven there
   against MAME for 2,985 IRQs); context switch, vblank entry and slave start follow AvP saturn/rt (owner's own code, lamb2k/avpsaturn).
   The 68000's registers are the global Cpu struct (r14); work RAM, object RAM, the I/O area, QSound RAM and graphics RAM are plain memory behind a 64 KB page map. */
#include "sat_rt.h"
#ifdef MVC_HOME_LIVE
#include "home_api.h"
#endif
#include "../../tools/host/arith.inc"
#ifdef SAT_READOUT
#include "gfx/readout.h"     /* lane console (94): the console readout, counters and picture */
#endif

extern u32 sat_ee_do;
#define LOWW(r, v) ((r) = ((r) & 0xffff0000u) | ((v) & 0xffffu))
#define LOWB(r, v) ((r) = ((r) & 0xffffff00u) | ((v) & 0xffu))
#ifndef SAT_RASTER_BIAS
#define SAT_RASTER_BIAS 246   /* arcade scanline v (MAME vpos: first visible line 16, vblank at 240) to SCU timer 0 compare value (v - 16) mod 262: Saturn line 0 is the first visible line, 262 lines */
#endif
#ifdef SAT_RASTER_TEST
#define SAT_RASTER_GAME_OFF 1   /* test build: the game's own writes (0x0106 at start = no raster) do not change the test line */
#else
#define SAT_RASTER_GAME_OFF 0
#endif
#define cpu sat_cpu
Cpu sat_cpu;
SatDebug sat_dbg;
#if defined(SAT_BENCH) || defined(SAT_IRQQ)
#define SAT_QP 1           /* quiet pass machinery (bench and lane irqtime): the poll site, the work flag the scheduler reads at the end of a pass */
#endif
#ifdef SAT_QP
#ifndef BN_POLL_SLOT
#define BN_POLL_SLOT 0xffu    /* -DBN_POLL_SLOT=14: the task slot that only polls; its slices are counted as idle by the Ymir probe (the master's work is then t + h of the V lines) */
#endif
#ifndef BN_POLL_PC
#define BN_POLL_PC 0u      /* -DBN_POLL_PC=0x...: the 68000 address of the game's wait-for-the-interrupt yield loop (game derived, kept outside git, docs/notes/lanes/82-bench.md) */
#endif
#if defined(SAT_IRQQ) && !(BN_POLL_PC)
#error SAT_IRQQ needs -DBN_POLL_PC=0x....u (game derived, outside git): without it no scheduler pass is ever quiet and every game interrupt is forced by the cap (tools/irqtime/README.md, tools/pages/nba.sh GAMEFLAGS)
#endif
static u32 bn_work;       /* a task did more than poll in this scheduler pass (it slept, ended, started or yielded anywhere but the poll site) */
#define BN_WORK() (bn_work = 1)
#else
#define BN_WORK() ((void)0)
#endif
u32 sat_dacc[16];     /* lane diskahead (RUNTIME 81): see sat_rt.h */
#ifdef SAT_FLOG
u32 sat_flog[384][2], sat_flog_n;     /* lane diskahead (diagnostic build): every disc miss of the fight window: vblank << 4 | kind (1 granule fill, 2 ROM piece load, 3 code group), sector << 4 | half (fill) or group (code) */
#define FLOG(kind, v) do { if (RAMB[0x4105] >= 8u && sat_flog_n < 384u) { sat_flog[sat_flog_n][0] = sat_dbg.vblanks << 4 | (kind); sat_flog[sat_flog_n++][1] = (v); } } while (0)
#else
#define FLOG(kind, v) ((void)0)
#endif
u32 sat_ldg[32];       /* lane align (RUNTIME 69): load gate counters, see sat_rt.h */
#ifdef SAT_WLOG2
#ifndef SAT_WLOG_N
#define SAT_WLOG_N 512u      /* lane bench: -DSAT_WLOG_N=128 for an image that has little high RAM to spare (the bench image) */
#endif
#ifdef SAT_WLOG_LEAN
#define BN_LOW __attribute__((section(".lwbss")))     /* low RAM: the bench image has little high RAM to spare */
#else
#define BN_LOW
#endif
u32 sat_wlog[SAT_WLOG_N][2] BN_LOW;      /* lane loadfin (RUNTIME 74, diagnostic build): every masked wait that spun: vblank << 4 | kind (0 rom_drain, 1 rom_fetch, 2 ovl_load, 3 ovl_pend_drain, 4 opx_piece), spins; read by tools/ymir/mvstall.py */
u32 sat_wlog_n BN_LOW;
#ifdef SAT_WLOG3
volatile u32 sat_slave_draw, sat_ovl_pick; u32 nw_pk, nw_st; u32 sat_wlog3[512][2];
#endif
void sat_wlog_add(u32 i, u32 n)
{
    if (sat_wlog_n < SAT_WLOG_N && (SAT_WLOG_N == 512u || RAMB[0x4105] >= 8u)) { u32 *e = sat_wlog[sat_wlog_n]; e[0] = sat_dbg.vblanks << 4 | i; e[1] = n;
#ifdef SAT_WLOG3
        sat_wlog3[sat_wlog_n][0] = nw_pk; sat_wlog3[sat_wlog_n][1] = nw_st;
#endif
        sat_wlog_n++; }
#ifdef SAT_WLOG3
    UNCACHED(sat_ovl_pick) = 0; nw_pk = 0;
#endif
}
#endif
extern u32 sat_scu_ims;
static u16 sat_frc_vb;
/* memory: ROMB is the cart (linker symbol 0x02400000); work RAM, object RAM banks, I/O image, QSound RAM, graphics RAM */
u8 RAMB[0x10000] __attribute__((aligned(16), section(".hwbss")));
/* The object RAM page is 0x708000..0x709fff (MAME maps nothing else there and drops writes outside it). The page table maps a whole 64 KB, so a write above 0x709fff (the lifted game's
   list builder runs past the end when its state differs from the golden, seen at the select screen of match1p) must land in padding, not in the work RAM image that follows. */
struct { u8 b[2][0x2000]; u8 guard[0x6000]; } OBJS __attribute__((aligned(16), section(".hwbss")));
#define OBJB (OBJS.b)
u8 IOIMG[0x4400] __attribute__((aligned(16), section(".hwbss")));
u8 QSRAM[0x2000] __attribute__((aligned(16), section(".hwbss")));
#if defined(SAT_VRAM_ALL_LOW) && !defined(SAT_VRAM_LOW)
#define SAT_VRAM_LOW 1
#endif
#ifdef SAT_VRAM_LOW
/* Heat placement (runtime lane, host counts in docs/notes/RUNTIME.md section 11): the arcade graphics RAM is 192 KB. Pages 0x90 and 0x91 (scroll maps, mostly written, about 130 accesses a frame) go to low RAM;
   page 0x92 (the object list sources at 0x924000..0x926fff that the list builder copies every frame, and the palette) stays in high RAM. VRAMP(o) is the pointer for an offset into 0x900000. */
#ifdef SAT_VRAM_ALL_LOW
/* lever 1c (runtime lane 3): page 0x92 too. Its object list sources are written by the list builder's callees and copied every frame (reads about 6.3 M and writes 2.1 M over 7,431 frames, RUNTIME.md section 13);
   the native copy of saturn/game/mvc_objlist.h reads them once. All 192 KB leave high RAM. */
u8 VRAMB[0x30000] __attribute__((aligned(16), section(".lwbss")));
#else
u8 VRAMB[0x20000] __attribute__((aligned(16), section(".lwbss")));
static u8 VRAMH[0x10000] __attribute__((aligned(16), section(".hwbss")));
#endif
#else
u8 VRAMB[0x30000] __attribute__((aligned(16), section(".hwbss")));
#endif
u8 *VRAMPG[3];
#ifdef SAT_BGDIRTY
/* lane bakebg: dirty granules of the stage map pages (saturn/gfx/sat_bgcells.h). Set by the master after a store (lifted sites, native loops, I/O path), taken by the slave. 768 bytes, 4 bytes in low RAM. */
volatile u8 sat_bgd[768] __attribute__((aligned(16), section(".lwbss")));
volatile u32 sat_bgd_any __attribute__((section(".lwbss")));
#define BGD_IO(a) do { u32 o_ = (a) - 0x908000u; if (o_ < 0x18000u) { sat_bgd[o_ >> 7] = 1; sat_bgd_any = 1; } } while (0)
#else
#define BGD_IO(a) ((void)0)
#endif
#ifdef SAT_PALDIRTY
/* lane tick6 (RUNTIME 71): dirty marks of the CPS palette page, 32 byte groups (192), relative to the palette base the hand-off last copied (sat_palbase_o). Set by the lifted store sites (lifter macro PALD_MARK, after the store),
   by the I/O write path below and by the native loops (mvc_fill.h); taken and cleared by sat_gfx.c snap_pal_reg. Master only (the handler and the tasks), so high RAM. */
volatile u8 sat_pald[256] __attribute__((aligned(16), section(".hwbss")));
u32 sat_palbase_o = 0x80000000u;
#ifdef PAL_NEG_IO    /* lane palon, negative control for the palette check (-DSAT_PALCHECK): the I/O path does not mark, a word it changes must show as a differing word */
#define PALD_IO(a) ((void)0)
#else
#define PALD_IO(a) do { u32 p_ = (a) - 0x900000u - sat_palbase_o; if (p_ < 0x1800u) { sat_pald[p_ >> 5] = 1; sat_pald[(p_ + 3u) >> 5] = 1; } } while (0)
#endif
/* lane palmark (RUNTIME 80), lane palon (docs/notes/lanes/84-palon.md): the mark of a lifted store as one call of a function per store size (lifter LIFT_PALCALL). sat_pal_lo is the palette page start (0x900000 + the CPS-A base), set
   by the hand-off with sat_palbase_o. m1: a byte or word store (a word is even and so is the page start, it never straddles the start). m4: a long store, which may straddle the page start (word aligned) or end (marks both groups). markn: a run
   of n bytes (a movem of the lifter, one call for all its stores): every group it touches. The page is 0x1800 bytes. An address is masked to 24 bits as in the lifter page lookup. */
u32 sat_pal_lo = 0x80900000u;
#ifdef PAL_NEG_MARK    /* negative control for the palette check: the out of line marks mark nothing */
void sat_pald_m1(u32 a) { (void)a; }
void sat_pald_m4(u32 a) { (void)a; }
void sat_pald_markn(u32 a, u32 n) { (void)a; (void)n; }
#else
void sat_pald_m1(u32 a) { u32 p = (a & 0xffffffu) - sat_pal_lo; if (p < 0x1800u) sat_pald[p >> 5] = 1; }
void sat_pald_m4(u32 a) { u32 p = (a & 0xffffffu) - sat_pal_lo; if (p + 3u < 0x1803u) { u32 e = p + 3u; if (p >= 0x1800u) p = 0; if (e >= 0x1800u) e = 0x17ffu; sat_pald[p >> 5] = 1; sat_pald[e >> 5] = 1; } }
void sat_pald_markn(u32 a, u32 n) { u32 p = (a & 0xffffffu) - sat_pal_lo, e = p + n - 1u; if (p < 0x1800u || e < 0x1800u) { u32 g; if (p >= 0x1800u) p = 0; if (e >= 0x1800u) e = 0x17ffu; for (g = p >> 5; g <= (e >> 5); g++) sat_pald[g] = 1; } }
#endif
#ifdef SAT_PALTRAP_TEST
/* lane palfit, diagnostic (-DSAT_PALTRAP -DSAT_PALTRAP_TEST): a second method for the trap form. At start up the addresses around the two ends of a pretend palette page and a sample between, with every store size and run
   length, are marked through the trap and through the C function; the two mark arrays (48 words) must be equal. sat_ptrap_chk[0] counts the comparisons, [1] the ones that differ, [2] is 1 when the test has run. */
#include "sat_paltrap.h"
volatile u32 sat_ptrap_chk[4];
static void ptrap_test(void)
{
    static const u32 runs[] = { 1, 2, 3, 4, 6, 8, 16, 60, 192, 7000 };
    u32 lo = 0x911300u, save = sat_pal_lo, a, k, r, g, nbad = 0, ncmp = 0, sr, z;
    u32 ref[48];
    volatile u32 *f = (volatile u32 *)sat_pald;
    __asm__ volatile ("stc sr,%0" : "=r"(sr));
    __asm__ volatile ("ldc %0,sr" : : "r"(sr | 0xf0u));      /* no interrupt: the hand-off takes and clears the marks */
    sat_pal_lo = lo;
    for (k = 0; k < 3; k++) {
        for (r = 0; r < (k == 2 ? sizeof(runs) / sizeof(runs[0]) : 1u); r++) {
            u32 n = runs[r];
            for (z = 0; z < 3; z++) {      /* the start of the page, a sample inside it, the end of it */
                u32 from = z == 0 ? lo - 70u : z == 1 ? lo + 100u : lo + 0x1800u - 70u, cnt = z == 1 ? 160u : 140u, step = z == 1 ? 37u : 1u;
                for (a = from; cnt--; a += step) {
                    u32 v;
                    for (v = 0; v < 2; v++) {
                        u32 x = v ? (a | 0x7f000000u) : a;      /* the upper byte of a 68000 register is ignored */
                        for (g = 0; g < 48; g++) f[g] = 0;
                        if (k == 0) sat_pald_m1(x); else if (k == 1) sat_pald_m4(x); else sat_pald_markn(x, n);
                        for (g = 0; g < 48; g++) { ref[g] = f[g]; f[g] = 0; }
                        if (k == 0) PALD_T1(x); else if (k == 1) PALD_T4(x); else PALD_TN(x, n);
                        ncmp++;
                        for (g = 0; g < 48; g++) if (f[g] != ref[g]) { nbad++; break; }
                    }
                }
            }
        }
    }
    for (g = 0; g < 48; g++) f[g] = 0;
    sat_pal_lo = save;
    __asm__ volatile ("ldc %0,sr" : : "r"(sr));
    sat_ptrap_chk[0] = ncmp; sat_ptrap_chk[1] = nbad; sat_ptrap_chk[2] = 1;
}
#endif
#else
#define PALD_IO(a) ((void)0)
#endif
u8 ZEROPG[0x10000] __attribute__((aligned(16), section(".lwbss")));
#if defined(ROMGUARD) || defined(ROMDEMAND)
#include "romg.h"      /* sat_romg: one bit per 64 byte granule of the program ROM that the pack holds (generated by build.py from rompack.allow) */
u32 sat_romz_n, sat_romz_hits, sat_romz[32][2];   /* diagnosis (lane demand): reads of ROM granules the pack does not hold: distinct 64 byte granule addresses (first 32) and the reading 68000 address of the last hit */
u32 mvc_romz_last;
#ifndef ROMDEMAND
u8 *mvc_rfx(u32 a, u32 n) { (void)n; mvc_romz(a); return ROMPG[(a >> 12) & 0x3ffu] + (a & 0xfffu); }     /* lane align: the slow path of mvc_rfp, guard builds count the read and go on */
void mvc_romz(u32 a) { u32 i, g = a & 0x3fffc0u; sat_romz_hits++; for (i = 0; i < sat_romz_n && i < 32; i++) if (sat_romz[i][0] == g) { sat_romz[i][1]++; return; } if (sat_romz_n < 32) { sat_romz[sat_romz_n][0] = g; sat_romz[sat_romz_n][1] = 1; } sat_romz_n++; }
#endif
#endif
u8 *OPB = (u8 *)0x02400000u;
u8 *PAGE[256];
#ifdef ROMFINE
#include "rompack.h"
u8 *ROMPG[1024];
#endif
u8 *OBJ_CUR;
u32 irq_pc = 0xffffffffu;
int p_watch;
void irq_check(u32 a) { (void)a; }

static inline u32 rd16(const volatile u8 *p) { return *(const volatile u16 *)p; }
static inline u32 rd32(const volatile u8 *p) { return (rd16(p) << 16) | rd16(p + 2); }
static inline void wr16(volatile u8 *p, u32 v) { *(volatile u16 *)p = (u16)v; }
static inline void wr32(volatile u8 *p, u32 v) { wr16(p, v >> 16); wr16(p + 2, v); }
#define RAM_BASE 0xff0000u
#define r8(a) (RAMB[(a) - RAM_BASE])
#define r16(a) rd16(RAMB + ((a) - RAM_BASE))
#define r32(a) rd32(RAMB + ((a) - RAM_BASE))
#define w8(a, v) (RAMB[(a) - RAM_BASE] = (u8)(v))
#define w16(a, v) wr16(RAMB + ((a) - RAM_BASE), (v))
#define w32(a, v) wr32(RAMB + ((a) - RAM_BASE), (v))
#define G_SSP 0xff0200u
#define G_CUR 0xff0204u
#define G_FREEP 0xff0208u
#define G_FLAG 0xff4406u
#define G_W74 0xff448cu
#define G_B5A6 0xff445au
#define REC(i) (0xff0000u + (u32)(i) * 0x20u)
#define TASKS 16
#ifdef SAT_OVL
static void ovl_drop_task(int t);
#define OVL_DROP(t) ovl_drop_task(t)
#else
#define OVL_DROP(t) ((void)(t))
#endif
#define TSTK 2048

/* ---- I/O: only literal-address accesses reach these (computed ones read the page map, which maps the same memory) ---- */
static u8 *iop(u32 a)
{
    u32 pg = a >> 16;
    if (pg == 0x80) { u32 o = a & 0xffff; return o < sizeof IOIMG ? IOIMG + o : 0; }
    if (pg == 0x70) return OBJ_CUR + ((a & 0xffff) - 0x8000);
    if (pg == 0x61) return QSRAM + ((a & 0xffff) - 0x8000);
    if (pg >= 0x90 && pg <= 0x92) return VRAMP(a - 0x900000u);
    return 0;
}
/* The 93C46 is busy for a while after an erase or a write (MAME, golden match1p_win IRQ 411, cycle exact tap: the arcade's wait loop at 0x86b0 runs 44 passes (about 11,200 68000 cycles) after an erase and 79 passes
   (about 20,100 cycles) after a write; the golden's I/O log keeps only changes, so it shows 2). Answering ready at once made the arcade's IRQ 411 handler 62,000 cycles shorter than the arcade's (lane pacing2, RUNTIME 38).
   The busy reads are counted (one pass is about 255 cycles), not timed, so the cost stays the arcade's. */
#ifndef SAT_EE_BUSY_ERASE
#define SAT_EE_BUSY_ERASE 43
#endif
#ifndef SAT_EE_BUSY_WRITE
#define SAT_EE_BUSY_WRITE 78
#endif
static u32 ee_busy, ee_pend;
u32 IOR8(u32 a) { u8 *p = iop(a); if (a == 0x804021u) { if (ee_busy) { ee_busy--; return *p & ~1u; } return (*p & ~1u) | sat_ee_do; } if (!p) { sat_dbg.ioread_unk++; return 0; } return *p; }
u32 IOR16(u32 a) { u8 *p = iop(a); if (a == 0x804020u) { if (ee_busy) { ee_busy--; return rd16(p) & ~1u; } return (rd16(p) & ~1u) | sat_ee_do; } if (!p) { sat_dbg.ioread_unk++; return 0; } return rd16(p); }
u32 IOR32(u32 a) { u8 *p = iop(a); if (!p) { sat_dbg.ioread_unk++; return 0; } return rd32(p); }
static void bank_switch(u32 v) { OBJ_CUR = OBJB[v & 1]; PAGE[0x70] = OBJ_CUR - 0x8000; }
/* 93C46 serial EEPROM (64 x 16 bit) on the CPS2 port: word write at 0x804040 carries DI bit 12, CLK bit 13, CS bit 14; DO is bit 0 of the word read at 0x804020 (MAME cps2_eeprom_port_w).
   Blank at power up (the game writes its defaults); not saved yet. */
u32 sat_ee_do = 1;
static void ee_set_do(u32 v) { sat_ee_do = v; IOIMG[0x4021] = (u8)((IOIMG[0x4021] & ~1u) | v); }   /* computed-address reads see it through the I/O image */
static u16 ee_mem[64];
static struct { u8 cs, clk, started; u32 bits, nbits, op, addr, data, out, outn; u8 wen; } ee;
static void ee_port(u32 v)
{
    u32 di = (v >> 12) & 1, clk = (v >> 13) & 1, cs = (v >> 14) & 1;
    if (!cs) { ee.cs = 0; ee.started = 0; ee.bits = ee.nbits = 0; ee.outn = 0; ee.clk = clk; ee_set_do(1); if (ee_pend) { ee_busy = ee_pend; ee_pend = 0; } return; }
    if (!ee.cs) { ee.cs = 1; ee.started = 0; ee.bits = ee.nbits = 0; }
    if (clk && !ee.clk) {   /* rising edge */
        if (ee.outn) { ee_set_do((ee.out >> 15) & 1); ee.out <<= 1; if (--ee.outn == 0) { ee.addr = (ee.addr + 1) & 63; ee.out = ee_mem[ee.addr]; ee.outn = 16; } }   /* READ goes on with the next word while CS stays high */
        else if (!ee.started) { if (di) { ee.started = 1; ee.bits = 0; ee.nbits = 0; } }
        else {
            ee.bits = (ee.bits << 1) | di; ee.nbits++;
            if (ee.nbits == 8) {
                u32 op = (ee.bits >> 6) & 3, ad = ee.bits & 63;
                if (op == 2) { ee.addr = ad; ee.out = ee_mem[ad]; ee.outn = 16; ee_set_do(0); ee.started = 0; ee.nbits = 0; }       /* READ: a dummy 0 bit, then 16 data bits */
                else if (op == 0) {
                    u32 sub = (ee.bits >> 4) & 3;
                    if (sub == 3) ee.wen = 1; else if (sub == 0) ee.wen = 0;
                    else if (sub == 2 && ee.wen) { u32 i; for (i = 0; i < 64; i++) ee_mem[i] = 0xffff; ee_pend = SAT_EE_BUSY_ERASE; }
                    if (sub != 1) { ee.started = 0; ee.nbits = 0; }
                } else if (op == 3) { if (ee.wen) { ee_mem[ad] = 0xffff; ee_pend = SAT_EE_BUSY_ERASE; } ee.started = 0; ee.nbits = 0; }
            } else if (ee.nbits == 24) {
                u32 op = (ee.bits >> 22) & 3, ad = (ee.bits >> 16) & 63, d = ee.bits & 0xffff;
                if (op == 1 && ee.wen) { ee_mem[ad] = (u16)d; ee_pend = SAT_EE_BUSY_WRITE; }
                else if (op == 0 && ((ee.bits >> 20) & 3) == 1 && ee.wen) { u32 i; for (i = 0; i < 64; i++) ee_mem[i] = (u16)d; ee_pend = SAT_EE_BUSY_WRITE; }
                ee.started = 0; ee.nbits = 0; ee_set_do(1);
            }
        }
    }
    ee.clk = clk;
}
#ifdef SAT_SOUND
/* lane sound (docs/notes/lanes/87-sound.md): the SCSP driver of saturn/audio. Master side only here: the mailbox hook (IOW8), one frame call in the real vblank, the picks at the match start. The disc, the CD block
   and the SCSP loads are the slave's (sat_gfx.c). sat_snd_on is the run time byte: 0 leaves the game exactly as it was without the driver (no mailbox, no 0xff handshake answer). */
#include "audio/mvc_audio.h"
extern u8 *sat_snd_bounce(void);
volatile u32 sat_snd_on = SAT_SND_START;
#ifdef SAT_SND_AUTO_GF
static u8 snd_auto_ok;           /* the driver started (mvc_audio_init ok): the automatic switch on may fire */
#endif
volatile u32 sat_snd_w16;       /* word writes into the mailbox page (the hook sees bytes only): must stay 0 */
#define SND_IOW(a, v) do { if (((a) - 0x618000u) < 0x2000u && sat_snd_on) mvc_audio_io_write8((a), (v)); } while (0)
#define SND_IOW16(a) do { if (((a) - 0x618000u) < 0x2000u) sat_snd_w16++; } while (0)
#else
#define SND_IOW(a, v) ((void)0)
#define SND_IOW16(a) ((void)0)
#endif
/* QSound Z80 stand-in (the audio lane replaces it): the 68000 resets the Z80 by writing 0 to 0x619ffb and waits for it to answer 0x77 at 0x619fff */
static void raster_arm(u32 v);
#if MVC_OBJ_HOLD      /* lane art, off by default: never show an object list that a second build is overwriting (ho/bank_rule.h) */
#ifndef MVC_OBJ_LATCH_BANK
#error MVC_OBJ_HOLD needs MVC_OBJ_LATCH_BANK
#endif
#include "bank_rule.h"
/* lane home: where the rule works. 8 = fights only (as ART wrote it), 28 = only the end screens (mode 28), 36 = both. Ending 12 showed lists half second build, half first (END12M, PASS-P.txt); scene clears: e1h/bank_model.py */
#ifndef MVC_OBJ_HOLD_WHERE
#define MVC_OBJ_HOLD_WHERE 8
#endif
#define OBJ_HOLD_MODE (MVC_OBJ_HOLD_WHERE == 36 ? (1u << (RAMB[0x4105] & 31u) & 0x10000100u) != 0 : RAMB[0x4105] == MVC_OBJ_HOLD_WHERE)      /* modes are 0 to 28 (0x1c) */
#if MVC_OBJ_HOLD_OUT
static void obj_turn(u32 v) __attribute__((noinline));
#endif
extern u32 sat_gfx_ev[64][3];
typedef struct { ObjHold h; u32 busy; } ObjTwo;      /* lane home: words 6 and 7 of low_room.h (speed lane's list; 5 is ART's stage wait), so .bss does not grow; master only */
#define OBJ2 ((ObjTwo *)&sat_gfx_ev[34][0])
#define obj_hw (OBJ2->h)
#define obj_busy (OBJ2->busy)
      /* obj_busy: the byte 0xfff60e as it was before the vblank handler */
#endif
static int irq_now(void);      /* 1 while the lifted level 2 or 4 handler runs (defined with in_irq below) */
void IOW8(u32 a, u32 v) { u8 *p = iop(a); SND_IOW(a, v); if (a == 0x804040u) ee_port((v << 8) | (IOIMG[0x4041] & 0xff)); if (a == 0x619ffbu && v == 0) QSRAM[0x1fff] = 0x77; if (!p) { sat_dbg.iowrite_unk++; return; } PALD_IO(a); *p = (u8)v; BGD_IO(a); if ((a & ~1u) == 0x804150u && !SAT_RASTER_GAME_OFF) raster_arm(rd16(IOIMG + 0x4150)); }
void IOW16(u32 a, u32 v)
{
    u8 *p = iop(a);
    SND_IOW16(a);
    if (a == 0x8040e0u) {
#if MVC_OBJ_HOLD && MVC_OBJ_HOLD_OUT      /* lane home, off by default: the same lines in a function of their own behind mvc_rom_tick, so IOW16 does not grow and nothing the overlays call moves */
        obj_turn(v);
#else
#ifdef MVC_OBJ_LATCH_BANK
        /* The 0x708000 window writes one bank while the display reads the other.
           Re-selecting a bank must keep the same display list. */
#if MVC_OBJ_HOLD
        unsigned show, next = obj_hold(&obj_hw, v, obj_busy, irq_now() && OBJ_HOLD_MODE, &show);
        u8 *done = OBJB[show];
        obj_busy = 0;
#else
        u8 *done = OBJB[(v ^ 1u) & 1u];
#endif
#else
        u8 *done = OBJ_CUR;
#endif
#if MVC_OBJ_HOLD
        bank_switch(next);
#else
        bank_switch(v);
#endif
        sat_gfx_flip(done, irq_now());
#endif
    }
    if (a == 0x804040u) ee_port(v);
    if (!p) { sat_dbg.iowrite_unk++; return; }
    PALD_IO(a);     /* lane palon: the palette mark comes before the store (sat_gfx.c snap_pal_dirty copies a marked group at two hand-offs) */
    wr16(p, v);
    BGD_IO(a);
    if (a == 0x804150u && !SAT_RASTER_GAME_OFF) raster_arm(v);
}
void IOW32(u32 a, u32 v) { IOW16(a, v >> 16); IOW16(a + 2, v & 0xffff); }

/* ---- opcode view table bytes (OPX.BIN at 0x00200000, built by tools/build/build.py): binary search over merged ranges ---- */
#ifdef SAT_OVL
#include "ovl_cfg.h"
/* lane disc2 (docs/notes/lanes/93-disc2.md): -DSAT_RGNALLOC turns the region slots (low RAM) into one area with placed groups: OVL_RXN more slot numbers (after the configured ones) name groups that sit at any 16 byte aligned place of the area, so
   two or three small region groups share the space of a big slot. OVL_NS_ is the number of slot numbers the code loops over. Off: OVL_NS_ is OVL_NSLOT and nothing changes. */
#ifdef SAT_RGNALLOC
#define OVL_RXN 4u
#define OVL_NS_ (OVL_NSLOT + OVL_RXN)
u8 sat_rx_arm, sat_rx_on;      /* run time switch of the placed groups (lane disc2): poke sat_rx_arm = 1 any time before the fight (mvy.py --poke); the placement starts at the first group pick of the fight (game mode 8 or later), so both arms of an A/B play the same history up to it; sat_rx_on is set then and stays */
#else
#define OVL_NS_ OVL_NSLOT
#endif
/* per match fighter code preload (lane matchcode): the macro must follow the include, OVL_MATCH is defined there */
#if defined(SAT_OVL) && defined(OVL_MATCH)
void mvc_ovl_tick(void);
#define MVC_OVL_TICK() mvc_ovl_tick()
#else
#define MVC_OVL_TICK() ((void)0)
#endif
#ifndef OVL_NOPX
u32 sat_ovl_opx[OVL_NS_];     /* per slot: address of the group's own range list inside the slot (same format as OPX.BIN), 0 none (tools/build/opxlib.py, RUNTIME.md section 45) */
extern u16 sat_ovl_res[OVL_NS_];
#endif
#endif
static const u8 *opx_look(const u8 *h, u32 a)
{
    s32 lo = 0, hi = (s32)rd32(h) - 1;
    while (lo <= hi) {
        s32 m = (lo + hi) >> 1;
        const u8 *e = h + 4 + 12 * m;
        u32 st = rd32(e), n = rd32(e + 4);
        if (a < st) hi = m - 1; else if (a >= st + n) lo = m + 1; else return h + rd32(e + 8) + (a - st);
    }
    return 0;
}
#ifdef SAT_OPX_V2
#include "opx2.inc"
#else
#ifdef SAT_OPX_CACHE
/* lane master (RUNTIME 61.3): a small direct mapped cache of the ranges the binary searches found (the jump table reads of a fight come from a few hundred ranges and repeat). Entry: the range start and
   length, the delta to the bytes, and where it was found (main list, or overlay slot s holding group g: the entry is only valid while the slot still holds g). Switch: -DSAT_OPX_CACHE=1 (default state), run
   time byte sat_opx_cache_on (0 = the plain search, as before). Same answer as the search: an entry is a range the search returned. */
#ifndef SAT_OPX_CACHE_N
#define SAT_OPX_CACHE_N 64      /* lane mastercpu (RUNTIME 70.2): 64 (was 32): hits 83.7 to 87.1 percent on pair_00_01; 16 bytes an entry */
#endif
u8 sat_opx_cache_on = SAT_OPX_CACHE;
/* The vblank interrupt runs the board's 68000 level 2 handler on the same CPU, in the middle of any task code, and that handler reads jump tables and dispatches too. So the two caches (this and
   the dispatch cache) must survive a preemption between any two instructions: an update runs with interrupts masked and counts sat_cache_ver, a reader takes the count before it reads an entry and uses the
   entry only if the count is still the same afterwards (else it takes the plain search). Found by lane master: with both caches on, the pair_00_01 image stopped with E2 at vblank 4,895 (the same vblank
   in two runs), with either one off it ran on (RUNTIME 61.3). */
static volatile u32 sat_cache_ver;
static struct { u32 lo, len, d; u16 g; u8 s; } opx_c[SAT_OPX_CACHE_N];
static inline u32 cache_lock(void);
static inline void cache_unlock(u32 sr);
static inline u32 opx_ld32(const u8 *p) { return ((u32)p & 3u) ? rd32(p) : *(const u32 *)p; }
#if defined(SAT_OPX_PG) && !(defined(SAT_OVL) && !defined(OVL_NOPX))
#undef SAT_OPX_PG
#endif
#ifdef SAT_OPX_PG
/* lane mastercpu (RUNTIME 70.2): the miss path of the opx lookup. The plain miss is a binary search of the main list (515 ranges, 9 probes, each a low RAM line fill) and then of each loaded
   overlay slot's own list (about 9 ranges, in the cart window: every probe a cart line fill). Here the main list gets a page index (OPXPG_N pages of 1 KB, the number of the first range whose end is past
   the page start, built once from the list), and the lists of the loaded slots are merged into one sorted array in high RAM (ovx), rebuilt only when a slot's group or list address changes (the signature
   ovx_sr, ovx_so is compared on each use). Same answer as the searches: first range of the main list that holds the address, else a range of a loaded slot that holds it (all sources carry the same bytes
   of the opcode view). Switch: run time byte sat_opx_pg_on (default 1; 0 = the plain searches). -DSAT_CACHE_CHECK compares every result with the plain search (sat_cache_chk 4, 5). */
u8 sat_opx_pg_on = 1;
#define OPXPG_SH 10
#define OPXPG_N 1024u
#ifndef OVX_MAX
#define OVX_MAX 128u
#endif
static u16 opxpg_i[OPXPG_N];
static u32 opxpg_cnt;
static volatile u8 opxpg_ready;     /* 0 not built, 1 usable, 2 list reaches past 1 MB: not used */
static struct { u32 st, en, p, pm; u16 g; u8 s; } ovx[OVX_MAX];     /* pm = the largest end of the entries up to this one */
static u32 ovx_n;
static volatile u32 ovx_ver;
static u16 ovx_sr[OVL_NS_];
static u32 ovx_so[OVL_NS_];
static volatile u8 ovx_ok;          /* 1: ovx holds the slots as the signature says; 0: too many ranges, use the plain slot searches */
static void opxpg_build(void)
{
    const u8 *h = (const u8 *)0x00200000u;
    u32 n = opx_ld32(h), i = 0, p, ok = 1;
    for (p = 0; p < OPXPG_N; p++) {
        u32 b = p << OPXPG_SH;
        while (i < n && opx_ld32(h + 4 + 12 * i) + opx_ld32(h + 8 + 12 * i) <= b) i++;
        opxpg_i[p] = (u16)(i < n ? i : 0xffffu);
    }
    if (n && opx_ld32(h + 4 + 12 * (n - 1)) + opx_ld32(h + 8 + 12 * (n - 1)) > (OPXPG_N << OPXPG_SH)) ok = 0;
    opxpg_cnt = n;
    __asm__ volatile ("" ::: "memory");
    opxpg_ready = (u8)(ok ? 1 : 2);
}
/* the range of the main list that holds a: its entry (start, length, offset), or 0 */
static inline const u8 *opxpg_main(u32 a)
{
    const u8 *h = (const u8 *)0x00200000u, *e;
    u32 i = a >> OPXPG_SH, n = opxpg_cnt;
    if (i >= OPXPG_N) return 0;
    i = opxpg_i[i];
    if (i == 0xffffu) return 0;
    e = h + 4 + 12 * i;
    for (;;) {
        u32 st = *(const u32 *)e;
        if (a < st) return 0;
        if (a - st < *(const u32 *)(e + 4)) return e;
        if (++i >= n) return 0;
        e += 12;
    }
}
static inline u32 cache_lock(void);
static inline void cache_unlock(u32 sr);
#ifdef SAT_OPX_STAT
extern u32 sat_opxs[16];
#endif
static void ovx_build(void)
{
    u32 sr = cache_lock(), s, n = 0, ok = 1;
    for (s = 0; s < OVL_NS_; s++) { ovx_sr[s] = sat_ovl_res[s]; ovx_so[s] = sat_ovl_opx[s]; }
    ovx_ver++;
    __asm__ volatile ("" ::: "memory");
    for (s = 0; s < OVL_NS_ && ok; s++) {
        const u8 *h = (const u8 *)ovx_so[s];
        u32 k, c;
        if (!h || ovx_sr[s] == 0xffffu) continue;
        if ((u32)h & 3u) { ok = 0; break; }
        c = *(const u32 *)h;
        for (k = 0; k < c; k++) {
            const u8 *e = h + 4 + 12 * k;
            u32 st = *(const u32 *)e, en = st + *(const u32 *)(e + 4), j;
            if (n >= OVX_MAX) { ok = 0; break; }
            for (j = n; j > 0 && ovx[j - 1].st > st; j--) ovx[j] = ovx[j - 1];     /* insertion sort by start */
            ovx[j].st = st; ovx[j].en = en; ovx[j].p = (u32)h + *(const u32 *)(e + 8) - st; ovx[j].g = ovx_sr[s]; ovx[j].s = (u8)s;
            n++;
        }
    }
    { u32 j, m = 0; for (j = 0; j < n; j++) { if (ovx[j].en > m) m = ovx[j].en; ovx[j].pm = m; } }
#ifdef SAT_OPX_STAT
    { u32 j, ov = 0; for (j = 1; j < n; j++) if (ovx[j].st < ovx[j - 1].en) ov++; sat_opxs[13]++; sat_opxs[14] = ok; sat_opxs[15] = n; sat_opxs[10] = ov; if (n > sat_opxs[11]) sat_opxs[11] = n; }
#endif
    ovx_n = n; ovx_ok = (u8)ok;
    __asm__ volatile ("" ::: "memory");
    ovx_ver++;
    cache_unlock(sr);
}
#endif
#ifdef SAT_OPX_STAT
/* lane mastercpu (diagnostic build): 0 lookups, 1 cache hits, 2 found in the main list, 3 to 7 found in slot s, 8 not found, 9 probes of main list searches, 10 probes of slot searches, 11 slot searches run, 12 main searches run */
u32 sat_opxs[16];
u32 sat_disps[8];       /* 0 f_dispatch calls, 1 cache hits, 2 binary search probes, 3 searches run */
#define OSTAT(i) (sat_opxs[i]++)
#define OSTATN(i, n) (sat_opxs[i] += (n))
#else
#define OSTAT(i) ((void)0)
#define OSTATN(i, n) ((void)0)
#endif
static inline void opx_cfill(u32 a, u32 st, u32 n, const u8 *b, u32 s, u32 g)
{
    typeof(opx_c[0]) *c = &opx_c[(a >> 8) & (SAT_OPX_CACHE_N - 1)];
    u32 sr = cache_lock();
    sat_cache_ver++; c->lo = st; c->len = n; c->d = (u32)b - st; c->g = (u16)g; c->s = (u8)s;
    cache_unlock(sr);
}
static const u8 *opx_look_c(const u8 *h, u32 a, u32 s, u32 g)
{
    s32 lo = 0, hi = (s32)rd32(h) - 1;
    OSTAT(s == 0xffu ? 12 : 11);
    while (lo <= hi) {
        s32 m = (lo + hi) >> 1;
        OSTAT(s == 0xffu ? 9 : 10);
        const u8 *e = h + 4 + 12 * m;
        u32 st = rd32(e), n = rd32(e + 4);
        if (a < st) hi = m - 1; else if (a >= st + n) lo = m + 1;
        else {
            const u8 *b = h + rd32(e + 8);
            opx_cfill(a, st, n, b, s, g);
            return b + (a - st);
        }
    }
    return 0;
}
#endif
#ifdef SAT_CACHE_CHECK
/* lane master (RUNTIME 61.3), diagnostic build -DSAT_CACHE_CHECK: every cache hit is checked against the plain search. sat_cache_chk: 0 opx hits, 1 opx hits whose bytes differ from the plain search, 2 dispatch hits, 3 dispatch hits that differ */
u32 sat_cache_chk[12];     /* 0, 1 opx cache hits and differ; 2, 3 dispatch; 4, 5 page index results and differ; 6, 7 mvc_rfp calls and decisions that differ from the inline rule; 8, 9 overlay slot hints used and hints that differ from the search */
static const u8 *opx_find_plain(u32 a)
{
    const u8 *p = opx_look((const u8 *)0x00200000u, a);
    if (p) return p;
#if defined(SAT_OVL) && !defined(OVL_NOPX)
    { u32 s; for (s = 0; s < OVL_NS_; s++) if (sat_ovl_opx[s] && sat_ovl_res[s] != 0xffffu) { p = opx_look((const u8 *)sat_ovl_opx[s], a); if (p) return p; } }
#endif
    return 0;
}
#endif
#if defined(SAT_CACHE_CHECK) && defined(SAT_OPX_PG)
/* a page index result against the plain search: same bytes (compared as a 32 bit read) or both absent */
#define OPX_PGCHK(p) do { const u8 *q_ = opx_find_plain(a); sat_cache_chk[4]++; if ((q_ == 0) != ((p) == 0) || (q_ && rd32(q_) != rd32(p))) sat_cache_chk[5]++; } while (0)
#else
#define OPX_PGCHK(p) ((void)0)
#endif
#ifdef SAT_OPX_PG
/* the page index path (see above): 1 = answered (*out = the byte pointer, 0 = in no list), 0 = not usable now (the caller does the plain searches). fill: put the range in the cache */
static inline int opx_pg(u32 a, u32 fill, const u8 **out)
{
    u32 t2;
    const u8 *p;
    if (!opxpg_ready) opxpg_build();
    if (opxpg_ready != 1) return 0;
    {
        const u8 *me = opxpg_main(a);
        if (me) {
            u32 st = *(const u32 *)me;
            const u8 *b = (const u8 *)0x00200000u + *(const u32 *)(me + 8);
            OSTAT(2);
            if (fill) opx_cfill(a, st, *(const u32 *)(me + 4), b, 0xffu, 0);
            p = b + (a - st);
            OPX_PGCHK(p);
            *out = p;
            return 1;
        }
    }
    for (t2 = 0; t2 < 3u; t2++) {
        u32 v, lo, hi, rp = 0, rs = 0, rg = 0, rst = 0, rn = 0, k;
        for (k = 0; k < OVL_NS_; k++) if (ovx_sr[k] != sat_ovl_res[k] || ovx_so[k] != sat_ovl_opx[k]) break;
        if (k < OVL_NS_) ovx_build();
        v = ovx_ver;
        __asm__ volatile ("" ::: "memory");
        if ((v & 1u) || !ovx_ok) return 0;
        lo = 0; hi = ovx_n;
        while (lo < hi) { u32 m = (lo + hi) >> 1; if (ovx[m].st <= a) lo = m + 1; else hi = m; }
        { u32 j = lo; while (j && ovx[j - 1].pm > a) { j--; if (ovx[j].en > a) { rst = ovx[j].st; rn = ovx[j].en - rst; rp = ovx[j].p; rs = ovx[j].s; rg = ovx[j].g; break; } } }
        __asm__ volatile ("" ::: "memory");
        if (ovx_ver != v) continue;
        if (rp) {
            OSTAT(3 + rs);
            if (fill) opx_cfill(a, rst, rn, (const u8 *)(rp + rst), rs, rg);
            p = (const u8 *)(rp + a);
            OPX_PGCHK(p);
            *out = p;
            return 1;
        }
        OSTAT(8);
        OPX_PGCHK((const u8 *)0);
        sat_dbg.opx_miss = a;
        *out = 0;
        return 1;
    }
    return 0;
}
#endif
static __attribute__((noinline)) const u8 *opx_find_slow(u32 a)
{
    const u8 *p;
#ifdef SAT_OPX_CACHE
    if (sat_opx_cache_on) {
        u32 s, t;
        const typeof(opx_c[0]) *e = &opx_c[(a >> 8) & (SAT_OPX_CACHE_N - 1)];
        /* Read the entry as a snapshot: version, barrier, every field into a local, barrier, version again; equal = no update ran in between (the vblank handler can update the entry between any two
           instructions). The barriers are needed: without them GCC (-Os) moves the loads of the fields after the second read of the version (they are plain loads, the version is volatile), which hands a torn
           entry to the caller (found by lane ymircheck: fatal E3 with both caches on at some code layouts, none with the barrier; RUNTIME 61.3). A changed version: read again, then the plain search. */
        for (t = 0; t < 3u; t++) {
            u32 v = sat_cache_ver, lo, len, d, es, eg;
            __asm__ volatile ("" ::: "memory");
            lo = e->lo; len = e->len; d = e->d; es = e->s; eg = e->g;
            __asm__ volatile ("" ::: "memory");
            if (sat_cache_ver != v) continue;
            if (a - lo < len && (es == 0xffu
#if defined(SAT_OVL) && !defined(OVL_NOPX)
                || sat_ovl_res[es] == eg
#endif
                )) {
                return (const u8 *)(d + a);     /* (a hit here: the version changed under the first try) */
            }
            break;
        }
        OSTAT(0);
#ifdef SAT_OPX_PG
        if (sat_opx_pg_on && opx_pg(a, 1, &p)) return p;
#endif
        p = opx_look_c((const u8 *)0x00200000u, a, 0xffu, 0);
        if (p) { OSTAT(2); return p; }
#if defined(SAT_OVL) && !defined(OVL_NOPX)
        for (s = 0; s < OVL_NS_; s++) if (sat_ovl_opx[s] && sat_ovl_res[s] != 0xffffu) { p = opx_look_c((const u8 *)sat_ovl_opx[s], a, s, sat_ovl_res[s]); if (p) { OSTAT(3 + s); return p; } }
#endif
        OSTAT(8);
        sat_dbg.opx_miss = a;
        return 0;
    }
#endif
#ifdef SAT_OPX_PG
    if (sat_opx_pg_on && opx_pg(a, 0, &p)) return p;     /* cache switched off, page index on: the lookup without any cache */
#endif
    p = opx_look((const u8 *)0x00200000u, a);
    if (p) return p;
#if defined(SAT_OVL) && !defined(OVL_NOPX)
    { u32 s; for (s = 0; s < OVL_NS_; s++) if (sat_ovl_opx[s] && sat_ovl_res[s] != 0xffffu) { p = opx_look((const u8 *)sat_ovl_opx[s], a); if (p) return p; } }
#endif
    sat_dbg.opx_miss = a;
    return 0;
}
/* lane mastercpu (RUNTIME 70.2): the cache hit as a small inline body in the callers (mvc_opx8, 16, 32), the search and the fills out of line (opx_find_slow): the one function that held both saved six registers and the
   return address on every call (a stack write is 4 clocks on the model), 76 cycles a lookup, 320 lookups a vblank in a fight. One try at the snapshot; a changed version or a miss goes to the slow body, which reads again. */
static inline const u8 *opx_find(u32 a)
{
#if defined(SAT_OPX_CACHE) && !defined(SAT_OPX_NOINLINE)
    if (sat_opx_cache_on) {
        const typeof(opx_c[0]) *e = &opx_c[(a >> 8) & (SAT_OPX_CACHE_N - 1)];
        u32 v = sat_cache_ver, lo, len, d, es, eg;
        __asm__ volatile ("" ::: "memory");
        lo = e->lo; len = e->len; d = e->d; es = e->s; eg = e->g;
        __asm__ volatile ("" ::: "memory");
        if (sat_cache_ver == v && a - lo < len && (es == 0xffu
#if defined(SAT_OVL) && !defined(OVL_NOPX)
            || sat_ovl_res[es] == eg
#endif
            )) {
#ifdef SAT_CACHE_CHECK
            const u8 *q = opx_find_plain(a), *h = (const u8 *)(d + a);
            sat_cache_chk[0]++; if (q != h && !(q && rd32(q) == rd32(h))) sat_cache_chk[1]++;
#endif
            OSTAT(0); OSTAT(1);
            return (const u8 *)(d + a);
        }
    }
#endif
    return opx_find_slow(a);
}
#endif
/* lane master (RUNTIME 61.5): a table read that no range list holds (opx_miss) used to read the raw cart at 0x02400000 + a, which is not the program ROM (the cart holds the pack's pages in
   another order), so the byte was garbage and the jump table index went out of the cases (fatal E3). Now: -DSAT_OPX_MISS_FATAL stops with fatal 0xed and the address (diagnostic builds), otherwise the
   byte comes from the ROM view the lifted code reads through (ROMPG, with the piece loaded first when the pack does not hold the granule). Lane e3 (RUNTIME 64.3): that is the DATA view, which below 1 MB is the encrypted program, not the opcode view the OP reads need, so below 1 MB the byte now comes from the opcode view pieces of ROMD.BIN (mvc_opx_piece). */
#ifdef SAT_OPX_MISS_FATAL
static const u8 *opx_rom(u32 a, u32 n) { (void)n; sat_fatal(0xed, a); return (const u8 *)0; }
#elif defined(ROMDEMAND)
extern void mvc_romz(u32 a); extern u8 sat_romc[1024]; extern u8 *mvc_rfx(u32 a, u32 n);
const u8 *mvc_opx_piece(u32 a);
#ifdef SAT_OPX_FORCE
extern u8 sat_opx_raw;
#endif
static const u8 *opx_rom(u32 a, u32 n)
{
    u32 g = (a & 0x3fffffu) >> 6, h = ((a + n - 1u) & 0x3fffffu) >> 6;
#ifdef SAT_OPX_FORCE
    if (sat_opx_raw) return (const u8 *)0x02400000u + a;
#endif
    if (a < 0x100000u) return mvc_opx_piece(a);     /* lane e3 (RUNTIME 64): below 1 MB the opcode view is not the data view (CPS2 encryption): the real opcode bytes come from ROMD.BIN */
    /* lane e3b (RUNTIME 75): a granule the core pack lacks goes the way of every other ROM read (frame pointer, arena, fill, or the load with the pointer made inside the critical section); the old check of sat_romc and the later load of ROMPG could see a drop of the frames in between */
    if (!((sat_romg[g >> 3] >> (g & 7u)) & 1u) || (h != g && !((sat_romg[h >> 3] >> (h & 7u)) & 1u))) return mvc_rfx(a, n);
    return ROMPG[(a >> 12) & 0x3ffu] + (a & 0xfffu);
}
#else
static const u8 *opx_rom(u32 a, u32 n) { (void)n; return (const u8 *)0x02400000u + a; }
#endif
#if defined(MVC_RFP_EXT) && defined(ROMDEMAND)
/* lane mastercpu (RUNTIME 70.5, 71): the lifted code's ROM read check (lifter header, mvc_rfp) as one function, the same rule as the inline copy it replaces (lane align, RUNTIME 69): a granule the core pack lacks, or a read that crosses into
   one, goes to mvc_rfx (the frame of the piece, loaded first when it is not there); any other read is the pointer in place. The inline copies were static in each of the 86 chunks (a register save sequence and a library call for the
   variable shift each time); this one has a bit table for the mask, saves nothing (mvc_rfx is a tail call) and stays in the instruction cache between calls. */
extern u8 *mvc_rfx(u32 a, u32 n);
static const u8 rfp_bit[8] = { 1, 2, 4, 8, 16, 32, 64, 128 };
u8 *mvc_rfp(u32 a, u32 n)
{
    u32 g = (a & 0x3fffffu) >> 6;
#ifdef SAT_CACHE_CHECK
    {   /* the decision of the inline rule it replaces (variable shifts), against this one's: does the slow path (mvc_rfx) run */
        u32 h = g + 1u, o, nw;
        o = !((sat_romg[g >> 3] >> (g & 7u)) & 1u) || (((a & 63u) + n > 64u) && !((sat_romg[h >> 3] >> (h & 7u)) & 1u));
        nw = !(sat_romg[g >> 3] & rfp_bit[g & 7u]) || (((a & 63u) + n > 64u) && !(sat_romg[h >> 3] & rfp_bit[h & 7u]));
        sat_cache_chk[6]++; if (o != nw) sat_cache_chk[7]++;
    }
#endif
    if (!(sat_romg[g >> 3] & rfp_bit[g & 7u])) return mvc_rfx(a, n);
    if ((a & 63u) + n > 64u) { u32 h = g + 1u; if (!(sat_romg[h >> 3] & rfp_bit[h & 7u])) return mvc_rfx(a, n); }
    return ROMPG[(a >> 12) & 0x3ffu] + (a & 0xfffu);
}
/* lane romclass (98): the lifter's RDC reads (LIFT_ROMCOLD: the plain data reads of code that ran in none of the 104 census routes), the RDF rule of the lifted header as a call, in cold code (the cart, with
   -DSAT_RDC_COLD; high RAM spare is too small for inline copies). ROM address: the piece pointer (mvc_rfp); any other: the page lookup, longs as two words (the header's MVC_RD32). tools/code/test_rdc.py checks them. */
#ifdef SAT_RDC_COLD
#define RDC_COLD __attribute__((section(".cartcode"), noinline))
#else
#define RDC_COLD __attribute__((noinline))
#endif
/* RDC begin */
RDC_COLD u8 mvc_rdc8(u32 a) { return (a & 0x00c00000u) == 0u ? *(volatile u8 *)mvc_rfp(a, 1u) : *(volatile u8 *)(PAGE[(a >> 16) & 0xffu] + (a & 0xffffu)); }
RDC_COLD u16 mvc_rdc16(u32 a) { return (a & 0x00c00000u) == 0u ? *(volatile u16 *)mvc_rfp(a, 2u) : *(volatile u16 *)(PAGE[(a >> 16) & 0xffu] + (a & 0xffffu)); }
RDC_COLD u32 mvc_rdc32(u32 a)
{
    if ((a & 0x00c00000u) == 0u) {
        const u8 *p = mvc_rfp(a, 4u);
        if (!((u32)p & 3u)) return *(const volatile u32 *)p;
        if (!((u32)p & 1u)) return ((u32)*(const volatile u16 *)p << 16) | *(const volatile u16 *)(p + 2);
        return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3];
    } else {
        const volatile u8 *q = PAGE[(a >> 16) & 0xffu] + (a & 0xffffu);
        return ((u32)*(const volatile u16 *)q << 16) | *(const volatile u16 *)(q + 2);
    }
}
/* RDC end */
#endif
/* lane e3 (RUNTIME 64): -DSAT_E3_PROBE=1 (diagnostic builds; about 1 KB of high RAM): probe of the table reads that no range list holds. The first 16 misses are recorded (address, the lifted caller's return address, vblank); the 68000 registers at the first one are
   copied (the lifted code keeps them in sat_cpu). Off the hot path (only a miss gets here). */
#ifdef SAT_OPX_FORCE
/* diagnostic (-DSAT_OPX_FORCE=1): run time byte sat_opx_fk (poke it): 0 off, 0xff every table read below 1 MB, else the reads of the 4 KB page of that number are treated as range list misses, so the opcode view
   pieces of ROMD.BIN (mvc_opx_piece) are exercised on pages and tables the census does hold. */
u8 sat_opx_fk;
u8 sat_opx_raw;         /* 1: a miss reads the raw cart at 0x02400000 + a as before lane e3 (A/B of the garbage byte) */
const u8 *mvc_opx_piece(u32 a);
extern u32 sat_opxd[4];
static const u8 *opx_find_f(u32 a)
{
    const u8 *p = opx_find(a);
    if (sat_opx_fk && a < 0x100000u && (sat_opx_fk == 0xffu || (a >> 12) == sat_opx_fk)) {
        if (p && *p != *mvc_opx_piece(a)) sat_opxd[3]++;      /* the disc piece and the range list byte must agree where both exist */
        return (const u8 *)0;
    }
    return p;
}
#define OPX_FIND(a) opx_find_f(a)
#else
#define OPX_FIND(a) opx_find(a)
#endif
#ifdef SAT_OPX_CHECK
/* lane opx (97): -DSAT_OPX_CHECK, a check build: every table read is answered by opx_find and by the plain searches (main list, then each loaded slot's list, in slot order) with interrupts masked, and the two
   are compared (the same 4 bytes, or both absent). sat_opxck: 0 reads checked, 1 differences, 2 last differing address, 3 cache fills (for -DSAT_OPX_BREAK=N: fill number N is stored with its delta off by 4, the
   failing control). A difference is only counted; the answer of opx_find is used, so a wrong answer also shows in play. */
u32 sat_opxck[8];
static const u8 *opxck_plain(u32 a)
{
    const u8 *p = opx_look((const u8 *)0x00200000u, a);
    u32 s;
    if (p) return p;
    for (s = 0; s < OVL_NS_; s++) if (sat_ovl_opx[s] && sat_ovl_res[s] != 0xffffu) { p = opx_look((const u8 *)sat_ovl_opx[s], a); if (p) return p; }
    return 0;
}
static const u8 *opx_find_ck(u32 a)
{
    u32 sr = cache_lock();
    const u8 *p = opx_find(a), *q = opxck_plain(a);
    sat_opxck[0]++;
    if ((p == 0) != (q == 0) || (p && rd32(p) != rd32(q))) { sat_opxck[1]++; sat_opxck[2] = a; }
    cache_unlock(sr);
    return p;
}
#undef OPX_FIND
#define OPX_FIND(a) opx_find_ck(a)
#endif
#ifdef SAT_OPX_DIAG
#include "opx_diag.inc"
#else
#define OPX_FIND2(a, n) OPX_FIND(a)
#endif
u32 sat_opxm_n;      /* table reads served from the opcode view pieces because no range list held them (always counted) */
#ifdef SAT_E3_PROBE
u32 sat_opxm[16][3];
Cpu sat_opxm_cpu;
static void opx_miss_note(u32 a, u32 lr)
{
    if (sat_opxm_n < 16) { u32 *e = sat_opxm[sat_opxm_n]; e[0] = a; e[1] = lr; e[2] = sat_dbg.vblanks; if (!sat_opxm_n) sat_opxm_cpu = sat_cpu; }
    sat_opxm_n++;
}
#else
#define opx_miss_note(a, lr) (sat_opxm_n++)
#endif
#if defined(SAT_OPX_V2) && defined(SAT_OPX_LEAN) && !defined(SAT_OPX_DIAG) && !defined(SAT_OPX_FORCE)
/* lane opx (97), -DSAT_OPX_LEAN: the cache hit is the whole body of the entry point (no saved registers, no stack frame: it only reads r0 to r7); a miss is a tail call into the old body (opx8_s ...), which keeps
   the caller's return address. The old shape saved r8, r9 and pr on every read (a stack write is 4 clocks on the model) and kept the hit test behind a second function. */
#define OPX_SLOW(a) opx_find_slow(a)
#ifdef SAT_OPX_SAFE
static __attribute__((noinline)) u32 opx_safe(u32 a, u32 n) { u32 sr = cache_lock(), v; const u8 *q; opx_miss_note(a, 0); q = opx_rom(a, n); v = n == 1u ? (u32)*q : n == 2u ? (u32)rd16(q) : rd32(q); cache_unlock(sr); return v; }
#endif
#ifdef SAT_OPX_SAFE      /* a miss is read before interrupts come back: the vblank handler can load pieces too, and there are two frames */
__attribute__((noinline, used)) u32 opx8_s(u32 a) { const u8 *p = OPX_SLOW(a); return p ? *p : opx_safe(a, 1); }
#else
__attribute__((noinline, used)) u32 opx8_s(u32 a) { const u8 *p = OPX_SLOW(a); if (!p) opx_miss_note(a, (u32)__builtin_return_address(0)); return p ? *p : (u32)*opx_rom(a, 1); }
#endif
#ifdef SAT_OPX_SAFE      /* a miss is read before interrupts come back: the vblank handler can load pieces too, and there are two frames */
__attribute__((noinline, used)) u32 opx16_s(u32 a) { const u8 *p = OPX_SLOW(a); return p ? rd16(p) : opx_safe(a, 2); }
#else
__attribute__((noinline, used)) u32 opx16_s(u32 a) { const u8 *p = OPX_SLOW(a); if (!p) opx_miss_note(a, (u32)__builtin_return_address(0)); return p ? rd16(p) : rd16(opx_rom(a, 2)); }
#endif
#ifdef SAT_OPX_SAFE      /* a miss is read before interrupts come back: the vblank handler can load pieces too, and there are two frames */
__attribute__((noinline, used)) u32 opx32_s(u32 a) { const u8 *p = OPX_SLOW(a); return p ? rd32(p) : opx_safe(a, 4); }
#else
__attribute__((noinline, used)) u32 opx32_s(u32 a) { const u8 *p = OPX_SLOW(a); if (!p) opx_miss_note(a, (u32)__builtin_return_address(0)); return p ? rd32(p) : rd32(opx_rom(a, 4)); }
#endif
/* The entry points are assembler (no registers saved: they use r0 to r7 only; a hit is 40 instructions and a return, a miss or an update under the read jumps to the C body, which keeps the caller's return address). The
   text is the C of opx_chit (opx2.inc) written out: set = (a >> 8) & 63, 24 bytes a set, way 0 then way 1: fields, the version again (a changed count is a miss), then a - lo < length and (bit 15 of the tag, or the slot
   holds the group). Check build: the C bodies below stand in (SAT_OPX_CHECK compares in them). */
#ifdef SAT_OPX_CHECK
#define OPXN(n) "opxa" #n      /* check build: the assembler bodies under other names; the C entry points below compare each answer with the plain searches */
#else
#define OPXN(n) "mvc_opx" #n
#endif
#define OPXLEAN_ASM(NAME, SLOW, TAIL) \
    ".global _" NAME "\n_" NAME ":\n" \
    "\tmov r4,r0\n\tshlr8 r0\n\tand #63,r0\n\tmov r0,r1\n\tadd r0,r1\n\tadd r0,r1\n\tshll2 r1\n\tshll r1\n" \
    "\tmov.l 2f,r2\n\tadd r2,r1\n\tmov.l 3f,r7\n\tmov.l @r7,r6\n" \
    "\tmov.l @r1,r2\n\tmov.l @(4,r1),r3\n\tmov.l @(8,r1),r5\n\tmov.l @r7,r0\n\tcmp/eq r0,r6\n\tbf 9f\n" \
    "\tmov r4,r0\n\tsub r2,r0\n\tmov r5,r2\n\tshlr16 r2\n\tcmp/hs r2,r0\n\tbt 5f\n" \
    "\tmov r5,r0\n\tshll16 r0\n\tcmp/pz r0\n\tbf 8f\n" \
    "\tmov r5,r0\n\tshlr8 r0\n\tand #127,r0\n\tadd r0,r0\n\tmov.l 4f,r2\n\tmov.w @(r0,r2),r2\n\textu.w r2,r2\n\textu.b r5,r5\n\tcmp/eq r5,r2\n\tbt 8f\n" \
    "5:\n" \
    "\tmov.l @(12,r1),r2\n\tmov.l @(16,r1),r3\n\tmov.l @(20,r1),r5\n\tmov.l @r7,r0\n\tcmp/eq r0,r6\n\tbf 9f\n" \
    "\tmov r4,r0\n\tsub r2,r0\n\tmov r5,r2\n\tshlr16 r2\n\tcmp/hs r2,r0\n\tbt 9f\n" \
    "\tmov r5,r0\n\tshll16 r0\n\tcmp/pz r0\n\tbf 8f\n" \
    "\tmov r5,r0\n\tshlr8 r0\n\tand #127,r0\n\tadd r0,r0\n\tmov.l 4f,r2\n\tmov.w @(r0,r2),r2\n\textu.w r2,r2\n\textu.b r5,r5\n\tcmp/eq r5,r2\n\tbf 9f\n" \
    "8:\n\tadd r4,r3\n" TAIL \
    "9:\n\tmov.l 6f,r1\n\tjmp @r1\n\tnop\n" \
    "\t.align 2\n2:\t.long _sat_opx_c\n3:\t.long _sat_cache_ver\n4:\t.long _sat_ovl_res\n6:\t.long _" SLOW "\n"
__asm__(".text\n.align 2\n"
    OPXLEAN_ASM(OPXN(8), "opx8_s", "\tmov.b @r3,r0\n\textu.b r0,r0\n\trts\n\tnop\n")
    ".align 2\n"
    OPXLEAN_ASM(OPXN(16), "opx16_s", "\tmov.w @r3,r0\n\textu.w r0,r0\n\trts\n\tnop\n")
    ".align 2\n"
    OPXLEAN_ASM(OPXN(32), "opx32_s", "\tmov.w @r3,r1\n\tmov.w @(2,r3),r0\n\tshll16 r1\n\textu.w r0,r0\n\trts\n\tor r1,r0\n"));
#ifdef SAT_OPX_CHECK
extern u32 opxa8(u32 a), opxa16(u32 a), opxa32(u32 a);
#define OPXCK_ASM(N, FN, RD) u32 mvc_opx##N(u32 a) { u32 sr = cache_lock(), r = FN(a); const u8 *q = opxck_plain(a); sat_opxck[0]++; if (q && (RD) != r) { sat_opxck[1]++; sat_opxck[2] = a; } cache_unlock(sr); return r; }
OPXCK_ASM(8, opxa8, (u32)*q)
OPXCK_ASM(16, opxa16, rd16(q))
OPXCK_ASM(32, opxa32, rd32(q))
#endif
#else
u32 mvc_opx8(u32 a) { const u8 *p = OPX_FIND2(a, 1); if (!p) opx_miss_note(a, (u32)__builtin_return_address(0)); return p ? *p : (u32)*opx_rom(a, 1); }
u32 mvc_opx16(u32 a) { const u8 *p = OPX_FIND2(a, 2); if (!p) opx_miss_note(a, (u32)__builtin_return_address(0)); return p ? rd16(p) : rd16(opx_rom(a, 2)); }
u32 mvc_opx32(u32 a) { const u8 *p = OPX_FIND2(a, 4); if (!p) opx_miss_note(a, (u32)__builtin_return_address(0)); return p ? rd32(p) : rd32(opx_rom(a, 4)); }
#endif

/* ---- fatal ---- */
void sat_fatal(u32 code, u32 detail)
{
    __asm__ volatile ("ldc %0,sr" : : "r"(0xf0));
    sat_dbg.fatal = code; sat_dbg.fatal_detail = detail;
    rd_put(0, 26, "FATAL", 4); rd_hex(6, 26, code, 4, 4); rd_hex(11, 26, detail, 8, 4);
    for (;;) ;
}
void sat_exception(u32 vec, u32 pc, u32 pr)
{
    sat_dbg.exc_pc = pc; sat_dbg.exc_pr = pr;
    rd_put(0, 27, "EXC", 4); rd_hex(4, 27, vec, 2, 4); rd_hex(7, 27, pc, 8, 4); rd_hex(16, 27, pr, 8, 4);
    sat_fatal(0xf0 + vec, pc);
}

/* ---- the lifted code's runtime hooks ---- */
static int mask, in_irq, in_user;
static int irq_now(void) { return in_irq; }
volatile u32 sat_halt_at = 0xffffffffu, sat_halted;
static inline void set_mask(int m)
{
    mask = m;
    if (!in_irq) { u32 v = m ? 0xf0u : 0u; __asm__ volatile ("ldc %0,sr" : : "r"(v) : "memory"); }
}
/* ---- pacing (lane pacing, docs/notes/RUNTIME.md section 36; build flag -DSAT_PACE with the lifter's LIFT_PACE) ----
   The arcade's vblank falls where the 68000 (11.8 MHz) would have got to, not where the SH-2 got to. Every lifted basic block adds the 68000 cycles it cost to sat_pace_used (PACE in the lifted code, the
   native kernel does the same with the board code's cycles, PK below). The vblank interrupt is taken by the hardware at the real vblank; the game is held (spun) at a charge point once its clock has used the whole
   frame budget (grant) until the real vblank arrives, so a fast SH-2 never runs the game ahead of the arcade. When the real vblank comes early (the SH-2 is slower than the arcade for that frame) it is taken at once.
   Rule at each delivered interrupt: grant = min(used, grant) + B, B = 197,862.4 cycles (11.8 MHz / 59.6374 Hz). The handler's own cycles and the 44 cycle acceptance come out of the next grant and `used` is put
   back, so the variables have one writer at a time (main code adds, the handler only saves and restores). Held only while the 68000 mask is open, never inside the handler, and not before the start-up sync. */
#ifdef SAT_PACE
#include "mvc_pace_k.h"
#ifdef SAT_PACE_SLACK
/* slack form (lane pacing2): r13 holds used - grant, the check at a charge point is "slack >= 0" (one cmp/pz and a branch, no load of the grant word). While the clock is off (before the start-up anchor, inside
   the handler) the slack is -0x40000000. The grant itself is implied: only the handler ever needed it. */
register s32 sat_pace_used asm("r13");
#define PACE_OVER() ((s32)sat_pace_used >= 0)
#define PACE_FAR (-0x40000000)
static s32 pace_s_prev;     /* slack right after the last interrupt (debug arrays: the work of a frame is the slack at the interrupt less this) */
#else
register u32 sat_pace_used asm("r13");     /* a global register (-ffixed-r13): one add per charge point, no memory traffic; not switched with the task (ctx.S sat_switch) */
volatile u32 sat_pace_grant = 0x40000000u;
#define PACE_OVER() ((s32)(sat_pace_used - sat_pace_grant) >= 0)
#endif
static int pace_on;
s32 sat_pace_slack[512], sat_pace_cost[512], sat_pace_busy[512], sat_pace_kern[512], sat_pace_u[512];
static u32 pace_idle_acc, pace_idle_prev, pace_u_prev;
u32 sat_pace_dbg[16];    /* 0 pace_on, 1 holds entered, 2 interrupts taken with the clock short (slow case), 3 taken with the clock at or past the grant, 4 disc drops, 5 used at the last interrupt, 6 grant at the last interrupt, 7 handler cost (last), 8 largest handler cost, 9 largest overshoot (used - grant) at an interrupt, 10 hold spins that ended, 11 interrupts masked at hold time */
static volatile u32 pace_vbs;     /* strict rule: a real vblank passed while the game's clock was short of its grant (the interrupt is due as soon as the clock gets there) */
static void vblank_game(u32 *sp, int hw);
static inline u32 crit_in(void);
static inline void crit_out(u32 sr);
static volatile u32 pace_stall;   /* the master waited for the disc (a ROM piece or an overlay) with the interrupt masked: that time is not 68000 time */
#define PACE_STALL() (pace_stall = 1)
static u32 pace_frac;       /* tenths of a cycle carried between frames */
#define PACE_B 197862u
#ifndef SAT_PACE_K0
#define SAT_PACE_K0 9       /* the golden IRQ index (0 based) at whose delivery the clock is anchored */
#endif
void sat_pace_hold(void)
{
    if (!pace_on || mask || in_irq) { sat_pace_dbg[11]++; return; }
    sat_pace_dbg[1]++;
    while (PACE_OVER()) {
#ifndef SAT_PACE_EARLY
        if (pace_vbs) {     /* the real vblank came while the game was short of its grant: the interrupt is due now */
            u32 sr = crit_in();
            pace_vbs = 0; sat_pace_dbg[10]++;
            vblank_game(0, 0);
            crit_out(sr);
            return;
        }
#endif
    }
}
#define PCHK() do { if (PACE_OVER()) sat_pace_hold(); } while (0)
#ifdef SAT_PACE_DBG
u32 pace_kacc;
#define PK(pc) (sat_pace_used += pk_tab[((pc) - 0x318) >> 1], pace_kacc += pk_tab[((pc) - 0x318) >> 1])
#else
#define PK(pc) (sat_pace_used += pk_tab[((pc) - 0x318) >> 1])
#endif
#define PKC(pc) do { PCHK(); PK(pc); } while (0)
#ifdef SAT_PACE_DBG
#define PADD(n) (sat_pace_used += (u32)(s32)(n), pace_kacc += (u32)(s32)(n))
#else
#define PADD(n) (sat_pace_used += (u32)(s32)(n))
#endif
#define PADD_T(n) PADD(n)
#else
#define PCHK()
#define PACE_STALL()
#define PK(pc)
#define PKC(pc)
#define PADD(n)
#define PADD_T(n)
#endif
void f_unhandled(u32 a);
extern const u32 mvc_dtab_n;
#ifdef MVC_DTAB8
extern const struct { u32 a; void (*f)(void); } mvc_dtab[];
#define DTAB_F(m) (mvc_dtab[m].f)
#else
/* lane palfit (docs/notes/lanes/85-palfit.md): the dispatch table in three arrays, 6 bytes an entry in place of 8 (tools/build/lift_sh2.py): the entries of a 64 KB block of 68000 addresses are mvc_dtab_blk[b] to mvc_dtab_blk[b + 1] - 1, found by
   the low 16 bits (sorted), the function is mvc_dtab_f[m]. The same entries in the same order as the {a, f} table, so the same address finds the same function; an address of 4 MB or more is in no block (as it was in no entry). 13,046 bytes of cart code: 3.2 pages. */
extern const unsigned short mvc_dtab_blk[65], mvc_dtab_lo[];
extern void (*const mvc_dtab_f[])(void);
#define DTAB_F(m) (mvc_dtab_f[m])
#endif
#ifdef SAT_DISP_CACHE
/* lane master (RUNTIME 61.4): direct mapped cache of the dispatch table (mvc_dtab is in the cart: every probe of the binary search is a line fill of 80 clocks). The table is constant, so an entry never goes stale.
   -DSAT_DISP_CACHE=1 default state, run time byte sat_disp_cache_on (0 = plain search). */
#ifndef SAT_DISP_CACHE_N
#define SAT_DISP_CACHE_N 128    /* lane mastercpu (RUNTIME 70.3): 128 (was 32): hits 83.0 to 96.8 percent on pair_00_01 (shadow tags: 64 86.7, 128 97.05, 256 97.2, 512 97.3); 8 bytes an entry */
#endif
u8 sat_disp_cache_on = SAT_DISP_CACHE;
static struct { u32 a; void (*f)(void); } disp_c[SAT_DISP_CACHE_N];
#ifndef SAT_OPX_CACHE
static volatile u32 sat_cache_ver;
static inline u32 cache_lock(void);
static inline void cache_unlock(u32 sr);
#endif
#endif
#ifdef SAT_E3_PROBE
static void bj_note(u32 a);
#endif
#ifdef SAT_OPX_STAT
#define DSTAT(i) (sat_disps[i]++)
static u32 dsh[4][512];     /* shadow tags of direct mapped dispatch caches of 64, 128, 256, 512 entries (hits counted in sat_disps 4 to 7) */
static void dsim(u32 a) { u32 z; for (z = 0; z < 4; z++) { u32 n = 64u << z, k = ((a >> 1) ^ (a >> 5)) & (n - 1); if (dsh[z][k] == a) sat_disps[4 + z]++; else dsh[z][k] = a; } }
#else
#define DSTAT(i) ((void)0)
#endif
#ifndef MVC_DTAB8
static s32 dtab_find(u32 a)
{
    u32 b = a >> 16, k = a & 0xffffu;
    s32 lo, hi;
    if (b >= 64u) return -1;
    lo = (s32)mvc_dtab_blk[b]; hi = (s32)mvc_dtab_blk[b + 1u] - 1;
    while (lo <= hi) {
        s32 m = (lo + hi) >> 1;
        u32 v = mvc_dtab_lo[m];
        DSTAT(2);
        if (v == k) return m;
        if (v < k) lo = m + 1; else hi = m - 1;
    }
    return -1;
}
#else
static s32 dtab_find(u32 a)
{
    s32 lo = 0, hi = (s32)mvc_dtab_n - 1;
    while (lo <= hi) {
        s32 m = (lo + hi) >> 1;
        DSTAT(2);
        if (mvc_dtab[m].a == a) return m;
        if (mvc_dtab[m].a < a) lo = m + 1; else hi = m - 1;
    }
    return -1;
}
#endif
void f_dispatch(u32 a)
{
    s32 m;
    DSTAT(0);
#ifdef SAT_OPX_STAT
    dsim(a);
#endif
#ifdef SAT_DISP_CACHE
    u32 k = ((a >> 1) ^ (a >> 5)) & (SAT_DISP_CACHE_N - 1);
    if (sat_disp_cache_on) {     /* the same snapshot read as opx_find (RUNTIME 61.4): version, barrier, both fields into locals, barrier, version again */
        u32 t;
        for (t = 0; t < 3u; t++) {
            u32 v = sat_cache_ver, ca; void (*cf)(void);
            __asm__ volatile ("" ::: "memory");
            ca = disp_c[k].a; cf = disp_c[k].f;
            __asm__ volatile ("" ::: "memory");
            if (sat_cache_ver != v) continue;
            if (ca == a) {
                DSTAT(1);
#ifdef SAT_CACHE_CHECK
                s32 m2 = dtab_find(a); void (*pf)(void) = m2 >= 0 ? DTAB_F(m2) : 0;
                sat_cache_chk[2]++; if (pf != cf) sat_cache_chk[3]++;
#endif
                cf(); return;
            }
            break;
        }
    }
#endif
    DSTAT(3);
    m = dtab_find(a);
    if (m >= 0) {
#ifdef SAT_DISP_CACHE
        if (sat_disp_cache_on) { u32 sr = cache_lock(); sat_cache_ver++; disp_c[k].a = a; disp_c[k].f = DTAB_F(m); cache_unlock(sr); }
#endif
        DTAB_F(m)(); return;
    }
    sat_dbg.nofn = a;
#ifdef SAT_SOFT_MISS
    f_unhandled(a);
    return;
#endif
#ifdef SAT_E3_PROBE
    bj_note(a);      /* lane e3: the same state record for a jump to nowhere (E2) */
#endif
    sat_fatal(0xe2, a);
}
/* the lifted DISPATCH(site,target) (build flag -DDISPATCH_LOG): remember which computed jump or call site is dispatching, so a NOFN stop names it (sat_dbg.disp_site) */
void f_dispatch_site(u32 site, u32 a) { sat_dbg.disp_site = site; f_dispatch(a); }
void f_setsr(u32 v) { set_mask(((v >> 8) & 7) >= 2); }
void f_sysreg(void) {}
#ifdef SAT_E3_PROBE
/* lane e3 (RUNTIME 64): the state of the ROM piece cache at the first bad jump, with the 68000 registers (RUNTIME 57.3): for each address register a0 to a6 that points into the program ROM, one flag word
   (sat_romc of its page | frame number << 8 | the piece the frame holds + 1 << 16), the page pointer ROMPG and the 4 bytes read through it at (a - 2); the prefetch in flight and the load clock. The word the
   lifted code read is then compared with the real ROM after the run (sat_bj words 8 to 28, sat_bj_cpu). Off the hot path. */
u32 sat_bj[32];
Cpu sat_bj_cpu;
void mvc_rom_probe(u32 *o);
static void bj_note(u32 a)
{
    if (sat_bj[0]) return;
    sat_bj_cpu = sat_cpu;
    sat_bj[1] = sat_dbg.vblanks; sat_bj[2] = (u32)in_irq | (u32)mask << 1;
    mvc_rom_probe(sat_bj);
    sat_bj[0] = a;
}
#else
#define bj_note(a) ((void)0)
#endif
#ifdef SAT_SOFT_MISS
/* discovery build: a call into a function that is not in the image is recorded (first 64 distinct) and returns, so one run lists many of them; the game may misbehave after the first */
u32 sat_miss[64], sat_miss_n, sat_miss_hits;
/* event log (runtime lane 2): the first 24 events of a run in order, {vblank, kind 1 = function not in the image / 2 = jump table index outside the cases, address or site, d0, a6, d1}: which comes first, a miss or a bad jump */
u32 sat_evl[24][5], sat_evl_n;
static void evlog(u32 kind, u32 a) { if (sat_evl_n < 24) { u32 *e = sat_evl[sat_evl_n++]; e[0] = sat_dbg.vblanks; e[1] = kind; e[2] = a; e[3] = sat_cpu.d[0]; e[4] = sat_cpu.a[6]; } }
void f_unhandled(u32 a)
{
    u32 i;
    sat_miss_hits++;
    for (i = 0; i < sat_miss_n; i++) if (sat_miss[i] == a) return;
    evlog(1, a);
    if (sat_miss_n < 64) sat_miss[sat_miss_n++] = a;
    if (sat_miss_hits > 100000) sat_fatal(0xe1, a);
}
#else
void f_unhandled(u32 a) { sat_fatal(0xe1, a); }
#endif
#ifdef SAT_SOFT_MISS
/* discovery build: a lifted jump table switch whose index is outside the cases the lifter recovered (the cases come from golden coverage; the Saturn run takes other random paths, e.g. the
   jump at 0x25264 in a round of the runtime lane's discovery loop) is recorded (site address, first 16 distinct) and falls out of the function like a soft function miss */
u32 sat_badj[16], sat_badj_n, sat_bad_regs[16];
void f_badjump(u32 a)
{
    u32 i;
    bj_note(a);
    for (i = 0; i < sat_badj_n; i++) if (sat_badj[i] == a) return;
    evlog(2, a);
    if (sat_badj_n == 0) { u32 k; for (k = 0; k < 8; k++) { sat_bad_regs[k] = sat_cpu.d[k]; sat_bad_regs[8 + k] = sat_cpu.a[k]; } }   /* registers at the first bad jump */
    if (sat_badj_n < 16) sat_badj[sat_badj_n++] = a;
}
#else
void f_badjump(u32 a) { bj_note(a); sat_fatal(0xe3, a); }
#endif
#if defined(SAT_E3_PROBE) && !defined(ROMDEMAND)
void mvc_rom_probe(u32 *o) { (void)o; }
#endif

/* ---- native task kernel (the board's 0x318..0x50a) ---- */
static u32 task_stk[TASKS][TSTK / 4] __attribute__((aligned(16), section(".hwbss")));
static u32 task_sp[TASKS];
static u32 sched_sp;
static int cur = -1;
extern void sat_switch(u32 *save_sp, u32 load_sp);
extern void f_54a(void), f_e2(void);
void f_trap1(u32 pc);
static void task_tramp(void)
{
    f_dispatch(r32(REC(cur) + 4));
#ifdef SAT_SOFT_MISS
    f_trap1(0);   /* discovery build: a task whose entry was missing ends instead of stopping the run */
#endif
    sat_fatal(0xe4, (u32)cur);
}
static inline u32 crit_in(void) { u32 sr; __asm__ volatile ("stc sr,%0\n\tldc %1,sr" : "=&r"(sr) : "r"(0xf0) : "memory"); return sr; }
static inline void crit_out(u32 sr) { __asm__ volatile ("ldc %0,sr" : : "r"(sr) : "memory"); }
static inline u32 cache_lock(void) { return crit_in(); }
static inline void cache_unlock(u32 sr) { crit_out(sr); }
/* 0x370: back to the scheduler: a7, a0, d0.w come off the scheduler's saved stack */
static void to_sched(int me)
{
    PKC(0x370); PKC(0x374); PKC(0x376); PKC(0x378);
    cpu.a[7] = r32(G_SSP); cpu.a[0] = r32(cpu.a[7]); cpu.a[7] += 4;
    LOWW(cpu.d[0], r16(cpu.a[7])); cpu.a[7] += 2;
    in_user = 0;
    sat_switch(&task_sp[me], sched_sp);
}
static void save_sr(u32 rec) { w16(rec + 2, mask ? 0x0600 : 0x0000); }
void f_trap0(u32 pc)   /* create task d0 (record offset) at entry a0 */
{
    u32 sr = crit_in(), r;
    (void)pc;
    LOWW(cpu.d[0], cpu.d[0] & 0x1e0); cpu.a[4] = 0xff0000; r = 0xff0000u + (cpu.d[0] & 0xffff);
#ifdef SAT_PACE
    PADD(PKS_T0); if (r8(r)) PADD(PKS_T0F); else PADD(-2);
#endif
    if (r8(r)) { cpu.a[6] = r32(G_FREEP); cpu.a[6] -= 4; w32(cpu.a[6], r32(r + 0xc)); w32(G_FREEP, cpu.a[6]); }
    cpu.a[6] = r32(G_FREEP); cpu.a[1] = r32(cpu.a[6]); cpu.a[6] += 4; w32(G_FREEP, cpu.a[6]); w32(r + 0xc, cpu.a[1]);
    w16(r, 0x0c00); w32(r + 4, cpu.a[0]);
    sat_dbg.last_new_task = r;
    crit_out(sr);
}
void f_trap1(u32 pc)   /* end the current task */
{
    int me = cur;
    BN_WORK();
    (void)pc;
    crit_in();
    OVL_DROP(me);
    PADD(PKS_T1);
    cpu.a[0] = r32(G_CUR); w8(cpu.a[0], 0); cpu.a[6] = r32(G_FREEP); cpu.a[6] -= 4; w32(cpu.a[6], r32(cpu.a[0] + 0xc)); w32(G_FREEP, cpu.a[6]);
    cpu.a[7] = r32(G_SSP); cpu.a[0] = r32(cpu.a[7]); cpu.a[7] += 4; LOWW(cpu.d[0], r16(cpu.a[7])); cpu.a[7] += 2;
    in_user = 0;
    { u32 dead; (void)me; sat_switch(&dead, sched_sp); }
}
void f_trap2(u32 pc)   /* kill the task at record offset d0 */
{
    u32 sr = crit_in(), r;
    (void)pc;
    cpu.a[4] = 0xff0000; r = 0xff0000u + (cpu.d[0] & 0xffff);
    OVL_DROP((int)((cpu.d[0] & 0xffff) / 0x20u));
#ifdef SAT_PACE
    PADD(PKS_T2); if (r8(r)) PADD(PKS_T2F); else PADD(-2);
#endif
    if (r8(r)) { w8(r, 0); cpu.a[6] = r32(G_FREEP); cpu.a[6] -= 4; w32(cpu.a[6], r32(r + 0xc)); w32(G_FREEP, cpu.a[6]); }
    crit_out(sr);
}
void f_trap3(u32 pc)   /* wait d0 frames (d0.b = 0: suspend) and yield */
{
    int me = cur;
    BN_WORK();
    PKC(0x454); PKC(0x458);
#ifdef SAT_PACE
    if (!r16(G_W74)) PADD(2);
#endif
    if (r16(G_W74)) { PKC(0x45a); LOWB(cpu.d[1], r8(G_B5A6)); PKC(0x45e); LOWW(cpu.d[1], cpu.d[1] & 0xe0); PKC(0x462); LOWW(cpu.d[1], (cpu.d[1] & 0xffff) >> 3); PKC(0x464); LOWW(cpu.d[0], cpu.d[0] + cpu.d[1]); }
#ifdef SAT_BN_PASS
    BN_YL(pc | (u32)me << 24 | 1u << 28);
#endif
    PKC(0x466); cpu.a[0] = r32(G_CUR); PKC(0x46a); LOWW(cpu.d[1], 0x100); PKC(0x46e); PKC(0x470);
#ifdef SAT_PACE
    if (cpu.d[0] & 0xff) PADD(2);
#endif
    if ((cpu.d[0] & 0xff) == 0) { PKC(0x472); LOWW(cpu.d[1], 0x200); }
    PKC(0x476); LOWW(cpu.d[0], cpu.d[0] | cpu.d[1]); PKC(0x478); w16(cpu.a[0], cpu.d[0]);
    PKC(0x47a); cpu.a[1] = cpu.a[7]; PKC(0x47c); w32(cpu.a[0] + 8, cpu.a[1]); PKC(0x480); save_sr(cpu.a[0]); PKC(0x484); w32(cpu.a[0] + 4, pc); PKC(0x488);
    to_sched(me);
}
void f_trap4(u32 pc)   /* yield, stay ready */
{
    int me = cur;
#ifdef SAT_QP
    if ((r32(cpu.a[7] + 60u) & 0xffffffu) != BN_POLL_PC) BN_WORK();     /* the caller of the yield wrapper 0x48c: its return address sits above the 15 saved registers */
#endif
#ifdef SAT_BN_PASS
    BN_YL((r32(cpu.a[7] + 60u) & 0xffffffu) | (u32)me << 24);     /* the caller of the yield wrapper 0x48c: its return address sits above the 15 saved registers */
#endif
    PKC(0x498); cpu.a[0] = r32(G_CUR); PKC(0x49c); w8(cpu.a[0], 4); PKC(0x4a0); cpu.a[1] = cpu.a[7]; PKC(0x4a2); w32(cpu.a[0] + 8, cpu.a[1]); PKC(0x4a6); save_sr(cpu.a[0]); PKC(0x4aa); w32(cpu.a[0] + 4, pc); PKC(0x4ae);
    to_sched(me);
}
void f_trap5(u32 pc) { (void)pc; PADD_T(PKS_T5); cpu.a[4] = 0xff0000; w8(0xff0000u + (cpu.d[0] & 0xffff), 2); w8(0xff0000u + (cpu.d[0] & 0xffff) + 1, 0); }
void f_trap6(u32 pc) { (void)pc; PADD_T(PKS_T6); cpu.a[4] = 0xff0000; w8(0xff0000u + (cpu.d[0] & 0xffff), 4); w8(0xff0000u + (cpu.d[0] & 0xffff) + 1, cpu.d[1] & 0xff); }
void f_trap7(u32 pc)   /* restart the current task at a0 */
{
    int me = cur;
    BN_WORK();
    (void)pc;
    OVL_DROP(me);
    PADD_T(PKS_T7);
    cpu.a[4] = r32(G_CUR); w16(cpu.a[4], 0x0c00); w32(cpu.a[4] + 4, cpu.a[0]);
    to_sched(me);
}
void f_trap12(u32 pc) { (void)pc; PADD_T((cpu.d[0] & 0xff) ? PKS_T12A : PKS_T12B - 2); set_mask((cpu.d[0] & 0xff) != 0); }
void f_trap8(u32 pc) { (void)pc; sat_fatal(0xd8, 8); }
void f_trap9(u32 pc) { (void)pc; sat_fatal(0xd8, 9); }
void f_trap10(u32 pc) { (void)pc; sat_fatal(0xd8, 10); }
void f_trap11(u32 pc) { (void)pc; sat_fatal(0xd8, 11); }
void f_trap13(u32 pc) { (void)pc; sat_fatal(0xd8, 13); }
void f_trap14(u32 pc) { (void)pc; sat_fatal(0xd8, 14); }
void f_trap15(u32 pc) { (void)pc; sat_fatal(0xd8, 15); }

/* ---- demand loaded code overlays (lane demand; tools/build/ovl.py, docs/notes/RUNTIME.md section 30) ----
   A function that is not in the resident list is an overlay: the resident part has a thunk f_x -> mvc_ovl_call(k). The thunk looks for the group in one of OVL_NS_ slots of OVL_SLOT bytes in the
   cart (window OVL_WIN, ovl_cfg.h), loads it from the disc if it is not there (the slave does the disc work, below), counts the call as active in that slot and calls it. A slot is evicted only when
   nothing is active in it: act[context][slot] is raised around the call, per task (and one context for the interrupt handlers), so a task parked inside an overlay function (the cooperative kernel
   switches inside calls) keeps its slot. A task that ends, is killed or restarts while inside an overlay function drops its counts (f_trap1, f_trap2, run_task of a fresh task). A load that finds
   no slot free (every slot active) stops with E7: with K slots that needs K nested groups on the stacks at once. Every load is logged (sat_ovl_log). */
#if defined(SAT_OVL) || defined(ROMDEMAND)
volatile u32 sat_ovl_req, sat_ovl_g, sat_ovl_dst, sat_ovl_cap, sat_ovl_ok, sat_ovl_rd;     /* handshake with the slave (sat_gfx.c sat_ovl_poll): req 1 asked, 2 done */
#endif
#ifdef SAT_OVL
#ifdef MVC_OVL_FN4
extern const struct { unsigned short g, off; } mvc_ovl_fn[];
#define OVL_FN_G(k) ((u32)mvc_ovl_fn[k].g)
#define OVL_FN_OFF(k) ((u32)mvc_ovl_fn[k].off)
#else
/* lane palfit (docs/notes/lanes/85-palfit.md): the overlay function table as the offset of each function (mvc_ovl_off) and the first function index of each group (mvc_ovl_gst), tools/build/lift_sh2.py: 2 pages of cart code. The functions of a group are
   consecutive, so its group is the last one whose first index is k or less; an empty group shares its first index with the next one and is passed over by the same rule. */
extern const unsigned short mvc_ovl_off[], mvc_ovl_gst[];
extern const u32 mvc_ovl_nfn, mvc_ovl_ng;
static u32 ovl_grp(u32 k)
{
    u32 lo = 0, hi = mvc_ovl_ng;
    while (hi - lo > 1u) { u32 m = (lo + hi) >> 1; if (mvc_ovl_gst[m] <= k) lo = m; else hi = m; }
    return lo;
}
#define OVL_FN_G(k) ovl_grp(k)
#define OVL_FN_OFF(k) ((u32)mvc_ovl_off[k])
#endif
#if !defined(SAT_OVLMEMO_OFF) && !defined(MVC_OVL_FN4)
/* lane ovlcall (docs/notes/lanes/90-ovlcall.md): the group and the offset of function k are a pure function of k (the two cart tables above); mvc_ovl_call looked them up on every call (a binary search of 8.7 steps over mvc_ovl_gst, 17.8 cycles of cart data penalty a read: 7,600 cycles a tick on k01, 12,700 on kw, MODELLED-YMIR).
   A memo in high RAM keeps the last answer of each index: entry = ((k >> 8) + 1) << 24 | g << 16 | off, 0 empty. The index (k * 9 + (k >> 8)) & 255 with the tag k >> 8 names one k: the same answer as the tables, never another. Hit rate on the benchmark fights 99.5 percent (kw, k01, lose, h1 model). Off: -DSAT_OVLMEMO_OFF. -DSAT_OVL_CHECK recomputes the table answer on every call and stops with fatal 0xee when it differs. */
#define OVL_MEMO 1
#define OVL_MEMO_N 256u
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
/* lane place (107): the hot pool adds a group per fighter (more than 255 groups): the entry is tag (5 bits, k >> 8 plus 1, k under 7,936) << 27 | group (11 bits) << 16 | offset */
#define OVL_MEMO_TSH 27u
#define OVL_MEMO_GMAX 2048u
#define OVL_MEMO_TMAX 32u
#else
#define OVL_MEMO_TSH 24u
#define OVL_MEMO_GMAX 256u
#define OVL_MEMO_TMAX 256u
#endif
static u32 ovl_memo[OVL_MEMO_N] __attribute__((aligned(16), section(".hwbss")));
#define OVL_MEMO_IX(k) ((((k) * 9u) + ((k) >> 8)) & (OVL_MEMO_N - 1u))
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
/* lane place (107, docs/notes/lanes/107-place.md): the per match hot subset. Each fighter has a hot group (type hot, tools/pages/hotsel.py): COPIES of its hottest overlay functions, loaded into the high RAM hot pool (slots OVL_HOTP0 ..
   + OVL_HOTPOOL, kind 3) while the select and VS screens are up, like the fighter's own groups (hot_step). The original groups keep every function, so both copies are the same code. A call that reaches mvc_ovl_call
   through the thunk of a copied function is redirected to the copy when the copy's group is resident (hot_fill, on a memo miss: the memo entry names the hot group and the offset in it, so every later call goes straight there);
   when it is not resident the original group runs, as before. The memo is cleared whenever a pool slot is issued or finished (hot_flush) and when the arm byte changes. sat_hot_arm = 0 (poke at the first fight interrupt,
   mvy.py --poke-fight) runs every function from its original group with the same loads: the same fight on the same history. sat_hot[]: 0 hot memo fills, 1 pool loads finished, 2 memo flushes, 3 demand loads of a hot group, 4 hot group preloads issued. */
extern const unsigned short mvc_hot_k[], mvc_hot_g[], mvc_hot_off[], mvc_ovl_hotg[32];
extern const u32 mvc_hot_n;
u8 sat_hot_arm = 1;
u32 sat_hot[8];
static u8 hot_seen = 1;
#ifndef SAT_HOT_BREAK
#define SAT_HOT_BREAK 0u      /* the failing control: -DSAT_HOT_BREAK=2 adds 2 to the offset of every hot copy (a jump into the middle of an instruction: the run must fail) */
#endif
static void hot_flush(void) { u32 i; for (i = 0; i < OVL_MEMO_N; i++) ovl_memo[i] = 0; sat_hot[2]++; }
static u32 hot_find(u32 k)      /* index in the hot tables of function k, or 0xffffffff */
{
    u32 lo = 0, hi = mvc_hot_n;
    while (lo < hi) { u32 m = (lo + hi) >> 1; if (mvc_hot_k[m] < k) lo = m + 1u; else hi = m; }
    return (lo < mvc_hot_n && mvc_hot_k[lo] == k) ? lo : 0xffffffffu;
}
#endif
#endif
#ifdef SAT_OVL_CHECK
u32 sat_ovl_chk[4];      /* 0 calls checked, 1 memo hits, 2 answers that differ from the tables, 3 slot hints that differ from the search of sat_ovl_res (each also stops with fatal 0xee) */
#ifndef SAT_OVL_BREAK
#define SAT_OVL_BREAK 0u     /* the failing control: -DSAT_OVL_BREAK=4 stores a wrong offset in the memo (the check must stop the run) */
#endif
#endif
extern const u32 mvc_ovl_nfn, mvc_ovl_ng;
extern const unsigned short mvc_ovl_gneed16[];   /* file bytes of each group / 16, rounded up (the slot it needs) */
extern const unsigned char mvc_ovl_gkind[];      /* slot kind of each group: 0 region (low work RAM), 1 window (cart), 2 either */
#ifdef OVL_NHOT
/* lane tick6 (RUNTIME 71): fast overlay slots. Slot kind 3 sits in high RAM (this array): each hot window group (the ids of OVL_HOT, from build.py --ovl-hot-groups) has a slot of its own there, OVL_HOTS0 + its place in
   the list, and runs from it instead of from the cart window, where each 16 byte line of code costs 80 clocks against 7 (MODELLED-YMIR: 15 to 30 thousand master cycles a vblank in k01 and h1). A hot group is only ever
   loaded into its own slot (so no hot group takes another's place and none can be swapped in and out of a shared pool); every other group never uses a kind 3 slot. The loader reads whole sectors into a slot: build.py
   sizes each slot to the group's file rounded up to 2 KB, and the buffer has 2 KB of slack. */
/* lane palon: the 2 KB of slack this buffer had are gone. The loader (sat_gfx.c ovl_poll) reads secs = ceil(file bytes / 2048) sectors and refuses a group whose file is larger than the slot (nb > sat_ovl_cap); build.py makes every hot slot a whole number of sectors
   at least as large as the group's `need` (>= its file bytes), and no other group is loaded into a kind 3 slot, so a read never passes the end of the slot. */
u8 sat_ovl_hot[OVL_HOTBYTES] __attribute__((aligned(16), section(".hwbss")));
static const u16 ovl_hot_g[OVL_NHOT] = OVL_HOT;
u8 sat_ovl_hot_on = 1;      /* run time switch (A/B runs, mvy.py --poke): 0 = hot groups use the window slots like any group */
static u32 ovl_hot_slot(u32 g) { u32 i; for (i = 0; i < OVL_NHOT; i++) if (ovl_hot_g[i] == g) return OVL_HOTS0 + i; return 0xffu; }
#endif
#ifdef SAT_RGNALLOC
static u32 ovl_ssz[OVL_NS_] = OVL_SSZ, ovl_sbase[OVL_NS_] = OVL_SBASE;     /* the region entries (and the extra ones) are the place and size of the group they hold (rx_pick); rx_init reads the configured values before the first placement */
#else
#ifdef MVC_OVL_RUN
static const u32 ovl_ssz[OVL_NS_] = OVL_SSZ;
u32 ovl_sbase[OVL_NS_] = OVL_SBASE;      /* the slave points a cart slot at a group's own pages (ovl_run.h) */
#else
static const u32 ovl_ssz[OVL_NS_] = OVL_SSZ, ovl_sbase[OVL_NS_] = OVL_SBASE;
#endif
#endif
static const u8 ovl_skind[OVL_NS_] = OVL_SKIND;
typedef struct { u32 clock, calls, loads, evicts, fail, ticks, maxticks, maxdepth, depth, pre, demand, pticks; } SatOvl;
SatOvl sat_ovl;
u16 sat_ovl_res[OVL_NS_] = { [0 ... OVL_NS_ - 1] = 0xffffu };
u32 sat_ovl_used[OVL_NS_];
volatile u32 sat_ovl_opxa;                      /* slave -> master: address of the loaded group's own range list, 0 none */
static u8 ovl_act[TASKS + 2][OVL_NS_], ovl_dep[TASKS + 2];
#ifdef SAT_OVLCHAIN
static u16 ovl_chain[TASKS + 2][24];       /* lane loadfin diagnostic (fatal 0xea): the function index (mvc_ovl_fn) of each nested call of a context, dumped at the fault */
u32 sat_ovlchain_hdr[4], sat_ovlchain_k[24], sat_ovlchain_dep[16], sat_ovlchain_act[16], sat_ovlchain_act2[24];
#endif
#ifndef OVL_MAXDEPTH
#define OVL_MAXDEPTH 12
#endif
#ifndef OVL_LOGN
#define OVL_LOGN 256
#endif
u32 sat_ovl_log[OVL_LOGN][4] __attribute__((section(".lwbss")));     /* per load: vblank, group | slot << 16 | 1 << 31 when it was a prefetch, evicted group (0xffff none), master ticks waited */
static u32 ovl_act_total(u32 s) { u32 c, t = 0; for (c = 0; c < TASKS + 2; c++) t += ovl_act[c][s]; return t; }
static void ovl_drop_task(int t) { u32 s; if (t < 0 || t >= TASKS) return; for (s = 0; s < OVL_NS_; s++) ovl_act[t][s] = 0; ovl_dep[t] = 0; }
#ifdef ROMDEMAND
static void rom_drain(void);
static u32 rom_busy(void);
#endif
static u32 ovl_pend = 0xffffu, ovl_pend_s, ovl_pend_t, ovl_pend_ev;     /* a prefetch in flight: group, slot, tick it was issued */
/* the slot for group g: a free one that is big enough (the smallest of them), else the least recently used idle one that is big enough; 0xff none */
#ifdef OVL_MATCH
extern const unsigned short mvc_ovl_chg[2][32];
static u8 oc_pk[4]; static u32 oc_stable, oc_evn;     /* oc_evn: blocking preloads that evicted another group since the picks last changed (at most OC_EVMAX: the picked groups and the mode group of the select screen must not take each other's slot again and again) */
#define OC_EVMAX 8u
/* 1 when group g is the code of one of the four picked fighters: a demand load takes another slot first, so a fight does not swap a fighter out for a rarely called group */
#ifdef SAT_RX_CART
static inline __attribute__((always_inline))      /* inlined only with the placement code in the cart (rx_w, -DSAT_RX_CART): it gets its own copy and the high RAM code does not grow by an outlined one; production keeps the outlined form (lane disc3: byte identity with main) */
#else
static
#endif
u32 ovl_picked(u32 g)
{
    u32 c, q, j;
    if (g == 0xffffu) return 0;
    for (j = 0; j < 4; j++) { c = oc_pk[j]; if (c >= 2u && c < 64u && !(c & 1u)) { for (q = 0; q < 2u; q++) if (mvc_ovl_chg[q][c >> 1] == g) return 1;
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
        if (mvc_ovl_hotg[c >> 1] == g) return 1;
#endif
    } }
    return 0;
}
#define OVL_PINKEY(s) (ovl_picked(sat_ovl_res[s]) ? 0x40000000u : 0u)
#else
#define OVL_PINKEY(s) 0u
#endif
/* lane fit2 (RUNTIME 52): which slot a demand load evicts: a picked fighter's slot last, then (only with -DOVL_HITS, an experiment) the least called slot, then the least recently used. The call count order was measured on the 1P boss run and
   made it worse (2,549 loads against 1,305 to IRQ 14,000, HOST), so the default is plain LRU. */
#ifdef OVL_HITS
static u32 ovl_hits[OVL_NS_];
#define OVL_HIT_OF(s) ovl_hits[s]
#else
#define OVL_HIT_OF(s) 0u
#endif
static u32 ovl_pick1(u32 g)
{
    u32 s, v = 0xffu, bt = 0xffffffffu, bh = 0, bp = 0, fsz = 0xffffffffu, need = (u32)mvc_ovl_gneed16[g] * 16u, k = mvc_ovl_gkind[g];
    for (s = 0; s < OVL_NS_; s++) {
#ifdef OVL_NHOT
#ifdef OVL_HOTPOOL
        if (ovl_skind[s] == 3u && (k != 3u || s < OVL_HOTP0)) continue;      /* kind 3: a static hot group's own slot is chosen by ovl_pick; the pool slots take the hot groups of the picked fighters (lane place 107) */
#else
        if (ovl_skind[s] == 3u) continue;      /* kind 3: only the group the slot belongs to (ovl_pick) */
#endif
#endif
        if (ovl_ssz[s] < need || (k != 2u && ovl_skind[s] != k)) continue;
#ifdef SAT_RGNALLOC
        if (sat_rx_on && k != 0u && ovl_skind[s] == 0u) continue;      /* lane disc2: the region slots belong to the placed groups (rx_pick) */
#endif
        if (sat_ovl_res[s] == 0xffffu) { if (ovl_ssz[s] < fsz) { fsz = ovl_ssz[s]; v = s; } }
        else if (fsz == 0xffffffffu && !ovl_act_total(s)) {
            u32 pn = OVL_PINKEY(s) ? 1u : 0u, h = OVL_HIT_OF(s);
            if (v == 0xffu || pn < bp || (pn == bp && (h < bh || (h == bh && sat_ovl_used[s] < bt)))) { bp = pn; bh = h; bt = sat_ovl_used[s]; v = s; }
        }
    }
    return v;
}
#ifdef SAT_RGNALLOC
/* lane disc2 (docs/notes/lanes/93-disc2.md): placed region groups. The region slots are one area (low RAM, contiguous: checked once in rx_init, else the old slots stay). A group of kind 0 takes the cheapest place of the area, a 16 byte aligned run of its own
   size (gneed16 * 16): candidates start at the area start, at the end of every resident group and flush against the start of every resident group; groups the run overlaps are evicted (never one that has a call on a stack); the cost of an evicted group is
   4 + 60 * 2048 / (age + 2048), times 16 for the group of a picked fighter (the old rule: a picked fighter's place last, else the least recently used). A free slot number (the four region ones and OVL_RXN more) is given the place and the size. Old fixed slots:
   a group always had a slot of its own size class and two small groups could not share one. The slave relocates a group to any base (the footer positions get (base - OVL_LINK1) added), so any place works. A cached OPX range of a slot number is dropped when the
   number is given a place (sat_cache_ver, opx_c): the same number can name another base. */
#ifdef SAT_RX_CART
#define RX_COLD __attribute__((section(".cartcode"), noinline))      /* the placement code runs about 30 times a fight: cart (unread pages, with .cartin by the linker script of build.py), not high RAM */
#else
#define RX_COLD
#endif
static u32 rx_r0, rx_r1, rx_ev = 0xffffu;
static u8 rx_ids[OVL_NS_], rx_n, rx_ok;
u32 sat_rx[4];      /* 0 placed loads, 1 loads that evicted 2 or more groups, 2 loads with no place (fatal), 3 placed in a free gap (no eviction) */
static RX_COLD void rx_init(void)
{
    u32 s, n0 = 0, i;
    rx_ok = 2;
    for (s = 0; s < OVL_NSLOT; s++) if (ovl_skind[s] == 0u) rx_ids[n0++] = s;
    if (!n0) return;
    for (i = 0; i + 1 < n0; i++) if (ovl_sbase[rx_ids[i]] + ovl_ssz[rx_ids[i]] != ovl_sbase[rx_ids[i + 1]]) return;
    rx_r0 = ovl_sbase[rx_ids[0]]; rx_r1 = ovl_sbase[rx_ids[n0 - 1]] + ovl_ssz[rx_ids[n0 - 1]];
    for (i = 0; i < OVL_RXN; i++) { s = OVL_NSLOT + i; rx_ids[n0++] = s; ovl_sbase[s] = rx_r0; ovl_ssz[s] = 0; }
    rx_n = n0; rx_ok = 1;
}
static RX_COLD void rx_inval(u32 id)
{
#ifdef SAT_OPX_CACHE
    u32 sr = cache_lock(), i;
    sat_cache_ver++;
#ifdef SAT_OPX_V2
    for (i = 0; i < OPXC_SETS * 2u; i++) if (!(opx_c[i].w & 0x8000u) && ((opx_c[i].w >> 8) & 0x7fu) == id) opx_c[i].w &= 0xffffu;
#else
    for (i = 0; i < SAT_OPX_CACHE_N; i++) if (opx_c[i].s == id) opx_c[i].len = 0;
#endif
    cache_unlock(sr);
#else
    (void)id;
#endif
}
static RX_COLD u32 rx_w(u32 id)
{
    u32 age = sat_ovl.clock - sat_ovl_used[id], w = 4u + (60u * 2048u) / (age + 2048u);
#ifdef OVL_MATCH
    if (ovl_picked(sat_ovl_res[id])) w *= 16u;
#endif
    return w;
}
static RX_COLD u32 rx_pick(u32 g, u32 free_only)      /* a slot number with its place set, the groups in the way evicted (rx_ev the first of them); 0xff: no place (every candidate run has a call on a stack) */
{
    u32 need = (u32)mvc_ovl_gneed16[g] * 16u, cand[2 * OVL_NS_ + 2], nc = 0, c, i, j, best = 0xffffffffu, ba = 0, bm = 0, m, cost, ok, a, v = 0xffu;
    if (rx_r1 - rx_r0 < need) return 0xffu;
    cand[nc++] = rx_r0; cand[nc++] = rx_r1 - need;
    for (i = 0; i < rx_n; i++) {
        j = rx_ids[i]; if (sat_ovl_res[j] == 0xffffu) continue;
        cand[nc++] = ovl_sbase[j] + ovl_ssz[j];
        if (ovl_sbase[j] >= rx_r0 + need) cand[nc++] = ovl_sbase[j] - need;
    }
    for (c = 0; c < nc; c++) {
        a = cand[c];
        if (a < rx_r0 || a + need > rx_r1) continue;
        m = 0; cost = 0; ok = 1;
        for (i = 0; i < rx_n; i++) {
            u32 b, e;
            j = rx_ids[i]; if (sat_ovl_res[j] == 0xffffu) continue;
            b = ovl_sbase[j]; e = b + ovl_ssz[j];
            if (b < a + need && e > a) { if (ovl_act_total(j)) { ok = 0; break; } m |= 1u << i; cost += rx_w(j); }
        }
        if (!ok || (free_only && m)) continue;
        for (i = 0; i < rx_n; i++) { j = rx_ids[i]; if (sat_ovl_res[j] == 0xffffu || ((m >> i) & 1u)) break; }
        if (i == rx_n) continue;
        if (cost < best || (cost == best && a < ba)) { best = cost; ba = a; bm = m; }
    }
    if (best == 0xffffffffu) { if (!free_only) sat_rx[2]++; return 0xffu; }
    rx_ev = 0xffffu;
    for (i = 0; i < rx_n; i++) if ((bm >> i) & 1u) { j = rx_ids[i]; if (rx_ev == 0xffffu) rx_ev = sat_ovl_res[j]; else sat_ovl.evicts++; sat_ovl_res[j] = 0xffffu; rx_inval(j); }
    for (i = 0; i < rx_n; i++) { j = rx_ids[i]; if (sat_ovl_res[j] == 0xffffu) { v = j; break; } }
    ovl_sbase[v] = ba; ovl_ssz[v] = need; rx_inval(v);
    sat_rx[0]++; if (!bm) sat_rx[3]++; else if (bm & (bm - 1u)) sat_rx[1]++;
    return v;
}
#endif
#ifdef SAT_RGNALLOC
static RX_COLD u32 rx_try(u32 g, u32 free_only)      /* the placed place of a region group (0xff none), 0xfe: not a placed group (rx_init failed, or another kind): the caller goes on with the fixed slots */
{
    if (!sat_rx_on) { if (sat_rx_arm && RAMB[0x4105] >= 8u) sat_rx_on = 1; else return 0xfeu; }
    if (!rx_ok) rx_init();
    if (rx_ok == 1u && mvc_ovl_gkind[g] == 0u) return rx_pick(g, free_only);
    return 0xfeu;
}
#endif
static u32 ovl_pick(u32 g)
{
#ifdef SAT_RGNALLOC
    { u32 r = rx_try(g, 0); if (r != 0xfeu) return r; }
#endif
#ifdef OVL_NHOT
    if (sat_ovl_hot_on) { u32 hs = ovl_hot_slot(g); if (hs != 0xffu) return (sat_ovl_res[hs] == 0xffffu || !ovl_act_total(hs)) ? hs : ovl_pick1(g); }     /* a hot group's own slot (busy only if the group itself is being called: not then, it is the group) */
#endif
    return ovl_pick1(g);
}
#ifdef SAT_RGNALLOC
static u32 ovl_pick_free(u32 g) { u32 r = rx_try(g, 1); return r != 0xfeu ? r : ovl_pick(g); }     /* a preload that must not evict: only a free gap */
#define OVL_PICK_ASYNC(g) ovl_pick_free(g)
#else
#define OVL_PICK_ASYNC(g) ovl_pick(g)
#endif
static void ovl_issue(u32 g, u32 v)
{
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
    if (ovl_skind[v] == 3u) hot_flush();      /* a pool slot is about to change: no memo entry may name it */
#endif
    UNCACHED(sat_ovl_g) = g; UNCACHED(sat_ovl_dst) = ovl_sbase[v]; UNCACHED(sat_ovl_cap) = ovl_ssz[v]; UNCACHED(sat_ovl_ok) = 0; UNCACHED(sat_ovl_opxa) = 0; UNCACHED(sat_ovl_req) = 1;
}
static void ovl_finish(u32 g, u32 v, u32 ev, u32 t0, u32 pre)     /* the slave is done (req 2) */
{
    if (UNCACHED(sat_ovl_ok) != 1u) { sat_ovl.fail++; sat_fatal(0xe9, g | UNCACHED(sat_ovl_rd) << 16); }
    UNCACHED(sat_ovl_req) = 0;
    R8(0xfffffe92) = 0x11;            /* purge the cache: the slave wrote the slot behind it */
    sat_ovl_res[v] = (u16)g; sat_ovl_used[v] = ++sat_ovl.clock;
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
    if (ovl_skind[v] == 3u) { hot_flush(); sat_hot[1]++; if (!pre) sat_hot[3]++; }     /* the new copy is resident: the entries are made again on the next calls */
#endif
#ifndef OVL_NOPX
    sat_ovl_opx[v] = UNCACHED(sat_ovl_opxa);
#endif
    sat_ovl.loads++; if (ev != 0xffffu) sat_ovl.evicts++;
    if (pre) sat_ovl.pre++; else sat_ovl.demand++;
    sat_ovl.ticks += t0; if (t0 > sat_ovl.maxticks) sat_ovl.maxticks = t0;     /* free running timer ticks (frc, divided by 8 of the 28.6 MHz clock) the master waited */
#if OVL_LOGN == 64 || OVL_LOGN == 32
    __asm__ volatile ("nop");   /* 64 rows need a shorter test than 256: keeps the functions behind this one where the overlays call them (HOME lane) */
#endif
    if (sat_ovl.loads <= OVL_LOGN) { u32 *e = sat_ovl_log[sat_ovl.loads - 1]; e[0] = sat_dbg.vblanks; e[1] = g | v << 16 | (pre ? 0x80000000u : 0); e[2] = ev; e[3] = t0; }
}
static void ovl_pend_drain(void)    /* nothing else may use the handshake while a prefetch is in flight */
{
    u32 n = 0;
    if (ovl_pend == 0xffffu) return;
    while (UNCACHED(sat_ovl_req) != 2u) { if (++n > 0x20000000u) { sat_ovl.fail++; sat_fatal(0xe8, ovl_pend); } MVC_WAIT_PUMP(n); }
    LDG_WAIT_DONE(3, n);
    ovl_finish(ovl_pend, ovl_pend_s, ovl_pend_ev, 0, 1);
    ovl_pend = 0xffffu;
}
static u32 ovl_load(u32 g)
{
    u32 v, ev, n = 0, t0;
#if (defined(MVC_OVL_JOIN) && MVC_OVL_JOIN) || MVC_TITLE_OVERLAYS
    /* A demand can arrive before the next tick collects its own prefetch.
       Finish through the normal cache purge and publication path. */
    if (ovl_pend != 0xffffu && ovl_pend == g) {
        v = ovl_pend_s;
        ovl_pend_drain();
        if (v < OVL_NS_ && sat_ovl_res[v] == g) return v;
    }
#endif
    ovl_pend_drain();
#ifdef ROMDEMAND
    rom_drain();
#endif
    v = ovl_pick(g);
    if (v == 0xffu) { sat_ovl.fail++; sat_fatal(0xe7, g); }
    ev = sat_ovl_res[v];
#ifdef SAT_RGNALLOC
    if (rx_ok == 1u && mvc_ovl_gkind[g] == 0u) ev = rx_ev;
#endif
    sat_ovl_res[v] = 0xffffu;
#ifdef OVL_HITS
    { u32 q; for (q = 0; q < OVL_NS_; q++) if (q != v && ovl_hits[q]) ovl_hits[q]--; ovl_hits[v] = 0; }
#endif
    FLOG(3, g);
    ovl_issue(g, v);
    PACE_STALL();
    t0 = R16(0xfffffe12u);
    while (UNCACHED(sat_ovl_req) != 2u) { if (++n > 0x20000000u) { sat_ovl.fail++; sat_fatal(0xe8, g); } MVC_WAIT_PUMP(n); }
    LDG_WAIT_DONE(2, n);
    t0 = (u16)(R16(0xfffffe12u) - t0);
    ovl_finish(g, v, ev, t0, 0);
    return v;
}
#ifdef OVL_NG
static u8 ovl_gs[OVL_NG];
#endif
#ifndef SAT_OVLTAIL_OFF
/* lane loadfin (RUNTIME 76): tail calls through overlay thunks no longer keep a frame each. The group's function is called through mvc_ovl_callit, whose return address is mvc_ovl_callit_ret. A function that ends in a jump to another overlay function (the lifter's tail call, the thunk is a jmp: PR is unchanged) enters
   mvc_ovl_call with PR = mvc_ovl_callit_ret: it only leaves the function to call (ovl_tail) and returns to the dispatcher that called it, which settles the counts of the finished function and calls the next one at the same depth. Image y_1p stopped with fatal 0xea (13 nested calls) in a polling loop of two
   adjacent 68000 routines (0x5386e in group 9, 0x53876 in group 174) that call each other once an iteration: a frame an iteration, for as long as the CPU waits. */
__asm__(".text\n"
        ".align 2\n"
        ".global _mvc_ovl_callit\n"
        "_mvc_ovl_callit:\n"
        "\tsts.l pr,@-r15\n"
        "\tjsr @r4\n"
        "\tnop\n"
        ".global _mvc_ovl_callit_ret\n"
        "_mvc_ovl_callit_ret:\n"
        "\tlds.l @r15+,pr\n"
        "\trts\n"
        "\tnop\n");
extern void mvc_ovl_callit(void *fn);
extern char mvc_ovl_callit_ret[];
static u16 ovl_tail[TASKS + 2];
u32 sat_ovl_tails;      /* tail calls turned into a jump of the dispatcher */
#endif
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
static u32 hot_fill(u32 k, u32 ix, u32 tg, u32 *g, u32 *off)     /* 1: the hot copy of function k is resident, the memo entry names it (stored here, inside the critical section, so a flush cannot be overtaken) */
{
    u32 h = hot_find(k), s, sr, r = 0;
    if (h == 0xffffffffu) return 0;
    sr = crit_in();
    for (s = OVL_HOTP0; s < OVL_HOTP0 + OVL_HOTPOOL; s++)
        if (sat_ovl_res[s] == mvc_hot_g[h]) { *g = mvc_hot_g[h]; *off = mvc_hot_off[h] + SAT_HOT_BREAK; ovl_memo[ix] = tg << OVL_MEMO_TSH | *g << 16 | *off; sat_hot[0]++; r = 1; break; }
    crit_out(sr);
    return r;
}
#ifdef SAT_OVL_CHECK
static u32 hot_is(u32 k, u32 g, u32 off) { u32 h = hot_find(k); return h != 0xffffffffu && mvc_hot_g[h] == g && (u32)mvc_hot_off[h] + SAT_HOT_BREAK == off; }
#endif
#endif
void mvc_ovl_call(u32 k)
{
    u32 g, off, sr, s;
    int ctx = in_irq ? TASKS : (cur < 0 ? TASKS + 1 : cur);
#ifndef SAT_OVLTAIL_OFF
    if (__builtin_return_address(0) == (void *)mvc_ovl_callit_ret) { ovl_tail[ctx] = (u16)(k + 1u); sat_ovl_tails++; return; }
    for (;;) {
#endif
#ifdef OVL_MEMO
#ifndef SAT_OVL_CHECK
#define SAT_OVL_BREAK_V 0u
#else
#define SAT_OVL_BREAK_V SAT_OVL_BREAK
#endif
    { u32 ix = OVL_MEMO_IX(k), e = ovl_memo[ix], tg = (k >> 8) + 1u;
      if ((e >> OVL_MEMO_TSH) == tg) { g = (e >> 16) & (OVL_MEMO_GMAX - 1u); off = e & 0xffffu; }
      else {
          g = OVL_FN_G(k); off = OVL_FN_OFF(k);
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
          if (sat_hot_arm && tg < OVL_MEMO_TMAX && hot_fill(k, ix, tg, &g, &off)) goto memo_done;     /* the fighter's hot copy is resident: the entry was stored (inside the critical section) */
#endif
          if (g < OVL_MEMO_GMAX && tg < OVL_MEMO_TMAX && off < 65536u) ovl_memo[ix] = tg << OVL_MEMO_TSH | g << 16 | (off ^ SAT_OVL_BREAK_V);
      }
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
      memo_done:;
#endif
#ifdef SAT_OVL_CHECK
      sat_ovl_chk[0]++; if ((e >> OVL_MEMO_TSH) == tg) sat_ovl_chk[1]++;
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
      if ((g != OVL_FN_G(k) || off != OVL_FN_OFF(k)) && !hot_is(k, g, off)) { sat_ovl_chk[2]++; sat_fatal(0xee, k | 1u << 16); }
#else
      if (g != OVL_FN_G(k) || off != OVL_FN_OFF(k)) { sat_ovl_chk[2]++; sat_fatal(0xee, k | 1u << 16); }
#endif
#endif
    }
#else
    g = OVL_FN_G(k); off = OVL_FN_OFF(k);
#endif
#ifdef SAT_BENCH
    BN_OG(g);
#endif
    sr = crit_in();
#ifdef OVL_NG
    /* lane mastercpu (RUNTIME 70.6): the slot a group was last found in, checked against sat_ovl_res (a slot that holds another group, or none, fails the check and the search runs as before): same slot as the search gives, as a group is in one slot at a time */
    s = ovl_gs[g];
#ifdef SAT_CACHE_CHECK
    if (s < OVL_NS_ && sat_ovl_res[s] == g) { u32 q; for (q = 0; q < OVL_NS_; q++) if (sat_ovl_res[q] == g) break; sat_cache_chk[8]++; if (q != s) sat_cache_chk[9]++; }
#endif
#ifdef SAT_OVL_CHECK
    if (s < OVL_NS_ && sat_ovl_res[s] == g) { u32 q; for (q = 0; q < OVL_NS_; q++) if (sat_ovl_res[q] == g) break; if (q != s) { sat_ovl_chk[3]++; sat_fatal(0xee, k | 2u << 16); } }
#endif
    if (s >= OVL_NS_ || sat_ovl_res[s] != g) {
        for (s = 0; s < OVL_NS_; s++) if (sat_ovl_res[s] == g) break;
        if (s == OVL_NS_) s = ovl_load(g);
        ovl_gs[g] = (u8)s;
    }
#else
    for (s = 0; s < OVL_NS_; s++) if (sat_ovl_res[s] == g) break;
    if (s == OVL_NS_) s = ovl_load(g);
#endif
    sat_ovl_used[s] = ++sat_ovl.clock; sat_ovl.calls++;
#ifdef OVL_HITS
    if (ovl_hits[s] < 0xfffffu) ovl_hits[s]++;
#endif
    ovl_act[ctx][s]++;
    if (++sat_ovl.depth > sat_ovl.maxdepth) sat_ovl.maxdepth = sat_ovl.depth;
#ifdef SAT_OVLCHAIN
    if (ovl_dep[ctx] < 24u) ovl_chain[ctx][ovl_dep[ctx]] = (u16)k;
    if (ovl_dep[ctx] + 1u > OVL_MAXDEPTH) { u32 q, r; sat_ovlchain_hdr[0] = (u32)ctx; sat_ovlchain_hdr[1] = ovl_dep[ctx] + 1u; sat_ovlchain_hdr[2] = sat_dbg.vblanks; for (q = 0; q < 24u; q++) sat_ovlchain_k[q] = ovl_chain[ctx][q]; for (q = 0; q < TASKS + 2 && q < 16u; q++) sat_ovlchain_dep[q] = ovl_dep[q]; for (q = 0; q < OVL_NS_; q++) sat_ovlchain_act[q] = ovl_act_total(q); for (r = 0; r < 24u; r++) sat_ovlchain_act2[r] = r < OVL_NS_ ? ovl_act[ctx][r] : 0; }
#endif
    if (++ovl_dep[ctx] > OVL_MAXDEPTH) { sat_ovl.fail++; sat_fatal(0xea, sat_ovl.depth); }   /* a loop of tail calls through overlay thunks keeps one frame each: stop before the 2 KB task stack runs out */
    crit_out(sr);
#ifndef SAT_OVLTAIL_OFF
    ovl_tail[ctx] = 0;
    mvc_ovl_callit((void *)(ovl_sbase[s] + off));
#else
    ((void (*)(void))(ovl_sbase[s] + off))();
#endif
    sr = crit_in();
    if (ovl_act[ctx][s]) { ovl_act[ctx][s]--; sat_ovl.depth--; if (ovl_dep[ctx]) ovl_dep[ctx]--; }     /* 0: the task was ended or restarted inside the function and its counts dropped */
    crit_out(sr);
#ifndef SAT_OVLTAIL_OFF
    if (!ovl_tail[ctx]) break;
    k = (u32)ovl_tail[ctx] - 1u; ovl_tail[ctx] = 0;
    }
#endif
}
/* lane preload (RUNTIME 67): the picks that are final now, for the ROM piece prefetch and the code group preload (sel_final.h; the slave's planner has its own copy of the two flags) */
#define SEL_FINAL_DEFINE
#include "sel_final.h"
static u8 sel_lo[2], sel_cage;
static u32 sel_cage_gf;
#ifdef SAT_PICK_OLD      /* the rule of main before this lane (A/B builds): from the card on or after 180 still frames, the raw words, P2's stale ones included. who: 0 code groups, 1 ROM pieces */
static u8 so_prev[2][4]; static u32 so_stable[2];
static u32 sel_picks(u32 mode, const u8 *raw, u8 *fin, u32 who)
{
    u32 j, same = 1, ok, card = RAMB[0x4160];
    for (j = 0; j < 4; j++) { if (raw[j] != so_prev[who][j]) { so_prev[who][j] = raw[j]; same = 0; } }
    so_stable[who] = same ? so_stable[who] + 1 : 0;
    ok = mode >= 8 || (mode == 4 && (card != 0 || so_stable[who] >= 180u));
    if (ok && raw[0] >= 0x40u && raw[1] >= 0x40u) ok = 0;
    for (j = 0; j < 4; j++) fin[j] = ok ? raw[j] : 0xffu;
    return ok ? 4 : 0;
}
#else
#if MVC_KEEP_BLOBS
/* one block of 28 bytes, so that low RAM grows by one step of 16 only: the blobs in the arena (offset >> 6, entry), how many, how many of them were kept; game frames since a second pick is on the cursor */
static struct { u16 ab[8]; u8 ae[8], an, held, lk; } glk __attribute__((section(".lwbss"), aligned(4)));
#define gl_ab glk.ab
#define gl_ae glk.ae
#define gl_an glk.an
#define gl_held glk.held
#define sel_lk glk.lk
/* a player who joins chooses under a standing card, and sel_final takes the cursor for his picks. Here his first pick counts 20 game frames after the second cursor opened (so long the program reads no pads), the second at its confirm; until then the team he began with stays */
__attribute__((section(".blk_k"), noinline)) static u32 sel_late(const u8 *raw, u8 *fin, u32 n)
{
    u32 s = RAMB[0x41b0], p = 2;
    if (s - 1u >= 3u) { s = RAMB[0x4180]; p = 0; }
    if (s - 1u < 3u) {
        if (sel_lo[0] < 2u) { sel_lo[0] = fin[p]; sel_lo[1] = fin[p + 1]; }
        if (s != 3u || sel_lk < 20u) fin[p] = sel_lo[0];
        fin[p + 1] = sel_lo[1];
    }
    (void)raw;
    return n;
}
__attribute__((section(".blk_k"), noinline))      /* .text is full */
#endif
static u32 sel_picks(u32 mode, const u8 *raw, u8 *fin, u32 who)
{
    u32 card = RAMB[0x4160];
    if (who) {     /* once a vblank: the ROM tick counts. Lane loadfin (RUNTIME 74): in game frames, not vblanks: a held vblank is not a game frame, and the CPU team is written 4 or 5 game frames after the card comes up (k01: picks 14, 4 at the card, 28, 10 a few frames later; the hold counted its own vblanks and took the first as final) */
#ifdef MVC_UPD_CLOCK      /* HOME: updates that have ended (mvc_home_tick, the only writer), the same clock as the slave's snapshot (sat_gfx.c); 0x448a counts interrupts */
        extern volatile u8 mvc_upd[]; u32 gf = mvc_upd[1];      /* its low byte is enough: only "has it changed since the last vblank" is asked. The full word costs 4 bytes more */
#else
        u32 gf = *(const u16 *)(RAMB + 0x448a);
#endif
        if (mode == 4 && card) { if (gf != sel_cage_gf) {
            sel_cage_gf = gf; if (sel_cage < 255) sel_cage++;
#if MVC_KEEP_BLOBS
            if (RAMB[0x4180] != 3u && RAMB[0x41b0] != 3u) sel_lk = 0; else if (sel_lk < 255u) sel_lk++;
#endif
        } } else { sel_cage = 0; sel_cage_gf = gf; }
    }
#if MVC_KEEP_TEAM      /* lane art, off by default: the old team stays loaded while a player who joined chooses (sat_gfx.c, sel_keep) */
    extern unsigned int sel_keep(unsigned int, unsigned int, unsigned int, unsigned int, unsigned int, unsigned char *, const unsigned char *, unsigned char *);
    return sel_keep(mode, card, RAMB[0x4180], RAMB[0x41b0], sel_cage, sel_lo, raw, fin);
#elif MVC_KEEP_BLOBS
    { u32 n = sel_final(mode, card, RAMB[0x4180], RAMB[0x41b0], sel_cage, sel_lo, raw, fin); return mode == 4 && card && sel_cage >= SEL_CAGE_N ? sel_late(raw, fin, n) : n; }
#else
    return sel_final(mode, card, RAMB[0x4180], RAMB[0x41b0], sel_cage, sel_lo, raw, fin);
#endif
}
#endif
#ifdef OVL_MATCH
/* Per match code (lane matchcode, RUNTIME.md section 45): the picked fighters' code groups (the character's own code, tools/build/matchgroups.py) are loaded into the region while the select and
   VS screens are up, so a fight never loads code. Called every vblank next to mvc_rom_tick. A character's group list is mvc_ovl_chg[part][code >> 1] (0xffff none). Groups are issued one at a time
   (the handshake is shared with the ROM prefetch), the biggest first, only when the slave has no request open; the evicted group is dropped at issue time, so a call into it meanwhile loads it again
   (the demand path drains the prefetch first). */
#ifdef OVM_LISTS
/* ---- lane align2 (RUNTIME 73): the window groups of the match, loaded while the select screen and the VS card are up ----
   tools/pages/ovlmatch.py makes a list of the shared (window) groups a fight calls for the common set, each fighter and each stage (host fight dumps; ovm_lt[entity] = {offset, count} into ovm_ll). The match's lists are
   loaded one group at a time (the handshake is shared with the ROM reads) into an empty window slot, else into the least recently used idle slot whose group is not on the match's lists; the VS card hold waits for them.
   sat_ldg[28] groups loaded, [29] groups of the lists without a slot, [30] lists done. */
#include "ovl_match.h"
static u32 ovm_mask[8], ovm_sig = 0xffffffffu, ovm_done = 1;
static u32 ovm_ents(u32 *e)       /* the five lists of the match (common, four fighters, stage) and a signature of them */
{
    u32 j, n = 0, sg = 0, sid = RAMB[0x4113], mode = RAMB[0x4105];
    e[n++] = 63u;
    for (j = 0; j < 4; j++) { u32 c = oc_pk[j]; if (c >= 2u && c < 64u && !(c & 1u)) e[n++] = c; }
    if (sid < 10u && (mode >= 8u || (mode == 4u && RAMB[0x4160] && (sid != 0u || oc_stable >= 100u)))) e[n++] = 48u + sid;
    for (j = 0; j < n; j++) sg = sg * 67u + e[j] + 1u;
    return sg * 8u + n;
}
static u32 ovm_step(void)       /* 1 when a group was issued, 0 when the lists are done; called with the handshake free */
{
    u32 e[6], n, sg = ovm_ents(e), i, k, s;
    n = sg & 7u;
    if (sg != ovm_sig) {
        ovm_sig = sg; ovm_done = 0;
        for (i = 0; i < 8; i++) ovm_mask[i] = 0;
        for (i = 0; i < n; i++) for (k = 0; k < ovm_lt[e[i]][1]; k++) { u32 g = ovm_ll[ovm_lt[e[i]][0] + k]; ovm_mask[g >> 5] |= 1u << (g & 31); }
    }
    if (ovm_done) return 0;
    for (i = 0; i < n; i++) {
        for (k = 0; k < ovm_lt[e[i]][1]; k++) {
            u32 g = ovm_ll[ovm_lt[e[i]][0] + k], v = 0xffu, bt = 0xffffffffu, need = (u32)mvc_ovl_gneed16[g] * 16u, fsz = 0xffffffffu;
            if (g >= mvc_ovl_ng) continue;
            for (s = 0; s < OVL_NS_; s++) if (sat_ovl_res[s] == g) break;
            if (s < OVL_NS_) { sat_ovl_used[s] = ++sat_ovl.clock; continue; }
            for (s = 0; s < OVL_NS_; s++) {
                if (ovl_ssz[s] < need || ovl_skind[s] != 1u) continue;
                if (sat_ovl_res[s] == 0xffffu) { if (ovl_ssz[s] < fsz) { fsz = ovl_ssz[s]; v = s; } }
                else if (fsz == 0xffffffffu && !ovl_act_total(s) && !((ovm_mask[sat_ovl_res[s] >> 5] >> (sat_ovl_res[s] & 31)) & 1u) && sat_ovl_used[s] < bt) { bt = sat_ovl_used[s]; v = s; }
            }
            if (v == 0xffu) { sat_ldg[29]++; continue; }
            ovl_pend = g; ovl_pend_s = v; ovl_pend_t = R16(0xfffffe12u); ovl_pend_ev = sat_ovl_res[v];
            sat_ovl_res[v] = 0xffffu;
            ovl_issue(g, v); sat_ldg[28]++;
            return 1;
        }
    }
    ovm_done = 1; sat_ldg[30]++;
    return 0;
}
static u32 ovm_busy(void) { return !ovm_done; }
#endif
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
/* lane place (107): the hot groups of the picked fighters, one at a time, after every fighter's own groups are in (the handshake is free, the ROM prefetch is not in flight). A pool slot that holds the group of a fighter that is no longer
   picked (the last match) is taken first; the group is issued like a preload, collected by the next tick. 1 when a group was issued. Called with the critical section taken. */
static u32 hot_step(void)
{
    u32 j, s, id, h, v, i;
    for (j = 0; j < 4; j++) {
        id = oc_pk[j];
        if (id < 2u || id >= 64u || (id & 1u)) continue;
        h = mvc_ovl_hotg[id >> 1];
        if (h == 0xffffu) continue;
        for (s = OVL_HOTP0; s < OVL_HOTP0 + OVL_HOTPOOL; s++) if (sat_ovl_res[s] == h) break;
        if (s < OVL_HOTP0 + OVL_HOTPOOL) { sat_ovl_used[s] = ++sat_ovl.clock; continue; }
        v = ovl_pick1(h);       /* an empty pool slot, else the least recently used idle one, a slot of a picked fighter last */
        if (v == 0xffu) continue;
        if (sat_ovl_res[v] != 0xffffu && ovl_picked(sat_ovl_res[v])) continue;      /* never swap a picked fighter's copy out (the pool has a slot for each of the four) */
        i = sat_ovl_res[v];
        ovl_pend = h; ovl_pend_s = v; ovl_pend_t = R16(0xfffffe12u); ovl_pend_ev = i;
        sat_ovl_res[v] = 0xffffu;
        ovl_issue(h, v); sat_hot[4]++;
        return 1;
    }
    return 0;
}
#endif
#if MVC_INTRO_OVERLAY
#include "intro_overlay.h"
#endif
void mvc_ovl_tick(void)
{
    u32 mode = RAMB[0x4105], j, p, same = 1, ok, s, bg = 0xffffu, bn = 0, sr;
    u8 fin[4], raw[4];
    for (j = 0; j < 4; j++) raw[j] = RAMB[0x40b1 + 2 * j];
    ok = sel_picks(mode, raw, fin, 0) != 0;      /* lane preload: a pick counts at its confirm (sel_final.h), not after 180 still frames */
    for (j = 0; j < 4; j++) { u8 id = fin[j]; if (id != oc_pk[j]) { oc_pk[j] = id; same = 0; oc_evn = 0; } }
    oc_stable = same ? oc_stable + 1 : 0;
    sr = crit_in();
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
    if (hot_seen != sat_hot_arm) { hot_seen = sat_hot_arm; hot_flush(); }      /* the run time arm changed: the next calls make their memo entries again */
#endif
    if (ovl_pend != 0xffffu) {      /* collect a prefetch when the slave is done, never wait here */
        if (UNCACHED(sat_ovl_req) == 2u) { ovl_finish(ovl_pend, ovl_pend_s, ovl_pend_ev, (u32)((u16)(R16(0xfffffe12u) - ovl_pend_t)), 1); ovl_pend = 0xffffu; }
        crit_out(sr);
        return;
    }
    if (!ok) { crit_out(sr); return; }
    /* no release of the groups of earlier picks: a slot is overwritten only by the demand path (ovl_pick takes a slot of a fighter that is not picked first). Releasing a slot and loading into it at once crashed Yaba runs right after the preload was issued. */
    for (j = 0; j < 4; j++) {
        u32 id = oc_pk[j];
        if (id < 2u || id >= 64u || (id & 1u)) continue;
        for (p = 0; p < 2; p++) {
            u32 g = mvc_ovl_chg[p][id >> 1], need;
            if (g == 0xffffu) continue;
            for (s = 0; s < OVL_NS_; s++) if (sat_ovl_res[s] == g) break;
            if (s < OVL_NS_) { sat_ovl_used[s] = ++sat_ovl.clock; continue; }     /* resident: keep it fresh */
            need = mvc_ovl_gneed16[g];
            if (need > bn) { bn = need; bg = g; }
        }
    }
#ifdef ROMDEMAND
    if (bg != 0xffffu && UNCACHED(sat_ovl_req) && rom_busy()) rom_drain();     /* the ROM piece prefetch of the picked fighters keeps the handshake busy for hundreds of vblanks: the fighters' code goes first, the one piece in flight is collected now */
#endif
    if (bg != 0xffffu && !UNCACHED(sat_ovl_req)) {
        u32 v = OVL_PICK_ASYNC(bg);
#if MVC_INTRO_OVERLAY
        if (mvc_intro_admit(mode, bg, v)) { /* issued */ } else
#endif
        if (v != 0xffu && sat_ovl_res[v] == 0xffffu) {      /* an asynchronous preload takes only an empty slot: two fighters that fit the same slot must not evict each other every tick */
            ovl_pend = bg; ovl_pend_s = v; ovl_pend_t = R16(0xfffffe12u); ovl_pend_ev = sat_ovl_res[v];
            sat_ovl_res[v] = 0xffffu;
            ovl_issue(bg, v);
        }
#ifdef OVL_EVICT_PRELOAD      /* off by default: on the 24 short routes it halves nothing (HOST: 660 loads against 342, in fight fighter loads 50 to 33, RUNTIME 52.4) */
        else if (v != 0xffu && (mode >= 8 || (mode == 4 && RAMB[0x4160] != 0)) && oc_evn < OC_EVMAX && !ovl_picked(sat_ovl_res[v])) {
            /* lane fit2 (RUNTIME 52): no empty slot (the title and select groups of the last screens hold two). Once the VS card is up (or the fight has begun), a slot whose group is not one of the picked fighters' and has no
               call on any stack (ovl_pick checks both) is taken by a blocking load, the way a demand load takes it: the master waits for the slave inside this call, so no code runs while the slot is rewritten. The asynchronous
               release of earlier versions did not check for calls on the stacks: a fighter's tasks sleep inside the group's functions for the whole fight, and a rewritten slot under them ends in a jump to nowhere (E3). */
            oc_evn++; ovl_load(bg); sat_ovl.demand--; sat_ovl.pre++;
        }
#endif
    }
#ifdef OVM_LISTS
    if (bg == 0xffffu && !UNCACHED(sat_ovl_req)
#ifdef ROMDEMAND
        && !rom_busy()
#endif
        ) ovm_step();     /* the fighters' own code is in: the window groups of the match's lists */
#endif
#if defined(SAT_HOTSET) && defined(OVL_HOTPOOL)
    if (bg == 0xffffu && !UNCACHED(sat_ovl_req)
#ifdef ROMDEMAND
        && !rom_busy()
#endif
        ) hot_step();     /* the fighters' own code is in: their hot copies go to the high RAM pool */
#endif
    crit_out(sr);
}
#endif
#endif

#ifdef ROMDEMAND
/* ---- demand loaded program ROM pieces (lane permatch; tools/build/matchpack.py, docs/notes/RUNTIME.md section 31) ----
   The resident pack (rompack_base, ROMPG) holds only the core granules. A read of any other granule (lifter macro mvc_rfp) calls mvc_romz: the 4 KB piece comes from ROMD.BIN (piece p at sector 3 p: 4096
   bytes, then its 64 byte tail in the third sector) into one of ROMD_N frames of 4160 bytes in the cart (ROMD_BASE) and ROMPG[p] points at it; sat_romc[p] = 1 says the frame holds the whole piece.
   First in first out; a demand load never evicts one of the last 8 frames loaded. mvc_rom_tick (every vblank) prefetches the lists of the four picked fighters (rom_lists.h), one piece per tick, only into free
   frames: the eviction is done by the master alone, which is the only one that reads ROMPG and sat_romc, so no cached copy of them is ever stale. The slave only reads the disc (sat_gfx.c rom_poll). */
#include "rom_cfg.h"
#include "rom_lists.h"
#ifdef ROMGRAN
#include "rom_gdir.h"
#endif
u8 sat_romc[1024];
u32 sat_romd[16];       /* 0 loads, 1 demand loads, 2 prefetch loads, 3 evicts, 4 failures, 5 ticks waited, 6 max ticks of one load, 7 prefetch runs, 8 pieces listed, 9 max resident, 10 skipped (disc busy), 11 hold */
#ifdef SAT_RLOG_OFF     /* lane palon: -DSAT_RLOG_OFF drops this diagnostic log (2,052 bytes of high RAM; nothing in tools reads it any more) from the recipe images: the room for the palette marks beside the benchmark switch and the hot slots */
#define RLOG_NOTE(v) ((void)0)
#else
u32 sat_rlog[512], sat_rlog_n;     /* lane align: every ROM piece load, piece | pref << 10 | (mode >= 8) << 11 | vblank << 12 (first 512) */
#define RLOG_NOTE(v) do { if (sat_rlog_n < 512u) sat_rlog[sat_rlog_n++] = (v); } while (0)
#endif
u32 sat_romd_log[64][2];     /* first demand loads: vblank, piece | frame << 16 */
volatile u32 sat_rom_hold;   /* master -> slave: a prefetch is pending, do not start a new file */
volatile u32 sat_disc_busy;  /* slave -> master: a stage pack or a character file is open */
extern volatile u32 sat_load_idle;
#ifdef SAT_LOADIND
extern volatile u32 sat_loadind_frames, sat_loadind_closing;
#if defined(SAT_SOUND) && defined(SAT_LOADIND_EARLY_CLEAN)
volatile u32 sat_loadind_audio_tail;
#endif
int sat_gfx_loadind_release(void);
#endif
u32 mvc_ld_hold(void);
static u16 rf_p[ROMD_N]; static u32 rf_st[ROMD_N], rf_clk;
/* lane align (RUNTIME 69): the score of a frame for the demand load's victim: the cover (0 to 63) of the prefetched piece, 64 for a demand loaded piece (the game used it). A demand load takes the lowest score, the oldest among equals (first in first out, which threw out the hottest prefetched pieces first, was the rule before; -DSAT_EVICT_FIFO). */
static u8 rf_sc[ROMD_N]; static u32 rf_sc_pend;
/* lane master2 (RUNTIME 61.2): the frames were evicted first in first out, which throws out the hottest listed pieces first (the list is loaded hot first), and a demand for one of them follows at once.
   -DSAT_ROM_EVICT (not in the recipe) sat_rom_evict 1 (measured WORSE, RUNTIME 61.2: 320 demand loads against 49): a demand load takes the coldest frame instead: the prefetched piece with the highest list position, or a demand loaded piece (position 0xfffe), oldest first, never one of the last 8
   loaded. sat_rom_evict 2: as 1 but a demand loaded piece counts as hottest (position 0). sat_rom_evict 0 (default): first in first out as before. */
#ifdef SAT_ROM_EVICT      /* compiled out by default: measured worse, and its rank array costs 2 bytes a frame of high RAM (160 bytes at 80 frames) */
u8 sat_rom_evict = 0;
static u16 rf_rk[ROMD_N]; static u32 rf_rk_pend;
#endif
static inline u8 *rf_core(u32 p) { return rompack_base[p] == (-2147483647 - 1) ? ZEROPG : (u8 *)0x02400000u + rompack_base[p]; }
static volatile u32 rom_q_req;      /* lane e3b (RUNTIME 75): requests for the scheduler (mvc_rom_quiesce): 1 give the frames back, 2 clear the granule index and arena */
static u32 rf_pend = 0xffffu, rf_pend_p;     /* an asynchronous prefetch in flight: frame, piece */
static u32 rom_pick(u32 pref)
{
    u32 i, v = 0xffffu, best = 0xffffffffu;
    for (i = 0; i < ROMD_N; i++) {
        if (!rf_p[i]) { v = i; break; }
        if (!pref && rf_st[i] + (ROMD_N > 16 ? 8u : ROMD_N / 2u) <= rf_clk) {     /* never one of the last 8 loaded (lane align: with the 8 fallback frames of the granule recipe, the last 4: with 8 there was no victim, fatal 0xec) */
#ifdef SAT_ROM_EVICT
            u32 key = sat_rom_evict ? ((u32)(0xffffu - rf_rk[i]) << 16) | (rf_st[i] >> 0 & 0xffffu) : rf_st[i];     /* smallest key goes: highest position, then oldest */
#else
#ifdef SAT_EVICT_FIFO
            u32 key = rf_st[i];
#else
            u32 key = ((u32)rf_sc[i] << 24) | (rf_st[i] & 0xffffffu);     /* smallest key goes: lowest score, then oldest */
#endif
#endif
            if (key < best) { best = key; v = i; }
        }
    }
    return v;
}
static void rom_issue(u32 p, u32 v)
{
    UNCACHED(sat_ovl_g) = 0x8000u | p; UNCACHED(sat_ovl_dst) = ROMD_BASE + v * 4160u; UNCACHED(sat_ovl_cap) = 4160u; UNCACHED(sat_ovl_ok) = 0; UNCACHED(sat_ovl_req) = 1;
}
static int rom_finish(u32 p, u32 v, u32 pref, u32 t0)       /* the slave is done (req 2): returns 1 when the frame holds the piece */
{
    u32 i, res = 0, ok = UNCACHED(sat_ovl_ok) == 1u;
    if (!ok && !pref) { sat_romd[4]++; sat_fatal(0xeb, p | UNCACHED(sat_ovl_rd) << 12); }
    UNCACHED(sat_ovl_req) = 0;
    if (!ok) { sat_romd[4]++; return 0; }
    R8(0xfffffe92) = 0x11;            /* purge the cache: the slave wrote the frame behind it */
    if (rf_p[v]) { u32 q = rf_p[v] - 1u; sat_romc[q] = 0; ROMPG[q] = rf_core(q); sat_romd[3]++; }
#ifdef SAT_ROM_EVICT
    rf_rk[v] = pref ? (u16)rf_rk_pend : (sat_rom_evict == 2 ? 0u : 0xfffeu);
#endif
    rf_sc[v] = pref ? (u8)rf_sc_pend : 64u; rf_p[v] = (u16)(p + 1u); rf_st[v] = ++rf_clk; ROMPG[p] = (u8 *)(ROMD_BASE + v * 4160u); sat_romc[p] = 1;
    RLOG_NOTE(p | (pref << 10) | ((RAMB[0x4105] >= 8u) << 11) | (sat_dbg.vblanks << 12));
    sat_romd[0]++; sat_romd[5] += t0; if (t0 > sat_romd[6]) sat_romd[6] = t0;
    for (i = 0; i < ROMD_N; i++) res += rf_p[i] != 0; if (res > sat_romd[9]) sat_romd[9] = res;
    if (!pref) { if (sat_romd[1] < 64) { sat_romd_log[sat_romd[1]][0] = sat_dbg.vblanks; sat_romd_log[sat_romd[1]][1] = p | v << 16; } sat_romd[1]++; } else sat_romd[2]++;
    return 1;
}
#ifdef ROMGRAN
static u32 gl_busy(void);
static void gl_drain(void);
static u32 rom_busy(void) { return rf_pend != 0xffffu || gl_busy(); }
#else
static u32 rom_busy(void) { return rf_pend != 0xffffu; }
#endif
static void rom_drain(void)     /* nothing else may use the handshake while a prefetch is in flight (rom_fetch and ovl_load call this first, with interrupts masked) */
{
    u32 n = 0;
#ifdef SAT_OVL
    ovl_pend_drain();
#endif
#ifdef ROMGRAN
    gl_drain();
#endif
    if (rf_pend == 0xffffu) return;
    PACE_STALL();
    while (UNCACHED(sat_ovl_req) != 2u) { if (++n > 0x20000000u) { sat_romd[4]++; sat_fatal(0xe8, rf_pend_p); } MVC_WAIT_PUMP(n); }
    LDG_WAIT_DONE(0, n);
    if (!sat_romc[rf_pend_p]) rom_finish(rf_pend_p, rf_pend, 1, 0);
    rf_pend = 0xffffu;
}
static int rom_fetch(u32 p, u32 pref)      /* synchronous; pref 1: only into a free frame, false when there is none */
{
    u32 v, n = 0, t0;
    rom_drain();
    if (in_irq && !pref) sat_romd[12]++;     /* lane e3: demand loads taken while the 68000 vblank handler runs (it preempts the game at any instruction) */
    v = rom_pick(pref);
    if (v == 0xffffu) { if (pref) return 0; sat_romd[4]++; sat_fatal(0xec, p); }
    rom_issue(p, v);
    PACE_STALL();
    t0 = R16(0xfffffe12u);
    while (UNCACHED(sat_ovl_req) != 2u) { if (++n > 0x20000000u) { sat_romd[4]++; sat_fatal(0xe8, p); } MVC_WAIT_PUMP(n); }
    LDG_WAIT_DONE(1, n);
    t0 = (u16)(R16(0xfffffe12u) - t0);
    return rom_finish(p, v, pref, t0);
}
#ifdef ROMD_OPXN
/* lane e3 (RUNTIME 64.3): the opcode view of the program ROM below 1 MB (256 pieces, ROMD.BIN pieces 1024 + k, the same layout as the data pieces) for a table read no OPX range holds (an OP site the census routes
   never reached: RUNTIME 58.6, 64.1). ROMD_OPXN frames after the ROM frame cache hold them (first in first out); a read is the rare slow path (one disc piece), it never touches the data piece frames. */
u32 sat_opxd[4];       /* 0 pieces loaded, 1 failures, 2 last piece */
static u8 opx_pk[ROMD_OPXN] = { 0xff, 0xff }; static u8 opx_nx;
const u8 *mvc_opx_piece(u32 a)
{
    u32 k = (a >> 12) & 0xffu, f, sr, n = 0;
    for (f = 0; f < ROMD_OPXN; f++) if (opx_pk[f] == k) return (const u8 *)(ROMD_BASE + (ROMD_N + f) * 4160u) + (a & 0xfffu);
    sr = crit_in();
    rom_drain();
    f = opx_nx; opx_nx = (u8)((opx_nx + 1u) % ROMD_OPXN); opx_pk[f] = 0xffu;
    rom_issue(1024u + k, ROMD_N + f);
    PACE_STALL();
    while (UNCACHED(sat_ovl_req) != 2u) if (++n > 0x20000000u) { sat_opxd[1]++; sat_fatal(0xe8, a); }
    LDG_WAIT_DONE(4, n);
    if (UNCACHED(sat_ovl_ok) != 1u) { sat_opxd[1]++; sat_fatal(0xeb, a | UNCACHED(sat_ovl_rd) << 24); }
    UNCACHED(sat_ovl_req) = 0;
    R8(0xfffffe92) = 0x11;            /* purge the cache: the slave wrote the frame behind it */
    opx_pk[f] = (u8)k; sat_opxd[0]++; sat_opxd[2] = k;
    crit_out(sr);
    return (const u8 *)(ROMD_BASE + (ROMD_N + f) * 4160u) + (a & 0xfffu);
}
#else
const u8 *mvc_opx_piece(u32 a) { sat_fatal(0xed, a); return (const u8 *)0; }
#endif
/* lane e3b (RUNTIME 75): every frame given back at once, what mvc_rom_tick does at a new set of picks (the vblank interrupt, any instruction of the game). One place for the handler and the diagnostic below. */
static void rom_drop_all(void)
{
    u32 k, sr = crit_in();
    for (k = 0; k < ROMD_N; k++) if (rf_p[k]) { u32 q = rf_p[k] - 1u; sat_romc[q] = 0; ROMPG[q] = rf_core(q); rf_p[k] = 0; }
    crit_out(sr);
}
#ifdef SAT_ROM_RACE
/* diagnostic (-DSAT_ROM_RACE=1; poke sat_rom_race = N): every Nth demand load of a task drops all frames right after its critical section ends, the way the vblank interrupt that was pending during the masked disc wait does
   (RUNTIME 75: the E3 of RUNTIME 57.3). Counters sat_rom_race_n (loads seen), sat_rom_race_hit (drops made). With -DSAT_RFX_RACY (the slow path as it was) it faults at once; the fix does not. */
u8 sat_rom_race = SAT_ROM_RACE; u32 sat_rom_race_n, sat_rom_race_hit;
#define ROM_RACE_POINT() do { if (sat_rom_race && !in_irq && ++sat_rom_race_n % sat_rom_race == 0u) { sat_rom_race_hit++; rom_drop_all(); } } while (0)
#else
#define ROM_RACE_POINT() ((void)0)
#endif
void mvc_romz(u32 a)
{
    u32 sr = crit_in(), p = (a & 0x3fffffu) >> 12;
    if (!sat_romc[p]) rom_fetch(p, 0);
    crit_out(sr);
    ROM_RACE_POINT();
}
/* lane e3b (RUNTIME 75): the byte pointer of a read that needed the piece loaded, made INSIDE the critical section. The old slow path called mvc_romz and then loaded ROMPG[p] after its crit_out: the vblank interrupt that was pending
   during the masked disc wait is taken right at crit_out, its mvc_rom_tick drops every frame (a new set of picks) and puts ROMPG back to the core pack, and the read went on through the core pointer of a granule the core pack
   does not hold (the E3 at 0x25264, RUNTIME 57.3). The frame the pointer names keeps its bytes after a drop (the frame is only given to a new piece by a later disc read), so a pointer made here stays right for the few
   instructions the lifted code needs to use it. */
u8 *mvc_romy(u32 a)
{
    u32 sr = crit_in(), p = (a & 0x3fffffu) >> 12;
    u8 *q;
    if (!sat_romc[p]) { FLOG(2, a & 0x3fffffu); rom_fetch(p, 0); }
    q = ROMPG[p] + (a & 0xfffu);
    crit_out(sr);
    ROM_RACE_POINT();
    return q;
}
#ifdef ROMGRAN
/* ---- lane align (RUNTIME 69): ROM granule files, AvP's rule "everything the match can read is resident" at the granule the pack uses (tools/build/granpack.py, docs/notes/RUNTIME.md section 69) ----
   A fighter (entry = its game id) and a stage (entry 48 + stage) each have a file of the 64 byte granules their census routes read that the core pack lacks (ROMG.BIN, one blob each). The four fighters' blobs and the stage's
   come into an arena in the cart while the select screen and the VS card are up (the slave reads them with the same handshake as a ROM piece, op 0x4000 | first sector). Each blob's keys (granule numbers) are then entered into a
   direct index: sat_gt_idx[page] -> a table of 64 u16 (arena offset in 64 byte units + 1, 0 = not loaded). mvc_rfx (the slow path of the lifter's mvc_rfp: the core pack lacks the granule) finds the granule with two loads and
   no search; a granule it does not hold goes to the demand piece load as before (sat_gran[6] counts those). The frame cache stays as the fallback. A new match (other fighters than before) clears index and arena. */
#ifndef FL_SM0
#define FL_SM0
#endif
#ifndef FL_SM1
#define FL_SM1
#endif
#ifndef FL_SM2
#define FL_SM2
#endif
#ifndef FL_SM3
#define FL_SM3
#endif
#ifndef FL_SM4
#define FL_SM4
#endif
#ifndef FL_SM5
#define FL_SM5
#endif
u16 sat_gt_idx[1024];
u32 sat_gran[16];       /* 0 blobs mapped, 1 blobs refused (arena full), 2 granules mapped, 3 reads served from the arena, 4 reads that straddled into a granule not next to it (demand), 5 granules without a table, 6 reads of a non-core granule neither in a frame nor in the arena (demand), 7 arena bytes used, 8 tables used, 9 resets */
static u16 *const gt_tab = (u16 *)ROMG_BASE;
static u32 gt_n, ga_top, gl_state, gl_k, gl_n, gl_dof, gl_base, gl_ent;       /* gl_state 0 idle, 1 read in flight, 2 entering keys */
static u8 gl_done[64], gl_rst, gl_active;
#if MVC_KEEP_BLOBS      /* lane art, off by default: a player who joins changes one pick, and every blob of the arena was read again, also the common one, player 1's and the stage's; the blob of the fighter whose pose the game was playing came last and was read piece by piece on demand. Here the blobs that are still wanted stay where they are and are entered again without the disc; only the others are read, into a gap that fits. No gap: the old full reset (gl_rst 2) */
#define GL_CARTFN __attribute__((section(".blk_k"), noinline))
#endif
#ifdef SAT_ROMG_TAIL_TABLES
#if !defined(ROMG_FILL_N) || ROMG_ARENA != ROMG_BASE + ROMG_NT * 128 || ROMG_ARENA_BYTES % 128 || ROMG_NT + ROMG_ARENA_BYTES / 128 > 65535
#error "Tail tables require a fill ring and a contiguous, u16-indexable table/data arena"
#endif
#ifndef ROMG_TAIL_MIN_FREE
#define ROMG_TAIL_MIN_FREE 0u
#endif
#if ROMG_TAIL_MIN_FREE < 0 || ROMG_TAIL_MIN_FREE > ROMG_ARENA_BYTES - 128u
#error "ROMG_TAIL_MIN_FREE must leave room for at least one tail table"
#endif
/* Count down from the unused end of the arena. A match reset discards these indices. */
static u32 gl_tail_count;
static u16 gl_recent_page[8];
static u32 gl_recent_next;
volatile u32 sat_romg_tail_on = 1;
#endif
#ifdef SAT_REPLAN_STAGE
/* A refused stage may be retried after selection if an earlier stage is still resident. */
#define GL_STAGE_RETRY 2u
static u8 gl_loaded_stage;
#endif
#if MVC_KEEP_BLOBS
#define FL_RESET_AT GL_CARTFN
#else
#define FL_RESET_AT
#endif
#ifdef ROMG_FILL_N
static void fl_reset(void);
#endif
#if MVC_KEEP_BLOBS
GL_CARTFN      /* .text is full */
#endif
static void gl_reset(void)
{
    u32 i;
    for (i = 0; i < 1024; i++) sat_gt_idx[i] = 0;
    for (i = 0; i < 64; i++) gl_done[i] = 0;
    gt_n = 0; ga_top = 0; gl_state = 0; sat_gran[9]++;
#if MVC_KEEP_BLOBS
    gl_an = 0; gl_held = 0;
#endif
#ifdef SAT_ROMG_TAIL_TABLES
    gl_tail_count = 0;
    gl_recent_next = 0;
    for (i = 0; i < 8; i++) gl_recent_page[i] = 0xffffu;
#endif
#ifdef SAT_REPLAN_STAGE
    gl_loaded_stage = 0;
#endif
#ifdef ROMG_FILL_N
    fl_reset();
#endif
}
#ifdef ROMG_FILL_N
/* ---- lane align2 (RUNTIME 73): the granule fill, the fallback of the arena ----
   A read of a granule neither in a piece frame nor in the arena used to load the whole 4 KB piece (3 sectors, one of 8 frames that evict each other: 193 to 272 loads in a fight for 51 to 62 distinct pieces, RUNTIME 69 table E).
   Now one disc sector is read (ROMD.BIN sector 3 p + granule / 32) and the aligned run of ROMG_FILL_U granules around the miss goes into a slot of a ring after the arena (ROMG_FILL_N slots, first in first out), entered in
   the same index (sat_gt_idx, the page's table): the fight loads each missed run once. A read across a granule edge fills the run of each granule (two runs side by side in the ring); a read across the page edge, or a page
   without a free table, takes the piece frame as before. The slave does the disc work (sat_gfx.c fill_poll, op 0x2000 | sector). Counters sat_gran[12] fills (disc sectors), [13] slots evicted, [14] refused to the piece frames. */
#ifdef SAT_FLXTRA
/* lane speed (PLAN9 EXTRA SLOTS): 16 more slots in the free end of the arena, right below the 24 tail tables. Slot numbers 0 to 15 the extra ones, 16 to 18 the 3 KB of the tail tables (never a slot, owner 0xfffe), 19 on the ring as before: one
   address rule for all. They come in at the first fill of a fight when the arena ends below them (FL_ADMIT). A new file that needs the room only sets rom_q_req 4 (gl_want, in the interrupt); the scheduler gives them back (fl_give), where no task
   has a read open, and they stay out for the rest of the fight. */
#define FL_X 19u
#define FL_XTOP (ROMG_ARENA_BYTES - FL_X * 1024u)
#define ROMG_FILL_BASE (ROMG_ARENA + FL_XTOP)
#define FL_UNITS (FL_XTOP >> 6)
#define FL_NN (ROMG_FILL_N + FL_X)
#ifndef FL_OWN_AT
#define FL_OWN_AT
#endif
#ifndef FL_GIVE_AT
#define FL_GIVE_AT __attribute__((noinline))
#endif
static u16 fl_own[FL_NN] FL_OWN_AT;
static signed char fl_next, fl_init, fl_in;      /* fl_in: the extra slots are in use; fl_init 2: given back, not again in this fight */
#else
#define ROMG_FILL_BASE (ROMG_ARENA + ROMG_ARENA_BYTES)
#define FL_UNITS (ROMG_ARENA_BYTES >> 6)
static u16 fl_own[ROMG_FILL_N];       /* per slot: page << 6 | first granule of its run, 0xffff free */
static u32 fl_next, fl_init;
#endif
#ifdef SAT_DKSHADOW
static void dk_sh_clear(void);
#endif
/* MVC-59 trial only. Allocate the full ring at build time, use a smaller
   FIFO until a fight or demo starts. Keep the expanded limit until reset. */
#ifdef MVC_FILL_BOOT_SLOTS
#include "fill_map.h"
#if MVC_FILL_BOOT_SLOTS < 4 || MVC_FILL_BOOT_SLOTS > ROMG_FILL_N || ROMG_FILL_U != 16
#error MVC_FILL_BOOT_SLOTS requires a valid ring of 1 KiB runs
#endif
#ifdef SAT_FLXTRA
static signed char fl_limit;
#else
static u32 fl_limit;
#endif
#ifdef MVC_FILL_DEMO_LOOP
static volatile u32 fl_phase;
#define FL_ADMIT() ((void)0)
#else
#ifdef SAT_FLXTRA
#define FL_ADMIT() do { if (RAMB[0x4105] == 8u) { fl_limit = FL_NN; if (fl_init == 1 && !fl_in && ga_top <= FL_XTOP) { fl_next = 0; fl_in = 1; } } else fl_init = 1; } while (0)
#else
#define FL_ADMIT() (fl_limit = mvc_fill_limit(fl_limit, ROMG_FILL_N, RAMB[0x4105]))
#endif
#endif
#define FL_LIMIT fl_limit
#else
#define FL_ADMIT() ((void)0)
#define FL_LIMIT ROMG_FILL_N
#endif
#ifdef SAT_FLXTRA
FL_RESET_AT static void fl_reset(void) { u32 i; for (i = 0; i < FL_NN; i++) fl_own[i] = 0xffffu; fl_next = FL_X; fl_init = 1;
    fl_in = 0; fl_own[16] = 0xfffeu;      /* a run of free slots never reaches over the tail tables */
#else
FL_RESET_AT static void fl_reset(void) { u32 i; for (i = 0; i < ROMG_FILL_N; i++) fl_own[i] = 0xffffu; fl_next = 0; fl_init = 1;
#endif
#ifdef MVC_FILL_BOOT_SLOTS
#ifdef SAT_FLXTRA
    fl_limit = FL_X + MVC_FILL_BOOT_SLOTS;
#else
    fl_limit = MVC_FILL_BOOT_SLOTS;
#endif
#ifdef MVC_FILL_DEMO_LOOP
    if (fl_phase >= MVC_DEMO) fl_phase = MVC_DEMO;
#endif
#endif
#ifdef SAT_DKSHADOW
    dk_sh_clear();
#endif
}
FL_SM4 static u32 fl_iox(u32 p, u32 g0, u32 slot, u32 len)       /* len bytes from granule g0 of the piece (within its sector, or whole sectors when g0 is a sector start and len a multiple of 2048) into the slots from `slot`: 1 when it is there (a masked wait of the master, counted as rom_fetch) */
{
    u32 n = 0, ok;
    FLOG(1, (3u * p + (g0 >> 5)) << 4 | ((g0 >> 4) & 1u));
    UNCACHED(sat_ovl_g) = 0x2000u | (3u * p + (g0 >> 5)); UNCACHED(sat_ovl_dst) = ROMG_FILL_BASE + slot * (ROMG_FILL_U * 64u); UNCACHED(sat_ovl_cap) = (((g0 & 31u) * 64u) << 16) | len;
    UNCACHED(sat_ovl_ok) = 0; UNCACHED(sat_ovl_req) = 1;
    PACE_STALL();
    while (UNCACHED(sat_ovl_req) != 2u) { if (++n > 0x20000000u) { sat_romd[4]++; sat_fatal(0xe8, p); } MVC_WAIT_PUMP(n); }
    LDG_WAIT_DONE(1, n);
    ok = UNCACHED(sat_ovl_ok) == 1u;
    UNCACHED(sat_ovl_req) = 0;
    R8(0xfffffe92) = 0x11;            /* purge the cache: the slave wrote the slot behind it */
    sat_gran[12]++; sat_romd[0]++; sat_romd[1]++; sat_romd[5] += n;
    RLOG_NOTE(p | ((RAMB[0x4105] >= 8u) << 11) | (sat_dbg.vblanks << 12));
    if (!ok) { sat_gran[10] = UNCACHED(sat_ovl_rd); sat_gran[11] = 0x2000u | p; sat_romd[4]++; }
    return ok;
}
#define fl_io(p, g0, slot) fl_iox(p, g0, slot, ROMG_FILL_U * 64u)
#if (2048u % (ROMG_FILL_U * 64u)) == 0
/* lane diskahead (RUNTIME 81): a sector is one disc access whatever part of it is wanted (Ymir CD block: a fixed 5 drive ticks a Play, 0.4 frame a sector). FL_RPS runs of the fill unit are in a sector. The old fill made one access per run, so a read that
   straddled a run edge (two runs side by side) read the same sector twice, and the other half of a sector read for one run was read again later (k01: 79 fills for 56 different sectors). sat_dk_sec = 1: the slave reads whole sectors, straight into the ring; a fill that
   reads two runs of one sector is one access; and while the ring has never wrapped over a slot (only free slots ahead), the other runs of the sector read go into the next slots as well (no eviction for them), entered only where the index has nothing. */
#define FL_RPS (2048u / (ROMG_FILL_U * 64u))
#ifndef SAT_DKSEC_OFF
#define DK_SEC 1
#ifndef SAT_DKEDGE_OFF
#define DK_EDGE 1
#endif
#endif
#endif
u8 sat_dk_sec = 1;     /* switch of the sector fill (poke 0 = the old fill of one run an access); build off: -DSAT_DKSEC_OFF */
u8 sat_dk_edge = 0;    /* switch of the page edge fill below (0 = the 4 KB piece load); DEFAULT OFF: with the sector fill on it ended two of about 45 boot delay timelines in fatal 0xe3 (BADJUMP at 0x24e26, RUNTIME 81.5), never with either switch alone; build off: -DSAT_DKEDGE_OFF */
u32 sat_dk[8];     /* lane diskahead: [0] fills that read extra runs of the sector, [1] extra runs entered, [2] accesses saved by one read of two wanted runs, [3] accesses (fl_iox calls), [5] page edge fills, [4] diagnostic -DSAT_DKSHADOW: the accesses the old fill (one per missed run, nothing kept of the sector) would have made for the same reads of this run */
#ifdef SAT_DKSHADOW
static u32 dk_sh[(1024u * (64u / ROMG_FILL_U) + 31u) / 32u];     /* the runs the old fill would hold (bit of page * runs a page + run), shadow of the ring without eviction */
static void dk_sh_clear(void) { u32 i; for (i = 0; i < sizeof dk_sh / 4; i++) dk_sh[i] = 0; }
static void dk_shadow(u32 p, u32 g, u32 r, u32 n)       /* a read served from the ring: would the old fill have missed it */
{
    u32 g1 = g + ((r + n - 1u) >> 6), ra = g / ROMG_FILL_U, rb = g1 / ROMG_FILL_U, k, miss = 0, rpp = 64u / ROMG_FILL_U;
    for (k = ra; k <= rb; k++) { u32 b = p * rpp + k; if (!(dk_sh[b >> 5] >> (b & 31u) & 1u)) miss = 1; }
    if (miss) { sat_dk[4] += rb - ra + 1u; for (k = ra; k <= rb; k++) { u32 b = p * rpp + k; dk_sh[b >> 5] |= 1u << (b & 31u); } }
}
#endif
#ifdef SAT_DKCHECK
/* diagnostic: a ring entry (unit o of page p, granule g) must be in a slot that is owned by that page and run, at that granule (fatal 0xd2: page << 8 | granule, detail 2: the owner) */
static void dk_ck(u32 p, u32 g, u32 o)
{
    u32 u = o - 1u, sl, j, ow;
    if (u < FL_UNITS) return;
    sl = (u - FL_UNITS) / ROMG_FILL_U; j = (u - FL_UNITS) % ROMG_FILL_U;
    if (sl >= ROMG_FILL_N) sat_fatal(0xd2, p << 8 | g);
    ow = fl_own[sl];
    if (ow == 0xffffu || (ow >> 6) != p || (ow & 63u) + j != g) { sat_dk[6] = p << 16 | g << 8 | sl; sat_dk[7] = ow; sat_fatal(0xd2, p << 8 | g); }
}
#endif
#ifdef SAT_DKINV
#define dk_inv_call() dk_inv()
#else
#define dk_inv_call() ((void)0)
#endif
#ifdef SAT_DKINV
/* diagnostic: after every fill, every ring entry of every table is in a slot owned by that page and granule range (fatal 0xd3: page << 8 | granule; sat_dk[6] = the slot, [7] = its owner) */
static void dk_inv(void)
{
    u32 p, g;
    for (p = 0; p < 1024u; p++) {
        u32 ti = sat_gt_idx[p]; const u16 *t; if (!ti) continue; t = gt_tab + (ti - 1u) * 64u;
        for (g = 0; g < 64u; g++) {
            u32 o = t[g], u, sl, j, ow;
            if (!o || o - 1u < FL_UNITS) continue;
            u = o - 1u - FL_UNITS; sl = u / ROMG_FILL_U; j = u % ROMG_FILL_U;
            ow = sl < ROMG_FILL_N ? fl_own[sl] : 0xffffu;
            if (ow == 0xffffu || (ow >> 6) != p || (ow & 63u) + j != g) { sat_dk[6] = sl; sat_dk[7] = ow; sat_fatal(0xd3, p << 8 | g); }
        }
    }
}
#endif
#ifdef SAT_ROMG_TAIL_TABLES
/* Called with interrupts masked after rom_drain, only when an uncached page needs
   a table. First misses retain the normal piece fallback. A repeated miss can
   use an index in unused arena space without dropping a prefetched granule. */
#ifdef SAT_IQB
__attribute__((noinline))      /* one caller is left (gl_edge is out): kept a function, so rt.o's text keeps its layout */
#endif
FL_SM0 static u32 gl_demand_table(u32 page)
{
    u32 i, table, bytes;
    u16 *entries;
    if (gt_n < ROMG_NT) {
        table = ++gt_n;
    } else {
        if (!sat_romg_tail_on || RAMB[0x4105] != 8u || gl_tail_count >= 24u)
            return 0;
        /* Leave room at admission time for later requests in the same arena. */
        bytes = (gl_tail_count + 1u) * 128u + ROMG_TAIL_MIN_FREE;
        if (bytes > ROMG_ARENA_BYTES - ga_top)
            return 0;
        for (i = 0; i < 8; i++) if (gl_recent_page[i] == page) break;
        if (i == 8u) {
            gl_recent_page[gl_recent_next] = (u16)page;
            gl_recent_next = (gl_recent_next + 1u) & 7u;
            return 0;
        }
        table = ROMG_NT + ROMG_ARENA_BYTES / 128u - gl_tail_count;
        gl_tail_count++;
    }
    entries = gt_tab + (table - 1u) * 64u;
    for (i = 0; i < 64u; i++) entries[i] = 0;
    sat_gt_idx[page] = (u16)table;
    return table;
}
#endif
#ifdef DK_EDGE
/* lane diskahead (RUNTIME 81): a read at the very end of a page (granule 63) that runs into the first granule of the next page (a long at 0xffe: every ROM piece load of the fights was one) used to load the whole 4 KB piece, 4.6 frames in two accesses,
   into one of 2 frames that evict each other (kw: 12 loads of 8 pages). The sector 3 p + 1 and the one after it (the piece tail, whose first 64 bytes are the first granule of page p + 1) are one disc access of two sectors (2.4 frames): slots s and s + 1
   hold the granules 32 to 63 of page p, slot s + 2 the tail (its first granule is entered in the table of page p + 1, the unit right after granule 63 of page p, so the read is contiguous), slot s + 3 is the rest of the tail sector (free). */
#ifndef SAT_IQB
static u8 *gl_edge(u32 p, u32 r)
{
    u32 sr, ti, t2, s, i, j;
    u16 *t, *u;
    if (p >= 1023u) return 0;
    sr = crit_in();
    rom_drain();
    if (!fl_init) fl_reset();
    FL_ADMIT();
    ti = sat_gt_idx[p]; t2 = sat_gt_idx[p + 1u];
#ifdef SAT_ROMG_TAIL_TABLES
    if (!ti) ti = gl_demand_table(p);
    if (!ti) { sat_gran[14]++; crit_out(sr); return 0; }
    if (!t2) t2 = gl_demand_table(p + 1u);
    if (!t2) { sat_gran[14]++; crit_out(sr); return 0; }
#else
    if (!ti) { if (gt_n >= ROMG_NT) { sat_gran[14]++; crit_out(sr); return 0; } { u16 *q = gt_tab + gt_n * 64u; for (j = 0; j < 64; j++) q[j] = 0; } ti = ++gt_n; sat_gt_idx[p] = (u16)ti; }
    if (!t2) { if (gt_n >= ROMG_NT) { sat_gran[14]++; crit_out(sr); return 0; } { u16 *q = gt_tab + gt_n * 64u; for (j = 0; j < 64; j++) q[j] = 0; } t2 = ++gt_n; sat_gt_idx[p + 1u] = (u16)t2; }
#endif
    t = gt_tab + (ti - 1u) * 64u; u = gt_tab + (t2 - 1u) * 64u;
    if (t[63] && u[0] == (u16)(t[63] + 1u)) { u8 *q = (u8 *)(ROMG_ARENA + ((t[63] - 1u) << 6) + r); dk_inv_call(); crit_out(sr); return q; }     /* an interrupt filled it first */
    s = fl_next; if (s + 4u > FL_LIMIT) s = 0;
    fl_next = s + 4u >= FL_LIMIT ? 0 : s + 4u;
    for (i = 0; i < 4u; i++) {
        u32 o = fl_own[s + i];
        if (o != 0xffffu) {
            u32 op = o >> 6, og = o & 63u, ot = sat_gt_idx[op], base = FL_UNITS + (s + i) * ROMG_FILL_U;
            if (ot) { u16 *tt = gt_tab + (ot - 1u) * 64u; for (j = 0; j < ROMG_FILL_U; j++) if (tt[og + j] == (u16)(base + j + 1u)) tt[og + j] = 0; }
            fl_own[s + i] = 0xffffu; sat_gran[13]++;
        }
    }
    if (!fl_iox(p, 32u, s, 4096u)) { sat_dk[3]++; sat_gran[14]++; crit_out(sr); return 0; }
    sat_dk[3]++; sat_dk[5]++;
    for (i = 0; i < 2u; i++) {      /* granules 32 to 63 of page p; the first half only where nothing is entered */
        u32 base = FL_UNITS + (s + i) * ROMG_FILL_U;
        for (j = 0; j < ROMG_FILL_U; j++) { u16 *e = &t[32u + i * ROMG_FILL_U + j]; if (i == 1u || !*e) *e = (u16)(base + j + 1u); }
        fl_own[s + i] = (u16)(p << 6 | (32u + i * ROMG_FILL_U));
    }
    u[0] = (u16)(FL_UNITS + (s + 2u) * ROMG_FILL_U + 1u); fl_own[s + 2u] = (u16)((p + 1u) << 6);
#ifdef SAT_DKEDGE_CHECK
    {   /* diagnostic: the 128 bytes the piece load would have given (granule 63 and the tail) against the ring's */
        u32 k; const u8 *a0, *b0; rom_fetch(p, 0); a0 = ROMPG[p] + 4032u; b0 = (const u8 *)(ROMG_ARENA + ((t[63] - 1u) << 6));
        for (k = 0; k < 128u; k++) if (a0[k] != b0[k]) sat_fatal(0xd1, p << 8 | k);
    }
#endif
    { u8 *q = (u8 *)(ROMG_ARENA + ((t[63] - 1u) << 6) + r); dk_inv_call(); crit_out(sr); return q; }
}
#endif
#endif

volatile u8 mvc_hot_count = 0;
static const u32 hot_key[28]={40087,40131,58733,58789,63280,63281,77266,79252,81338,82777,91028,91709,91711,91712,91799,98519,101888,116539,119046,195493,207348,208740,209249,210263,220650,221004,235663,245048};
static const u8 hot_data[448] __attribute__((aligned(4)))={
#include "hot_data.inc"   /* made from your own ROM: 16 bytes for each number in hot_key; not published */
};

#ifdef MVC_BOUNDARY

volatile unsigned char mvc_boundary_on = 0;
static const unsigned short boundary_keys[28] __attribute__((section(".boundary")))={28037,46815,47052,47203,48133,48162,48175,48195,48202,48204,48310,48324,48362,48418,48445,48460,48510,48573,48574,48577,48629,48872,48884,48886,48893,48903,48909,51837};
static const unsigned char boundary_values[112] __attribute__((section(".boundary"),aligned(4)))={
#include "boundary_values.inc"   /* made from your own ROM: 4 bytes for each number in boundary_keys; not published */
};

#endif
static u8 *hot_read(u32 a, u32 n)
{
    u32 i, key=(a>>4)&262143u, offset=a&15u;
#ifdef MVC_BOUNDARY

    if(n==4u && (a&63u)==62u && mvc_boundary_on) {
        unsigned short k=(unsigned short)(a>>6);
        for(i=0;i<28u;i++)
            if(boundary_keys[i]==k)return (u8 *)(boundary_values+4*i);
    }
#endif
    if (!n || n>16u || mvc_hot_count!=28u) return 0;
    for (i=0; i<28u; ++i) {
        if (hot_key[i]==key) {
            if (offset+n>16u && (i==27u || hot_key[i+1]!=key+1u)) return 0;
            return (u8 *)(hot_data+16*i+offset);
        }
    }
    return 0;
}
#ifdef SAT_IQB
/* lane speed e3 (M2G): a fill taken inside the vblank interrupt (in_irq: the lifted 68000 handler, delivered at any instruction of a task) used to take ring slots by the
   usual eviction, and a slot it took could be the one a preempted task had just looked up in the index and was about to read (art cap_m2fa: rfx(0x85eda) resolved
   to slot 0x12, the interrupt refilled slots 0x12-0x13 with piece 0x1c3, the task read 0: fatal E3 0x24e26). Here an interrupt miss changes nothing a task can hold:
   not the index, the ring owners, the ring cursor or the frames. Its runs (one or two 1 KB runs, the second may be the first granule of the next page, in the piece
   tail sector) go to a private buffer (IQB: 2 KB of cart between the opcode view frames and the granule tables, used by nothing else) that only the interrupt reads.
   Interrupts do not nest, so the buffer stays put for the handler's read. The page edge fill (gl_edge, default off, the other evicting fill) is left out of this
   build: its room pays for this code, so rt.o's text keeps its size (padded after mvc_rfx) and nothing after it moves; sat_dk_edge stays but does nothing. No new
   variables (high RAM is full): sat_dk[5] counts the interrupt misses read into the buffer, sat_dk[6] the ones served from it again, sat_dk[7] is 1 + the key of the
   runs it holds (0 empty); [5] counted page edge fills, [6] and [7] were only written by the SAT_DKCHECK diagnostic. */
#define IQB_BASE (((ROMD_BASE + (ROMD_N + ROMD_OPXN) * 4160u) + 1023u) & ~1023u)
#if IQB_BASE + 2048u > ROMG_BASE
#error no room for the interrupt fill buffer
#endif
#define IQB_SLOT ((u32)0u - ((ROMG_FILL_BASE - IQB_BASE) >> 10))      /* fl_iox's slot argument that lands on IQB_BASE (ROMG_FILL_BASE + slot * 1024, modulo 2^32) */
#define iqb_k sat_dk[7]
/* lane speed e3 (G2): the next task-level fill (gl_fill outside the interrupt, interrupts masked; the task asking holds no other ROM pointer, and tasks only yield
   between 68000 instructions, so no task has a read in flight) copies the runs the interrupt read into IQB (iqb_k bit 31: not entered yet) into the fill ring
   the usual way (the next slot, its old run's entries cleared), so the interrupt's next reads of them hit the ring as they did before IQB, not the disc again (G1d:
   up to 77 interrupt disc reads in a fight where m2fa made a few fills). Two runs are entered side by side (a read across them hits only so), as gl_fill does; a read into the piece tail is not entered. sat_dk[4] counts
   the copies made (it was the SAT_DKSHADOW diagnostic's). */
#ifdef SAT_FLHOLD
/* lane speed (PLAN9 HOLD): a fill used to write all 16 entries of its run, also over those of loaded blob pieces; the slot's eviction then cleared them, and loaded pieces were read from the disc again. Now a fill writes only empty
   entries and the asked ones, and a read that misses although a slot (or two neighbours) still holds its run(s) is pointed at that slot: no disc, no eviction, nothing moves. A slot with an owner always holds the whole run. */
static u32 fl_held(u32 key, u32 nr);
static u32 fl_take(u32 nr);
static void fl_enter(u16 *t, u32 key, u32 s, u32 nr);
#endif
static void iqb_adopt(void)      /* called by gl_fill outside the interrupt, after crit_in, rom_drain, fl_reset and FL_ADMIT */
{
    u32 k = iqb_k & 0x7fffffffu, p, k0, nr, ti, s, i, j;
    u16 *t;
    iqb_k = k;
    if (!k) return;
    k--; nr = (k & 1u) + 1u; k0 = (k >> 1) & 3u; p = (k >> 3) & 0x3ffu;
    if (k0 + nr > 4u) return;      /* a read into the piece tail: gl_fill does not enter those either */
    ti = sat_gt_idx[p];
#ifdef SAT_ROMG_TAIL_TABLES
    if (!ti) ti = gl_demand_table(p);
#endif
    if (!ti) return;
    t = gt_tab + (ti - 1u) * 64u + k0 * ROMG_FILL_U;
#ifdef SAT_FLHOLD
    i = p << 6 | k0 * ROMG_FILL_U;
    if (fl_held(i, nr)) return;
    s = fl_take(nr);
    { u32 *d = (u32 *)(ROMG_FILL_BASE + s * (ROMG_FILL_U * 64u)); const u32 *q = (const u32 *)IQB_BASE; for (j = nr * ROMG_FILL_U * 16u; j; j--) *d++ = *q++; }
    fl_enter(t, i, s, nr);
    sat_dk[4]++;
#else
    for (j = 0; j < nr * ROMG_FILL_U; j++) if (!t[0] || t[j] != (u16)(t[0] + j)) break;
    if (j == nr * ROMG_FILL_U) return;      /* every granule there already, side by side (a run can be partly in the arena from a blob, partly missing) */
    s = fl_next; if (s + nr > FL_LIMIT) s = 0;      /* as gl_fill: the next slots, their old runs lose their entries */
    fl_next = s + nr >= FL_LIMIT ? 0 : s + nr;
    for (i = 0; i < nr; i++) {
        u32 o = fl_own[s + i];
        if (o != 0xffffu) {
            u32 op = o >> 6, og = o & 63u, ot = sat_gt_idx[op], base = FL_UNITS + (s + i) * ROMG_FILL_U;
            if (ot) { u16 *tt = gt_tab + (ot - 1u) * 64u; for (j = 0; j < ROMG_FILL_U; j++) if (tt[og + j] == (u16)(base + j + 1u)) tt[og + j] = 0; }
            sat_gran[13]++;
        }
        fl_own[s + i] = (u16)(p << 6 | (k0 + i) * ROMG_FILL_U);
    }
    { u32 *d = (u32 *)(ROMG_FILL_BASE + s * (ROMG_FILL_U * 64u)); const u32 *q = (const u32 *)IQB_BASE; for (j = 0; j < nr * ROMG_FILL_U * 16u; j++) d[j] = q[j]; }
    for (j = 0; j < nr * ROMG_FILL_U; j++) t[j] = (u16)(FL_UNITS + s * ROMG_FILL_U + j + 1u);
    sat_dk[4]++;
#endif
}
#endif
static u8 *gl_fill(u32 a, u32 n)
{
    u32 p = (a >> 12) & 0x3ffu, g = (a >> 6) & 63u, r = a & 63u, g1, k0, nr, ti, s, i, j, sr;
    u16 *t;
    if (n == 0u || n > 64u) return 0;
    if (in_irq) sat_gran[15]++;     /* lane e3b (RUNTIME 75): fills taken inside the vblank interrupt (it preempts a task at any instruction; a slot it evicts could be under a read of that task) */
    g1 = g + ((r + n - 1u) >> 6);
#ifdef SAT_IQB
    if (in_irq) {
        k0 = g / ROMG_FILL_U; nr = g1 / ROMG_FILL_U - k0 + 1u; i = (p << 2 | k0) << 1;
        if ((iqb_k & 0x7fffffffu) == (i | (nr - 1u)) + 1u || (iqb_k & 0x7fffffffu) == (i | 1u) + 1u) { sat_dk[6]++; goto iqb_hit; }
#ifdef SAT_FLHOLD
        s = fl_held(p << 6 | k0 * ROMG_FILL_U, nr); if (s) return (u8 *)(ROMG_FILL_BASE + ((s - 1u) << 10) + ((g & 15u) << 6) + r);      /* read in place; the index stays as it is */
#endif
        sr = crit_in(); rom_drain(); iqb_k = 0; s = IQB_SLOT; goto iqb_fill;
    }
#endif
#if defined(DK_EDGE) && !defined(SAT_IQB)
    if (g1 == 64u && g == 63u && sat_dk_edge) return gl_edge(p, r);
#endif
    if (g1 > 63u) return 0;
    k0 = g / ROMG_FILL_U; nr = g1 / ROMG_FILL_U - k0 + 1u;
    sr = crit_in();
    rom_drain();
    if (!fl_init) fl_reset();
    FL_ADMIT();
#ifdef SAT_IQB
    if (iqb_k >> 31) iqb_adopt();
#endif
    ti = sat_gt_idx[p];
    if (!ti) {
#ifdef SAT_ROMG_TAIL_TABLES
        ti = gl_demand_table(p);
        if (!ti) { sat_gran[14]++; crit_out(sr); return 0; }
#else
        if (gt_n >= ROMG_NT) { sat_gran[14]++; crit_out(sr); return 0; }
        { u16 *q = gt_tab + gt_n * 64u; for (j = 0; j < 64; j++) q[j] = 0; }
        ti = ++gt_n; sat_gt_idx[p] = (u16)ti;
#endif
    }
    t = gt_tab + (ti - 1u) * 64u;
#ifdef SAT_FLXTRA
    if (!(t[g] && (g1 == g || t[g1] == (u16)(t[g] + (g1 - g))))) {      /* else an interrupt filled it first */
        s = fl_held(p << 6 | k0 * ROMG_FILL_U, nr);
        if (s) s--;
        else {
            i = (nr + (k0 & 1u) + 1u) & ~1u; s = fl_next;      /* free slots ahead: the whole sectors come along, they cost no eviction */
            if (s + i > (u32)fl_limit) i = 0;
            for (j = 0; j < i; j++) if (fl_own[s + j] != 0xffffu) i = 0;
            if (i) { nr = i; k0 &= ~1u; }
            s = fl_take(nr);
iqb_fill:
            j = k0 & 1u ? 1u : nr;      /* whole sectors are one access */
            for (i = 0; i < nr; i += j) if (!fl_iox(p, (k0 + i) * ROMG_FILL_U, s + i, j * ROMG_FILL_U * 64u)) { sat_gran[14]++; crit_out(sr); return 0; }
            if (in_irq) { iqb_k = (((p << 2 | k0) << 1 | (nr - 1u)) + 1u) | 0x80000000u; sat_dk[5]++; crit_out(sr);
iqb_hit:
                return (u8 *)(IQB_BASE + ((g & 15u) << 6) + r); }
        }
        t[g] = t[g1] = 0; fl_enter(t + k0 * ROMG_FILL_U, p << 6 | k0 * ROMG_FILL_U, s, nr);      /* masked (crit_in): nobody sees the asked entries empty */
    }
    { u8 *q = (u8 *)(ROMG_ARENA + ((t[g] - 1u) << 6) + r); crit_out(sr); return q; }
}
#else
    if (t[g] && (g1 == g || t[g1] == (u16)(t[g] + (g1 - g)))) { u8 *q = (u8 *)(ROMG_ARENA + ((t[g] - 1u) << 6) + r); dk_inv_call(); crit_out(sr); return q; }     /* an interrupt filled it first */
#ifdef SAT_FLHOLD
    s = fl_held(p << 6 | k0 * ROMG_FILL_U, nr);
    if (s) { s--; goto fl_done; }
#endif
#ifdef DK_SEC
    if (sat_dk_sec) {
        u32 r0 = k0 / FL_RPS * FL_RPS, r1 = (k0 + nr - 1u) / FL_RPS * FL_RPS + FL_RPS, tot = r1 - r0, fr = 1;
        s = fl_next;
        if (s + tot > FL_LIMIT) fr = 0; else for (i = 0; i < tot; i++) if (fl_own[s + i] != 0xffffu) { fr = 0; break; }
        if (fr) {     /* free slots ahead: the whole sectors, the extra runs cost no eviction */
            fl_next = s + tot >= FL_LIMIT ? 0 : s + tot;
            if (!fl_iox(p, r0 * ROMG_FILL_U, s, tot * ROMG_FILL_U * 64u)) { sat_dk[3]++; sat_gran[14]++; crit_out(sr); return 0; }
            sat_dk[3]++;
            for (i = 0; i < tot; i++) {
                u32 base = FL_UNITS + (s + i) * ROMG_FILL_U, rr = r0 + i, wanted = rr >= k0 && rr < k0 + nr;
#ifdef SAT_FLHOLD
                if (!i) t[g] = t[g1] = 0;
                fl_enter(t + rr * ROMG_FILL_U, p << 6 | rr * ROMG_FILL_U, s + i, 1u); (void)base;
#else
                for (j = 0; j < ROMG_FILL_U; j++) { u16 *e = &t[rr * ROMG_FILL_U + j]; if (wanted || !*e) *e = (u16)(base + j + 1u); }
                fl_own[s + i] = (u16)(p << 6 | rr * ROMG_FILL_U);
#endif
                if (!wanted) sat_dk[1]++;
            }
            if (tot > nr) sat_dk[0]++;
#ifdef SAT_DKSHADOW
            sat_dk[4] += nr; { u32 k, rpp = 64u / ROMG_FILL_U; for (k = 0; k < nr; k++) { u32 b = p * rpp + k0 + k; dk_sh[b >> 5] |= 1u << (b & 31u); } }
#endif
            { u8 *q = (u8 *)(ROMG_ARENA + ((t[g] - 1u) << 6) + r); dk_inv_call(); crit_out(sr); return q; }
        }
    }
#endif
#ifdef SAT_FLHOLD
    s = fl_take(nr);
#else
    s = fl_next; if (s + nr > FL_LIMIT) s = 0;
    fl_next = s + nr >= FL_LIMIT ? 0 : s + nr;
    for (i = 0; i < nr; i++) {      /* free the slots: the run that was in one loses its entries (when they still point there) */
        u32 o = fl_own[s + i];
        if (o != 0xffffu) {
            u32 op = o >> 6, og = o & 63u, ot = sat_gt_idx[op], base = FL_UNITS + (s + i) * ROMG_FILL_U;
            if (ot) { u16 *tt = gt_tab + (ot - 1u) * 64u; for (j = 0; j < ROMG_FILL_U; j++) if (tt[og + j] == (u16)(base + j + 1u)) tt[og + j] = 0; }
            fl_own[s + i] = 0xffffu; sat_gran[13]++;
        }
    }
#endif
#ifdef SAT_IQB
iqb_fill:
#endif
#ifdef DK_SEC
    if (sat_dk_sec && nr >= FL_RPS && k0 % FL_RPS == 0 && nr % FL_RPS == 0) {      /* the runs are whole sectors: one access */
        if (!fl_iox(p, k0 * ROMG_FILL_U, s, nr * ROMG_FILL_U * 64u)) { sat_dk[3]++; sat_gran[14]++; crit_out(sr); return 0; }
        sat_dk[3]++; sat_dk[2] += nr - nr / FL_RPS;
    } else
#endif
    for (i = 0; i < nr; i++) if (!fl_io(p, (k0 + i) * ROMG_FILL_U, s + i)) { sat_gran[14]++; crit_out(sr); return 0; }
#ifdef SAT_IQB
    if (in_irq) { iqb_k = (((p << 2 | k0) << 1 | (nr - 1u)) + 1u) | 0x80000000u; sat_dk[5]++; crit_out(sr);
iqb_hit:
        return (u8 *)(IQB_BASE + ((g & 15u) << 6) + r); }
#endif
#ifdef SAT_FLKEEP
    /* lane speed (PLAN9 KEEP): an entry that already leads to its piece (a loaded blob, or another slot) stays, so that the slot's eviction, which clears only entries that point into it, cannot take a
       loaded piece out of the table. Only empty entries and the asked ones are written (a read across two pieces needs them side by side). Masked (crit_in): nobody sees the asked ones empty. */
    t[g] = t[g1] = 0;
#endif
#ifdef SAT_FLHOLD
fl_done:      /* masked (crit_in): nobody sees the asked entries empty */
    t[g] = t[g1] = 0; fl_enter(t + k0 * ROMG_FILL_U, p << 6 | k0 * ROMG_FILL_U, s, nr);
#else
    for (i = 0; i < nr; i++) {
        u32 base = FL_UNITS + (s + i) * ROMG_FILL_U;
#ifdef SAT_FLKEEP
        for (j = 0; j < ROMG_FILL_U; j++) { u16 *e = &t[(k0 + i) * ROMG_FILL_U + j]; if (!*e) *e = (u16)(base + j + 1u); }
#else
        for (j = 0; j < ROMG_FILL_U; j++) t[(k0 + i) * ROMG_FILL_U + j] = (u16)(base + j + 1u);
#endif
        fl_own[s + i] = (u16)(p << 6 | (k0 + i) * ROMG_FILL_U);
    }
#endif
#ifdef SAT_DKSHADOW
    sat_dk[4] += nr; { u32 k, rpp = 64u / ROMG_FILL_U; for (k = 0; k < nr; k++) { u32 b = p * rpp + k0 + k; dk_sh[b >> 5] |= 1u << (b & 31u); } }
#endif
    { u8 *q = (u8 *)(ROMG_ARENA + ((t[g] - 1u) << 6) + r); dk_inv_call(); crit_out(sr); return q; }
}
#endif
#endif
u8 *mvc_romy(u32 a);
/* lane e3b (RUNTIME 75): is the pointer of ROMPG one of a piece frame (a whole piece, the pointer stays right for the instructions that use it even when the vblank interrupt gives the frame back); one load of ROMPG decides, no second look at sat_romc */
#define RF_IS_FRAME(pp) ((u32)(pp) - (u32)ROMD_BASE < (u32)ROMD_N * 4160u)
/* Discs with the leaf (rfx_leaf.s, put in by the link step): mvc_rfx is then the short path in assembler, without the stack, and this function is called mvc_rfx_long and gets only what the leaf does not answer.
   A change to the tests or their order below must be made in rfx_leaf.s too. */
u8 *mvc_rfx(u32 a, u32 n)
{
    u32 p = (a >> 12) & 0x3ffu, ti;
#ifdef SAT_BENCH
    BN_TOUCH(a);
#endif
#ifndef SAT_RFX_RACY
    { u8 *pp = ROMPG[p]; if (RF_IS_FRAME(pp)) return pp + (a & 0xfffu); }
#else
    if (sat_romc[p]) return ROMPG[p] + (a & 0xfffu);
#endif
    ti = sat_gt_idx[p];
    if (ti) {
        const u16 *t = gt_tab + (ti - 1u) * 64u;
        u32 g = (a >> 6) & 63u, o = t[g], r = a & 63u;
        if (o) {
            if (r + n <= 64u || (g < 63u && t[g + 1u] == (u16)(o + 1u))
#ifdef DK_EDGE
                || (g == 63u && p < 1023u && sat_gt_idx[p + 1u] && gt_tab[(sat_gt_idx[p + 1u] - 1u) * 64u] == (u16)(o + 1u))
#endif
               ) {
#ifdef SAT_DKSHADOW
                if ((u32)o - 1u >= FL_UNITS) dk_shadow(p, g, r, n);
#endif
#ifdef SAT_DKCHECK
                dk_ck(p, g, o);
                if (r + n > 64u) { if (g < 63u) dk_ck(p, g + 1u, t[g + 1u]); else dk_ck(p + 1u, 0u, gt_tab[(sat_gt_idx[p + 1u] - 1u) * 64u]); }
#endif
                sat_gran[3]++; return (u8 *)(ROMG_ARENA + ((o - 1u) << 6) + r); }
            sat_gran[4]++;
        }
    }
#ifdef ROMG_FILL_N
    { u8 *q = hot_read(a,n); if (q) return q; q = gl_fill(a, n); if (q) return q; }
#endif
    sat_gran[6]++;
#ifdef SAT_RFX_RACY
    mvc_romz(a);
    return ROMPG[p] + (a & 0xfffu);
#else
    return mvc_romy(a);
#endif
}
#ifdef SAT_FLHOLD
static __attribute__((noinline)) u32 fl_held(u32 key, u32 nr)      /* 1 + the slot of run key (page << 6 | first granule), the next one beside it when nr is 2; 0: not there */
{
    u32 s;
    for (s = 0; s + nr <= FL_LIMIT; s++) if (fl_own[s] == key && (nr == 1u || fl_own[s + 1u] == key + ROMG_FILL_U)) return s + 1u;
    return 0;
}
FL_SM5 static __attribute__((noinline)) u32 fl_take(u32 nr)      /* the next nr slots; the runs that were in them lose the entries that still point there */
{
#ifdef SAT_FLXTRA
    s32 s = fl_next, e, lo = fl_in ? 0 : (s32)FL_X; u16 *w;
    if (s < (s32)FL_X && s + (s32)nr > 16) s = FL_X;
    if (s + (s32)nr > fl_limit) s = lo;
    e = s + nr; fl_next = e >= fl_limit ? lo : e;
#else
    u32 s = fl_next, e; u16 *w;
    if (s + nr > FL_LIMIT) s = 0;
    fl_next = s + nr >= FL_LIMIT ? 0 : s + nr;
#endif
    e = FL_UNITS + s * ROMG_FILL_U; w = fl_own + s;
    do {
        u32 o = *w, x = e + ROMG_FILL_U;
        if (o != 0xffffu) {
            u32 ot = sat_gt_idx[o >> 6];
            if (ot) { u16 *tt = gt_tab + (ot - 1u) * 64u + (o & 63u); do { e++; if (*tt == (u16)e) *tt = 0; tt++; } while (e != x); }
            *w = 0xffffu; sat_gran[13]++;
        }
        w++; e = x;
    } while (--nr);
    return s;
}
static __attribute__((noinline)) void fl_enter(u16 *t, u32 key, u32 s, u32 nr)      /* t: the entry of the first run's first granule */
{
#ifdef SAT_FLXTRA
    u32 e = FL_UNITS + s * ROMG_FILL_U, j;
    for (j = 0; j < nr * ROMG_FILL_U; j++) { if (!(j & 15u)) fl_own[s++] = (u16)(key + j); e++; if (!*t) *t = (u16)e; t++; }
#else
    u32 e = FL_UNITS + s * ROMG_FILL_U, j;
    for (j = nr * ROMG_FILL_U; j; j--) { e++; if (!*t) *t = (u16)e; t++; }
    fl_own[s] = (u16)key; if (nr == 2u) fl_own[s + 1u] = (u16)(key + ROMG_FILL_U);
#endif
}
#endif
#ifdef SAT_FLXTRA
/* scheduler only, masked: the entries that lead into the extra slots go, each run counted in sat_gran[13] (the slave's script reader stops at a new count) */
static FL_GIVE_AT void fl_give(void)
{
    u32 s;
    rom_q_req &= ~4u;
    for (s = 0; s < 16u; s++) { fl_next = s; fl_take(1); }
    fl_next = FL_X; fl_in = 0; fl_init = 2;
}
#endif
#if MVC_KEEP_BLOBS
GL_CARTFN      /* it grew: no game function behind it may move */
#endif
FL_SM1 static void gl_finish_read(void)     /* the slave is done (req 2) with the blob of gl_ent */
{
    const u8 *h = (const u8 *)(ROMG_ARENA + gl_base);
    u32 ok = UNCACHED(sat_ovl_ok) == 1u;
    UNCACHED(sat_ovl_req) = 0;
    R8(0xfffffe92) = 0x11;            /* purge the cache: the slave wrote the arena behind it */
#if MVC_TITLE_ROM
    if (!ok && gl_ent == 60) {
        gl_state = 0; gl_done[60] = 1; sat_gran[7] = ga_top = 0;
        sat_gran[1]++;
        return;
    }
#endif
#if MVC_ASSIST_ROM || MVC_MATCH_ROM
    /* An unsuccessful base load vetoes the optional entry until gl_reset.
       sat_gran counters are cumulative and must not gate a later match. */
#if MVC_JIN_ROM || MVC_MATCH_ROM == 2
#define GL_VETO() (gl_done[61] = gl_done[62] = 1)
#define GL_OPTIONAL(e) ((e) == 61u || (e) == 62u)
#define GL_COUNT 8u
#else
#define GL_VETO() (gl_done[62] = 1)
#define GL_OPTIONAL(e) ((e) == 62u)
#define GL_COUNT 7u
#endif
    if (!ok) GL_VETO();
#endif
    if (!ok) { gl_done[gl_ent] = 1; sat_gran[1]++; sat_gran[10] = UNCACHED(sat_ovl_rd); sat_gran[11] = gl_ent; gl_state = 0; return; }     /* a failed read: the fallback covers it */
    gl_n = ((u32)h[0] << 8) | h[1]; gl_dof = ((u32)h[4] << 24) | ((u32)h[5] << 16) | ((u32)h[6] << 8) | h[7]; gl_k = 0; gl_state = 2;
#if MVC_KEEP_BLOBS
    if (gl_an < 8u) { gl_ae[gl_an] = (u8)gl_ent; gl_ab[gl_an++] = (u16)(gl_base >> 6); }
#endif
}
/* Leave fresh ROM page indices available to the live granule fill path. */
#ifndef ROMG_DEMAND_RESERVE
#define ROMG_DEMAND_RESERVE 0
#endif
#if ROMG_DEMAND_RESERVE < 0 || ROMG_DEMAND_RESERVE >= ROMG_NT
#error "ROMG_DEMAND_RESERVE must leave at least one preload table"
#endif
#if ROMG_DEMAND_RESERVE > 0 && !defined(ROMG_FILL_N)
#error "ROMG_DEMAND_RESERVE requires a demand fill ring"
#endif
__attribute__((section(".cartcode"), noinline)) static void gl_enter(void)      /* a few hundred keys a tick: the index is filled from the blob's key list */
{
    const u8 *h = (const u8 *)(ROMG_ARENA + gl_base);
    u32 c = 0;
    while (gl_k < gl_n && c < 384u) {
        u32 key = ((u32)h[8 + 2 * gl_k] << 8) | h[9 + 2 * gl_k], p = key >> 6, g = key & 63u, ti = sat_gt_idx[p];
        if (!ti) {
#if MVC_MATCH_ROM
            if (gt_n >= ROMG_NT - ROMG_DEMAND_RESERVE) GL_VETO();
#endif
            if (gt_n >= ROMG_NT - ROMG_DEMAND_RESERVE) { sat_gran[5]++; gl_k++; c++; continue; }
            { u32 q; u16 *t = gt_tab + gt_n * 64u; for (q = 0; q < 64; q++) t[q] = 0; }
            ti = ++gt_n; sat_gt_idx[p] = (u16)ti;
        }
#if MVC_ASSIST_ROM || MVC_MATCH_ROM
        if (GL_OPTIONAL(gl_ent) && gt_tab[(ti - 1u) * 64u + g]) { gl_k++; c++; continue; }
#endif
        gt_tab[(ti - 1u) * 64u + g] = (u16)(((gl_base + gl_dof + 64u * gl_k) >> 6) + 1u);
        sat_gran[2]++; gl_k++; c++;
    }
    if (gl_k >= gl_n) {
#ifdef SAT_REPLAN_STAGE
        if (gl_ent >= 48u && gl_ent < 58u) gl_loaded_stage = (u8)gl_ent;
#endif
        gl_done[gl_ent] = 1; sat_gran[0]++; gl_state = 0; sat_gran[8] = gt_n;
    }
}
#if MVC_TITLE_ROM
#ifdef SAT_FLXTRA
#define fl_own (fl_own + FL_X)      /* it looks at the ring's third and fourth slot */
#include "title_preload.h"
#undef fl_own
#else
#include "title_preload.h"
#endif
#endif
static u32 gl_busy(void) { return gl_state != 0; }
static void gl_drain(void)      /* masked wait: a blob read in flight must end before another job uses the handshake (rom_fetch, ovl_load and the opcode piece call rom_drain first) */
{
    u32 n = 0;
    if (gl_state != 1) return;
    while (UNCACHED(sat_ovl_req) != 2u) { if (++n > 0x20000000u) { sat_gran[1]++; sat_fatal(0xe8, gl_ent); } MVC_WAIT_PUMP(n); }
    LDG_WAIT_DONE(0, n);
    gl_finish_read();
}
/* one step a vblank (mvc_rom_tick): enter keys, collect a finished read, or ask for the next blob the picks need (P1 first, P2 first, P1 second, P2 second, then the stage) */
#if MVC_ASSIST_ROM || MVC_MATCH_ROM
#if MVC_MATCH_ROM
#if MVC_ASSIST_ROM || MVC_JIN_ROM
#error "The match and assist trials share slot 62"
#endif
#include "match_rom.h"
#else
#include "assist_rom.h"
#endif
#endif
#if MVC_KEEP_BLOBS
#define GLK_FIRST && gl_rst != 2u      /* a full reset that waits stays one */
#else
#define GLK_FIRST
#endif
#if MVC_KEEP_BLOBS
#ifndef GLK_SEC
#define GLK_SEC __attribute__((section(".blk_k"), noinline))
#endif
#define GL_AT(i) ((u32)gl_ab[i] << 6)
#define GL_END(i) (GL_AT(i) + ((rom_gdir[gl_ae[i]][1] + 63u) & ~63u))
GLK_SEC static u32 gl_room(u32 bytes)      /* the lowest place where bytes fit between the blobs that are there */
{
    u32 b = 0, i;
    for (i = 0; i < gl_an; i++) if (b < GL_END(i) && GL_AT(i) < b + bytes) { b = GL_END(i); i = 0xffffffffu; }
    return b;
}
static u8 pf_pk[5];      /* defined below */
/* by the scheduler only, as gl_reset. The keys (up to 4,000) go in by portions of 384 with the interrupts let in between them: gl_rst 3 meanwhile, so the tick reads nothing and a new pick (gl_rst 1) is seen at the end */
#if MVC_KEEP_PACK && !MVC_STAGE_WAIT
#error "MVC_KEEP_PACK needs MVC_STAGE_WAIT: else the old stage is read again at every change of mind on the select screen"
#endif
GLK_SEC static void gl_keep(u32 sr)
{
    u32 i, n = 0;
#if MVC_KEEP_PACK      /* lane speed, off by default: the files that stay move down to the bottom, so nothing is left free below ga_top (the copies of game data lie above it only). gl_ab is always in order of address then: a new file goes on top of all. The stage's file is not kept: its number may still be the old one */
    u32 k, b, m;
#define GLK_STAGE(e) 0
#else
#define GLK_STAGE(e) ((e) == pf_pk[4])
#endif
    for (i = 0; i < gl_an; i++) {
        u32 e = gl_ae[i];
        if (e == 63u || e == pf_pk[0] || e == pf_pk[1] || e == pf_pk[2] || e == pf_pk[3] || GLK_STAGE(e)) { gl_ab[n] = gl_ab[i]; gl_ae[n++] = (u8)e; }
    }
    gl_reset(); gl_rst = 3;
    for (i = 0; i < n; i++) {
#if MVC_KEEP_PACK
        b = ga_top >> 2; m = GL_AT(i) >> 2;
        if (m != b) {      /* only after gl_reset: nobody finds a key; a read already under way in the slave is a hint only */
            for (k = 0; k < rom_gdir[gl_ae[i]][1]; k += 4u) {
                UNCACHED(((u32 *)ROMG_ARENA)[b++]) = UNCACHED(((u32 *)ROMG_ARENA)[m++]);
                if (!(k & 1020u)) { crit_out(sr); crit_in(); }
            }
            gl_ab[i] = (u16)(ga_top >> 6);
            R8(0xfffffe92) = 0x11;      /* purge the cache: written behind it */
        }
#endif
        const u8 *h = (const u8 *)(ROMG_ARENA + GL_AT(i));
        gl_ent = gl_ae[i]; gl_base = GL_AT(i); gl_an = (u8)(i + 1u);
        if (GL_END(i) > ga_top) ga_top = GL_END(i);
        gl_n = ((u32)h[0] << 8) | h[1]; gl_dof = ((u32)h[4] << 24) | ((u32)h[5] << 16) | ((u32)h[6] << 8) | h[7]; gl_k = 0; gl_state = 2;
        while (gl_state == 2) { gl_enter(); crit_out(sr); crit_in(); }
    }
    gl_held = (u8)n; sat_gran[7] = ga_top;
    if (gl_rst == 3u) { gl_rst = 0; rom_q_req &= ~2u; }
}
#define GL_TOP_FOR(bytes) (gl_held ? gl_room(bytes) : ga_top)
#else
#define GL_TOP_FOR(bytes) ga_top
#endif
static u32 gl_want(const u8 *pk)      /* 1 when something is still to load or enter */
{
    static const u8 ord[6] = { 5, 0, 2, 1, 3, 4 };     /* the common granules (entry 63) first, then P1 first, P2 first, P1 second, P2 second, the stage */
    u32 i;
#ifdef SAT_REPLAN_STAGE
    /* Stage-card changes can occur before fight entry. Only the scheduler can discard mappings. */
    if (RAMB[0x4105] == 8u && pk[4] >= 48u && pk[4] < 58u && gl_done[pk[4]] == GL_STAGE_RETRY)
        gl_rst = 1;
#endif
    if (gl_rst) {
        if (gl_state == 1) { if (UNCACHED(sat_ovl_req) == 2u) gl_finish_read(); else return 1; }
        rom_q_req |= 2u; return 1;      /* lane e3b (RUNTIME 75): the index and arena are cleared by the scheduler (mvc_rom_quiesce), not here in the vblank interrupt */
    }
    if (gl_state == 2) { gl_enter(); return 1; }
    if (gl_state == 1) { if (UNCACHED(sat_ovl_req) == 2u) gl_finish_read(); return 1; }
#if MVC_ASSIST_ROM || MVC_MATCH_ROM
    for (i = 0; i < GL_COUNT; i++) {
        u32 e = i >= 6 ? 68u - i : pk[ord[i]], bytes;
        if (GL_OPTIONAL(e)) {
            if (i < 6 || gl_done[e] || pk[4] < 48u || pk[4] >= 58u || !gl_done[pk[4]]
                || pk[0] >= 46u || pk[1] >= 46u || pk[2] >= 46u || pk[3] >= 46u
                || ga_top > ROMG_ARENA_BYTES || gt_n > ROMG_NT) continue;
#if MVC_MATCH_ROM
#if MVC_MATCH_ROM == 2
            if (e == 61u) {
                if (!mvc_stage5_room(pk, gl_done, RAMB[0x4105], RAMB[0x4160],
                                     ROMG_ARENA_BYTES - ga_top, ROMG_NT - gt_n, rom_gdir[e][1]))
                    continue;
            } else
#endif
            if (!mvc_match_room(pk, gl_done, RAMB[0x4105], RAMB[0x4160],
                                ROMG_ARENA_BYTES - ga_top, ROMG_NT - gt_n, rom_gdir[e][1]))
                continue;
#else
#if MVC_JIN_ROM
            if (e == 61u) {
                if (!mvc_jin_room(pk, RAMB[0x4105], RAMB[0x4008],
                                  ROMG_ARENA_BYTES - ga_top, ROMG_NT - gt_n, rom_gdir[e][1]))
                    continue;
            } else
#endif
            if (!mvc_assist_room(RAMB[0x4105], RAMB[0x4008],
                                    *(const u16 *)(RAMB + 0x40d8), *(const u16 *)(RAMB + 0x40da),
                                    ROMG_ARENA_BYTES - ga_top, ROMG_NT - gt_n, rom_gdir[e][1]))
                continue;
#endif
        }
#else
    for (i = 0; i < 6; i++) {
        u32 e = pk[ord[i]], bytes;
#endif
        if (e >= 64u || gl_done[e]) continue;
#if MVC_STAGE_RESERVE
        /* Stage zero is provisional in two-player selection. Keep room for
           one final stage. Leave fighter, graphics and piece timing alone. */
        if (e == 48u && mvc_stage_pending(RAMB[0x4105], RAMB[0x4160], RAMB[0x4180], RAMB[0x41b0])
            && mvc_stage_risk(rom_gdir, (ROMG_ARENA_BYTES - gl_tail_count * 128u) - ga_top)) continue;
#endif
        bytes = rom_gdir[e][1];
        if (!bytes) { gl_done[e] = 1; continue; }
#ifdef SAT_FLXTRA
        if (fl_in && GL_TOP_FOR(bytes) + bytes > FL_XTOP) { rom_q_req |= 4u; return 1; }      /* the scheduler gives the extra slots back first */
#endif
        if (GL_TOP_FOR(bytes) + bytes > ROMG_ARENA_BYTES
#ifdef SAT_ROMG_TAIL_TABLES
            - gl_tail_count * 128u
#endif
        ) {
#if MVC_KEEP_BLOBS
            if (gl_held) { gl_rst = 2; return 1; }      /* the gaps are too small: as before, everything new */
#endif
#if MVC_MATCH_ROM
            GL_VETO();
#endif
            gl_done[e] = 1;
#ifdef SAT_REPLAN_STAGE
            if (e >= 48u && e < 58u && gl_loaded_stage && gl_loaded_stage != e)
                gl_done[e] = GL_STAGE_RETRY;
#endif
            sat_gran[1]++;
            continue;
        }     /* no room: the demand loads cover it */
        if (UNCACHED(sat_ovl_req) || rf_pend != 0xffffu) return 1;     /* the handshake is busy: next tick */
        gl_ent = e;
#if MVC_KEEP_BLOBS
        gl_base = GL_TOP_FOR(bytes); if (((gl_base + bytes + 63u) & ~63u) > ga_top) ga_top = (gl_base + bytes + 63u) & ~63u; sat_gran[7] = ga_top;
#else
        gl_base = ga_top; ga_top = (ga_top + bytes + 63u) & ~63u; sat_gran[7] = ga_top;
#endif
       
        UNCACHED(sat_ovl_g) = 0x4000u | rom_gdir[e][0]; UNCACHED(sat_ovl_dst) = ROMG_ARENA + gl_base; UNCACHED(sat_ovl_cap) = bytes; UNCACHED(sat_ovl_ok) = 0; UNCACHED(sat_ovl_req) = 1;
        gl_state = 1;
        return 1;
    }
    return 0;
}
#else
u8 *mvc_romy(u32 a);
#define RF_IS_FRAME(pp) ((u32)(pp) - (u32)ROMD_BASE < (u32)ROMD_N * 4160u)
u8 *mvc_rfx(u32 a, u32 n)
{
    u32 p = (a >> 12) & 0x3ffu;
    (void)n;
#ifdef SAT_RFX_RACY
    if (!sat_romc[p]) mvc_romz(a);
    return ROMPG[p] + (a & 0xfffu);
#else
    { u8 *pp = ROMPG[p]; if (RF_IS_FRAME(pp)) return pp + (a & 0xfffu); }     /* lane e3b (RUNTIME 75): see the granule variant */
    return mvc_romy(a);
#endif
}
#endif
/* lane e3 (RUNTIME 64.4): mvc_rom_tick runs inside the real vblank interrupt, at any SH-2 instruction of the game; the drop of the old fighters' frames below changes sat_romc and ROMPG there. The window this
   leaves for a read between the sat_romc check and the ROMPG load of mvc_rfp was analysed and not reproduced; a delayed free (protocol P, 64.4) was tried and was WORSE under stress, so the free is immediate
   as before. Counters: sat_romd[12] demand loads taken inside the vblank handler, [13] drops of a fighter set. -DSAT_ROM_STRESS=N (diagnostic): the picks count as new every Nth tick of a fight. */
#ifdef SAT_ROM_STRESS
u8 sat_rom_stress;
#endif
#if MVC_STAGE_WAIT      /* lane art, off by default; the slave has the same rule (sat_gfx.c). On the select screen after a fight (0xff4107 or 0xff4125 is set) the stage number is the old fight's until 5 frames after the last player is done (states 1 to 10: still choosing). It was trusted: 18 sectors of the old stage were read from ROMG.BIN under the first cursor, and its piece list. sel_cage counts the frames of the card: a player who chooses holds it at 88, so the number counts 12 frames after the last one is done, then also a 0 */
GLK_SEC static u32 glk_stage(u32 mode, u32 ok, u32 sid, u32 card)
{
    u32 s = mode == 4u && (RAMB[0x4107] | RAMB[0x4125]);
    if (s && ((u32)RAMB[0x4180] - 1u < 10u || (u32)RAMB[0x41b0] - 1u < 10u)) sel_cage = 88;
    return ok && sid < 10u && (mode >= 8u || (mode == 4u && card && ((sid && !s) || sel_cage >= 100u))) ? 48u + sid : 0xffu;
}
#endif
#if MVC_BLOB_LATE      /* lane art, off by default, needs MVC_KEEP_BLOBS: on the select screen after a fight (0xff4107 or 0xff4125 is set) no new file of ROMG.BIN is begun before the last player is done (a state byte of 4 and more, none of 1 to 3). They are for the fight. Asked for at the first confirm, the file held the one request word while the game waited for a piece of its own: 15 to 21 fields without a game frame in 8 of 8 runs on b3, the first thing under the second cursor; and 28 fields before the first cursor for player 2's old picks. A file on its way is still taken in. If the states never get there, the VS card's hold waits for the files as for any other */
GLK_SEC static u32 glk_late(u32 mode)
{
    u32 a = RAMB[0x4180], b = RAMB[0x41b0];
    return mode == 4u && (RAMB[0x4107] | RAMB[0x4125]) && !gl_state && (a - 1u < 3u || b - 1u < 3u || (a | b) < 4u);
}
#endif
static u8 pf_stage_ok; static u8 pf_pk[5], pf_sig[5]; static u16 pf_l[ROMD_LISTMAX]; static u8 pf_cv[ROMD_LISTMAX];     /* [4]: the stage's list entry (48 + stage, lane align RUNTIME 69), 0xff until the stage is final */ static u32 pf_n, pf_i, pf_stable, pf_have;
/* lane e3b (RUNTIME 75): the owner of every mapping change the vblank interrupt asks for. mvc_rom_tick (interrupt, any instruction of a task) only sets requests; the scheduler (f_318, top of each pass: no task is running, so no lifted
   ROM read is in flight) gives the frames back and clears the granule index. What the interrupt still does itself: publish a prefetched piece in a free frame, enter keys of a new blob into free index tables (they add, they never remove). */
volatile u32 sat_rom_qn;
FL_SM2 void mvc_rom_quiesce(void)
{
    u32 sr = crit_in();
    if (rom_q_req & 1u) { rom_q_req &= ~1u; rom_drop_all(); sat_rom_qn++; }
#ifdef ROMGRAN
#ifdef SAT_FLXTRA
    if (rom_q_req & 4u) fl_give();      /* before the reset, which lets them in again */
#endif
    if ((rom_q_req & 2u) && gl_state != 1) {
        rom_q_req &= ~2u;
#if MVC_KEEP_BLOBS
        if (gl_rst == 1u && RAMB[0x4105] == 4u && RAMB[0x4160]) gl_keep(sr); else
#endif
        { gl_reset(); gl_rst = 0; }
    }
#endif
    crit_out(sr);
}
FL_SM3 void mvc_rom_tick(void)
{
    u32 mode = RAMB[0x4105], j, same = 1, ok;
    u32 sr;
    u8 fin[4], raw[4];
#ifdef SAT_ROM_STRESS
    if (sat_rom_stress && mode >= 8 && sat_dbg.vblanks % sat_rom_stress == 0) pf_have = 0;     /* in the fight only (every sat_rom_stress th tick): the select screen needs its character files */
#endif
    for (j = 0; j < 4; j++) raw[j] = RAMB[0x40b1 + 2 * j];
    ok = sel_picks(mode, raw, fin, 1) != 0;      /* lane preload: a pick counts at its confirm (sel_final.h), not after 180 still frames */
    for (j = 0; j < 4; j++) { u8 id = fin[j]; if (id != pf_pk[j]) { pf_pk[j] = id; same = 0; } }
#ifdef SAT_SOUND
    if (!same && sat_snd_on && fin[0] != 0xffu && fin[1] != 0xffu && fin[2] != 0xffu && fin[3] != 0xffu) mvc_audio_match_begin(fin);     /* the four fighters are final: the slave plans and loads their clips */
#endif
    {   /* lane align (RUNTIME 69): the stage's own piece list, from the card on (the game sets the stage byte about 80 frames after the card number: stage 0 is trusted after 100 frames, as the slave's planner does) */
        u32 sid = RAMB[0x4113], card = RAMB[0x4160];
#if MVC_STAGE_WAIT
        u8 e = (u8)glk_stage(mode, ok, sid, card);
#else
        u8 e = (ok && sid < 10u && (mode >= 8 || (mode == 4 && card && (sid != 0 || sel_cage >= 100u)))) ? (u8)(48u + sid) : 0xffu;
#endif
        if (e != pf_pk[4]) { pf_pk[4] = e; same = 0; }
        pf_stage_ok = (e != 0xffu) || (ok && sid >= 10u);     /* a stage without a list (10, 11) is as final as one with */
    }
    pf_stable = same ? pf_stable + 1 : 0;
    if (ok && !(pf_have && pf_sig[0] == pf_pk[0] && pf_sig[1] == pf_pk[1] && pf_sig[2] == pf_pk[2] && pf_sig[3] == pf_pk[3] && pf_sig[4] == pf_pk[4])) {   /* a new set of fighters: drop the old frames, list the new pieces (hot first, one fighter after the other in turn) */
        u32 r, f, k, n = 0, grow = pf_have;
        for (f = 0; f < 4; f++) if (pf_sig[f] != 0xffu && pf_sig[f] != pf_pk[f]) grow = 0;     /* the stage (entry 4) is not a fighter: a changed stage only adds a list, it never drops the frames the game may be reading (lane align, e_k01 E3 0x25264 when the stage byte moved at the card) */
        if (!grow) {    /* other fighters than before (a new match, or a pick taken back): the old frames go, at the next scheduler pass (mvc_rom_quiesce): no task has a ROM read in flight there, and this interrupt may have preempted one */
            rom_q_req |= 1u;
        }
#ifdef ROMGRAN
        { u32 chg = 0; for (f = 0; f < 4; f++) if (pf_sig[f] != 0xffu && pf_sig[f] != pf_pk[f]) chg = 1; if (chg GLK_FIRST) gl_rst = 1; }     /* other fighters than before: the granule files of the old ones go too, once a read in flight has ended (a stress drop of the frames keeps them) */
#endif
        /* lane preload (RUNTIME 67): the picks now arrive one at a time during the select screen (a pick counts at its confirm). A set that only grows (P1's team, then the CPU team at the stage card) drops nothing: every frame is kept and
           the new pieces go into free frames. So the cache is not full of the first picks, each fighter gets at most a quarter of the frames (ROMD_N / 4 pieces, hot first) */
        /* lane align (RUNTIME 69): the lists are merged by cover, not in turns: an entry is piece | cover << 10 (cover = the share of the fights with this fighter or stage that read the piece, 0 to 63, tools/build/fightpack.py);
           each step takes the head with the highest cover among the five lists (ties: the lower position, which is the old turn by turn order when every cover is 0). Each list gives at most ROMD_N / 4 pieces. */
        {
            u32 ptr[5], cnt[5], base[5], seen[32];
            for (k = 0; k < 32; k++) seen[k] = 0;
            for (f = 0; f < 5; f++) {
                u32 id = pf_pk[f]; ptr[f] = 0; cnt[f] = 0; base[f] = 0;
                if (id >= 64u) continue;
                base[f] = rom_lt[id][0]; cnt[f] = rom_lt[id][1];
#ifndef SAT_PICK_OLD
                if (cnt[f] > ROMD_N / 4u) cnt[f] = ROMD_N / 4u;
#endif
            }
            (void)r;
            while (n < ROMD_LISTMAX) {
                u32 bf = 5, bc = 0, bp = 0;
                for (f = 0; f < 5; f++) {
                    while (ptr[f] < cnt[f]) { u32 d = rom_ll[base[f] + ptr[f]] & 0x3ffu; if (seen[d >> 5] >> (d & 31) & 1u) ptr[f]++; else break; }
                    if (ptr[f] < cnt[f]) {
                        u32 c = rom_ll[base[f] + ptr[f]] >> 10;
                        if (bf == 5 || c > bc || (c == bc && ptr[f] < bp)) { bf = f; bc = c; bp = ptr[f]; }
                    }
                }
                if (bf == 5) break;
                { u32 d = rom_ll[base[bf] + ptr[bf]] & 0x3ffu; seen[d >> 5] |= 1u << (d & 31); pf_cv[n] = (u8)(bc); pf_l[n++] = (u16)d; ptr[bf]++; }
            }
        }
        pf_n = n; pf_i = 0; pf_have = 1; for (j = 0; j < 5; j++) pf_sig[j] = pf_pk[j]; sat_romd[7]++; sat_romd[8] = n;
    }
#ifdef ROMGRAN
    gl_active = 0;
#if MVC_TITLE_ROM
    if (!sat_gran[9] && (gl_done[60] >= 2 || (!gl_done[60] && (!mode || gl_ent == 60)))) {
        sr = crit_in();
        mvc_title_tick(mode, ok);
        crit_out(sr);
    }
#endif
#if MVC_BLOB_LATE
    if (glk_late(mode)) ;
    else
#endif
    if (ok || gl_rst) { u8 gk[6]; for (j = 0; j < 5; j++) gk[j] = pf_pk[j]; gk[5] = ok ? 63u : 0xffu; sr = crit_in(); gl_active = gl_want(gk); crit_out(sr); }
#endif
    sr = crit_in();
    if (rf_pend != 0xffffu) {       /* a prefetch is in flight: collect it when the slave is done, never wait here */
        if (UNCACHED(sat_ovl_req) == 2u) { if (!sat_romc[rf_pend_p]) rom_finish(rf_pend_p, rf_pend, 1, 0); rf_pend = 0xffffu; }
        crit_out(sr);
        return;
    }
    if (rom_q_req & 1u) { sat_rom_hold = 1; crit_out(sr); return; }      /* no prefetch while the frames of the old picks are still to be given back */
    if (pf_i < pf_n) {
        sat_rom_hold = 1;
        #ifdef ROM_HOLD_FILES
        if (UNCACHED(sat_disc_busy) || UNCACHED(sat_ovl_req)) { sat_romd[10]++; crit_out(sr); return; }
#else
        if (UNCACHED(sat_ovl_req)) { sat_romd[10]++; crit_out(sr); return; }       /* an open stage or character file no longer blocks a prefetch: the slave suspends it (sat_gfx.c disc_suspend) */
#endif
        while (pf_i < pf_n && sat_romc[pf_l[pf_i]]) pf_i++;
        if (pf_i < pf_n) {
            u32 v = rom_pick(1);
            if (v == 0xffffu) pf_i = pf_n;
            else { rf_pend = v; rf_pend_p = pf_l[pf_i];
#ifdef SAT_ROM_EVICT
                rf_rk_pend = pf_i;
#endif
                rf_p[v] = 0; rf_sc_pend = pf_cv[pf_i]; rom_issue(rf_pend_p, v); pf_i++; }
        }
    } else sat_rom_hold = 0;
    crit_out(sr);
}
/* lane align (RUNTIME 69): AvP's rule, no loads in a fight. At the VS card the game is held (its vblank interrupt is not run, the picture and the disc go on) until everything the match needs is in: the lists of the four fighters and
   the stage are built and loaded, no prefetch is in flight, the slave has no file, stage pack or character on its way (sat_load_idle). At most LD_HOLD_MAX vblanks (a timeout is counted and the demand loads stay as the fallback).
   sat_ldg[22] vblanks held, [23] holds that ended by the timeout, [24] holds. -DSAT_LDHOLD_OFF leaves the game running. */
volatile u32 sat_load_idle;
#ifndef LD_HOLD_MAX
#define LD_HOLD_MAX 900u
#endif
#ifndef LD_SLAVE_REL
#define LD_SLAVE_REL LD_HOLD_MAX     /* lane align2 (RUNTIME 73): frames the hold waits when only the slave is not idle (its stage store and character files stream at the CD speed) */
#endif
#ifndef FS_HOLD_MAX
#define FS_HOLD_MAX 900u
#endif
#ifndef FS_MASTER_MAX
#define FS_MASTER_MAX 400u     /* vblanks the fight start hold waits for the master's own lists (a list that is never done must not hold the fight) */
#endif
#ifndef FS_HOLD_MIN
#define FS_HOLD_MIN 2u
#endif
static u32 ld_fs_armed, ld_fs_n, ld_fs_seq, ld_fs_spare __attribute__((used));
#ifdef SAT_SOUND
/* lane sound3: once the loads are done the fight start hold waits a few more vblanks for the sound driver's match clips (the slave reads them in full steps while the game is held), at most SND_HOLD_MAX; the rest loads in the fight as before. mvc_audio_old = the lane sound2 behaviour (no wait). */
#ifndef SND_HOLD_MAX
#define SND_HOLD_MAX 20u
#endif
static u32 ld_snd_n;
u8 sat_snd_hold_max = SND_HOLD_MAX;
u8 sat_snd_mblock = 2;       /* lane sound3: no CD music in the fight and, 1: while the VS card is up, 2: from the character select on (lab byte, poke 0 for the old behaviour) */
#ifndef MVC_PLAN_MAX_KB
#define MVC_PLAN_MAX_KB 120UL
#endif
u8 sat_snd_plan8 = (u8)(MVC_PLAN_MAX_KB / 8UL);     /* the match plan cap in units of 8 KB (120 KB = 15) */     /* run time (poke an exact byte): the cap in vblanks, lab arms */
static u32 snd_hold_ok(void)
{
    if (!sat_snd_on || mvc_audio_old || mvc_audio_match_ready()) return 1;
    return ++ld_snd_n > sat_snd_hold_max;
}
#define SND_HOLD_RESET() (ld_snd_n = 0)
#else
#define snd_hold_ok() 1
#define SND_HOLD_RESET() ((void)0)
#endif
static u32 ld_hold_n, ld_hold_done, ld_hold_sl, ld_hold_gate, ld_hold_go, ld_hold_gf0;
extern volatile u32 sat_ld_hold_on;
/* lane loadfin (RUNTIME 76): what the master still waits for, the causes of the hold except the slave (32): used by the VS card hold and by the fight start hold */
static u32 ld_pend_master(void)
{
    return (!pf_have ? 1u : 0u) | (!pf_stage_ok ? 2u : 0u) | ((pf_sig[0] != pf_pk[0] || pf_sig[1] != pf_pk[1] || pf_sig[2] != pf_pk[2] || pf_sig[3] != pf_pk[3] || pf_sig[4] != pf_pk[4]) ? 4u : 0u) | (pf_i < pf_n ? 8u : 0u) | (rf_pend != 0xffffu ? 16u : 0u)
#ifdef SAT_OVL
        | (ovl_pend != 0xffffu ? 64u : 0u)
#endif
#ifdef ROMGRAN
        | ((gl_active || gl_rst) ? 128u : 0u)
#endif
#ifdef OVM_LISTS
        | (ovm_busy() ? 256u : 0u)
#endif
        ;
}
#ifdef SAT_FILLPRE
/* lane disc2 (docs/notes/lanes/93-disc2.md), DIAGNOSTIC ONLY, never in a release image: the ceiling of the first use granule fills. fillpre_list.h (outside git, from the miss log of the same benchmark fight) names the ROMD.BIN sectors the fight asks for; they are all filled in the fight start hold,
   so the fight window has no fill left to wait for. The ring must be big enough (build FP). */
#include "fillpre_list.h"
static u32 fillpre_done;
static void fillpre_run(void) { u32 i; if (fillpre_done) return; fillpre_done = 1; for (i = 0; i < sizeof fillpre_sec / sizeof fillpre_sec[0]; i++) { u32 s = fillpre_sec[i], p = s / 3u, k = s % 3u; if (k < 2u) gl_fill((p << 12) | (k << 11), 1); } }
#define FILLPRE_RUN() fillpre_run()
#else
#define FILLPRE_RUN() ((void)0)
#endif
#ifdef SAT_HWHY
u32 sat_hwhy[16];      /* diagnostic (lane disc2): per held vblank of the fight start hold, how often each pending bit of ld_pend_master (0..8), the slave not idle (9), the load sequence not reached (10) held it */
#endif
#if MVC_DEMO_HOLD
u32 mvc_ld_hold_fs(void) __attribute__((noinline));      /* lane art: the fight hold, renamed; mvc_ld_hold is the demo hold wrapper in sat_gfx.c (low RAM), which calls it. High RAM code keeps its size */
u32 mvc_ld_hold_fs(void)
#else
u32 mvc_ld_hold(void)
#endif
{
    u32 mode = RAMB[0x4105], pend, pend_why;
#ifdef SAT_LDHOLD_OFF
    return 0;
#endif
#ifndef SAT_FSHOLD_OFF
    /* lane loadfin (RUNTIME 74): the hold goes on into the first frames of the fight until the slave is idle (the select and VS art is given back at mode 8, so the fighters and stage files that did not fit the pool at the VS card load now, and the stage pack is built into VDP2), at most FS_HOLD_MAX vblanks. The last picture (the VS card) stays on the screen. Armed by a VS card hold of this match. */
    if (mode == 8u && ld_fs_armed) {
#if defined(SAT_LOADIND) && defined(SAT_SOUND) && defined(SAT_LOADIND_EARLY_CLEAN)
        u32 previous_sound_wait = ld_snd_n;
#endif
        if (
#ifdef SAT_LOADIND
            UNCACHED(sat_loadind_closing) ||
#endif
            (ld_fs_n >= FS_HOLD_MIN && ((UNCACHED(sat_load_idle) && UNCACHED(sat_load_seq) >= ld_fs_seq && (!ld_pend_master() || ld_fs_n >= FS_MASTER_MAX) && snd_hold_ok()) || ld_fs_n >= FS_HOLD_MAX))) {
#ifdef SAT_LOADIND
            if (!sat_gfx_loadind_release()) {
                sat_ldg[10]++;
                R16(0x21000000) = 0xffff;   /* wake slave to replot the clean frozen list */
                return 1;
            }
#if defined(SAT_SOUND) && defined(SAT_LOADIND_EARLY_CLEAN)
            UNCACHED(sat_loadind_audio_tail) = 0;
#endif
#endif
            ld_fs_armed = 0; FILLPRE_RUN(); SND_HOLD_RESET(); if (ld_fs_n >= FS_HOLD_MAX) sat_ldg[23]++; sat_ld_hold_on = 0;
            return 0; }
        ld_fs_n++; sat_ldg[10]++; sat_ld_hold_on = 1;
#ifdef SAT_LOADIND
        UNCACHED(sat_loadind_frames) = ld_fs_n;
#if defined(SAT_SOUND) && defined(SAT_LOADIND_EARLY_CLEAN)
        /* Only hide early while audio is the remaining wait. A clean frozen
           list may then reach the display while the slave services audio. */
        UNCACHED(sat_loadind_audio_tail) = ld_snd_n != previous_sound_wait &&
            ld_snd_n + 32u >= sat_snd_hold_max;
#endif
#endif
#ifdef SAT_HWHY
        { u32 w_ = ld_pend_master(), b_; for (b_ = 0; b_ < 9u; b_++) if ((w_ >> b_) & 1u) sat_hwhy[b_]++; if (!UNCACHED(sat_load_idle)) sat_hwhy[9]++; if (!(UNCACHED(sat_load_seq) >= ld_fs_seq)) sat_hwhy[10]++; }
#endif
        sat_gfx_hold_snap();
        if (ld_fs_n == 1) ld_fs_seq = UNCACHED(sat_hold_seq);
        R16(0x21000000) = 0xffff;
        return 1;
    }
    if (mode != 4u && mode != 8u) ld_fs_armed = 0;
    if (mode == 4u && !RAMB[0x4160]) ld_fs_armed = 0;
#endif
    if (mode != 4u || !RAMB[0x4160]) { ld_hold_n = 0; ld_hold_done = 0; ld_hold_sl = 0; ld_hold_gate = 0; ld_hold_go = 0; sat_ld_hold_on = 0; return 0; }
    ld_fs_armed = 1; ld_fs_n = 0;
#ifndef SAT_VSHOLD_ON
    sat_ld_hold_on = 0; return 0;      /* lane loadfin (RUNTIME 76): no hold at the VS card: the card runs and the loads go on beside it; the fight start hold waits for what is left (frozen time k01 396 vblanks to about 100) */
#endif
    if (ld_hold_done) { sat_ld_hold_on = 0; return 0; }
#ifndef SAT_HOLDGATE_OFF
    {   /* lane loadfin (RUNTIME 74): the hold starts when the match is decided: the CPU team written (SEL_CAGE_N game frames at the card) and the stage byte set (or 100 game frames at the card). Before, it started at the card and the master took the picks of the first frames as final */
        u32 gf = *(const u16 *)(RAMB + 0x448a), el;
        if (!ld_hold_gate) { ld_hold_gf0 = gf; ld_hold_gate = 1; }
        el = (gf - ld_hold_gf0) & 0xffffu;
        if (!ld_hold_go) { if (el >= SEL_CAGE_N && (RAMB[0x4113] || el >= 100u)) ld_hold_go = 1; else { sat_ld_hold_on = 0; return 0; } }
    }
#endif
    pend_why = ld_pend_master() | (!UNCACHED(sat_load_idle) ? 32u : 0u);
    pend = pend_why != 0;
    if (!pend) { ld_hold_done = 1; sat_ld_hold_on = 0; return 0; }
    if (pend_why == 32u) { if (++ld_hold_sl >= LD_SLAVE_REL) { ld_hold_done = 1; sat_ldg[27]++; sat_ld_hold_on = 0; return 0; } } else ld_hold_sl = 0;     /* only the slave is not idle (worst four on stage 1: its stage store or a file that never finishes): 300 frames, counted in sat_ldg[27] */
    if (ld_hold_n >= LD_HOLD_MAX) { ld_hold_done = 1; sat_ldg[23]++; sat_ldg[26] = pend_why; sat_ld_hold_on = 0; return 0; }     /* why it timed out: bits 1 no list, 2 stage not final, 4 list outdated, 8 list not done, 16 prefetch in flight, 32 slave not idle, 64 group in flight, 128 granule blob */
    if (!ld_hold_n) sat_ldg[24]++;
    ld_hold_n++; sat_ldg[22]++; sat_ld_hold_on = 1;
#ifndef SAT_HOLDWAKE_OFF
    sat_gfx_hold_snap();            /* lane loadfin (RUNTIME 74): the slave's copies of the game state are refreshed and the slave is woken every held vblank. The slave runs its idle loop (the hold service of RUNTIME 73) only when woken, and the held game flips no picture: the service never ran (1,054 idle wakeups on k01, none with the hold on) and the planner kept the select screen state of the last flip */
    R16(0x21000000) = 0xffff;
#endif
    return 1;
}
#ifdef SAT_E3_PROBE
void mvc_rom_probe(u32 *o)      /* lane e3: see bj_note */
{
    u32 k;
    o[3] = rf_pend; o[4] = rf_pend_p; o[5] = rf_clk;
    for (k = 0; k < 7; k++) {
        u32 a = sat_cpu.a[k], pg = (a >> 12) & 0x3ffu, *w = o + 8 + 3 * k;
        const u8 *pp;
        w[0] = w[1] = w[2] = 0;
        if (a >= 0x400000u) continue;
        pp = ROMPG[pg];
        w[0] = sat_romc[pg] | (0xffu << 8);
        if ((u32)pp >= ROMD_BASE && (u32)pp < ROMD_BASE + ROMD_N * 4160u) { u32 v = ((u32)pp - ROMD_BASE) / 4160u; w[0] = sat_romc[pg] | v << 8 | (u32)rf_p[v] << 16; }
        w[1] = (u32)pp;
        pp += ((a - 2u) & 0xfffu);
        w[2] = (u32)pp[0] << 24 | (u32)pp[1] << 16 | (u32)pp[2] << 8 | pp[3];
    }
}
#endif
#endif

/* Start up sync, both directions (runtime lane 4). The arcade board's start up takes SAT_BOOT_IRQS (9) vblank interrupts before the game writes its start marker (byte 0xff4114 = 1, word 0x100); the
   golden's IRQ 9 is the first to see it. Too slow (marker not set by the 9th interrupt): later interrupts are dropped (sat_vblank). Too quick (marker set after fewer than 9 interrupts, since the
   graphics RAM clears are native islands now): the scheduler runs no task until the 10th interrupt is in, which is the point the arcade's marker task wakes from its first wait; the marker
   word reads 0 meanwhile (as at the golden's IRQ 0 to 8; boot_marker keeps it) and comes back at the entry of IRQ 9. The vblank handler runs as normal, so the frame counter, the random state and the IRQ index stay on the golden. */
#ifndef SAT_BOOT_IRQS
#define SAT_BOOT_IRQS 9
#endif
static u32 boot_sync = 1, boot_hold, boot_marker;
u32 boot_dropped, boot_held;
static void boot_latch(void)   /* the marker appeared early: hide it and hold the tasks */
{
    u32 m = r16(0xff4114);
    if (boot_sync && !boot_hold && m && sat_dbg.vblanks < SAT_BOOT_IRQS) { boot_marker = m; w16(0xff4114, 0); boot_hold = 1; }
}
static int boot_gate(void)   /* 1: do not run a task now */
{
#ifndef SAT_NO_BOOT_SYNC
    if (!boot_sync) return 0;
    boot_latch();
    if (boot_hold) {
        if (sat_dbg.vblanks < SAT_BOOT_IRQS + 1) { boot_held++; return 1; }
        boot_hold = 0; boot_sync = 0;   /* the marker word came back at the 10th interrupt's entry (sat_vblank) */
    }
    if (r16(0xff4114)) boot_sync = 0;
#endif
    return 0;
}
#ifdef SAT_GT_RING
/* lane mastercpu (diagnostic build): master cycles (FRC ticks, /8) each task record used in one vblank, without the vblank handler's own time: sat_tk_ring[vblank mod 64][0..15], [16] = the vblank number, [17] = handler ticks */
u32 sat_tk_acc[16], sat_tk_ring[64][18], sat_tk_hdl, sat_tk_hdl_row;
#endif
static void run_task(int i)
{
    u32 r = REC(i), st = r8(r);
#ifdef SAT_GT_RING
    u32 tk0 = (u16)R16(0xfffffe12u), tkh0 = sat_tk_hdl;
#endif
    cur = i;
    PADD_T(PKS_D0 + (st == 4 ? PKS_H4 : st == 8 ? PKS_H8 : PKS_HC));
    /* 0x34c..0x362: push 0x33e, d0.w, a0; save a7; remember the current record */
    cpu.a[7] -= 4; w32(cpu.a[7], 0x33e); cpu.a[7] -= 2; w16(cpu.a[7], cpu.d[0]); cpu.a[7] -= 4; w32(cpu.a[7], cpu.a[0]); w32(G_SSP, cpu.a[7]); w32(G_CUR, cpu.a[0]);
    LOWW(cpu.d[1], (u32)(s32)(signed char)st);
    sat_dbg.task_runs++;
#ifdef SAT_QP
    if ((u32)i == BN_POLL_SLOT) sat_dbg.idle_passes++;     /* the wait loop: the probe counts the slice as idle time (the write sets its idle phase, the next task run clears it) */
#endif
    if (st == 0xc) {
        u32 *sp = task_stk[i] + TSTK / 4;
        BN_WORK();
        OVL_DROP(i);
        int k;
        w8(r, 8); cpu.a[1] = r32(r + 4); cpu.a[4] = r32(r + 0xc); set_mask(0); in_user = 1;
        *--sp = (u32)task_tramp;
        for (k = 0; k < 6; k++) *--sp = 0;
        cpu.a[7] = cpu.a[4];
        sat_switch(&sched_sp, (u32)sp);
    } else if (st == 4 || st == 8) {
        if (st == 4) w8(r, 8);
        cpu.a[7] -= 4; w32(cpu.a[7], r32(r + 4)); cpu.a[7] -= 2; w16(cpu.a[7], r16(r + 2)); cpu.a[1] = r32(r + 8);
        set_mask(((r16(r + 2) >> 8) & 7) >= 2); cpu.a[7] += 6; cpu.a[7] = cpu.a[1]; in_user = 1;
        if (!task_sp[i]) sat_fatal(0xe6, (u32)i);
        sat_switch(&sched_sp, task_sp[i]);
    } else sat_fatal(0xe5, st | (u32)i << 8);
#ifdef SAT_GT_RING
    sat_tk_acc[i & 15] += (u32)(u16)((u16)R16(0xfffffe12u) - (u16)tk0) - (sat_tk_hdl - tkh0);
#endif
    cur = -1;
}
#if defined(SAT_BENCH) || defined(SAT_IRQQ)
#ifdef SAT_IRQQ
u8 sat_iq_defer;       /* set while the rule's real vblank does its work: sat_pad_tick then only polls the pad (the words go to the game with the interrupt, sat_pad_publish) */
#endif
/* the real vblank's own work when the game interrupt is not taken at once (benchmark rule, lane irqtime rule): pad, VDP1 frame change, hand-off snapshot, ROM and overlay ticks; 1 = the game is held at the VS card (no game interrupt) */
static u32 __attribute__((noinline)) vb_work(void)
{
    sat_pad_tick();
    sat_gfx_snapshot();
#ifdef ROMDEMAND
    if (!in_irq) { MVC_OVL_TICK(); mvc_rom_tick(); }
    if (!in_irq && mvc_ld_hold()) return 1;
#endif
#ifdef SAT_CLIP_PATTERN      /* lane steady30 (105), diagnostic for the Yaba clip only: a real vblank the replayed model pattern gives no game interrupt (sat_gfx.c sat_clip_skip) */
    { extern u32 sat_clip_skip(void); if (sat_clip_skip()) return 1; }
#endif
    return 0;
}
#endif
#ifdef SAT_BENCH
/* ---- lane bench (RUNTIME 82): the fixed benchmark ------------------------------------------------------------------------------------------------------------------------
   Why: the game's vblank interrupt (the lifted handler 0x54a) advances the frame counter 0xff448a and the random state 0xff4494 and wakes the sleeping tasks. It lands where the real vblank finds the master, so what
   the game draws from its random state, and the frame in which an input is read, follow the timing of the build (layout, disc waits). In the arcade it lands with every task asleep.
   Rule while sat_bn_on: the real vblank does the video work (pad, VDP1, hand-off snapshot, ROM and overlay ticks) and marks the game interrupt pending (bn_pend); the interrupt itself (the handler and the graphics
   hand-off in it) is delivered by the scheduler at the end of the first pass that runs no task (the idle pass), once however many vblanks went by; the input script is keyed by the number of delivered interrupts.
   The game then sees one interrupt per round of its tasks, whatever the image, and every game word is a function of the interrupt count. The fight start is the first delivery with the mode byte 0xff4105 = 8; at every
   300th delivery from it the state is hashed (fighter structs, 64 KB of work RAM in 4 KB blocks, ROM granules and code groups touched since the fight began). */
#ifndef SAT_BN_ON
#define SAT_BN_ON 3          /* bit 0 interrupt at the idle pass, bit 1 script keyed by delivered interrupts; -DSAT_BN_ON=0: an observe image (poke sat_bn_on=3 for the benchmark) */
#endif
u8 sat_bn_on = SAT_BN_ON;
u32 sat_bn_irq;                    /* interrupts delivered */
u32 sat_bn[8] __attribute__((section(".lwbss")));                     /* 0 vblanks merged into a pending game interrupt, 4 most real vblanks one interrupt waited for the idle pass, 2 fight start (interrupt number), 3 fight start seen, 5 deliveries forced by age (no quiet pass in 13 vblanks), 6 the same at the fight start */
#ifdef SAT_BN_BLK
#define BN_HW 24
#elif defined(SAT_BN_FIGHTSET)
#define BN_HW 11      /* lane m1proof: 8 + the game ticks since boot, the forced and the quiet deliveries of the rule at the snapshot */
#else
#define BN_HW 8
#endif
u32 sat_bn_h[13][BN_HW] __attribute__((section(".lwbss")));           /* per snapshot (delivery 300 i after the fight start, i = 0..12): 0 that count + 1, 1 fighter structs, 2 granule bitmap, 3 group bitmap, 4 all of the 64 KB game work RAM, 5 random state, 6 picks, 7 stage and partners; 8..23 (SAT_BN_BLK) the 16 blocks of 4 KB */
u8 sat_bn_g[1024];
u8 sat_bn_og[64] __attribute__((section(".lwbss")));
#ifdef SAT_BN_PASS
/* diagnostic (observe image, high RAM to spare only without the hot slots): one word a scheduler pass, ring of 2,048: bits 0..15 the task slots that ran, 16..22 the tick byte 0xff4114 (low 7 bits) at the end of the pass,
   23 a game interrupt handler ran in it, 24 a real vblank came in it, 25..31 the frame counter 0xff448a (low 7 bits) at the end. Read with mvy.py --dumpsym sat_bn_pl:8192,sat_bn_pi:4 */
u32 sat_bn_pl[2048], sat_bn_pi;
u32 sat_bn_yl[1024], sat_bn_yi;     /* every trap 3 (sleep) and trap 4 (yield): pc | slot << 24 | 1 << 28 for a sleep; 0xffffffff = a game interrupt handler ran. mvy.py --dumpsym sat_bn_yl:4096,sat_bn_yi:4 */
#define BN_PL_IRQ() (sat_bn_pl[sat_bn_pi & 2047u] |= 1u << 23)
#define BN_PL_VB() (sat_bn_pl[sat_bn_pi & 2047u] |= 1u << 24)
#endif
#ifndef BN_AGE_MAX
#define BN_AGE_MAX 12u
#endif
static volatile u32 bn_pend; static u32 bn_age;
static void vblank_game(u32 *sp, int hw);
void sat_pad_script(void);
#ifdef SAT_PACE
#error SAT_BENCH is for unpaced images
#endif
static u32 bn_hash(const u8 *p, u32 n)
{
    const u32 *w = (const u32 *)p; u32 h = 0x811c9dc5u;
    for (n >>= 2; n; n--) { h = ((h << 5) | (h >> 27)) ^ *w++; h *= 0x9e3779b1u; }
    return h;
}
#ifdef SAT_BN_FIGHTSET
/* lane m1proof (docs/notes/lanes/91-m1proof.md), diagnostic only, not in any release image: the delivery rule is switched AT THE FIGHT START, inside the game interrupt that sees mode 8, so that the arms of an A/B share the whole history up to that
   interrupt and the switch lands on the same interrupt in every run (a poke from outside lands a few vblanks late, different each run). The bytes are poked at any time before the fight (they change nothing until the fight starts):
   sat_fs_iq = value for sat_iq_on, sat_fs_bn = value for sat_bn_on (0xff = leave as built), sat_fs_skew = from the fight start the input script is read this many interrupts late (the failing control of the per tick state check). */
u8 sat_fs_iq = 0xff, sat_fs_bn = 0xff, sat_fs_skew;
#ifdef SAT_IRQQ
extern u8 sat_iq_on;
extern u32 sat_iq[8];
#endif
#endif
#ifndef BN_SNAP
#define BN_SNAP 300u      /* delivered interrupts between two state snapshots (13 of them from the fight start); lane m1proof builds the diagnostic images with 16 or 40 to find the first interrupt where two arms part */
#endif
static void bn_note(void)   /* before every game interrupt (both modes): the fight start and the snapshots */
{
    u32 k;
    if (!sat_bn[3] && RAMB[0x4105] == 8u) { u32 i; sat_bn[3] = 1; sat_bn[2] = sat_bn_irq; sat_bn[6] = sat_bn[5]; for (i = 0; i < sizeof sat_bn_g; i++) sat_bn_g[i] = 0; for (i = 0; i < sizeof sat_bn_og; i++) sat_bn_og[i] = 0;
#ifdef SAT_BN_FIGHTSET
        if (sat_fs_bn != 0xffu) sat_bn_on = sat_fs_bn;
#ifdef SAT_IRQQ
        if (sat_fs_iq != 0xffu) sat_iq_on = sat_fs_iq;
#endif
#endif
    }
    k = sat_bn_irq - sat_bn[2];
    if (sat_bn[3] && k % BN_SNAP == 0u && k / BN_SNAP <= 12u) {
        u32 *o = sat_bn_h[k / BN_SNAP];
        o[0] = k + 1u; o[1] = bn_hash(RAMB + 0x3000, 0x1000); o[2] = bn_hash(sat_bn_g, sizeof sat_bn_g); o[3] = bn_hash(sat_bn_og, sizeof sat_bn_og); o[4] = bn_hash(RAMB, 0x10000);
        o[5] = r16(0xff4494) | (bn_hash(RAMB + 0x20c, 16) & 0xffff0000u);                                               /* random state, hash of its table 0xff020c..0xff021b */
        o[6] = (u32)RAMB[0x40b1] << 24 | (u32)RAMB[0x40b3] << 16 | (u32)RAMB[0x40b5] << 8 | RAMB[0x40b7];            /* the four picks */
        o[7] = (u32)RAMB[0x4113] << 24 | (u32)RAMB[0x40d9] << 16 | (u32)RAMB[0x40db] << 8 | (RAMB[0x4160] & 0xffu);   /* stage, the two special partners, the stage card byte */
#ifdef SAT_BN_BLK
        { u32 i; for (i = 0; i < 16u; i++) o[8 + i] = bn_hash(RAMB + i * 0x1000u, 0x1000); }
#elif defined(SAT_BN_FIGHTSET)
        o[8] = sat_dbg.gtick;      /* the game's own tick count (as the last interrupt saw it), and the forced and quiet deliveries so far (sat_iq[3], sat_iq[2]; 0 without the rule) */
#ifdef SAT_IRQQ
        o[9] = sat_iq[3]; o[10] = sat_iq[2];
#else
        o[9] = o[10] = 0;
#endif
#endif
    }
}
static void bn_vblank(void)    /* the real vblank under the benchmark rules (called from vblank_game): pad, VDP1, snapshot, ROM and overlay ticks, the hold; then the game interrupt is only marked */
{
    if (vb_work()) return;      /* the game waits at the VS card for the match load: no game interrupt */
    if (in_irq) return;
    if (bn_pend) { sat_bn[0]++; if (++bn_age > sat_bn[4]) sat_bn[4] = bn_age; }
    bn_pend = 1;
}
static void bn_deliver(void)    /* the scheduler's idle pass: the game interrupt that the real vblank left pending */
{
    u32 sr = crit_in();
    bn_pend = 0; bn_age = 0;
    sat_pad_script();
    vblank_game(0, 0);     /* hw = 0: the counters and the handler only */
    crit_out(sr);
}
#endif
#ifdef SAT_IRQQ
/* ---- lane irqtime (docs/notes/lanes/83-irqtime.md): the game interrupt at a quiet point in normal play -----------------------------------------------------------------------------------
   In the arcade the 68000 usually finishes its frame work before the vblank, so the interrupt lands while the game idles in its wait loop. Here the master is slower and the real vblank lands inside the frame tasks
   in 22 to 42 percent of the interrupts (lane bench 82.1): the handler wakes tasks that have not slept yet, the tick is lost, the master idles until the next interrupt.
   Rule while sat_iq_on (a run time byte, default SAT_IQ_ON = 0; not before the start up sync is done, not under the benchmark's own rule): the real vblank does all of its work at once exactly as in a normal build (pad poll,
   VDP1 frame change, hand-off snapshot, ROM and overlay ticks, the load hold) and queues the game interrupt (iq_q, at most sat_iq_cap entries). The scheduler delivers the OLDEST queued interrupt at the end of the first pass in which no task
   did more than poll (the wait loop: -DBN_POLL_PC, as the benchmark). Nothing is dropped or merged: every real vblank that would have given an interrupt queues exactly one, and each is delivered once, in order. When the oldest
   has waited sat_iq_cap real vblanks without a quiet pass, the next real vblank delivers it at once, in the interrupt, as a normal build would have (counted: sat_iq[3]). The input: the pad is polled at the real vblank and its word kept
   with the queued interrupt; it reaches the game's input words (and the input script, keyed by the interrupt's own index) when that interrupt is delivered, so every sample is used once, in order. sat_dbg.vblanks counts delivered interrupts (and holds). */
#ifdef SAT_PACE
#error SAT_IRQQ is for unpaced images
#endif
#ifndef SAT_IQ_ON
#define SAT_IQ_ON 0
#endif
#ifndef SAT_IQ_CAP
#define SAT_IQ_CAP 2
#endif
u8 sat_iq_on = SAT_IQ_ON;      /* run time switch: 1 = quiet point delivery */
#ifdef SAT_IQ_LOG
u8 sat_iq_cap = SAT_IQ_CAP;    /* longest wait of a queued interrupt for a quiet pass, in real vblanks (1 to 4): a run time byte in the diagnostic image, a constant otherwise */
#else
#define sat_iq_cap SAT_IQ_CAP
#endif
u32 sat_iq[8] __attribute__((section(".lwbss")));       /* 0 real vblanks seen by the rule, 1 queued, 2 delivered at a quiet pass, 3 forced by the cap, 4 real vblanks that came inside a handler (not queued, as a normal build drops them), 5 held (VS card), 6 longest queue, 7 sum of the waits in real vblanks */
static u32 iq_h, iq_age;                                /* oldest entry, real vblanks it has waited */
u32 sat_iq_n __attribute__((section(".lwbss")));        /* entries queued now */
#define iq_n sat_iq_n
#ifdef SAT_PAD2
static u32 iq_raw[4];                                   /* per queued interrupt: both pads sampled at its vblank */
#else
static u16 iq_raw[4];                                   /* legacy recipe, port 1 only */
#endif
static u32 iq_cur_raw; static u32 iq_pub;
void sat_pad_publish(u32 raw);
static void vblank_game(u32 *sp, int hw);
#ifdef SAT_IQ_LOG
/* diagnostic copies of the counters for the fight window only (game mode 0xff4105 >= 8), the same indexes as sat_iq and sat_iq_dh, the pad check sum, and the failing control (-DSAT_IQ_DROP=N: every Nth delivery is silently not made) */
u32 sat_iqf[8] __attribute__((section(".lwbss"))), sat_iqdf[5] __attribute__((section(".lwbss")));
u32 sat_iq_dh[5] __attribute__((section(".lwbss")));    /* delivered interrupts by wait in real vblanks: 0..3, 4 or more */
#ifdef SAT_IQ_BM       /* the proof image (no wait log: low RAM): which interrupt indexes were given their input words */
#ifdef SAT_IQ_BM_HIGH   /* lane recipe (86): the proof image of the final recipe (marks, hot slots) has 640 B too little low RAM; the bitmap goes to high RAM, which has 3,344 B spare there without the benchmark switch */
u8 sat_iq_bm[2048];
#else
u8 sat_iq_bm[2048] __attribute__((section(".lwbss")));
#endif   /* sat_iq_bm: bit k = the input words of interrupt index k were given to the game (once; sat_iq_dup counts a second time) */
u32 sat_iq_dup;
#endif
u32 sat_iq_ck, sat_iq_pn;     /* check sum and count of the input words the game was given at each delivered interrupt (key = its index, the I/O words 0x804000 and 0x804010) */
#define IQF(i, n) do { if (RAMB[0x4105] >= 8u) sat_iqf[i] += (n); } while (0)
#else
#define IQF(i, n) ((void)0)
#endif
#ifdef SAT_IQ_LOG
/* diagnostic (switch off or on): the landing place of every game interrupt (task slot 0..15, 16 the scheduler, 17 inside a handler) and what followed: sat_iql[c] = {interrupts, game ticks gained before the next interrupt, cycles of the real vblank's video work, cycles of the handler} (FRC /8 ticks, so x8) */
u32 sat_iql[18][4] __attribute__((section(".lwbss")));
static u32 iq_cls, iq_lp, iq_lt, iq_t0, iq_t1;
u32 sat_iq_vcyc __attribute__((section(".lwbss")));    /* cycles / 8 of the real vblank's video work under the rule (the normal path books it in sat_iql[c][2]) */
static inline u32 iq_frc(void) { u32 h = R8(0xfffffe12u), l = R8(0xfffffe13u); return (h << 8) | l; }
static inline u32 iq_landing(void) { return in_irq ? 17u : (cur < 0 ? 16u : (u32)cur & 15u); }
#endif
extern void home_pads(int); extern volatile unsigned char home_tape;
static void iq_deliver(u32 *sp, u32 forced)
{
    u32 sr = crit_in();
#ifdef SAT_IQ_LOG
    u32 w = iq_age;
#endif
    iq_cur_raw = iq_raw[iq_h & 3u]; iq_pub = 1;
    iq_h++; iq_n--; iq_age = (iq_n && iq_age && !home_tape) ? iq_age - 1u : 0u;      /* the next entry was queued one real vblank after this one; while practice records or plays (cap 127) the count starts again at each delivery: vblanks dropped then made it creep to the cap, and an interrupt was forced into a running step */
#ifdef SAT_IQ_DROP
    { static u32 dn; if (++dn % (SAT_IQ_DROP) == 0u) { crit_out(sr); return; } }     /* the failing control: this interrupt is silently lost (its pad word too) */
#endif
    sat_iq[forced ? 3 : 2]++;
#ifdef SAT_IQ_LOG
    sat_iq[7] += w; sat_iq_dh[w > 4u ? 4u : w]++;
    IQF(forced ? 3 : 2, 1); IQF(7, w);
    if (RAMB[0x4105] >= 8u) sat_iqdf[w > 4u ? 4u : w]++;
#endif
#ifdef SAT_IQ_LOG
    iq_cls = forced ? iq_landing() : 16u;
#endif
    home_pads(cur); vblank_game(sp, 0); home_pads(99);
    crit_out(sr);
}
static void iq_vblank(u32 *sp)    /* a real vblank under the rule (called from vblank_game, hw = 1) */
{
    u32 cap = sat_iq_cap;
#ifdef SAT_IQ_LOG
    u32 f0 = iq_frc();
#endif
#ifdef SAT_IQ_LOG
    sat_iq[0]++; IQF(0, 1);
#endif
    {   u32 held;
        sat_iq_defer = 1; held = vb_work(); sat_iq_defer = 0;
#ifdef SAT_IQ_LOG
        sat_iq_vcyc += (iq_frc() - f0) & 0xffffu;
#endif
        if (held) {
#ifdef SAT_IQ_LOG
            sat_iq[5]++; IQF(5, 1);
#endif
            sat_dbg.vblanks++; sat_dbg.ticks_irq++; return; }      /* the game waits at the VS card for the match load: no game interrupt (the index is used up, as in a normal build) */
    }
    if (in_irq) {
#ifdef SAT_IQ_LOG
        sat_iq[4]++; IQF(4, 1);
#endif
        return;
    }
#ifdef SAT_IQ_LOG
    if (cap - 1u > 3u) cap = 2u;      /* a poke outside 1 to 4: the default */
#endif
#ifdef MVC_HOME_LIVE
    cap=home_irq(iq_n); int paused=(s32)cap<0; cap&=0xffu;
#endif
    if (iq_n && ++iq_age >= cap) iq_deliver(sp, 1);      /* the oldest has waited the cap: deliver it now, here in the interrupt */
    if (!iq_n) iq_age = 0;
#ifdef MVC_HOME_LIVE
    if (paused) return;
#endif
    iq_raw[(iq_h + iq_n) & 3u] = sat_pad_raw; iq_n++;
#ifdef SAT_IQ_LOG
    sat_iq[1]++; IQF(1, 1);
    if (iq_n > sat_iq[6]) sat_iq[6] = iq_n;
#endif
}
#endif
/* the scheduler loop 0x318..0x34a; interrupts are open from 0x342 to 0x324 (the sr = 0x2000 at 0x33e to the sr = 0x2600 at 0x324) */
void f_318(void)
{
    u32 sa7 = cpu.a[7];
    for (;;) {
        int ran = 0;
#ifdef SAT_READOUT
        u32 ro_p0, ro_i0;
#endif
#ifdef SAT_PACE
        u32 pass_u0 = sat_pace_used;
#endif
#ifdef ROMDEMAND
        if (rom_q_req) mvc_rom_quiesce();
#endif
#ifdef SAT_QP
        bn_work = 0;
#endif
#ifdef SAT_READOUT
        ro_p0 = ro_frc(); ro_i0 = sat_ro_irq_t;      /* the readout's T and I: this pass's time, less the real vblank interrupts inside it */
#endif
#ifdef HOME_PAD_PASS
        { extern void home_pass(void); home_pass(); }     /* lane home, off by default: outside fights the pads belong to the pass (home_match.c) */
#endif
        PKC(0x318); w8(G_FLAG, 0); PKC(0x31c); cpu.a[0] = 0xff0000; PKC(0x320); LOWW(cpu.d[0], 15);
        for (;;) {
            u32 st;
            PKC(0x324);
            set_mask(1);
            PADD_T(14 + 12);
            if (r8(G_FLAG)) { PADD_T(10); break; }
            st = r8(cpu.a[0]); LOWB(cpu.d[1], st);
            PADD_T(8 + 8 + 8 + (st >= 4 ? 10 : 12 + 16));
            if (st >= 4 && !boot_gate()) {
#ifdef SAT_BN_PASS
                sat_bn_pl[sat_bn_pi & 2047u] |= 1u << ((cpu.a[0] - 0xff0000u) / 0x20u);
#endif
                run_task((cpu.a[0] - 0xff0000u) / 0x20u); ran = 1; cpu.a[7] = sa7; PKC(0x33e); }
            set_mask(0);
            PKC(0x342); cpu.a[0] += 0x20; PKC(0x346);
            LOWW(cpu.d[0], cpu.d[0] - 1);
            if ((cpu.d[0] & 0xffff) == 0xffff) { PADD_T(4); PKC(0x34a); break; }
        }
        if (!ran) sat_dbg.idle_passes++;
#ifdef SAT_READOUT
        { u32 d = (ro_frc() - ro_p0) & 0xffffu, irq = sat_ro_irq_t - ro_i0; d = d > irq ? d - irq : 0;      /* a pass in which no task did more than poll is idle time */
#ifdef SAT_QP
          if (bn_work) sat_ro_t_t += d; else sat_ro_i_t += d; }
#else
          sat_ro_t_t += d; }
#endif
#endif
#ifdef SAT_BN_PASS
        { u32 *e = &sat_bn_pl[sat_bn_pi & 2047u]; *e = (*e & ((3u << 23) | 0xffffu)) | ((u32)(RAMB[0x4114] & 0x7fu) << 16) | ((u32)(RAMB[0x448b] & 0x7fu) << 25); sat_bn_pi++; sat_bn_pl[sat_bn_pi & 2047u] = 0; }
#endif
#ifdef SAT_BENCH
        if (bn_pend && (!bn_work || bn_age >= BN_AGE_MAX)) { if (bn_work) sat_bn[5]++; bn_deliver(); }     /* a quiet pass (no task did more than poll); or, when none comes in 13 vblanks, the next pass (counted in sat_bn[5]) */
#endif
#ifdef SAT_IRQQ
        if (iq_n && !bn_work) iq_deliver(0, 0);     /* lane irqtime: a quiet pass delivers the oldest queued game interrupt */
#ifdef MVC_HOME_LIVE
        if (home_freeze) {
            u32 saved=crit_in();
            if(home_freeze && !rom_q_req) home_boundary();
            crit_out(saved);
        }
#endif
#endif
#ifdef SAT_PACE
        if (!ran) pace_idle_acc += sat_pace_used - pass_u0;
#endif
    }
}

/* ---- vblank: pad, graphics hand-off, then the board's level 2 handler (0x54a) on the supervisor stack ---- */
#ifndef SAT_VBT_N
#define SAT_VBT_N 512
#endif
u32 sat_vbt[SAT_VBT_N][10] __attribute__((section(".lwbss")));
#ifdef SAT_VBC_N
#ifndef SAT_VBD_N
#define SAT_VBD_N 256
#define SAT_VBD_FROM 0
#endif
u16 sat_vbc[SAT_VBC_N] __attribute__((section(".lwbss")));
#if SAT_VBD_N > 512
u16 sat_vbd[SAT_VBD_N][4];      /* a long window (the whole route) goes to high RAM, low RAM has no room */
#else
u16 sat_vbd[SAT_VBD_N][4] __attribute__((section(".lwbss")));
#endif
#endif
static void vblank_game(u32 *sp, int hw);
#ifdef SAT_PACE
static void pace_video(void)
{
    sat_pad_tick();
    sat_gfx_snapshot();
#ifdef ROMDEMAND
    if (!in_irq) { MVC_OVL_TICK(); mvc_rom_tick(); }
#endif
}
#endif
#ifdef SAT_HO_RING
static u16 ho_vb_t0;
#endif
#ifdef SAT_READOUT
static void sat_vblank_body(u32 *sp);
void sat_vblank(u32 *sp)      /* lane console (94): the readout's counters and the time the real vblank interrupt takes */
{
    u32 t0 = ro_frc();
    sat_ro_real_vb();
    sat_vblank_body(sp);
    sat_ro_irq_t += (ro_frc() - t0) & 0xffffu;
}
static void sat_vblank_body(u32 *sp)
#else
void sat_vblank(u32 *sp)
#endif
{
#ifdef SAT_HO_RING
    ho_vb_t0 = ho_frc();
#endif
    R32(0x25fe00a4) = ~1u;
    R32(0x25fe00a0) = sat_scu_ims;     /* the SCU masks everything when it accepts an interrupt: put the mask back */
#ifdef SAT_SOUND
#ifdef SAT_SND_AUTO_GF
    if (!sat_snd_on && snd_auto_ok && (u32)*(const u16 *)(RAMB + 0x448a) >= (u32)SAT_SND_AUTO_GF) sat_snd_on = 1;     /* lane music (102): sound goes on by itself at this game frame (the start up with the mailbox hook live from the first vblank stalls; lane sound's runs poked the byte at game frame 60 for the same reason) */
#endif
    if (sat_snd_on) { u32 gm = RAMB[0x4105];
#ifdef MVC_AUDIO_DLOG_N
        { extern volatile u32 mvc_audio_gmode; mvc_audio_gmode = gm; }
#endif
#if MVC_BLOCK_ONCE      /* lane speed, off by default: ONE write a field. Two (1, then 2 in a fight) let the slave read the 1 in between: its driver took the fight for over and the tune was off until the next one */
        { u32 b = ((sat_snd_mblock == 1u && ((gm == 4u && RAMB[0x4160]) || (gm >= 8u && gm < 12u))) || (sat_snd_mblock >= 2u && (gm == 4u || (gm >= 8u && gm < 12u))));
#ifdef MVC_AUDIO_STREAM
        if (gm >= 8u && gm < 12u) b = 2u;
#endif
        mvc_audio_music_block = (u8)b; }
#else
        mvc_audio_music_block = (u8)((sat_snd_mblock == 1u && ((gm == 4u && RAMB[0x4160]) || (gm >= 8u && gm < 12u))) || (sat_snd_mblock >= 2u && (gm == 4u || (gm >= 8u && gm < 12u)))); 
#ifdef MVC_AUDIO_STREAM
        if (gm >= 8u && gm < 12u) mvc_audio_music_block = 2u;     /* lane music2 (104): in a fight the stage music is streamed (the driver reads the value 2) */
#endif
#endif
        mvc_audio_gframe = *(const u16 *)(RAMB + 0x448a); mvc_audio_frame(); QSRAM[0x1f] = 0xff; }     /* the Z80's part: take the block the game wrote (it ends it with 0x61801f = 0) and answer ready */
#endif
#ifndef SAT_NO_BOOT_SYNC
    /* Start up sync (runtime lane 2). The board's start up takes exactly 9 vblank interrupts before the game writes its start marker (word 0xff4114 becomes 0x100; the golden's IRQ 9 is the
       first at pc 0x318, in all 25 routes). The Saturn's start up code (VRAM and object RAM clear tasks through the I/O calls) takes longer, so more vblanks arrive and the game's frame counter
       0xff448a and random state 0xff4494, which its handler advances once per interrupt, run ahead of the arcade's for ever. Until the marker is set the game is handed at most 9 vblanks,
       later ones in that window are dropped; sat_dbg.vblanks then counts the interrupts the game took, which is the arcade's IRQ index. */
    if (boot_hold && sat_dbg.vblanks == SAT_BOOT_IRQS) w16(0xff4114, boot_marker);   /* the golden's IRQ 9 is the first to see the marker */
    if (boot_sync && !boot_hold) {
        boot_latch();
        if (!boot_hold) {
            if (r16(0xff4114)) boot_sync = 0;
            else if (sat_dbg.vblanks >= SAT_BOOT_IRQS) { boot_dropped++; return; }
        }
    }
#endif
#ifdef SAT_PACE
#ifdef SAT_PACE_EARLY
    /* early rule (a console that must not slow the game): a vblank that was held pending while the master waited for the disc (interrupts masked) arrives with the game's clock short of its frame: the wait was not
       68000 time, so the arcade would not have taken the interrupt yet. It is dropped; the next real vblank (or the hold) delivers it. Any other early vblank is taken at once (the game runs behind the arcade) */
    if (pace_on && !in_irq && pace_stall) { pace_stall = 0; sat_pace_dbg[4]++; if (!PACE_OVER()) return; }
#else
    /* strict rule (default): the game's vblank interrupt is taken only when its clock has used the frame's grant, never at the real vblank before that. A real vblank that finds the game short of its grant only
       does the video work (pad, VDP1 frame change) and is remembered (pace_vbs); the hold takes the interrupt at once when the clock gets there, so the game follows the arcade's tick, random and mode sequence even
       where the SH-2 is slower than the 68000 (then the game runs slower than 60 Hz in those frames) */
    /* a real vblank that comes while the handler runs (in_irq) is the same case: the clock is short of the next grant. It used to fall through to vblank_game, which counted it as an interrupt and dropped it, so the interrupt index ran one ahead of the game's from there on (inputs, traces and halts keyed by it shifted) */
    if (pace_on && (in_irq || !PACE_OVER())) { pace_vbs = 1; sat_pace_dbg[2]++; pace_video(); return; }
#endif
#endif
#ifdef SAT_GT_RING
    { u32 h0 = (u16)R16(0xfffffe12u); vblank_game(sp, 1); sat_tk_hdl += (u32)(u16)((u16)R16(0xfffffe12u) - (u16)h0); sat_tk_hdl_row += (u32)(u16)((u16)R16(0xfffffe12u) - (u16)h0); }
#else
    vblank_game(sp, 1);
#endif
}
#ifdef SAT_GT_RING
u8 sat_gt_ring[4096];   /* lane mastercpu (diagnostic build only): game ticks gained between this vblank entry and the one before it (0, 1, 2 ...), index = vblank count mod 4096; read at the end of a run (mvy.py --dumpsym) and set against the V lines' task run counts */
#endif
volatile u8 sat_gtick_b;    /* a clean 8 bit count of the game's ticks for the kit's console readout (SatReadoutCfg.tick_byte): the game's own byte 0xff4114 has a flag in bit 7 and wraps at 128 */
#if MVC_OBJ_HOLD && MVC_OBJ_HOLD_OUT
static void obj_turn(u32 v)
{
    ObjTwo *q = OBJ2; const int irq = irq_now(); unsigned show, next;
    __asm__ ("" : "+r"(q));      /* one address for both words: the function has to fit the padding */
    next = obj_hold(&q->h, v, q->busy, irq && OBJ_HOLD_MODE, &show);
    q->busy = 0;
    bank_switch(next);
    sat_gfx_flip(OBJB[show], irq);
}
#endif
static void vblank_game(u32 *sp, int hw)
{
    static Cpu save;
    static int smask;
#ifdef SAT_BN_PASS
    if (hw) BN_PL_VB();
#endif
#ifdef SAT_BENCH
    if (hw && (sat_bn_on & 1)) { bn_vblank(); return; }     /* a real vblank under the benchmark rules: the video work only, the game interrupt is delivered at the idle pass (bn_deliver) */
#endif
#ifdef SAT_IRQQ
    if (hw && sat_iq_on && !boot_sync) { iq_vblank(sp); return; }     /* lane irqtime: the video work now, the game interrupt queued for a quiet pass */
#endif
#ifdef SAT_IQ_LOG
    if (hw) iq_cls = iq_landing();
    iq_t0 = iq_t1 = iq_frc();
#endif
    sat_dbg.vblanks++;
#ifdef SAT_HO_RING
    sat_ho_row = sat_ho_ring[sat_dbg.vblanks & 255u];
    { u32 k; for (k = 0; k < 20; k++) sat_ho_row[k] = 0; sat_ho_row[17] = (u16)sat_dbg.vblanks; sat_ho_row[15] = hw ? ho_vb_t0 : 0; }
    HO(0);
#endif
    { u32 t = RAMB[0x4114] & 0x7fu, d = (t - sat_dbg.gt_last) & 0x7fu; sat_dbg.gt_last = t; if (d <= 8u) sat_dbg.gtick += d; sat_gtick_b = (u8)sat_dbg.gtick;
#ifdef SAT_GT_RING
      sat_gt_ring[sat_dbg.vblanks & 4095u] = (u8)(d <= 8u ? d : 9u);
      { u32 *row = sat_tk_ring[sat_dbg.vblanks & 63u], k; for (k = 0; k < 16; k++) { row[k] = sat_tk_acc[k]; sat_tk_acc[k] = 0; } row[16] = sat_dbg.vblanks; row[17] = sat_tk_hdl_row; sat_tk_hdl_row = 0; }
#endif
    }     /* the game's tick byte (RUNTIME 67): a jump of more than 8 is a reset at a mode change, not ticks */
#ifdef SAT_PACE
    QSRAM[0x1f] = 0xff;     /* the sound Z80 takes the command block the game wrote (the game ends it with 0x61801f = 0) within a frame and answers 0xff (ready): the arcade's consumer (0xc54) sends one block a frame. Without it the game's sound queue stops after the first block and a wait that depends on it runs a frame longer than the arcade's (golden IRQ 399 to 412) */
#endif
#ifdef SAT_RASTER_PROBE
    { u16 f = R16(0xfffffe12u); sat_dbg.vblank_dt = (u16)(f - sat_frc_vb); sat_frc_vb = f; }   /* free running timer, /8: frame period and the raster interrupt's offset from vblank in */
#endif
    if (sat_dbg.vblanks <= SAT_VBT_N) {    /* boot trace (runtime lane 2): at each of the first SAT_VBT_N (512) vblank entries the game words the arcade golden holds at the same IRQ, to find where the Saturn start up differs (tools/build/boottrace.py) */
        u32 *e = sat_vbt[sat_dbg.vblanks - 1];
        e[0] = sat_dbg.vblanks - 1; e[1] = r16(0xff448a); e[2] = r16(0xff4114); e[3] = r16(0xff4494); e[4] = r16(0xff4104); e[5] = sat_dbg.task_runs; e[6] = sat_dbg.idle_passes; e[7] = in_user | (in_irq << 1) | ((u32)(cur & 0xff) << 8); e[8] = sp ? sp[13] : 0; e[9] = sp ? sp[14] : 0;   /* interrupted pc and sr */
    }
#ifdef SAT_VBC_N      /* compact trace (lane pacing, tools/build/pacetrace.py): a 16 bit hash of the tick, frame, random and mode words (0xff4114, 0xff448a, 0xff4494, 0xff4104) at each of the first SAT_VBC_N vblank entries, and the four words themselves for SAT_VBD_N entries from SAT_VBD_FROM */
    if (sat_dbg.vblanks <= SAT_VBC_N) {
        u32 t = r16(0xff4114), f = r16(0xff448a), r = r16(0xff4494), m = r16(0xff4104), k = sat_dbg.vblanks - 1;
        sat_vbc[k] = (u16)((((t * 31u + f) * 31u + r) * 31u + m) * 2654435761u >> 12);
        if (k >= SAT_VBD_FROM && k < SAT_VBD_FROM + SAT_VBD_N) { u16 *e = sat_vbd[k - SAT_VBD_FROM]; e[0] = t; e[1] = f; e[2] = r; e[3] = m; }
    }
#endif
    if (hw) {
        sat_pad_tick();
        HO(1);
        sat_gfx_snapshot();
#ifdef ROMDEMAND
        if (!in_irq) { MVC_OVL_TICK(); mvc_rom_tick(); }
#endif
        HO(4);
#ifdef SAT_IQ_LOG
        iq_t1 = iq_frc();
#endif
    }
#ifdef SAT_IRQQ
    else if (iq_pub) { iq_pub = 0; sat_pad_publish(iq_cur_raw);
#ifdef SAT_IQ_LOG
        { u32 k = sat_dbg.vblanks - 1u, w = ((u32)*(volatile u16 *)(IOIMG + 0x4000) << 16) | *(volatile u16 *)(IOIMG + 0x4010); sat_iq_ck = ((sat_iq_ck << 5) | (sat_iq_ck >> 27)) ^ (w + k * 0x9e3779b1u); sat_iq_pn++; 
#ifdef SAT_IQ_BM
          if (k < 16384u) { if (sat_iq_bm[k >> 3] & (1u << (k & 7u))) sat_iq_dup++; sat_iq_bm[k >> 3] |= (u8)(1u << (k & 7u)); }
#endif
        }
#endif
    }       /* the pad word of the delivered interrupt's own vblank, and the script row of its own index */
#endif
#ifdef SAT_PACE
    else { extern void sat_pad_script(void); sat_pad_script(); }
#endif
#ifdef ROMDEMAND
    if (hw && !in_irq && mvc_ld_hold()) { sat_dbg.ticks_irq++; return; }      /* lane align (RUNTIME 69): the game waits at the VS card for the match load. lane e3b (RUNTIME 75): the handler exit counter is also written on this early return; the Ymir phase probe takes it as the end of the handler phase (tools/ymir README, mvp::OnWrite on sat_dbg + 12), and without it kept the master in the handler phase for ever after the first hold */
#endif
    /* debug hold (tools/build/ramcmp.py): a harness writes sat_halt_at = N over the MCP bridge; at the N-th vblank entry (0 based, the golden IRQ index) the runtime spins here with sat_halted = 1 so RAM can be read as the arcade golden has it at that interrupt; writing another value releases it */
    if (sat_dbg.vblanks - 1 == UNCACHED(sat_halt_at)) { UNCACHED(sat_halted) = 1; while (UNCACHED(sat_halt_at) == sat_dbg.vblanks - 1) ; UNCACHED(sat_halted) = 0; }   /* uncached view: the harness writes the words behind the cache */
    if (in_irq) return;
#ifdef SAT_BENCH
    bn_note();
#ifdef SAT_BN_PASS
    BN_PL_IRQ(); BN_YL(0xffffffffu);
#endif
#endif
#ifdef SAT_PACE
    pace_vbs = 0;
#ifdef SAT_PACE_SLACK
    {   /* the pacing rule in slack terms: slack' = max(slack, 0) - one frame + what this interrupt costs the 68000 (acceptance 44 cycles plus the handler's own cycles) */
        s32 s0 = sat_pace_used, gn, c;
        if (!pace_on && sat_dbg.vblanks - 1 >= SAT_PACE_K0) { pace_on = 1; s0 = 0; }      /* the first grant is anchored here: used + one frame */
        if (pace_on) gn = (s0 < 0 ? 0 : s0) - (s32)PACE_B; else gn = PACE_FAR;
        sat_pace_dbg[0] = pace_on; sat_pace_dbg[5] = (u32)s0;
        if (sat_dbg.vblanks <= 512) { sat_pace_slack[sat_dbg.vblanks - 1] = s0; sat_pace_busy[sat_dbg.vblanks - 1] = (s32)((s0 - pace_s_prev) - (s32)(pace_idle_acc - pace_idle_prev)); sat_pace_u[sat_dbg.vblanks - 1] = s0; }
        pace_idle_prev = pace_idle_acc;
        if (s0 < 0) sat_pace_dbg[2]++; else { sat_pace_dbg[3]++; if ((u32)s0 > sat_pace_dbg[9]) sat_pace_dbg[9] = (u32)s0; }
        pace_frac += 4; if (pace_frac >= 10) { pace_frac -= 10; gn--; }
        sat_pace_used = PACE_FAR + 44;      /* no hold inside the handler */
        save = cpu; smask = mask;
        in_irq = 1; mask = 1;
        cpu.a[7] = (in_user ? r32(G_SSP) : cpu.a[7]) - 6;
        HO(5);
#if MVC_OBJ_HOLD
        obj_busy = RAMB[0xf60e];
#endif
        f_54a();
        sat_gfx_irq_end();
        HO(14);
        in_irq = 0; mask = smask;
        cpu = save;
        c = sat_pace_used - PACE_FAR;
        if (sat_dbg.vblanks <= 512) sat_pace_cost[sat_dbg.vblanks - 1] = c;
        sat_pace_dbg[7] = (u32)c; if ((u32)c > sat_pace_dbg[8]) sat_pace_dbg[8] = (u32)c;
        sat_pace_used = pace_on ? gn + c : PACE_FAR;
        pace_s_prev = sat_pace_used;
    }
#else
    {   /* the pacing rule: the next grant is min(used, grant) + one frame, less what this interrupt costs the 68000 (acceptance 44 cycles plus the handler's own cycles) */
        u32 u0 = sat_pace_used, g = sat_pace_grant, gn, c;
        if (pace_on) gn = ((s32)(u0 - g) < 0 ? u0 : g) + PACE_B; else gn = u0 + PACE_B;
        sat_pace_dbg[0] = pace_on; sat_pace_dbg[5] = u0; sat_pace_dbg[6] = g;
        if (sat_dbg.vblanks <= 512) { sat_pace_slack[sat_dbg.vblanks - 1] = (s32)(u0 - g); sat_pace_busy[sat_dbg.vblanks - 1] = (s32)((u0 - pace_u_prev) - (pace_idle_acc - pace_idle_prev)); }
#ifdef SAT_PACE_DBG
        { static u32 kp; if (sat_dbg.vblanks <= 512) sat_pace_kern[sat_dbg.vblanks - 1] = (s32)(pace_kacc - kp); kp = pace_kacc; }
#endif
        if (sat_dbg.vblanks <= 512) sat_pace_u[sat_dbg.vblanks - 1] = (s32)u0;
        pace_u_prev = u0; pace_idle_prev = pace_idle_acc;
        if ((s32)(u0 - g) < 0) sat_pace_dbg[2]++; else { sat_pace_dbg[3]++; if (u0 - g > sat_pace_dbg[9]) sat_pace_dbg[9] = u0 - g; }
        pace_frac += 4; if (pace_frac >= 10) { pace_frac -= 10; gn++; }
        sat_pace_grant = u0 + 0x40000000u;      /* no hold inside the handler */
        sat_pace_used = u0 + 44;
        save = cpu; smask = mask;
        in_irq = 1; mask = 1;
        cpu.a[7] = (in_user ? r32(G_SSP) : cpu.a[7]) - 6;
        HO(5);
#if MVC_OBJ_HOLD
        obj_busy = RAMB[0xf60e];
#endif
        f_54a();
        sat_gfx_irq_end();
        HO(14);
        in_irq = 0; mask = smask;
        cpu = save;
        c = sat_pace_used - u0;
        if (sat_dbg.vblanks <= 512) sat_pace_cost[sat_dbg.vblanks - 1] = (s32)c;
        sat_pace_dbg[7] = c; if (c > sat_pace_dbg[8]) sat_pace_dbg[8] = c;
        sat_pace_used = u0;
        if (!pace_on && sat_dbg.vblanks - 1 >= SAT_PACE_K0) pace_on = 1;
        sat_pace_grant = pace_on ? gn - c : u0 + 0x40000000u;
    }
#endif
#else
    save = cpu; smask = mask;
    in_irq = 1; mask = 1;
    cpu.a[7] = (in_user ? r32(G_SSP) : cpu.a[7]) - 6;
    HO(5);
#if MVC_OBJ_HOLD
    obj_busy = RAMB[0xf60e];
#endif
    f_54a();
    sat_gfx_irq_end();
    HO(14);
    in_irq = 0; mask = smask;
    cpu = save;
#endif
    sat_dbg.ticks_irq++;
#ifdef SAT_BENCH
    sat_bn_irq++;
#endif
#ifdef SAT_IQ_LOG
    {   /* the landing place of this interrupt and the ticks gained since the one before (the tick byte, as sat_dbg.gtick takes it) */
        u32 t = RAMB[0x4114] & 0x7fu, d = (t - iq_lt) & 0x7fu, e = iq_frc();
        if (d <= 8u) sat_iql[iq_lp][1] += d;
        iq_lt = t; iq_lp = iq_cls;
        sat_iql[iq_cls][0]++; sat_iql[iq_cls][2] += (iq_t1 - iq_t0) & 0xffffu; sat_iql[iq_cls][3] += (e - iq_t1) & 0xffffu;
    }
#endif
}

/* ---- level 4 raster interrupt (arcade: CPS-B word 0x804150 = the scanline, handler 0x564). From the boss stage the board takes one level 4 interrupt a frame, at an instruction
   boundary with the 68000 mask open, and runs the lifted handler f_564. Here: the game's write to 0x804150 programs SCU timer 0 (compare register T0C) for that line, the SCU
   timer 0 interrupt (vector 0x43, SH-2 level 12) enters sat_raster_entry (ctx.S) with every interrupt masked, and sat_raster() runs f_564 exactly as sat_vblank() runs f_54a.
   The 68000 mask (SR 0x2600 / 0x2700 in the game) is the SH-2 mask 0xf0, so one flag covers level 2 and level 4. ---- */
#define SCU(o) R32(0x25fe0000u + (o))
u32 sat_scu_ims = 0xfffffffeu;       /* SCU interrupt mask: bit 0 vblank in, bit 3 timer 0 */
extern void f_564(void);   /* the lifted level 4 handler; images built from a function list without it get the weak stub below: a raster interrupt then stops with E1 0x564 */
__attribute__((weak)) void f_564(void) { sat_fatal(0xe1, 0x564); }
static void raster_arm(u32 v)
{
    u32 line = v & 0x1ffu;
    sat_dbg.raster_line = line;
    if (line == 0 || line >= 262) { sat_scu_ims |= 8u; }   /* the game writes 0x0106 (beyond the last line) while no raster interrupt is wanted */
    else { SCU(0x90) = (line + SAT_RASTER_BIAS) % 262u; SCU(0x98) = 1; sat_scu_ims &= ~8u; }   /* T1MD bit 0 enables the SCU timers (timer 0 counts HBlank-ins from vblank out) */
    SCU(0xa0) = sat_scu_ims;
}
void sat_raster(void)
{
    static Cpu save;
    static int smask;
    SCU(0xa4) = ~8u;                  /* clear the timer 0 status bit */
    SCU(0xa0) = sat_scu_ims;
    sat_dbg.raster_irqs++;
#ifdef MVC_HOME_LIVE
    if (home_parked) return;
#endif
#ifdef SAT_RASTER_PROBE
    sat_dbg.raster_dt = (u16)(R16(0xfffffe12u) - sat_frc_vb);
#endif
    if (in_irq) { sat_dbg.raster_missed++; return; }
    save = cpu; smask = mask;
#ifdef SAT_PACE
#ifdef SAT_PACE_SLACK
    s32 s0 = sat_pace_used;      /* a raster interrupt costs the 68000 its handler: it comes out of the frame's grant, the grid stays */
    sat_pace_used = PACE_FAR + 44;
#else
    u32 u0 = sat_pace_used, g0 = sat_pace_grant;      /* a raster interrupt costs the 68000 its handler: it comes out of the frame's grant, the grid stays */
    sat_pace_grant = u0 + 0x40000000u; sat_pace_used = u0 + 44;
#endif
#endif
    in_irq = 1; mask = 1;
    cpu.a[7] = (in_user ? r32(G_SSP) : cpu.a[7]) - 6;
#ifndef SAT_RASTER_NOP              /* test builds: count and time the interrupt without running the handler */
    f_564();
#endif
    in_irq = 0; mask = smask;
    cpu = save;
#ifdef SAT_PACE
#ifdef SAT_PACE_SLACK
    { s32 c = sat_pace_used - PACE_FAR; sat_pace_used = pace_on ? s0 + c : PACE_FAR; }
#else
    { u32 c = sat_pace_used - u0; sat_pace_used = u0; sat_pace_grant = pace_on ? g0 - c : u0 + 0x40000000u; }
#endif
#endif
}

/* ---- start ---- */
u8 sat_boot_stack[8192] __attribute__((aligned(16), section(".hwstk")));
u8 sat_irq_stack[8192] __attribute__((aligned(16), section(".hwstk")));
u8 sat_slave_stack[1024] __attribute__((aligned(16), section(".hwstk")));
extern void sat_vblank_entry(void), sat_raster_entry(void), sat_exc_illegal(void), sat_exc_slot(void), sat_exc_addr(void);
#ifdef SAT_PALTRAP
extern void sat_ptrap_m1(void), sat_ptrap_m4(void), sat_ptrap_mn(void), sat_ptrap_none(void);
#endif
extern void sat_slave_main(void), sat_slave_entry(void);
#define SMPC(o) R8(0x20100000u + (o))
static void smpc_idle(void) { u32 n; for (n = 0; n < 4000000u && (SMPC(0x63) & 1); n++) ; }
static void slave_start(void)
{
    smpc_idle();
    SMPC(0x63) = 1; SMPC(0x1f) = 0x03;   /* SSHOFF */
    smpc_idle();
    *(void (**)(void))0x06000250u = sat_slave_entry;
    *(u32 *)0x060002acu = (u32)(sat_slave_stack + 256);
    SMPC(0x63) = 1; SMPC(0x1f) = 0x02;   /* SSHON */
    smpc_idle();
}
static void irq_on(void)
{
    void (**vt)(void) = (void (**)(void))0x06000000;
    u32 v = 0x06000000;
    vt[4] = sat_exc_illegal; vt[6] = sat_exc_slot; vt[9] = sat_exc_addr; vt[10] = sat_exc_addr;
    vt[0x40] = sat_vblank_entry;
    vt[0x43] = sat_raster_entry;
#ifdef SAT_PALTRAP
    /* lane palfit (docs/notes/lanes/85-palfit.md): the small palette mark of the lifter (ctx.S, `trapa #32` to `#34`). Vectors 32 to 63 are the SH-2 trap vectors. PAL_NEG_TRAP is the negative control: the small form marks nothing. */
#ifdef PAL_NEG_TRAP
    vt[32] = sat_ptrap_none; vt[33] = sat_ptrap_none; vt[34] = sat_ptrap_none;
#else
    vt[32] = sat_ptrap_m1; vt[33] = sat_ptrap_m4; vt[34] = sat_ptrap_mn;
#endif
#endif
    __asm__ volatile ("ldc %0,vbr" : : "r"(v));
    R32(0x25fe00a4) = 0xffffffffu;
    R32(0x25fe00a0) = sat_scu_ims;
}
#ifdef MVC_HOME_LIVE
__attribute__((section(".home_init")))
#endif
void sat_main(void)
{
#ifdef SAT_PACE_SLACK
    sat_pace_used = PACE_FAR;
#endif
    u32 i;
    extern u32 __hwbss_s[], __hwbss_e[];
    { u32 *z; for (z = __hwbss_s; z < __hwbss_e; z++) *z = 0; }
#ifdef ROMDEMAND
    { extern u32 __lwbss_s[], __lw_end[]; u32 *z; for (z = __lwbss_s; z < __lw_end; z++) *z = 0; }   /* low RAM bss (pool owners, tile cache index, ZEROPG, logs) assumed zero: it was only zero when the RAM was fresh; the linker places it differently in every image */
#endif
    sat_dbg.magic = 0x4d564353;
    for (i = 0; i < 256; i++) PAGE[i] = ZEROPG;
#ifdef ROMFINE
    for (i = 0; i < 0x40; i++) PAGE[i] = ZEROPG;                 /* the packed ROM is reached through ROMPG by the instructions that read it (tools/build/rompack.py) */
    for (i = 0; i < 1024; i++) ROMPG[i] = rompack_base[i] == (-2147483647 - 1) ? ZEROPG : (u8 *)0x02400000u + rompack_base[i];
#else
    for (i = 0; i < 0x40; i++) PAGE[i] = (u8 *)0x02400000u + (i << 16);
#endif
    PAGE[0xff] = RAMB; PAGE[0x80] = IOIMG; PAGE[0x61] = QSRAM - 0x8000;
    #ifdef SAT_VRAM_LOW
#ifdef SAT_VRAM_ALL_LOW
    { u32 *z; for (z = (u32 *)VRAMB; z < (u32 *)(VRAMB + 0x30000); z++) *z = 0; }
    VRAMPG[0] = VRAMB; VRAMPG[1] = VRAMB + 0x10000; VRAMPG[2] = VRAMB + 0x20000;
#else
    { u32 *z; for (z = (u32 *)VRAMB; z < (u32 *)(VRAMB + 0x20000); z++) *z = 0; }    /* low RAM bss is not cleared by the start up loop above */
    VRAMPG[0] = VRAMB; VRAMPG[1] = VRAMB + 0x10000; VRAMPG[2] = VRAMH;
#endif
#else
    for (i = 0; i < 3; i++) VRAMPG[i] = VRAMB + (i << 16);
#endif
    for (i = 0; i < 3; i++) PAGE[0x90 + i] = VRAMPG[i];
    bank_switch(0);
    for (i = 0; i < 0x4400 / 2; i++) ((u16 *)IOIMG)[i] = 0;
    ((u16 *)IOIMG)[0x4000 / 2] = 0xffff; ((u16 *)IOIMG)[0x4010 / 2] = 0xffff; ((u16 *)IOIMG)[0x4020 / 2] = 0xffff; ((u16 *)IOIMG)[0x4030 / 2] = 0xe021;
    QSRAM[0x1fff] = 0x77;
    { const u8 *e = (const u8 *)0x06013000u; for (i = 0; i < 64; i++) ee_mem[i] = (u16)((e[2 * i + 1] << 8) | e[2 * i]);   /* MAME stores the words little endian */ }   /* EE.BIN, loaded by the loader */
    rd_init();
#ifdef SAT_READOUT
    sat_ro_chips();      /* the chip read-back test (CRAM, VDP2 VRAM, VDP1 VRAM) before sat_gfx_init clears them */
#endif
    sat_gfx_init();
#ifdef SAT_READOUT
    sat_ro_start();
#endif
#ifdef SAT_SOUND
    if (!mvc_audio_init(0, sat_snd_bounce(), MVC_AUDIO_BOUNCE)) sat_snd_on = 0;
    else {
#ifdef SAT_SND_AUTO_GF
        snd_auto_ok = 1;
#endif
        u8 none[4]; none[0] = none[1] = none[2] = none[3] = 0xffu; mvc_audio_match_begin(none); }     /* the shared clips of the menus first: the fighters' plan replaces it at the picks */     /* SMPC sound on, SCSP cleared, tables bound; a table that is not there leaves the game silent */
#endif
    slave_start();
#ifdef SAT_RASTER_TEST
    raster_arm(SAT_RASTER_TEST);
#endif
    set_mask(1);
    R32(0x25fe00a4) = ~1u;     /* a vblank that came before the game started must not be taken at the first unmasked instruction: the board's first interrupt is the first after reset */
    irq_on();
#ifdef SAT_PALTRAP_TEST
    ptrap_test();
#endif
    set_mask(1);
    cpu.a[7] = 0xff245c;
    sat_dbg.stage = 1;
    f_e2();
    sat_fatal(0xe0, 0);   /* the reset routine returned */
}
