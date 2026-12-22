/* MvC Saturn port, lane runtime 3. Native replacement for the four copy loops of the 68000 object list builder (0x24748: the loops at 0x247ba,
 * 0x24800, 0x2483e, 0x2485c, 0x2487a). Header only, included by the lifted code when the lifter runs with LIFT_ISLANDS=1 (tools/code/lift68k.py),
 * so gcc inlines it into the lifted chunk. Game logic with 68000 addresses; no ROM bytes.
 *
 * The 68000 loop (a0 = source list in graphics RAM 0x92xxxx, a4 = destination in object RAM 0x70xxxx, d0.w = count - 1):
 *     loop: movem.l (a0)+,d1-d2 ; tst.l d1 ; beq next ; move.l d1,(a4)+ ; move.l d2,(a4)+ ; next: dbra d0,loop
 * copies each 8 byte entry whose first long is not zero. At the exit (d0.w = 0xffff) it leaves a0 = source + 8 * count, a4 = destination + 8 * copied,
 * d1/d2 = the last entry read (copied or not), flags dead (the lifter checks that before it emits the island).
 *
 * Not handled here (returns 0, the lifted loop runs): a source or destination that is not 4 byte aligned, a source outside graphics RAM pages 0x90..0x92,
 * a destination outside object RAM page 0x70, or a list that would cross a 64 KB page (the lifter's page model reads and writes each long on its own page).
 * Entries are opaque bytes: they are copied as they are (the host runner is little endian and only swaps the two values it hands back in d1/d2). */
#ifndef MVC_OBJLIST_H
#define MVC_OBJLIST_H

#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define MVC_BE32(x) __builtin_bswap32(x)
#else
#define MVC_BE32(x) (x)
#endif

/* page: the lifter's 256 entry page table (PAGE[a >> 16] + (a & 0xffff) is the byte for 68000 address a). o[0..3] = a0, a4, d1, d2 at the exit. */
static inline int mvc_isl_objcopy(u8 *const *page, u32 src, u32 dst, u32 n, u32 *o)
{
    const u32 *s, *s0;
    u32 *d, *d0, a = 0, b = 0;
    if (((src | dst) & 3) || (src >> 16) - 0x90u > 2u || (dst >> 16) != 0x70u) return 0;
    if ((src & 0xffffu) + n * 8u > 0x10000u || (dst & 0xffffu) + n * 8u > 0x10000u) return 0;
    s0 = s = (const u32 *)(page[(src >> 16) & 0xff] + (src & 0xffffu));
    d0 = d = (u32 *)(page[0x70] + (dst & 0xffffu));
    do {
        a = s[0]; b = s[1]; s += 2;
        if (a) { d[0] = a; d[1] = b; d += 2; }
    } while (--n);
    o[0] = src + (u32)((const u8 *)s - (const u8 *)s0);
    o[1] = dst + (u32)((u8 *)d - (u8 *)d0);
    o[2] = MVC_BE32(a);
    o[3] = MVC_BE32(b);
    return 1;
}

#endif
