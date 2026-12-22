/* artfit-dec: host tool. rcmap MXnn.BIN OUT.rcmap : runs the host C decoder (MVT5_HOST build of the REFERENCE mvt5.c, the version before the SH-2 work) over every code from 8 below the file's lowest code
   to 8 above its highest and writes records (u32 big endian code, s8 rc, 128 B tile if rc == 1). The model driver (RCMAP=...) replays them on the SH-2 build: same rc, same bytes, for decoded tiles, blank tiles and absent codes. */
#define MVT5_HOST 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "mvt5.h"
int main(int argc, char **argv)
{
    FILE *f = fopen(argv[1], "rb"); long n; unsigned char *im, *tab; Mvt5 m; uint32_t c, lo, hi; long cnt[3] = { 0, 0, 0 };
    fseek(f, 0, SEEK_END); n = ftell(f); rewind(f); im = malloc(n + 8192); fread(im, 1, n, f); fclose(f); memset(im + n, 0, 8192);
    tab = malloc(1 << 20); memset(&m, 0, sizeof m);
    if (mvt5_open(&m, im, tab)) { printf("open failed\n"); return 2; }
    mvt5_set_pages(&m, 0, 0, 100000u);
    lo = m.lo > 8 ? m.lo - 8 : 0; hi = m.hi + 8; f = fopen(argv[2], "wb");
    for (c = lo; c < hi; c++) { unsigned char out[128], r[5]; int rc = mvt5_tile(&m, c, out); r[0] = c >> 24; r[1] = c >> 16; r[2] = c >> 8; r[3] = (unsigned char)c; r[4] = (unsigned char)(signed char)rc;
        fwrite(r, 1, 5, f); if (rc == 1) fwrite(out, 1, 128, f); cnt[rc + 1]++; }
    fclose(f); printf("%s: window [%u, %u): absent %ld blank %ld decoded %ld\n", argv[1], lo, hi, cnt[0], cnt[1], cnt[2]);
    return 0;
}
