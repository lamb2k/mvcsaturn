/* MvC Saturn runtime shared definitions (lane platform). */
#ifndef SAT_RT_H
#define SAT_RT_H
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32; typedef signed int s32;
typedef struct { u32 d[8]; u32 a[8]; u32 ccz, ccn, ccc, ccv, ccx; } Cpu;
extern Cpu sat_cpu;
#define R8(a)  (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define UNCACHED(a) (*(volatile u32 *)((u32)&(a) | 0x20000000u))
typedef struct {
    u32 magic, stage, vblanks, ticks_irq, task_runs, idle_passes, fatal, fatal_detail, exc_pc, exc_pr, last_new_task, nofn;
    u32 opx_miss, gfx_handed, gfx_done, gfx_frames, gfx_cmds, gfx_missing, ioread_unk, iowrite_unk, pad_raw;
    u32 disp_site, raster_irqs, raster_line, raster_missed, f564_pc, raster_dt, vblank_dt;
    u32 gtick, gt_last;     /* lane preload (RUNTIME 67): the game's own tick byte 0xff4114 (low 7 bits; bit 7 is a flag), counted per game interrupt: gtick = game ticks since boot, gt_last = last value seen. Appended last: tools/ymir/mvy.py reads it from the debug block */
} SatDebug;
extern SatDebug sat_dbg;
extern u8 RAMB[], IOIMG[], VRAMB[], QSRAM[];
extern u8 *OBJ_CUR;
extern u8 *VRAMPG[3];
#define VRAMP(o) (VRAMPG[((o) >> 16) & 3] + ((o) & 0xffffu))   /* pointer into the arcade graphics RAM image, o = offset from 0x900000 (a map or palette read never crosses a 64 KB page) */
void sat_fatal(u32 code, u32 detail);
/* readout.c: VDP2 text on NBG3 */
void rd_init(void), rd_put(int col, int row, const char *s, int pal), rd_clear(void);
void rd_hex(int col, int row, u32 v, int digits, int pal);
void rd_dec(int col, int row, u32 v, int w, int pal);
#ifdef SAT_BENCH
/* lane bench (RUNTIME 82, docs/notes/lanes/82-bench.md): the fixed benchmark. Build switch -DSAT_BENCH (compiled out of release images), run time byte sat_bn_on (bit 0: the game interrupt waits for the idle pass, bit 1: the input script is keyed by the count of delivered interrupts; default 3, poke 0 = observe only, the image then behaves as a normal build and still logs; 1 and 2 are the ablations of docs/notes/lanes/82-bench.md).
   The game's vblank interrupt (the lifted handler) is taken only at an idle scheduler pass, once per round of tasks, and the input script is keyed by the count of delivered interrupts, so the fight is a function of the game's own ticks. */
extern u8 sat_bn_on;
extern u32 sat_bn_irq;                 /* game interrupts delivered (the handler's own count) */
extern u8 sat_bn_g[1024], sat_bn_og[64];   /* ROM granules (folded: 64 byte granule number mod 8192) read through mvc_rfx and code groups called since the fight began */
#ifdef SAT_BN_PASS
extern u32 sat_bn_yl[1024], sat_bn_yi;
#define BN_YL(v) (sat_bn_yl[sat_bn_yi++ & 1023u] = (v))
#endif
#define BN_KEY() ((sat_bn_on & 2) ? sat_bn_irq : sat_dbg.vblanks - 1)
#define BN_TOUCH(a) do { u32 i_ = ((a) >> 6) & 8191u; sat_bn_g[i_ >> 3] |= (u8)(1u << (i_ & 7u)); } while (0)
#define BN_OG(g) do { sat_bn_og[((g) >> 3) & 63u] |= (u8)(1u << ((g) & 7u)); } while (0)
#else
#define BN_KEY() (sat_dbg.vblanks - 1)
#endif
/* pad.c */
void sat_pad_tick(void);
extern u32 sat_pad_raw;
/* gfx */
void sat_gfx_init(void);
void sat_gfx_snapshot(void);    /* master, at vblank */
extern volatile u32 sat_hold_seq, sat_load_seq;
void sat_gfx_hold_snap(void);   /* master, a held vblank: refresh the slave's copies of the game state */
void sat_gfx_unstick(void);     /* master, in a disc wait with interrupts masked: write out the published VDP2 queues so that the slave's wait for the V-blank ends (lane preload, RUNTIME 67) */
/* lane align (RUNTIME 69): the load gate counters. sat_ldg[0..4] entries of the five masked waits (0 rom_drain, 1 rom_fetch, 2 ovl_load, 3 ovl_pend_drain, 4 mvc_opx_piece) that really spun, [5..9] their spins;
   [16] disc opens by the slave, [17] ROMD.BIN, [18] OVL.BIN, [19] stage and character files, [20] sectors read, [21] seeks, [22] vblanks the game was held at the VS card, [23] holds that ended by the timeout, [24] holds. Read at the fight start, the reset and the end by tools/ymir/mvy.py. */
extern u32 sat_ldg[32];
/* lane diskahead (RUNTIME 81): the disc counters of the fight window only (game mode >= 8, the fight start hold included). [0..4] masked waits by kind (as sat_ldg[0..4]), [5..9] their spins; the slave's reads: [10] ROMD.BIN read calls (a call is one disc access), [11] its sectors,
   [12] OVL.BIN reads, [13] its sectors, [14] ROMG.BIN reads, [15] its sectors. Read at the end of a run by tools/ymir (dumpsym sat_dacc:64). */
extern u32 sat_dacc[16];
#define DACC_WAIT(i, n) do { if (RAMB[0x4105] >= 8u) { sat_dacc[i]++; sat_dacc[5 + (i)] += (n); } } while (0)
#ifdef SAT_WLOG2
void sat_wlog_add(u32 i, u32 n);       /* lane loadfin (RUNTIME 74, diagnostic build): log of every masked wait, rt.c */
#define LDG_WAIT_DONE(i, n) do { if (n) { sat_ldg[i]++; sat_ldg[5 + (i)] += (n); DACC_WAIT(i, n); sat_wlog_add((i), (n)); } } while (0)
#else
#define LDG_WAIT_DONE(i, n) do { if (n) { sat_ldg[i]++; sat_ldg[5 + (i)] += (n); DACC_WAIT(i, n); } } while (0)
#endif
#ifdef SAT_WLOG3
/* lane nowait (RUNTIME 77, diagnostic build, with SAT_WLOG2): what the master waits for in each masked wait. The slave writes sat_slave_draw (0 idle loop, 1 in a picture, 2 in a decode ahead pass) and sat_ovl_pick (1 when it took the request);
   the master notes the slave state at its first spin and the spin at which the pick appeared (nw_pk, 0 when never seen), and logs both with the wait (sat_wlog3, same index as sat_wlog). Spins before the pick = the request waited for the slave, after = the disc work. */
extern volatile u32 sat_slave_draw, sat_ovl_pick; extern u32 nw_pk, nw_st;
#define NW_SPIN(n) do { if ((n) == 1u) { nw_st = UNCACHED(sat_slave_draw); nw_pk = 0; UNCACHED(sat_ovl_pick) = 0; } if (!nw_pk && UNCACHED(sat_ovl_pick)) nw_pk = (n); } while (0)
#else
#define NW_SPIN(n) ((void)0)
#endif
#ifdef SAT_UNSTICK_OFF
#define MVC_WAIT_PUMP(n) NW_SPIN(n)
#else
#define MVC_WAIT_PUMP(n) do { NW_SPIN(n); if (((n) & 0x3ffu) == 0) sat_gfx_unstick(); } while (0)
#endif
void sat_gfx_flip(u8 *done_bank, int in_handler); /* the game switched object banks: the finished bank. In the vblank handler the palette and registers are not taken yet: sat_gfx_irq_end takes them (lane screens 2) */
void sat_gfx_irq_end(void);     /* master: the lifted vblank handler has returned: the snapshot's palette and registers are taken now, as the arcade picture shows them */
void sat_gfx_draw(void);        /* slave */
#ifdef SAT_HO_RING
/* lane tick6 (diagnostic build only, default off): FRC stamps (16 bit, /8 of a master cycle) along the master's vblank interrupt, 20 a vblank, ring of 256, read with mvy.py --dumpsym sat_ho_ring:10240.
   [0] vblank_game entry, [1] after pad_tick, [2] after the VDP1 frame change, [3] after the VDP2 apply, [4] after the ROM and overlay tick, [5] before the lifted handler (f_54a), [6] flip entry, [7] after the cadence decision,
   [8] after the object copy, [9] after the state words, [10] after the slave wake, [11] flip exit, [12] irq_end entry, [13] after the palette and register copy, [14] vblank_game end, [15] sat_vblank entry,
   [16] flip kind (0 none, 1 hand-off, 2 odd), [17] vblank number, [18] objects copied, [19] spare */
extern u16 sat_ho_ring[256][20]; extern u16 *sat_ho_row;
static inline u16 ho_frc(void) { u32 h = R8(0xfffffe12u), l = R8(0xfffffe13u); return (u16)((h << 8) | l); }   /* FRCH then FRCL: a 16 bit read of the register pair gave the high byte twice in the model (2,056 cycle steps) */
#define HO(k) (sat_ho_row[k] = ho_frc())
#define HOV(k, v) (sat_ho_row[k] = (u16)(v))
#else
#define HO(k) ((void)0)
#define HOV(k, v) ((void)0)
#endif
#if defined(SAT_OVL) || defined(ROMDEMAND)
extern volatile u32 sat_ovl_req, sat_ovl_g, sat_ovl_dst, sat_ovl_cap, sat_ovl_ok, sat_ovl_rd;   /* overlay load handshake master -> slave (rt.c mvc_ovl_call, sat_gfx.c sat_ovl_poll) */
void sat_ovl_poll(void);
#endif
#ifdef ROMDEMAND
extern volatile u32 sat_rom_hold, sat_disc_busy, sat_load_idle;
#endif
#endif
