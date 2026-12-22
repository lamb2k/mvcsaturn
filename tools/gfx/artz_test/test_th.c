/* artz lane: PC test of the tile granular decoder (MVT2). For each THnn.BIN of DIR with THnn.blobs (reference blobs, concatenated) and THnn.lens (u32 lengths): decode every tile, compare. Build: -DARTZ_HOST. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../../saturn/codec/artz.h"
static unsigned char *slurp(const char *p, long *n) { FILE *f = fopen(p, "rb"); if (!f) return 0; fseek(f, 0, SEEK_END); *n = ftell(f); rewind(f); unsigned char *b = aligned_alloc(4, (*n + 64 + 3) & ~3L); memset(b, 0, *n + 64); if (fread(b, 1, *n, f) != (size_t)*n) exit(2); fclose(f); return b; }
int main(int argc, char **argv) {
    int files = 0, bad = 0; long tiles = 0, bytes = 0; static ArtzTH th; (void)argc;
    for (int id = 0; id < 40; id++) {
        char a[512], b[512], l[512]; long n, nb_, nl;
        snprintf(a, sizeof a, "%s/TH%02d.BIN", argv[1], id); snprintf(b, sizeof b, "%s/TH%02d.blobs", argv[1], id); snprintf(l, sizeof l, "%s/TH%02d.lens", argv[1], id);
        unsigned char *img = slurp(a, &n), *bl = slurp(b, &nb_), *ln = slurp(l, &nl); if (!img || !bl || !ln) continue;
        if (artz_th_open(&th, img)) { printf("%s open failed\n", a); bad++; continue; }
        files++; unsigned nt = (img[40] << 24) | (img[41] << 16) | (img[42] << 8) | img[43]; long pos = 0;
        snprintf(l, sizeof l, "%s/TH%02d.codes", argv[1], id); long ncd; unsigned char *cd = slurp(l, &ncd);
        for (unsigned i = 0; i < nt; i++) {
            unsigned code = (cd[4 * i] << 24) | (cd[4 * i + 1] << 16) | (cd[4 * i + 2] << 8) | cd[4 * i + 3], len = (ln[4 * i] << 24) | (ln[4 * i + 1] << 16) | (ln[4 * i + 2] << 8) | ln[4 * i + 3];
            unsigned e = artz_th_entry(&th, code); unsigned char out[256] __attribute__((aligned(4)));
            int r = (e == 0xFFFFFFFFu) ? -2 : artz_th_blob(&th, e, out);
            if (r != (int)len || (e & 255) != len || memcmp(out, bl + pos, len)) { if (bad < 5) printf("%s tile %u (code %u) mismatch\n", a, i, code); bad++; }
            pos += len; tiles++; bytes += len;
        }
        /* every code not in the file answers 0xFFFFFFFF */
        for (unsigned c = 0; c < 262144; c += 977) { unsigned e = artz_th_entry(&th, c); int in = 0; for (unsigned i = 0; i < nt && !in; i++) in = ((cd[4*i]<<24)|(cd[4*i+1]<<16)|(cd[4*i+2]<<8)|cd[4*i+3]) == c; if ((e != 0xFFFFFFFFu) != in) { printf("%s lookup of code %u wrong\n", a, c); bad++; } }
        printf("%s: tiles %u ok\n", a, nt);
    }
    printf("files %d tiles %ld blob bytes %ld BAD %d\n", files, tiles, bytes, bad); return bad != 0;
}
