/* Console readout, game side (lane console, docs/notes/lanes/94-console.md). Built only with -DSAT_READOUT (build.py --readout); the production image does not include this file's code.
   The kit's text module (kit/saturn/rt/sat_readout.c) makes the lines; this file is the picture and the counters.
   Why VDP1: the VDP2 layer of the platform text (NBG3) has no VRAM reads in any stage pack (RUNTIME 65), so it is not on screen in play. The text is drawn as six VDP1 sprites of 192 x 8 dots
   (4 bit, colour bank 95 of the CRAM, a bank the stage packs never use: 89 at most of 96), textures at the end of VDP1 VRAM; the master renders a changed cell into them about once a second,
   the slave adds six commands at the end of every picture's command list. */
#ifndef MVC_READOUT_H
#define MVC_READOUT_H
#ifdef SAT_READOUT
#include "rt/sat_rt.h"
#include "rt/sat_readout.h"
#define RO_ROWS 6u
#define RO_ROW_BYTES 768u                       /* 192 dots x 8 lines x 4 bits */
#define RO_TEX_BYTES (RO_ROWS * RO_ROW_BYTES)   /* 4,608 bytes = 36 tile cache slots of 128 bytes */
#define RO_TEX_BASE (0x80000u - RO_TEX_BYTES)   /* VDP1 VRAM offset */
#ifndef RO_X
#define RO_X 24                                  /* picture position of the block (the picture is 352 x 224; the CRT crops the edges) */
#endif
#ifndef RO_Y
#define RO_Y 92
#endif
#define RO_BANK 95u                              /* CRAM bank of the text: pen 1 white, 2 yellow (numbers), 3 black (cell background) */
extern volatile u32 sat_ro_vis;                 /* 1 once the first lines are in the textures */
extern u32 sat_ro_irq_t, sat_ro_t_t, sat_ro_i_t, sat_ro_g_t;     /* master time in FRC ticks (cycles / 8): real vblank interrupts, task passes with work, quiet passes, graphics hand-off */
extern u32 sat_ro_skip;                          /* sat_gfx.c: vblanks where the slave was still drawing */
u32 sat_ro_shown(void);                          /* sat_gfx.c: VDP1 pictures shown (v1.shown) */
u32 sat_ro_waits(void);                          /* sat_gfx.c: frame changes put off (v1.waits) */
static inline u32 ro_frc(void) { u32 h = R8(0xfffffe12u), l = R8(0xfffffe13u); return (h << 8) | l; }
/* Split for memory: readout.c (hot, high RAM) is what runs at every real vblank; readout_ro.c (cold, placed in unread cart pages by build.py, state in low RAM .lwbss) is everything that runs once a second or once at start. */
extern SatReadout sat_ro;                        /* readout_ro.c, low RAM */
extern u32 sat_ro_vb, sat_ro_field;              /* readout.c: real vblanks since start, master FRC ticks over them (the PROF field) */
void sat_ro_chips(void);                         /* power-up read-back test, before sat_gfx_init (cold) */
void sat_ro_start(void);                         /* after sat_gfx_init, which clears VDP1 VRAM (cold) */
void sat_ro_report(void);                        /* every 16th real vblank (cold): a report when a window of 60 vblanks is complete, then the cells are painted */
void sat_ro_real_vb(void);                       /* top of every real vblank (hot) */
#endif
#endif
