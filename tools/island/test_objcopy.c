/* Unit test of saturn/game/mvc_objlist.h against a literal model of the 68000 loop (runtime lane 3, HOST).
   Reference: byte addressed big endian memory, the loop as the 68000 runs it (movem.l (a0)+,d1-d2 ; tst.l d1 ; beq ; move.l d1,(a4)+ ; move.l d2,(a4)+ ; dbra d0). Random counts, zero patterns,
   alignments and page positions, edge counts (1, 2, the page limit, one over it). Equal registers and memory, or both sides refuse (return 0 means the lifted loop runs, not tested here).
   build: gcc -O2 -I saturn/game test_objcopy.c -o test_objcopy   (needs u8/u32 typedefs: this file defines them)  */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
#include "mvc_objlist.h"
static u8 *PAGE[256]; static u8 vram[4][0x10000], obj[0x10000], zero[0x10000], obj_ref[0x10000];
static u32 rnd(void) { static u32 s = 0x12345678; s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
static u32 rd32(const u8 *p) { return (u32)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
static void wr32(u8 *p, u32 v) { p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }
int main(void) {
    long cases = 0, handled = 0, refused = 0, bad = 0; int i;
    for (i = 0; i < 256; i++) PAGE[i] = zero;
    PAGE[0x70] = obj; for (i = 0; i < 3; i++) PAGE[0x90 + i] = vram[i];
    for (long it = 0; it < 20000; it++) {
        u32 pg = (rnd() % 16 == 0) ? 3 : rnd() % 3, off, dsto, n, k;
        u32 mode = rnd() % 8;
        n = mode == 0 ? 1 : mode == 1 ? 2 : (mode == 2 || mode == 4) ? 8192 : mode == 3 ? 8193 : 1 + rnd() % 600;
        off = (rnd() % 8 == 0 ? (rnd() & 0xffff) : (rnd() & 0xfff8)); dsto = (rnd() % 8 == 0 ? (rnd() & 0xffff) : (0x8000 + (rnd() & 0x1ff8)));
        if (mode == 2 || mode == 3) { off = 0; dsto = 0; }
        if (mode == 4) { off = 0; dsto = 8; }   /* destination end one entry past the page: must be refused */
        if (rnd() % 16 == 0) off |= 1 + rnd() % 3;
        u32 src = 0x900000u + (pg << 16) + off, dst = 0x700000u + dsto;
        u32 pz = rnd() % 4;
        for (k = 0; k < 0x10000; k++) vram[pg][k] = (u8)rnd();
        for (k = 0; k + 8 <= 0x10000; k += 8) if (rnd() % (pz + 2) == 0) wr32(vram[pg] + k, 0);   /* zero first longs */
        for (k = 0; k < 0x10000; k++) obj[k] = obj_ref[k] = (u8)rnd();
        u32 o[4]; int r = mvc_isl_objcopy(PAGE, src, dst, n, o); cases++;
        int expect_ok = !(pg > 2 || ((src | dst) & 3) || (off + n * 8 > 0x10000) || (dsto + n * 8 > 0x10000));
        if (!r) { refused++; if (expect_ok) { bad++; printf("refused but expected ok\n"); } if (memcmp(obj, obj_ref, sizeof obj)) { bad++; puts("refused but wrote"); } continue; }
        handled++;
        if (!expect_ok) { bad++; if (bad < 5) printf("handled but expected refusal: n %u src %x dst %x" "%c", n, src, dst, 10); continue; }
        { u32 a0 = src, a4 = dst, d1 = 0, d2 = 0, d0 = n - 1; u8 *s = vram[pg]; u8 *d = obj_ref;
          for (;;) { d1 = rd32(s + (a0 & 0xffff)); d2 = rd32(s + (a0 & 0xffff) + 4); a0 += 8; if (d1) { wr32(d + (a4 & 0xffff), d1); wr32(d + (a4 & 0xffff) + 4, d2); a4 += 8; } if ((d0 & 0xffff) == 0) break; d0--; }
          if (o[0] != a0 || o[1] != a4 || o[2] != d1 || o[3] != d2 || memcmp(obj, obj_ref, sizeof obj)) { bad++; if (bad < 5) printf("MISMATCH case %ld n %u src %x dst %x\n", cases, n, src, dst); } }
    }
    printf("cases %ld handled %ld refused %ld mismatches %ld\n", cases, handled, refused, bad);
    return bad != 0;
}
