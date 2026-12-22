/* HOST unit test of the sprite island's ROM residency guard (lane picture): mvc_isl_sprite must leave a ROM source that is not resident to the lifted loop.
 * build: gcc -O1 -DROMFINE -DROMDEMAND -I saturn/game tools/build/test_isl_rom_guard.c -o t   (add -DMVC_NO_ISL_ROM_GUARD for the negative control: the case "not resident" then fails)
 * Synthetic data only. The reference is the 68000 loop written out in C. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
u8 sat_romg[8192], sat_romc[1024];
u8 *ROMPG[1024];
#include "mvc_sprite.h"
static u8 rom[4096 * 4], ram70[0x10000], zero[0x10000], other[0x10000];
static u8 *page[256];
static void ref(const u8 *s, const signed char *c, u8 *d, u32 d4, u32 d1, u32 d6, u32 n, u32 *o)
{
    u32 hi = d4 >> 16, lo = d4 & 0xffff, raw = 0; int y = 0; u32 i;
    for (i = 0; i < n; i++) {
        raw = (u32)s[4*i] << 24 | s[4*i+1] << 16 | s[4*i+2] << 8 | s[4*i+3]; (void)raw;
        hi = (hi + (u32)(int)c[2*i]) & 0xffff; y = c[2*i+1]; lo = (lo + (u32)y) & 0xffff;
        d4 = (((hi << 16) | lo) & d6) | d1; hi = d4 >> 16; lo = d4 & 0xffff;
        d[8*i] = d4 >> 24; d[8*i+1] = d4 >> 16; d[8*i+2] = d4 >> 8; d[8*i+3] = d4; memcpy(d + 8*i + 4, s + 4*i, 4);
    }
    o[0] = d4;
}
static int run(u32 a1, u32 a2, u32 n, const char *name, int want_handled)
{
    u32 o[6], rd4[1]; u8 refd[0x400]; int h;
    memset(ram70, 0, sizeof ram70);
    h = mvc_isl_sprite(page, a1, a2, 0x708000u, 0x00100020u, 0x00c00000u, 0xffffffffu, n, o);
    if (h) {
        ref(ROMPG[(a1 >> 12) & 0x3ff] + (a1 & 0xfff), (const signed char *)(ROMPG[(a2 >> 12) & 0x3ff] + (a2 & 0xfff)), refd, 0x00100020u, 0x00c00000u, 0xffffffffu, n, rd4);
        if (memcmp(refd, ram70 + 0x8000, 8 * n) || o[3] != rd4[0]) { printf("FAIL %s: handled but the result differs\n", name); return 1; }
    } else if (memcmp(ram70 + 0x8000, zero, 8 * n)) { printf("FAIL %s: refused but wrote the destination\n", name); return 1; }
    if (h != want_handled) { printf("FAIL %s: handled=%d, want %d\n", name, h, want_handled); return 1; }
    printf("ok   %s: handled=%d\n", name, h);
    return 0;
}
int main(void)
{
    int bad = 0; u32 i;
    for (i = 0; i < sizeof rom; i++) rom[i] = (u8)(i * 2654435761u >> 13);
    for (i = 0; i < 1024; i++) ROMPG[i] = rom + 4096 * (i & 3);     /* a piece's bytes: four synthetic pieces repeated */
    for (i = 0; i < 256; i++) page[i] = other;
    page[0x70] = ram70;
    /* sources: attributes at 0x1000 (n*4 bytes), offsets at 0x1800 (n*2 bytes), both in ROM page 0 */
    memset(sat_romg, 0, sizeof sat_romg); memset(sat_romc, 0, sizeof sat_romc);
    bad += run(0x1000, 0x1800, 8, "nothing resident", 0);
    { u32 g; for (g = 0x1000 >> 6; g <= (0x1000 + 8 * 4 - 1) >> 6; g++) sat_romg[g >> 3] |= 1u << (g & 7); }
    bad += run(0x1000, 0x1800, 8, "attributes resident, offsets not", 0);
    { u32 g; for (g = 0x1800 >> 6; g <= (0x1800 + 8 * 2 - 1) >> 6; g++) sat_romg[g >> 3] |= 1u << (g & 7); }
    bad += run(0x1000, 0x1800, 8, "both in core granules", 1);
    bad += run(0x1000, 0x1800, 32, "attributes cross into a granule that is not resident (32 entries = 128 bytes)", 0);
    sat_romc[1] = 1;
    bad += run(0x1000, 0x1800, 32, "piece whole in the frame cache", 1);
    sat_romc[1] = 0;
    memset(sat_romg, 0xff, sizeof sat_romg);
    bad += run(0x1000, 0x1800, 32, "all granules resident", 1);
    printf(bad ? "RESULT FAIL %d\n" : "RESULT PASS\n", bad);
    return bad != 0;
}
