/* MvC Saturn port, lane runtime 3. Native replacement for the graphics RAM fill loop of the 68000 program (0x1326 and the clear routines that branch into it).
 * Header only, included by the lifted code when the lifter runs with LIFT_ISLANDS=1 (tools/code/lift68k.py). Game logic with 68000 addresses; no ROM bytes.
 *
 * The 68000 loop (a0 = running destination, a1 = limit, d0.w and d1.w = the two words of the pattern):
 *     loop: move.w d0,(a0)+ ; move.w d1,(a0)+ ; cmpa.l a1,a0 ; blt.b loop
 * stores the word pair at least once and goes on while a0 < a1 (signed). It left a0 = the first value at or above the limit and the flags of the last compare. On the Saturn the lifted form costs about
 * 60 cycles per pair (page lookup for every store); a 16 KB clear is about 250,000 cycles, half a frame. The boot trace of runtime lane 3 caught the whole of vblank 200 spent in it.
 *
 * Not handled (returns 0, the lifted loop runs): an odd address (an address error on the 68000), a destination outside graphics RAM pages 0x90..0x92 or object RAM page 0x70, a range that crosses a
 * 64 KB page or is longer than 64 KB, a negative address or limit (the lifter's page model is 24 bit). */
#ifndef MVC_FILL_H
#define MVC_FILL_H

#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define MVC_FILL_LE 1
#endif

#ifdef SAT_BGDIRTY
/* lane bakebg: the native loops that write graphics RAM mark the 128 byte granules of the stage map pages (0x908000..0x91ffff) they wrote, after the stores (saturn/gfx/sat_bgcells.h) */
extern volatile u8 sat_bgd[768]; extern volatile u32 sat_bgd_any;
#ifdef SAT_PALDIRTY
extern volatile u8 sat_pald[256]; extern u32 sat_palbase_o;
#endif
static inline void mvc_bgd_range(u32 a, u32 n)
{
    u32 lo = a & 0xffffffu, hi, g;
    if (n == 0) return;
    hi = lo + n - 1u;
    if (hi < 0x908000u || lo > 0x91ffffu) return;
    if (lo < 0x908000u) lo = 0x908000u;
    if (hi > 0x91ffffu) hi = 0x91ffffu;
    for (g = (lo - 0x908000u) >> 7; g <= (hi - 0x908000u) >> 7; g++) sat_bgd[g] = 1;
    sat_bgd_any = 1;
}
#define MVC_BGD_RANGE(a, n) mvc_bgd_range((u32)(a), (u32)(n))
#else
#define MVC_BGD_RANGE(a, n) ((void)0)
#endif
#ifdef SAT_BGDIRTY
#ifdef SAT_PALDIRTY
/* lane palon (docs/notes/lanes/84-palon.md): the palette marks of the native loops are set BEFORE the stores (the hand-off copies a marked group at two hand-offs in a row, so a store that follows its mark
   across a hand-off is still copied by the next one: sat_gfx.c snap_pal_dirty). The 32 byte groups of the palette page that the n bytes at a touch. */
static inline void mvc_pal_pre(u32 a, u32 n)
{
    u32 lo = a & 0xffffffu, hi, g, pb = 0x900000u + sat_palbase_o, a0, a1;
    if (n == 0) return;
    hi = lo + n - 1u; a0 = lo; a1 = hi;
#ifdef PAL_NEG_ISL    /* negative control: the native loops do not mark the palette page */
    if (0) {
#else
    if (sat_palbase_o < 0x40000u && a1 >= pb && a0 < pb + 0x1800u) {
#endif
        if (a0 < pb) a0 = pb;
        if (a1 > pb + 0x17ffu) a1 = pb + 0x17ffu;
        for (g = (a0 - pb) >> 5; g <= (a1 - pb) >> 5; g++) sat_pald[g] = 1;
    }
}
#define MVC_PAL_PRE(a, n) mvc_pal_pre((u32)(a), (u32)(n))
#else
#define MVC_PAL_PRE(a, n) ((void)0)
#endif
#else
#define MVC_PAL_PRE(a, n) ((void)0)
#endif

/* four stores a pass (the pass count is the iteration count / 4, the rest one at a time) */
#define MVC_FILL_LOOP(q, w, n) { u32 m_ = (n) >> 2; while (m_) { (q)[0] = (w); (q)[1] = (w); (q)[2] = (w); (q)[3] = (w); (q) += 4; m_--; } m_ = (n) & 3u; while (m_) { *(q)++ = (w); m_--; } }

/* page: the lifter's page table. o[0] = a0 after the loop. */
static inline int mvc_isl_fill2(u8 *const *page, u32 a0, u32 v0, u32 v1, u32 lim, u32 *o)
{
    u32 k, n, pg = (a0 >> 16) & 0xffu, w;
    u8 *p;
    if ((a0 & 1u) || (a0 >> 24) || (lim & 0x80000000u)) return 0;
    if (pg - 0x90u > 2u && pg != 0x70u) return 0;
    k = (a0 + 4u < lim) ? ((lim - a0 + 3u) >> 2) : 1u;   /* iterations: the first one always, then while a0 < lim (both below 2^31 here) */
    if ((a0 & 0xffffu) + 4u * k > 0x10000u) return 0;
    p = page[pg] + (a0 & 0xffffu);
    w = ((v0 & 0xffffu) << 16) | (v1 & 0xffffu);
    n = k;
    MVC_PAL_PRE(a0, 4u * k);
#ifdef MVC_FILL_LE
    w = __builtin_bswap32(w);
    if (!((u32)(unsigned long)p & 3u)) { u32 *q = (u32 *)p; MVC_FILL_LOOP(q, w, n) }
    else { u32 i; for (i = 0; i < n; i++) __builtin_memcpy(p + 4u * i, &w, 4); }
#else
    if (!(a0 & 3u)) { u32 *q = (u32 *)p; MVC_FILL_LOOP(q, w, n) }
    else { u16 *q = (u16 *)p; u32 hi = w >> 16, lo = w & 0xffffu; do { q[0] = (u16)hi; q[1] = (u16)lo; q += 2; } while (--n); }
#endif
    MVC_BGD_RANGE(a0, 4u * k);
    o[0] = a0 + 4u * k;
    return 1;
}

#endif
