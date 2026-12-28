/* 68000 timing helpers of the pacing model (lane pacing, docs/notes/RUNTIME.md section 36): the data dependent part of multiply, divide and shift cycles. The lifter (LIFT_PACE=1) adds PACEX(pace_mulu(src)) and
   the like next to the lifted instruction; the base cycles (38 for the multiplies, 76 for DIVU, 120 for DIVS, plus the effective address time) are in the block charge. The formulas are the cycle exact ones of the
   68000 (Jorge Cwik's analysis, as in WinUAE); the host runner proves them against the golden IRQ positions. Shared by the host runner, the Saturn runtime and the lifted code. */
#ifndef MVC_PACE_H
#define MVC_PACE_H
typedef unsigned int pu32;
static inline pu32 pace_pop16(pu32 x)
{
    x &= 0xffffu;
    x = x - ((x >> 1) & 0x5555u);
    x = (x & 0x3333u) + ((x >> 2) & 0x3333u);
    x = (x + (x >> 4)) & 0x0f0fu;
    return (x + (x >> 8)) & 0x1fu;
}
static inline pu32 pace_mulu(pu32 src) { return 2u * pace_pop16(src); }
static inline pu32 pace_muls(pu32 src) { pu32 t = (src & 0xffffu) << 1; return 2u * pace_pop16(t ^ (t >> 1)); }
/* DIVU: total 2 x mcycles, mcycles = 5 on overflow or zero divide, else 38 + the loop; the block charge holds 76 */
static inline pu32 pace_divu(pu32 dividend, pu32 src)
{
    pu32 dv = dividend, hd = (src & 0xffffu) << 16, mc;
    int i;
    if ((src & 0xffffu) == 0u || (dv >> 16) >= (src & 0xffffu)) return 10u - 76u;
    mc = 38u;
    for (i = 0; i < 15; i++) {
        pu32 t = dv;
        dv <<= 1;
        if ((int)t < 0) dv -= hd;
        else { mc += 2u; if (dv >= hd) { dv -= hd; mc--; } }
    }
    return mc * 2u - 76u;
}
/* DIVS: the block charge holds 120 */
static inline pu32 pace_divs(pu32 dividend, pu32 src)
{
    int dvd = (int)dividend, dsr = (short)src;
    pu32 mc = 6u, ad = dvd < 0 ? (pu32)-dvd : (pu32)dvd, as = dsr < 0 ? (pu32)-dsr : (pu32)dsr, aq;
    int i;
    if (dsr == 0) return 0u;
    if (dvd < 0) mc++;
    if (ad >= (as << 16)) return (mc + 2u) * 2u - 120u;
    aq = ad / as;
    mc += 55u;
    if (dsr >= 0) { if (dvd >= 0) mc--; else mc++; }
    for (i = 0; i < 15; i++) { if ((short)aq >= 0) mc++; aq <<= 1; }
    return mc * 2u - 120u;
}
#endif
