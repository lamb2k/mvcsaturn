/* lane memoadopt (RUNTIME 60): the hand-off copy of sat_gfx_flip. HOST. Old loop (SAT_SNAPFAST path of sat_gfx.c: marker = word 1 >= 0x8000 or word 3 >= 0xff00, copy up to and including it, 1,024 records at most)
   against sh2z_memo_copy8_until (SH2ZAM, portable C path on the host) on every recorded object list (records of u32 nobj + 0x2000 bytes: the model's frames.bin and seq_*.bin, 6 routes) and on random lists with the marker at
   every position and none. The destination starts with a pattern, so a copy that goes too far or stops short shows. -DNEG=1: the old loop with > for >= (negative control). usage: snapzam_check file.bin... */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "sh2zam/memo_experimental.h"
typedef uint32_t u32; typedef uint16_t u16;
static void old_copy(u16 *dst, const u16 *w)
{
    u32 n, i, *d = (u32 *)dst; const u32 *s = (const u32 *)w;
    for (n = 0; n < 0x400; n++)
#if NEG == 1
        if (w[n * 4 + 1] > 0x8000u || w[n * 4 + 3] > 0xff00u) break;
#else
        if (w[n * 4 + 1] >= 0x8000u || w[n * 4 + 3] >= 0xff00u) break;
#endif
    n = n < 0x400 ? n + 1 : 0x400;
    for (i = 0; i < n * 2; i++) d[i] = s[i];
}
static u16 a[0x1000] __attribute__((aligned(16))), b[0x1000] __attribute__((aligned(16))), src[0x1000] __attribute__((aligned(16)));
static unsigned long tot, bad;
static void one(void)
{
    memset(a, 0xa5, sizeof a); memset(b, 0xa5, sizeof b);
    old_copy(a, src); sh2z_memo_copy8_until(b, src, 0x400, 0x8000, 0xff00);
    tot++; if (memcmp(a, b, sizeof a)) bad++;
}
int main(int argc, char **argv)
{
    int i; unsigned long frames = 0; unsigned char rec[4 + 0x2000]; u32 x = 7, k, pos;
    for (i = 1; i < argc; i++) {
        FILE *f = fopen(argv[i], "rb"); if (!f) { perror(argv[i]); return 2; }
        while (fread(rec, 1, sizeof rec, f) == sizeof rec) { memcpy(src, rec + 4, 0x2000); one(); frames++; }
        fclose(f);
    }
    printf("recorded lists %lu: ", frames);
    for (pos = 0; pos <= 0x400; pos++) for (k = 0; k < 6; k++) {   /* random lists, first marker at pos (0x400 = none), a later marker too */
        u32 j; for (j = 0; j < 0x1000; j++) { x = x * 1664525u + 1013904223u; src[j] = (u16)(x >> 16); }
        for (j = 0; j < 0x400; j++) { src[j * 4 + 1] &= 0x7fff; src[j * 4 + 3] &= 0xfeff; if ((k & 1) && j % 3 == 0) src[j * 4 + 3] = 0xff00 - 1; }   /* below the limits; some at the limit - 1 */
        if (pos < 0x400) { if (k & 2) src[pos * 4 + 1] |= 0x8000; else src[pos * 4 + 3] = (u16)(0xff00 + (x >> 20) % 0xff); if (k & 4) src[pos * 4 + 1] = 0x8000; }
        if (pos + 5 < 0x400) src[(pos + 5) * 4 + 1] |= 0x8000;
        one();
    }
    printf("total %lu cases, differing %lu -> %s\n", tot, bad, bad ? "DIFFERENT" : "BIT EXACT");
    return bad != 0;
}
