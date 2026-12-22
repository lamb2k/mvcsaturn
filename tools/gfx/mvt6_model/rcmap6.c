/* lane fastcodec: host tool. rcmap6 MXnn.BIN OUT.rcmap : runs the host C reference (mvt6.c) over every code from 8 below the file's lowest code to 8 above its highest and writes records (u32 big endian code, s8 rc, 128 B tile if rc == 1),
   the format of tools/gfx/mvt5_model/rcmap.c. The model driver (RCMAP=...) replays them on the SH-2 build.  Build: gcc -m32 -O2 -DMVT6_HOST -DMVT6_NOASM -I../../../saturn/codec rcmap6.c ../../../saturn/codec/mvt6.c */
#define MVT6_HOST 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "mvt6.h"
int main(int argc, char **argv)
{
    FILE *f = fopen(argv[1], "rb"), *o; long n; unsigned char *im, *cart, *tab; Mvt6 m; uint16_t pg[1024]; uint32_t hp, np, i, c, wlo, whi;
    if (argc < 3 || !f) return 2;
    fseek(f, 0, SEEK_END); n = ftell(f); rewind(f); im = malloc(n + 8192); if (fread(im, 1, n, f) != (size_t)n) return 2; fclose(f);
    hp = (((uint32_t)im[36] << 24 | im[37] << 16 | im[38] << 8 | im[39]) + 4095u) / 4096u; np = (uint32_t)((n + 4095) / 4096) - hp;
    cart = calloc(1, 1024 * 4096); tab = malloc(MVT6_RAM_BYTES + 16);
    memcpy(cart + 900 * 4096, im, hp * 4096 > (uint32_t)n ? (size_t)n : hp * 4096);
    for (i = 0; i < np; i++) { pg[i] = (uint16_t)(1 + i); if (pg[i] >= 800) return 3; memcpy(cart + 4096u * pg[i], im + (hp + i) * 4096u, (hp + i) * 4096u + 4096u <= (uint32_t)n ? 4096u : (size_t)(n - (hp + i) * 4096u)); }
    if (mvt6_open(&m, cart + 900 * 4096, tab)) return 4;
    mvt6_set_pages(&m, pg, cart, hp);
    wlo = m.lo > 8 ? m.lo - 8 : 0; whi = m.hi + 8; o = fopen(argv[2], "wb");
    for (c = wlo; c < whi; c++) {
        unsigned char out[128]; int rc = mvt6_tile(&m, c, out); signed char r = (signed char)rc; unsigned char b[4] = { c >> 24, c >> 16, c >> 8, c };
        fwrite(b, 1, 4, o); fwrite(&r, 1, 1, o); if (rc == 1) fwrite(out, 1, 128, o);
    }
    fclose(o); printf("%s: codes %u..%u\n", argv[1], wlo, whi - 1); return 0;
}
