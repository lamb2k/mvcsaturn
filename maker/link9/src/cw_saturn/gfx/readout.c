/* VDP2 text readout on NBG3 (lane platform). The glyph table, cell layout and VDP2 cycle words are the probe's (saturn/probe/main.c, vdp2_cfg.h), same owner.
   Used for the fatal screen always and for the status lines when SAT_READOUT is defined. Font cells at VRAM 0x00000, map at 0x1E000. */
#include "rt/sat_rt.h"
#include "gfx/sat_vdp2_cfg.h"
#if defined(SAT_LOADIND) && !defined(SAT_READOUT)
#include "gfx/loadind.h"
#endif
#define V2_REG(o) R16(0x25F80000u + (o))
#define V2_VRAM 0x25E00000u
#define V2_CRAM 0x25F00000u
/* ---- VDP2 text ---------------------------------------------------------------------------------------------- */
#include "gfx/glyphs.inc"
#define MAP_BASE 0x1E000u
#define COLS 40
#define ROWS 28
static void font_init(void)
{
    int i, y, x;
    volatile u32 *cells = (volatile u32 *)V2_VRAM;
    for (i = 0; i < 8; i++) cells[i] = 0;
    for (i = 0; i < NGLYPH; i++)
        for (y = 0; y < 8; y++) {
            u32 w = 0;
            if (y < 7) for (x = 0; x < 5; x++) if (glyphs[i].r[y][x] == '1') w |= 1u << (28 - 4 * (x + 1));
            cells[(i + 1) * 8 + y] = w;
        }
    for (i = 0; i < 64 * 64 / 2; i++) ((volatile u32 *)(V2_VRAM + MAP_BASE))[i] = 0;
}
static int glyph_of(char c)
{
    int i;
    if (c >= 'a' && c <= 'z') c = (char)(c - 32);
    for (i = 0; i < NGLYPH; i++) if (glyphs[i].c == c) return i + 1;
    return 0;
}
void rd_put(int col, int row, const char *s, int pal)
{
    volatile u16 *m = (volatile u16 *)(V2_VRAM + MAP_BASE);
    while (*s && col < COLS) { if (col >= 0 && row >= 0 && row < ROWS) m[row * 64 + col] = (u16)((pal << 12) | glyph_of(*s)); s++; col++; }
}
void rd_clear(void) { int i; for (i = 0; i < 64 * 64 / 2; i++) ((volatile u32 *)(V2_VRAM + MAP_BASE))[i] = 0; }
void rd_hex(int col, int row, u32 v, int digits, int pal)
{
    char b[9]; int i;
    for (i = 0; i < digits; i++) { u32 n = (v >> (4 * (digits - 1 - i))) & 15; b[i] = (char)(n < 10 ? '0' + n : 'A' + n - 10); }
    b[digits] = 0; rd_put(col, row, b, pal);
}
void rd_dec(int col, int row, u32 v, int w, int pal)
{
    char b[12]; int i;
    for (i = w - 1; i >= 0; i--) { b[i] = (char)('0' + v % 10); v /= 10; }
    b[w] = 0; rd_put(col, row, b, pal);
}
static u16 rgb(u32 r, u32 g, u32 b) { return (u16)((b & 31) << 10 | (g & 31) << 5 | (r & 31)); }
void rd_init(void)
{
    int i;
    for (i = 0; i < 0x120; i += 2) V2_REG(i) = 0;
    V2_REG(0x78) = 1; V2_REG(0x7C) = 1; V2_REG(0x88) = 1; V2_REG(0x8C) = 1;   /* lane stagebg: the 1.0 coordinate increments of NBG0 and NBG1 survive the zero fill (a 0 draws the layer's first cell everywhere, RUNTIME 65) */
    V2_REG(0x0E) = SAT_V2_RAMCTL;
    V2_REG(0x10) = SAT_CYC_A0L; V2_REG(0x12) = SAT_CYC_A0U; V2_REG(0x14) = SAT_CYC_A1L; V2_REG(0x16) = SAT_CYC_A1U;
    V2_REG(0x18) = SAT_CYC_B0L; V2_REG(0x1A) = SAT_CYC_B0U; V2_REG(0x1C) = SAT_CYC_B1L; V2_REG(0x1E) = SAT_CYC_B1U;
    V2_REG(0x2A) = SAT_V2_CHCTLB; V2_REG(0x36) = SAT_V2_PNC3; V2_REG(0x3A) = SAT_V2_PLSZ;
    V2_REG(0x4C) = SAT_V2_MPAB3; V2_REG(0x4E) = SAT_V2_MPCD3;
    V2_REG(0xAC) = 0x0003; V2_REG(0xAE) = 0xFFFF;
    *(volatile u16 *)(V2_VRAM + 0x7FFFE) = 0;
    V2_REG(0xE0) = 0x0001;   /* sprite type 1 (lane gfx): 3 priority bits, 2 colour calc bits, 11 colour bits; VDP1 4 bit banks into CRAM */
    V2_REG(0xF0) = 0x0606; V2_REG(0xF2) = 0x0606; V2_REG(0xF4) = 0x0606; V2_REG(0xF6) = 0x0606;
    V2_REG(0xFA) = 0x0700;
    V2_REG(0x20) = 0x0008;
    for (i = 0; i < 2048; i++) ((volatile u16 *)V2_CRAM)[i] = 0;
    ((volatile u16 *)V2_CRAM)[16 + 1] = rgb(31, 31, 31); ((volatile u16 *)V2_CRAM)[32 + 1] = rgb(31, 31, 0);
    ((volatile u16 *)V2_CRAM)[48 + 1] = rgb(8, 31, 8);   ((volatile u16 *)V2_CRAM)[64 + 1] = rgb(31, 8, 8);
    font_init();
#if defined(SAT_LOADIND) && !defined(SAT_READOUT)
    loadind_boot_resume();
#endif
    V2_REG(0x00) = 0x8101;   /* 352 x 224 NTSC (the loader changed the clock) */
}


#ifdef SAT_READOUT
/* ---- the console readout, hot part (lane console, docs/notes/lanes/94-console.md; see readout.h): what runs at every real vblank. The rest is readout_ro.c, in the cart and low RAM. ---- */
#include "gfx/readout.h"
volatile u32 sat_ro_vis;
u32 sat_ro_irq_t, sat_ro_t_t, sat_ro_i_t, sat_ro_g_t;
u32 sat_ro_vb, sat_ro_field;
static u32 ro_frc0;
void sat_ro_real_vb(void)       /* once a real vblank: the time base and the tick count (the kit's sat_ro_vblank, inline); every 16th a report */
{
    u32 f = ro_frc();
    sat_ro_field += (f - ro_frc0) & 0xffffu; ro_frc0 = f;
    sat_ro_vb++;
    if (sat_ro.cfg.tick_byte) { u32 b = *sat_ro.cfg.tick_byte; sat_ro.ticks += (u8)(b - sat_ro.tick_last); sat_ro.tick_last = (u8)b; }
    if ((sat_ro_vb & 15u) == 0) sat_ro_report();
}
#endif
