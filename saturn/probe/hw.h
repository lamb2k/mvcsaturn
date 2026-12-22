/* Saturn hardware registers and small helpers for the timing probe (lane probe, 2026-11-15). Original code. */
#ifndef PROBE_HW_H
#define PROBE_HW_H
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32; typedef signed int s32;
#define R8(a)  (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))

/* SH7604 on-chip: free running timer and cache control */
#define FRT_TIER 0xFFFFFE10
#define FRT_FTCSR 0xFFFFFE11
#define FRT_FRC  0xFFFFFE12
#define FRT_TCR  0xFFFFFE16
#define FRT_TOCR 0xFFFFFE17
#define CCR      0xFFFFFE92
#define FRT_DIV  128u                   /* TCR clock select 2: phi/128 */
#define FRT_NOW() R16(FRT_FRC)
#define CLOCK_HZ 28636360u              /* 320 wide NTSC master clock, the mode the probe sets */

/* VDP1 */
#define V1_VRAM 0x25C00000u
#define V1_FB   0x25C80000u
#define V1_TVMR R16(0x25D00000)
#define V1_FBCR R16(0x25D00002)
#define V1_PTMR R16(0x25D00004)
#define V1_EWDR R16(0x25D00006)
#define V1_EWLR R16(0x25D00008)
#define V1_EWRR R16(0x25D0000A)
#define V1_ENDR R16(0x25D0000C)
#define V1_EDSR R16(0x25D00010)         /* bit 1 CEF: current frame draw end, bit 0 BEF */
/* VDP2 */
#define V2_REG(o) R16(0x25F80000u + (o))
#define V2_VRAM 0x25E00000u
#define V2_CRAM 0x25F00000u
#define V2_TVSTAT V2_REG(4)             /* bit 3 VBLANK */
/* SCU */
#define SCU(o) R32(0x25FE0000u + (o))
#define SCU_IMS 0xA0
#define SCU_IST 0xA4

/* cache and memory regions */
#define NOCACHE(a) ((a) | 0x20000000u)
#define HWRAM 0x06000000u               /* 1 MB high work RAM */
#define LWRAM 0x00200000u               /* 1 MB low work RAM */
#define CART  0x02400000u               /* 4 MB RAM cart */

extern u32 probe_max_ticks;             /* largest single interval timed; above about 60000 ticks (270 ms) a result may have wrapped */
static inline u32 frt_delta(u16 a, u16 b) { u32 d = (u16)(b - a); if (d > probe_max_ticks) probe_max_ticks = d; return d; }   /* ticks, one wrap allowed */

/* Chunked timing: run `chunk` repeatedly, summing the timer over each chunk, until the sum reaches TIME_TARGET ticks (about 90 ms).
   A single chunk is always far below one FRT wrap (293 ms at phi/128), so no interval can wrap unseen, on a fast emulator or a slow console. */
#define TIME_TARGET 20000u
#define TIME_CHUNKS(ticks_out, n_out, chunk) do { u32 _acc = 0, _n = 0; while (_acc < TIME_TARGET && _n < 200000u) {         u16 _a = FRT_NOW(); chunk; u16 _b = FRT_NOW(); _acc += frt_delta(_a, _b); _n++; } (ticks_out) = _acc; (n_out) = _n; } while (0)

/* in main.c */
void cache_purge(void);
void cache_on(void);
void cache_off(void);
void memcpy32(void *d, const void *s, u32 n);
#endif
