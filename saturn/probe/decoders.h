/* The three tile decoders under test, shared by the on-disc probe (tiles.c) and the CPU-only model (tools/probe/model/dec_model.c). Original code;
   the deflate decoder is AvP's lzdec.h. Needs lzdec.h and u8/u16/u32 before it. */
#ifndef PROBE_DECODERS_H
#define PROBE_DECODERS_H
static void lz4_dec(const u8 *s, u8 *d, u32 raw)
{
    u8 *de = d + raw;
    for (;;) {
        u32 tok = *s++, ll = tok >> 4, ml;
        const u8 *m;
        if (ll == 15) { u32 b; do { b = *s++; ll += b; } while (b == 255); }
        while (ll--) *d++ = *s++;
        if (d >= de) return;
        m = d - (s[0] | ((u32)s[1] << 8)); s += 2;
        ml = tok & 15;
        if (ml == 15) { u32 b; do { b = *s++; ml += b; } while (b == 255); }
        ml += 4;
        while (ml--) *d++ = *m++;
    }
}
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
#endif
