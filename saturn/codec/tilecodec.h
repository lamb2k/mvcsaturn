/* Tile decoders for the MvC Saturn port (lane codec, 2026-11-15). Original code. Each decodes ONE 16x16 4 bpp tile (128 B) from its own blob to dst
   (4 byte aligned) with no per-stream setup. Needs u8/u16/u32/s16/s32 typedefs before it. Format spec: tools/codec/codec.py and docs/notes/TILE-CODEC.md.
   Big endian throughout (SH-2). The blob pointer is 2 byte aligned (hrd) or any (hrw); tables live in high work RAM:
     hd  u32[N]   half-row dictionary of the character (N <= 4096 here: 16 KB)
     wd  u16[4095] word table of the character (8 KB), hrw only */
#ifndef TILECODEC_H
#define TILECODEC_H

/* Baseline: the probe lane's row scheme (saturn/probe/decoders.h row_dec, copied unchanged so the model measures it on real tiles). */
static void row_dec(const u8 *sp, u8 *dp)
{
    const u16 *s = (const u16 *)sp; u32 *d = (u32 *)dp;
    u32 hdr = ((u32)s[0] << 16) | s[1], p0 = 0, p1 = 0; int r;
    s += 2;
    for (r = 0; r < 16; r++) {
        u32 t = hdr >> 30, a, b;
        hdr <<= 2;
        if (t == 0) { a = ((u32)s[0] << 16) | s[1]; b = ((u32)s[2] << 16) | s[3]; s += 4; }
        else if (t == 1) { a = 0; b = 0; }
        else if (t == 2) { a = p0; b = p1; }
        else { a = (u32)(*s++ >> 8) * 0x01010101u; b = a; }
        d[0] = a; d[1] = b; d += 2; p0 = a; p1 = b;
    }
}

/* hrd: 8 B header of two u32 planes, bit 31 = half 0. Plane A: half has a payload. Plane B: no payload -> 0 zero, 1 same as the half above; payload -> 0 dictionary hit,
   1 raw. Items in half order: dictionary hit = u16 byte offset (4 * index) into hd; raw = u32 as two u16. */
#define HRD_H0(i) \
    if ((s32)A < 0) { if ((s32)B < 0) { d[i] = ((u32)s[0] << 16) | (u16)s[1]; s += 2; } else d[i] = *(const u32 *)((const u8 *)hd + *s++); } \
    else d[i] = 0; \
    A <<= 1; B <<= 1;
#define HRD_H(i) \
    if ((s32)A < 0) { if ((s32)B < 0) { d[i] = ((u32)s[0] << 16) | (u16)s[1]; s += 2; } else d[i] = *(const u32 *)((const u8 *)hd + *s++); } \
    else d[i] = ((s32)B < 0) ? d[i - 2] : 0; \
    A <<= 1; B <<= 1;
#define HRD_R(i) HRD_H(i) HRD_H(i + 1)

static void hrd_dec(const u8 *sp, u8 *dp, const u32 *hd)
{
    const s16 *s = (const s16 *)sp; u32 *d = (u32 *)dp;
    u32 A = ((u32)s[0] << 16) | (u16)s[1], B = ((u32)s[2] << 16) | (u16)s[3];
    s += 4;
    HRD_H0(0) HRD_H0(1)
    HRD_R(2) HRD_R(4) HRD_R(6) HRD_R(8) HRD_R(10) HRD_R(12) HRD_R(14) HRD_R(16) HRD_R(18) HRD_R(20)
    HRD_R(22) HRD_R(24) HRD_R(26) HRD_R(28) HRD_R(30)
}

/* hrw: same header; payload with B=1 is a word pair: two 12 bit indices (3 B, in a forward byte stream after the header) into the u16 word table at the start of
   the table block, index 0xFFF = escape with the raw u16 after the 3 bytes; payload with B=0 is a dictionary hit whose u16 offset (8192 + 4 * index into the table block)
   is read backwards from `end` (refs stored in reverse order, blob length even). tab = u16 wd[4096] then u32 hd[N]. */
#define HRW_H(i) \
    if ((s32)A < 0) { \
        if ((s32)B < 0) { \
            u32 a = ((u32)p[0] << 4) | (p[1] >> 4), c = ((u32)(p[1] & 15) << 8) | p[2]; \
            p += 3; \
            if (a == 0xFFF) { a = ((u32)p[0] << 8) | p[1]; p += 2; } else a = *(const u16 *)(tab + 2 * a); \
            if (c == 0xFFF) { c = ((u32)p[0] << 8) | p[1]; p += 2; } else c = *(const u16 *)(tab + 2 * c); \
            d[i] = (a << 16) | c; \
        } else d[i] = *(const u32 *)(tab + *--r); \
    } else d[i] = ((s32)B < 0) ? d[i - 2] : 0; \
    A <<= 1; B <<= 1;
#define HRW_R(i) HRW_H(i) HRW_H(i + 1)

static void hrw_dec(const u8 *p, u8 *dp, const u8 *tab, const u8 *end)
{
    const s16 *r = (const s16 *)end, *h = (const s16 *)p; u32 *d = (u32 *)dp;
    u32 A = ((u32)h[0] << 16) | (u16)h[1], B = ((u32)h[2] << 16) | (u16)h[3];
    p += 8;
    HRW_H(0) HRW_H(1)
    HRW_R(2) HRW_R(4) HRW_R(6) HRW_R(8) HRW_R(10) HRW_R(12) HRW_R(14) HRW_R(16) HRW_R(18) HRW_R(20)
    HRW_R(22) HRW_R(24) HRW_R(26) HRW_R(28) HRW_R(30)
}
#endif
