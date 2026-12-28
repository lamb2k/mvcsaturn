/* MvC Saturn port, lane runtime 4. Native replacement for the sprite entry loop of the 68000 sprite list builder (loop head 0x24e54 in the function at 0x24c2a).
 * Header only, included by the lifted code when the lifter runs with LIFT_ISLANDS=1 (tools/code/lift68k.py). Game logic with 68000 addresses; no ROM bytes.
 *
 * The 68000 loop (a1 = attribute longs, a2 = signed byte offsets, a4 = destination, d4 = running position, d6 = mask, d1 = flag bits, d7.w = count - 1):
 *     loop: move.l (a1)+,d2 ; move.b (a2)+,d0 ; ext.w d0 ; swap d4 ; add.w d0,d4 ; swap d4 ; move.b (a2)+,d0 ; ext.w d0 ; add.w d0,d4
 *           and.l d6,d4 ; or.l d1,d4 ; move.l d4,(a4)+ ; move.l d2,(a4)+ ; dbra d7,loop
 * The first byte moves the high half of d4 and the second the low half, each by a sign extended 16 bit add; d4 is masked and flagged, then stored with d2 as one 8 byte entry, and carries into the next
 * entry. At the exit (d7.w = 0xffff) it leaves a1 + 4n, a2 + 2n, a4 + 8n, d2 = the last long read, d4, d0.w = the last offset (sign extended), flags of the last "or.l" (the island sets them).
 *
 * Not handled here (returns 0, the lifted loop runs): a1 odd (a 68000 address error) or a4 not 4 byte aligned, a source in a page other than ROM (0x00..0x3f), graphics RAM (0x90..0x92) or work RAM (0xff), a destination
 * outside object RAM page 0x70, a range that crosses a 64 KB page, a count over 8192 (the lifter's page model reads each long on its own page). */
#ifndef MVC_SPRITE_H
#define MVC_SPRITE_H

#ifndef MVC_BE32
#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define MVC_BE32(x) __builtin_bswap32(x)
#else
#define MVC_BE32(x) (x)
#endif
#endif

#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define MVC_LD32U(p) ((u32)((const u16 *)(p))[0] | (u32)((const u16 *)(p))[1] << 16)   /* the four bytes at an address with 2 byte alignment, as one word in memory order */
#else
#define MVC_LD32U(p) ((u32)((const u16 *)(p))[0] << 16 | (u32)((const u16 *)(p))[1])
#endif

#ifdef ROMFINE
extern u8 *ROMPG[1024];
#endif
static inline int mvc_isl_sprite_pg(u32 pg) { return pg < 0x40u || pg - 0x90u < 3u || pg == 0xffu; }
#if defined(ROMDEMAND) && !defined(MVC_NO_ISL_ROM_GUARD)   /* MVC_NO_ISL_ROM_GUARD: negative control for the host proof only */
/* lane picture: per match ROM data (lane permatch) keeps only the core pack's 64 byte granules (sat_romg) and the whole 4 KB pieces of the frame cache (sat_romc) in memory. A ROM source of len bytes at a
 * may only be read here when every granule it touches is resident; otherwise the island returns 0 and the lifted loop runs, whose reads (mvc_rfp) load the piece. */
/* sat_romg and sat_romc are declared before this header by both includers (the lifter header with mvc_rfp; tools/host/host_kernel.c defines them above its include) */
static inline int mvc_isl_rom_has(u32 a, u32 len)
{
    u32 g, g1 = ((a + len - 1u) & 0x3fffffu) >> 6;
    if (sat_romc[(a >> 12) & 0x3ffu]) return 1;
    for (g = (a & 0x3fffffu) >> 6; g <= g1; g++) if (!((sat_romg[g >> 3] >> (g & 7u)) & 1u)) return 0;
    return 1;
}
#else
#define mvc_isl_rom_has(a, len) 1
#endif

/* page: the lifter's page table. o[0..5] = a1, a2, a4, d4, d2, d0.w at the exit. */
static inline int mvc_isl_sprite(u8 *const *page, u32 a1, u32 a2, u32 a4, u32 d4, u32 d1, u32 d6, u32 n, u32 *o)
{
    const u8 *s;
    const signed char *c;
    u32 *d, raw = 0, hi, lo, k = n;
    int y = 0;
    if ((a1 & 1) || (a4 & 3) || ((a1 | a2 | a4) >> 24) || n == 0 || n > 8192u) return 0;
    if (!mvc_isl_sprite_pg((a1 >> 16) & 0xffu) || !mvc_isl_sprite_pg((a2 >> 16) & 0xffu) || ((a4 >> 16) & 0xffu) != 0x70u) return 0;
    if ((a1 & 0xffffu) + n * 4u > 0x10000u || (a2 & 0xffffu) + n * 2u > 0x10000u || (a4 & 0xffffu) + n * 8u > 0x10000u) return 0;
#ifdef BCEN
    { extern void bcen(u32 a, int n); bcen(a1, (int)(n * 4u)); bcen(a2, (int)(n * 2u)); }   /* byte census: the ROM sources it reads */
#endif
#ifdef ROMFINE
    /* the program ROM is packed in 4 KB pieces (tools/build/rompack.py): a ROM source must lie inside one piece, otherwise the lifted loop runs */
    if (((a1 >> 16) & 0xffu) < 0x40u) { if ((a1 & 0xfffu) + n * 4u > 0x1000u || !mvc_isl_rom_has(a1, n * 4u)) return 0; s = ROMPG[(a1 >> 12) & 0x3ffu] + (a1 & 0xfffu); } else
#endif
    s = page[(a1 >> 16) & 0xffu] + (a1 & 0xffffu);
#ifdef ROMFINE
    if (((a2 >> 16) & 0xffu) < 0x40u) { if ((a2 & 0xfffu) + n * 2u > 0x1000u || !mvc_isl_rom_has(a2, n * 2u)) return 0; c = (const signed char *)(ROMPG[(a2 >> 12) & 0x3ffu] + (a2 & 0xfffu)); } else
#endif
    c = (const signed char *)(page[(a2 >> 16) & 0xffu] + (a2 & 0xffffu));
    d = (u32 *)(page[0x70] + (a4 & 0xffffu));
    hi = d4 >> 16; lo = d4 & 0xffffu;
    do {
        raw = MVC_LD32U(s); s += 4;
        hi = (hi + (u32)(int)c[0]) & 0xffffu;
        y = c[1]; c += 2;
        lo = (lo + (u32)y) & 0xffffu;
        d4 = (((hi << 16) | lo) & d6) | d1;
        hi = d4 >> 16; lo = d4 & 0xffffu;
        d[0] = MVC_BE32(d4); d[1] = raw; d += 2;
    } while (--k);
    o[0] = a1 + n * 4u; o[1] = a2 + n * 2u; o[2] = a4 + n * 8u; o[3] = d4; o[4] = MVC_BE32(raw); o[5] = (u32)y & 0xffffu;
    return 1;
}

#endif
