/* MvC Saturn port, lane speed. Native replacements ("islands") for the loops of the board's graphics RAM set-up stretch (68000 functions 0x9d06, 0x3e54 / 0x3e4e, 0x137e, 0x1254, 0x1240, 0x12c2,
 * 0x11d0, 0xa2aa and the callers of the same loops). Header only, included by the lifted code when the lifter runs with LIFT_ISLANDS=1 (tools/code/lift68k.py, `island_gl`), so gcc inlines the
 * kernels into the lifted chunk. Game logic with 68000 addresses; no ROM bytes.
 *
 * Common rules of every kernel here (the same contract as mvc_objlist.h / mvc_fill.h / mvc_sprite.h):
 *  - It runs the loop to its exit from the registers it is handed (d = the eight 68000 data registers, a = the eight address registers, both in the lifter's register block, plain numbers) and leaves
 *    the registers and the destination memory exactly as the 68000 loop leaves them, the flags too (fl[0..3] = Z N C V, fl[4] = X or -1 when the loop leaves X alone).
 *  - It may start at any iteration (the lifted loop head is the loop top, so a refused call comes back at every iteration with the state of that iteration).
 *  - It returns 0 and changes nothing when it cannot be sure: an odd or unaligned address, a 24 bit page model violation (upper address byte), a destination outside graphics RAM pages 0x90..0x92, object RAM page 0x70
 *    and work RAM page 0xff, or a range that crosses a 64 KB page (the lifter's page model reads and writes each long on its own page). The lifted loop then runs.
 *  - Memory is big endian bytes; a little endian host swaps the values it stores (MVC_BE32, as the other islands).
 * The ROM reading kernel (mvc_gl_tile) reads through ROMPG when the image has the packed ROM (ROMFINE), and reports the bytes it reads to the byte census (BCEN), as the lifted instructions do. */
#ifndef MVC_GFXLOOPS_H
#define MVC_GFXLOOPS_H

#ifndef MVC_BE32
#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define MVC_BE32(x) __builtin_bswap32(x)
#else
#define MVC_BE32(x) (x)
#endif
#endif
#ifndef MVC_LD32U
#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define MVC_LD32U(p) ((u32)((const u16 *)(p))[0] | (u32)((const u16 *)(p))[1] << 16)
#else
#define MVC_LD32U(p) ((u32)((const u16 *)(p))[0] << 16 | (u32)((const u16 *)(p))[1])
#endif
#endif
#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define MVC_BE16(x) ((u32)__builtin_bswap16((u16)(x)))
#else
#define MVC_BE16(x) ((u32)(u16)(x))
#endif

#ifdef ROMFINE
extern u8 *ROMPG[1024];
#ifdef ROMDEMAND
#define MVC_GL_ROMP(page, ad, n) mvc_rfp((u32)(ad), (n))   /* lane picture: a piece that is not resident is loaded, as the lifted reads do (lifter header, mvc_rfp) */
#else
#define MVC_GL_ROMP(page, ad, n) (ROMPG[((ad) >> 12) & 0x3ffu] + ((ad) & 0xfffu))
#endif
#else
#define MVC_GL_ROMP(page, ad, n) ((page)[((ad) >> 16) & 0xffu] + ((ad) & 0xffffu))
#endif
#ifdef BCEN
extern void bcen(u32 a, int n);
#define MVC_GL_BC(a, n) bcen((u32)(a), (n))
#else
#define MVC_GL_BC(a, n) ((void)0)
#endif

/* flags of a long move / and / or: Z and N from the value, V and C cleared, X alone */
static inline void mvc_gl_fmove(int *fl, u32 v) { fl[0] = (v == 0); fl[1] = ((int)v < 0); fl[2] = 0; fl[3] = 0; fl[4] = -1; }

/* host pointer of len bytes of destination memory at 68000 address p (4 byte aligned, one 64 KB page of graphics RAM 0x90..0x92, object RAM 0x708000..0x70ffff or work RAM 0xff), or 0 */
static inline u32 *mvc_gl_ptr(u8 *const *page, u32 p, u32 len)
{
    u32 pg = (p >> 16) & 0xffu;
    if ((p & 3u) || (p >> 24) || !((pg - 0x90u) < 3u || (pg == 0x70u && (p & 0xffffu) >= 0x8000u) || pg == 0xffu) || len == 0 || (p & 0xffffu) + len > 0x10000u) return 0;
    return (u32 *)(page[pg] + (p & 0xffffu));
}

/* host pointer of len bytes of destination memory at an even 68000 address p (one 64 KB page of graphics RAM, object RAM or work RAM), or 0. For the loops whose addresses are only 2 byte aligned (the 68000 allows it). */
static inline u16 *mvc_gl_ptr2(u8 *const *page, u32 p, u32 len)
{
    u32 pg = (p >> 16) & 0xffu;
    if ((p & 1u) || (p >> 24) || !((pg - 0x90u) < 3u || (pg == 0x70u && (p & 0xffffu) >= 0x8000u) || pg == 0xffu) || len == 0 || (p & 0xffffu) + len > 0x10000u) return 0;
    return (u16 *)(page[pg] + (p & 0xffffu));
}

/* long store run: k x "move.l dV,(aA)+" then "dbra dC,head". n = dC.w + 1 passes. Leaves aA + 4kn, dC.w = 0xffff, the flags of the long moved. An address with only 2 byte alignment is stored as two words. */
static inline int mvc_gl_lfill_dbra(u8 *const *page, u32 *d, u32 *a, int *fl, u32 vr, u32 ar, u32 cr, u32 k)
{
    u32 n = (d[cr] & 0xffffu) + 1u, cnt = k * n, v = d[vr], w = MVC_BE32(v), *q, a_ = a[ar];
    if (vr == cr) return 0;
#ifdef MVC_GL_NO_HALF
    if (a[ar] & 2u) return 0;
#endif
#ifdef MVC_GL_ONLY_HALF
    if (!(a[ar] & 2u)) return 0;
#endif
    MVC_PAL_PRE(a_, 4u * k * n);
    if (a[ar] & 2u) {
        u16 *h = mvc_gl_ptr2(page, a[ar], 4u * cnt), h0 = (u16)MVC_BE16(v >> 16), h1 = (u16)MVC_BE16(v);
        if (!h) return 0;
        while (cnt) { h[0] = h0; h[1] = h1; h += 2; cnt--; }
    } else {
        q = mvc_gl_ptr(page, a[ar], 4u * cnt);
        if (!q) return 0;
        while (cnt >= 4u) { q[0] = w; q[1] = w; q[2] = w; q[3] = w; q += 4; cnt -= 4u; }
        while (cnt) { *q++ = w; cnt--; }
    }
    MVC_BGD_RANGE(a_, 4u * k * n);
    a[ar] += 4u * k * n;
    d[cr] |= 0xffffu;
    mvc_gl_fmove(fl, v);
    return 1;
}

/* "move.l dV,(aA)+ ; cmpa.l aA,aL ; bhi head": at least one store, then on while aL > aA (unsigned). Leaves aA and the flags of the last compare (aL - aA). */
static inline int mvc_gl_lfill_cmp(u8 *const *page, u32 *d, u32 *a, int *fl, u32 vr, u32 ar, u32 lr)
{
    u32 p = a[ar], lim = a[lr], k, v = d[vr], w = MVC_BE32(v), np, res, *q;
    if (ar == lr || ((p | lim) >> 24)) return 0;
    k = (lim > p + 4u) ? ((lim - p + 3u) >> 2) : 1u;
    q = mvc_gl_ptr(page, p, 4u * k);
    if (!q) return 0;
    np = p + 4u * k;
    MVC_PAL_PRE(p, 4u * k);
    { u32 c = k; while (c >= 4u) { q[0] = w; q[1] = w; q[2] = w; q[3] = w; q += 4; c -= 4u; } while (c) { *q++ = w; c--; } }
    MVC_BGD_RANGE(p, 4u * k);
    a[ar] = np;
    res = lim - np;
    fl[0] = (res == 0); fl[1] = ((int)res < 0); fl[2] = (lim < np); fl[3] = (int)(((lim ^ np) & (lim ^ res)) >> 31); fl[4] = -1;
    return 1;
}

/* read-modify-write run: k x ("and.l dX,(aA)" [; "or.l dY,(aA)"] ... with the post increment on the last access of each long) then "dbra dC,head". orr = 0 for the and only form (the and has the
   post increment), 1 for and + or. Leaves aA + 4kn, dC.w = 0xffff, the flags of the last result. */
static inline int mvc_gl_rmw(u8 *const *page, u32 *d, u32 *a, int *fl, u32 orr, u32 xr, u32 yr, u32 ar, u32 cr, u32 k)
{
    u32 n = (d[cr] & 0xffffu) + 1u, cnt = k * n, mx = MVC_BE32(d[xr]), my = MVC_BE32(d[yr]), *q, last;
    if (xr == cr || (orr && yr == cr)) return 0;
    q = mvc_gl_ptr(page, a[ar], 4u * cnt);
    if (!q) return 0;
    MVC_PAL_PRE(a[ar], 4u * cnt);
    if (orr) { for (u32 i = 0; i < cnt; i++) q[i] = (q[i] & mx) | my; }
    else { for (u32 i = 0; i < cnt; i++) q[i] &= mx; }
    last = MVC_BE32(q[cnt - 1u]);
    MVC_BGD_RANGE(a[ar], 4u * cnt);
    a[ar] += 4u * cnt;
    d[cr] |= 0xffffu;
    mvc_gl_fmove(fl, last);
    return 1;
}

/* tile table copy (0x3e72 and 0x3e14), alone or with the outer loop around it. One pass: "moveq #0,d0 ; move.w (a1)+,d0 ; lsl.l #4,d0 ; lea (a0,d0.w or d0.l),a3 ; 4 x (move.l (a3)+,d2 ; add.l d1,d2 ;
   move.l d2,off(a4)) ; lea inc(a4),a4 ; dbra d5,head". The index words and the table are program ROM.
   outer = 0: the inner loop alone, n = d5.w + 1 passes from a4. Leaves a1 + 2n, a3, a4 + inc n, d0 (index << 4), d2 (last sum), d5.w = 0xffff.
   outer = 1: the loop at the head "lea (a2),a4 ; moveq #K,d5 ; inner loop ; lea step(a2),a2 ; dbra d6,head": m = d6.w + 1 blocks of K + 1 passes, block j at a2 + step j. Leaves also a2 + step m, d5 = 0xffff,
   d6.w = 0xffff and a4 = the last block's start + inc (K + 1).
   Both: Z N of d2, V C 0, X = the carry of the last add. */
static inline int mvc_gl_tile(u8 *const *page, u32 *d, u32 *a, int *fl, u32 o0, u32 o1, u32 o2, u32 o3, u32 inc, u32 lng, u32 outer, u32 K, u32 step)
{
    u32 n = outer ? K + 1u : (d[5] & 0xffffu) + 1u, m = outer ? (d[6] & 0xffffu) + 1u : 1u, a0 = a[0], a1 = a[1], a4 = outer ? a[2] : a[4], add = d[1], omax = o0, i, j, jo, ix = 0, a3 = 0, s = 0, x = 0, len, off[4];
    u8 *dst0, *dst;
    off[0] = o0; off[1] = o1; off[2] = o2; off[3] = o3;
    if (o1 > omax) omax = o1;
    if (o2 > omax) omax = o2;
    if (o3 > omax) omax = o3;
    if (((a0 | a1 | a4) & 1u) || ((inc | o0 | o1 | o2 | o3 | step) & 3u)) return 0;
    if (a1 + 2u * n * m > 0x400000u) return 0;   /* index words inside the 4 MB program ROM */
    if (lng ? (a0 + 0x100010u > 0x400000u) : (a0 < 0x8000u || a0 + 0x8010u > 0x400000u)) return 0;   /* the table: a0 plus d0.l (up to 0xffff0), or plus a signed 16 bit d0.w; four longs from there */
    len = step * (m - 1u) + inc * (n - 1u) + omax + 4u;
    dst0 = (u8 *)mvc_gl_ptr(page, a4, len);
    if (!dst0) return 0;
    MVC_PAL_PRE(a4, len);
    for (jo = 0; jo < m; jo++, dst0 += step) {
        dst = dst0;
        for (i = 0; i < n; i++, a1 += 2u, dst += inc) {
            const u8 *ip = MVC_GL_ROMP(page, a1, 2u);
            MVC_GL_BC(a1, 2);
            ix = MVC_BE16(*(const u16 *)ip);
            a3 = lng ? a0 + (ix << 4) : a0 + (u32)(int)(short)(ix << 4);
            if (!(a3 & 3u) && (a3 & 0xfffu) <= 0xff0u) {   /* the four longs inside one 4 KB piece and one page: one lookup */
                const u32 *tp = (const u32 *)MVC_GL_ROMP(page, a3, 16u);
                u32 v0 = MVC_BE32(tp[0]), v1 = MVC_BE32(tp[1]), v2 = MVC_BE32(tp[2]), v3 = MVC_BE32(tp[3]);
                MVC_GL_BC(a3, 16);
                *(u32 *)(dst + o0) = MVC_BE32(v0 + add);
                *(u32 *)(dst + o1) = MVC_BE32(v1 + add);
                *(u32 *)(dst + o2) = MVC_BE32(v2 + add);
                s = v3 + add;
                x = (s < v3);
                *(u32 *)(dst + o3) = MVC_BE32(s);
                a3 += 16u;
                continue;
            }
            for (j = 0; j < 4u; j++, a3 += 4u) {
                const u8 *tp = MVC_GL_ROMP(page, a3, 4u);
                u32 v = MVC_BE32(MVC_LD32U(tp));
                MVC_GL_BC(a3, 4);
                s = v + add;
                x = (s < v);
                *(u32 *)(dst + off[j]) = MVC_BE32(s);
            }
        }
    }
    MVC_BGD_RANGE(a4, len);
    a[1] = a1; a[3] = a3;
    if (outer) { a[2] += step * m; a[4] = a4 + step * (m - 1u) + inc * n; d[5] = 0xffffu; d[6] |= 0xffffu; }
    else { a[4] = a4 + inc * n; d[5] |= 0xffffu; }
    d[0] = ix << 4; d[2] = s;
    fl[0] = (s == 0); fl[1] = ((int)s < 0); fl[2] = 0; fl[3] = 0; fl[4] = (int)x;
    return 1;
}

/* graphics RAM copy with or (0xa2e8): "movem.l (a0)+,d0-d3 ; move.l #imm,d4 ; or.l d4,d0..d3 ; movem.l d0-d3,(a1) ; lea $10(a1),a1 ; dbra d7,head". n = d7.w + 1 passes of 16 bytes.
   Leaves a0 + 16n, a1 + 16n, d0..d3 (the last four longs or imm), d4 = imm, d7.w = 0xffff, Z N of d3, V C 0, X alone. */
static inline int mvc_gl_movor(u8 *const *page, u32 *d, u32 *a, int *fl, u32 imm)
{
    u32 n = (d[7] & 0xffffu) + 1u, len = 16u * n, *s = mvc_gl_ptr(page, a[0], len), *t = mvc_gl_ptr(page, a[1], len), bi = MVC_BE32(imm), r0 = 0, r1 = 0, r2 = 0, r3 = 0, i;
    if (!s || !t) return 0;
    MVC_PAL_PRE(a[1], len);
    for (i = 0; i < n; i++, s += 4, t += 4) {
        r0 = s[0] | bi; r1 = s[1] | bi; r2 = s[2] | bi; r3 = s[3] | bi;
        t[0] = r0; t[1] = r1; t[2] = r2; t[3] = r3;
    }
    MVC_BGD_RANGE(a[1], len);
    a[0] += len; a[1] += len;
    d[0] = MVC_BE32(r0); d[1] = MVC_BE32(r1); d[2] = MVC_BE32(r2); d[3] = MVC_BE32(r3); d[4] = imm; d[7] |= 0xffffu;
    mvc_gl_fmove(fl, d[3]);
    return 1;
}

#endif
