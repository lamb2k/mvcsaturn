/* The console readout, cold part (lane console, docs/notes/lanes/94-console.md; see readout.h). Built only with -DSAT_READOUT. Runs once at start and about once a second, so build.py puts this object
   and the kit's sat_readout.o in unread cart pages (the way it places cold lifted code) and the state in low RAM: the console image keeps its high RAM. */
#ifdef SAT_READOUT
#include "rt/sat_rt.h"
#include "gfx/readout.h"
#include "gfx/glyphs.inc"
#define V2_CRAM_RO 0x25F00000u
#define V1VRAM_RO 0x25C00000u
extern volatile u8 sat_gtick_b;       /* rt.c: a clean 8 bit count of the game's ticks (the byte 0xff4114 has a flag in bit 7 and wraps at 128) */
#ifdef SAT_IRQQ
extern u32 sat_iq[8];                 /* rt.c: [2] game interrupts delivered at a quiet pass, [3] forced by the cap */
#endif
#ifndef SAT_RO_ID
#define SAT_RO_ID "M6"                /* build id, build.py --readout-id (mode and source revision): the first thing to read on a photo */
#endif
static const char ro_id[] = SAT_RO_ID;
#ifdef SAT_RO_HIGHBSS      /* the benchmark pair without hot slots: the low RAM of a benchmark image has no 500 bytes left, its high RAM has 17 KB */
#define RO_BSS
#else
#define RO_BSS __attribute__((section(".lwbss")))
#endif
SatReadout sat_ro RO_BSS;
static u32 ro_chips RO_BSS;
u32 sat_ro_soak RO_BSS;        /* the loader's cart soak word (boot.c, 0x06013fe0): 0x5ac00000 | blocks << 8 | 1 if a word came back wrong; 0 = no soak ran */
u32 sat_ro_dbg[4] RO_BSS;   /* diagnostic, read by the harness: [0] real vblanks at the last report, [1] ticks counted by the readout, [2] sat_dbg.gtick at the same report, [3] gtick minus ticks at the first report: [2] - [1] must stay equal to [3] */
static int ro_glyph(char c)
{
    int i;
    if (c >= 'a' && c <= 'z') c = (char)(c - 32);
    for (i = 0; i < NGLYPH; i++) if (glyphs[i].c == c) return i + 1;
    return 0;
}
static void ro_cell(void *ctx, unsigned row, unsigned col, char ch, int number)
{
    volatile u32 *p = (volatile u32 *)(V1VRAM_RO + RO_TEX_BASE + row * RO_ROW_BYTES) + col;   /* word col of scan line 0; a scan line is 96 bytes = 24 words */
    int gi = ch ? ro_glyph(ch) : 0;
    u32 fg = number ? 2u : 1u, y, x;
    (void)ctx;
    for (y = 0; y < 8; y++) {
        u32 w = 0;
        if (gi)
            for (x = 0; x < 8; x++) {      /* dots 1 to 5 carry the glyph, the rest of the cell is the black background; a blank cell is transparent */
                u32 pen = 3u;
                if (y < 7 && x >= 1 && x <= 5 && glyphs[gi - 1].r[y][x - 1] == '1') pen = fg;
                w |= pen << (28 - 4 * x);
            }
        p[y * 24] = w;
    }
}
static u16 ro_rgb(u32 r, u32 g, u32 b) { return (u16)((b & 31) << 10 | (g & 31) << 5 | (r & 31)); }
static void ro_colours(void)
{
    volatile u16 *c = (volatile u16 *)V2_CRAM_RO + RO_BANK * 16;
    c[1] = ro_rgb(31, 31, 31); c[2] = ro_rgb(31, 31, 0); c[3] = ro_rgb(1, 1, 1);
}
void sat_ro_chips(void) { ro_chips = sat_ro_chip_selftest(); }
void sat_ro_start(void)
{
    SatReadoutCfg cfg;
    volatile u32 *t = (volatile u32 *)(V1VRAM_RO + RO_TEX_BASE);
    u32 i;
    for (i = 0; i < RO_TEX_BYTES / 4; i++) t[i] = 0;
    cfg.tick_byte = &sat_gtick_b;
#ifdef SAT_RO_TICK_WRONG
    cfg.tick_byte = (const volatile u8 *)&sat_dbg.task_runs + 3;     /* the failing control of the TICK check: a byte that is not the game's tick count */
#endif
    cfg.build_id = ro_id;
    cfg.min_vblanks = 60;
    sat_ro_init(&sat_ro, &cfg);
    ro_colours();
    sat_ro_soak = *(volatile u32 *)0x06013fe0u;
}
static unsigned ro_audio_status(void)
{
#ifdef SAT_SOUND
    extern volatile unsigned long mvc_audio_status;     /* lane music2 (104): the driver's own start report (low byte the SMPC start tries, 0x100 sound on and the 68000 spin code verified, 0x200 SMPC timeout, 0x400 table not read): HW SND 1 OK on a console that started it. sat_snd_on is 0 at the first report (the effects switch on at game frame 60) and read NO */
    return (unsigned)mvc_audio_status;
#else
    return 0;      /* this image has no sound code: HW SND 0 NO is the expected line */
#endif
}
void sat_ro_report(void)
{
    SatReadoutCounters n;
    int was = sat_ro.started, rep;
    n.vblanks = sat_ro_vb; n.pictures = sat_ro_shown();
#ifdef SAT_IRQQ
    n.missed = sat_iq[3];           /* MISS: game interrupts the cap had to force (no quiet pass in 2 vblanks); the same idea as AvP's "frame not finished when the next vblank came" */
#else
    n.missed = 0;
#endif
    n.flips = sat_dbg.gfx_frames; n.skipped = sat_ro_skip; n.held = sat_ro_waits();
    n.prof.field = sat_ro_field; n.prof.idle = sat_ro_i_t; n.prof.gfx = sat_ro_g_t; n.prof.sound = 0; n.prof.tick = sat_ro_t_t;
    rep = sat_ro_update(&sat_ro, &n);
    if (!was) sat_ro_selftest_line(&sat_ro, ro_audio_status(), ro_chips);
    if (rep || !was) {
        if (!was) sat_ro_dbg[3] = sat_dbg.gtick - sat_ro.ticks;
        sat_ro_dbg[0] = sat_ro_vb; sat_ro_dbg[1] = sat_ro.ticks; sat_ro_dbg[2] = sat_dbg.gtick;
        ro_colours();
        sat_ro_paint(&sat_ro, ro_cell, 0);
        sat_ro_vis = 1;
    }
}
#endif
