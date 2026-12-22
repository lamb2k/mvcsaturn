/* host test of mvt5.c: test_mvt5 MXnn.BIN expected.bin. Build for a 32 bit host (the decode tables hold 32 bit pointers, like the SH-2): gcc -m32 -O2 -DMVT5_HOST test_mvt5.c mvt5.c
   Loads the file the way the loader does (head contiguous, data pages scattered in a fake cart in reverse order), decodes every expected tile (records of u32 code + 128 B) and compares.
   Also checks: a code the file lacks returns -1; the Mvt5 field offsets the assembly uses; a negative control (one flipped bit in the bit stream must be caught: at least one tile differs). */
#define MVT5_HOST 1
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "mvt5.h"

static long run(Mvt5 *m, FILE *f, long *rec, int quiet)
{
    long bad = 0; unsigned char r[132], out[128];
    rewind(f); *rec = 0;
    for (;;) {
        uint32_t code; int rc;
        if (fread(r, 1, 132, f) != 132) break;
        code = (uint32_t)r[0] << 24 | r[1] << 16 | r[2] << 8 | r[3]; (*rec)++;
        rc = mvt5_tile(m, code, out);
        if (rc == 1 && !memcmp(out, r + 4, 128)) continue;
        if (rc == 0) { unsigned k, z = 1; for (k = 0; k < 128; k++) if (r[4 + k]) z = 0; if (z) continue; }
        bad++; if (!quiet && bad < 5) printf("code %u rc %d mismatch\n", code, rc);
    }
    return bad;
}

int main(int argc, char **argv)
{
    FILE *f = fopen(argv[1], "rb"); long n; unsigned char *im, *cart, *tab; Mvt5 m; uint16_t pg[512]; uint32_t hp, np, i; long bad, rec = 0, miss = 0, bad2, rec2;
    if (argc < 3) { printf("usage: test_mvt5 MXnn.BIN expected.bin\n"); return 2; }
    if (sizeof(void *) == 4 && (offsetof(Mvt5, bt) != MVT5_O_BT || offsetof(Mvt5, bmask) != MVT5_O_BMASK || offsetof(Mvt5, dict) != MVT5_O_DICT || offsetof(Mvt5, lp) != MVT5_O_LP || offsetof(Mvt5, nsbias) != MVT5_O_NSBIAS)) { printf("Mvt5 offsets differ from MVT5_O_*\n"); return 2; }
    fseek(f, 0, SEEK_END); n = ftell(f); rewind(f); im = malloc(n + 8192); if (fread(im, 1, n, f) != (size_t)n) return 2; fclose(f);
    hp = (((uint32_t)im[36] << 24 | im[37] << 16 | im[38] << 8 | im[39]) + 4095u) / 4096u; np = (uint32_t)((n + 4095) / 4096) - hp;
    cart = calloc(1, 1024 * 4096); tab = malloc(MVT5_TAB_BYTES);
    memcpy(cart + 900 * 4096, im, hp * 4096 > (uint32_t)n ? (size_t)n : hp * 4096);              /* head contiguous at cart page 900 */
    for (i = 0; i < np; i++) { pg[i] = (uint16_t)(800 - 2 * i); memcpy(cart + 4096u * pg[i], im + (hp + i) * 4096u, (hp + i) * 4096u + 4096u <= (uint32_t)n ? 4096u : (size_t)(n - (hp + i) * 4096u)); }   /* data pages scattered backwards */
    if (mvt5_open_begin(&m, cart + 900 * 4096, tab)) { printf("open failed\n"); return 2; }
    for (;;) { int r = mvt5_open_step(&m, 24); if (r < 0) { printf("open step failed\n"); return 2; } if (r) break; }   /* the steps the loader takes */
    mvt5_set_pages(&m, pg, cart, hp);
    f = fopen(argv[2], "rb"); if (!f) { puts("no expected tiles"); return 2; }
    bad = run(&m, f, &rec, 0);
    { unsigned char out[128]; if (mvt5_tile(&m, 0x7ffffff0u, out) != -1) miss++; }
    { unsigned char *p = cart + 4096u * pg[np / 2] + 1234; p[0] ^= 0x10; }                          /* negative control: one flipped bit in the stream */
    bad2 = run(&m, f, &rec2, 1);
    printf("%s: %ld tiles, ok %ld, bad %ld, absent-check %s, crossings %u, hp %u, negative control (1 bit flipped): %ld tiles differ %s\n", argv[1], rec, rec - bad, bad, miss ? "FAIL" : "ok", m.t_cross, hp, bad2, bad2 ? "(caught)" : "(NOT CAUGHT)");
    return (bad || miss || !bad2) ? 1 : 0;
}
