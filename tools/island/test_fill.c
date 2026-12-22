/* Unit test of saturn/game/mvc_fill.h against a literal model of the 68000 fill loop (runtime lane 3, HOST).
   Model: byte addressed big endian memory; loop: move.w d0,(a0)+ ; move.w d1,(a0)+ ; cmpa.l a1,a0 ; blt (signed). Random start (aligned, 2 aligned, odd), limits below, at and above the start, counts to the page end and over,
   all four graphics and object pages, an unmapped page. Equal final a0 and memory, or the native side refuses (not tested further: the lifted loop then runs).
   build: gcc -O2 -I saturn/game test_fill.c -o test_fill */
#include <stdio.h>
#include <string.h>
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32; typedef int s32;
#include "mvc_fill.h"
static u8 *PAGE[256]; static u8 pg[5][0x10000], ref[0x10000], zero[0x10000];
static u32 rnd(void) { static u32 s = 0x9e3779b9; s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
int main(void) {
    long cases = 0, handled = 0, refused = 0, bad = 0; int i;
    static const u32 pages[5] = {0x70, 0x90, 0x91, 0x92, 0x93};
    for (i = 0; i < 256; i++) PAGE[i] = zero;
    for (i = 0; i < 4; i++) PAGE[pages[i]] = pg[i];
    PAGE[0x93] = pg[4];
    for (long it = 0; it < 40000; it++) {
        u32 pi = rnd() % 5, k = rnd() % 8, a0, lim, v0 = rnd(), v1 = rnd(), o[1];
        u32 base = pages[pi] << 16, off = (rnd() % 4 == 0) ? (rnd() & 0xffff) : ((rnd() & 0xfff8) & 0xffff);
        if (k == 0) off |= 1; else if (k == 1) off = (off & ~3u) | 2;
        a0 = base + off;
        switch (rnd() % 6) { case 0: lim = a0 - (rnd() % 64); break; case 1: lim = a0 + 4; break; case 2: lim = a0 + (rnd() % 0x4000); break; case 3: lim = base + 0x10000; break; case 4: lim = base + 0x10000 + (rnd() % 12); break; default: lim = a0 + 1 + rnd() % 16; }
        for (u32 j = 0; j < 0x10000; j++) pg[pi == 4 ? 4 : pi][j] = ref[j] = (u8)rnd();
        cases++;
        int r = mvc_isl_fill2(PAGE, a0, v0, v1, lim, o);
        /* model */
        { u32 a = a0; u8 *m = ref; int over = 0, odd = a0 & 1, unmapped = (pi == 4);
          if (odd || unmapped) { if (r) { bad++; printf("handled odd or unmapped\n"); } refused++; continue; }
          for (;;) { if ((a >> 16) != (a0 >> 16) || (a & 0xffff) + 4 > 0x10000) { over = 1; break; } m[(a & 0xffff)] = v0 >> 8; m[(a & 0xffff) + 1] = v0; m[(a & 0xffff) + 2] = v1 >> 8; m[(a & 0xffff) + 3] = v1; a += 4; if (!((s32)a < (s32)lim)) break; }
          if (over) { if (r) { bad++; printf("handled a page crossing\n"); } refused++; continue; }
          if (!r) { bad++; printf("refused a good fill: a0 %x lim %x\n", a0, lim); continue; }
          handled++;
          if (o[0] != a || memcmp(pg[pi], ref, 0x10000)) { bad++; if (bad < 5) printf("MISMATCH a0 %x lim %x native %x model %x\n", a0, lim, o[0], a); } }
    }
    printf("cases %ld handled %ld refused %ld mismatches %ld\n", cases, handled, refused, bad);
    return bad != 0;
}
