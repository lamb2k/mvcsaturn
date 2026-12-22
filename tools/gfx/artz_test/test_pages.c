/* artz lane (2026-11-16): PC test of the page decoder. For each CZnn.BIN with its CZnn.raw (the encoder's raw pages, written by tools/gfx/artz_build.py --dump-raw):
   open the file, inflate every page (directly, then again through the 16 page cache in an order that forces misses and hits), compare every byte with the encoder's page,
   and look up every tile of the index. Built with -DARTZ_HOST on the host (WSL gcc). usage: test_pages DIR  (all CZ*.BIN in DIR) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
#include "../../../saturn/codec/artz.h"
static unsigned char *slurp(const char *p, long *n) { FILE *f = fopen(p, "rb"); if (!f) return 0; fseek(f, 0, SEEK_END); *n = ftell(f); rewind(f); unsigned char *b = malloc(*n + 16); memset(b + *n, 0, 16); if (fread(b, 1, *n, f) != (size_t)*n) exit(2); fclose(f); return b; }
int main(int argc, char **argv) {
    char fn[512], rn[512]; int files = 0, bad = 0; long pages_total = 0, bytes_total = 0, tiles_total = 0;
    static ArtzWork w; static ArtzCache cache; static unsigned char mem[ARTZ_NSLOT * ARTZ_PAGE] __attribute__((aligned(4)));
    for (int id = 0; id < 40; id++) {
        snprintf(fn, sizeof fn, "%s/CZ%02d.BIN", argv[1], id); snprintf(rn, sizeof rn, "%s/CZ%02d.raw", argv[2], id);
        long n, rn_; unsigned char *img = slurp(fn, &n), *raw = slurp(rn, &rn_);
        if (!img || !raw) continue;
        unsigned char *aimg = aligned_alloc(4, (n + 64 + 3) & ~3L); memset(aimg, 0, n + 64); memcpy(aimg, img, n);
        ArtzFile f; if (artz_open(&f, aimg)) { printf("%s: bad magic\n", fn); bad++; continue; }
        files++; static unsigned char out[ARTZ_PAGE];
        if ((long)f.npages * ARTZ_PAGE != rn_) { printf("%s: raw size %ld vs %u pages\n", fn, rn_, f.npages); bad++; continue; }
        for (unsigned p = 0; p < f.npages; p++) {
            const unsigned char *s = aimg + (f.data - aimg) + (((f.pdir[4*p]<<24)|(f.pdir[4*p+1]<<16)|(f.pdir[4*p+2]<<8)|f.pdir[4*p+3]) & 0x7fffffff);
            int stored = f.pdir[4*p] >> 7;
            if (stored) { if (memcmp(s, raw + (long)p * ARTZ_PAGE, ARTZ_PAGE)) { printf("%s page %u stored mismatch\n", fn, p); bad++; } continue; }
            memset(out, 0xA5, sizeof out);
            long got = artz_inflate(s, out, ARTZ_PAGE, &w);
            if (got != ARTZ_PAGE || memcmp(out, raw + (long)p * ARTZ_PAGE, ARTZ_PAGE)) { printf("%s page %u MISMATCH got %ld\n", fn, p, got); bad++; }
            pages_total++; bytes_total += ARTZ_PAGE;
        }
        artz_cache_init(&cache, mem, &w);
        unsigned seed = 12345 + id;
        for (unsigned k = 0; k < 4 * f.npages; k++) {   /* pseudo random page order with locality: forces hits and evictions */
            seed = seed * 1103515245u + 12345u; unsigned p = (k & 1) ? (seed >> 8) % f.npages : (k / 2) % f.npages;
            const unsigned char *g = artz_page(&cache, &f, p);
            if (!g || memcmp(g, raw + (long)p * ARTZ_PAGE, ARTZ_PAGE)) { printf("%s cache page %u MISMATCH\n", fn, p); bad++; }
        }
        /* every tile of the index resolves to a page and an offset inside it; the blob bytes through the cache equal the raw page bytes there */
        for (unsigned s = 0; s < f.nseg; s++) {
            const unsigned char *sg = f.segs + 12 * s; unsigned lo = (sg[0]<<24)|(sg[1]<<16)|(sg[2]<<8)|sg[3], cnt = (sg[4]<<24)|(sg[5]<<16)|(sg[6]<<8)|sg[7];
            for (unsigned c = lo; c < lo + cnt; c++) {
                unsigned pg, off; int r = artz_locate(&f, c, &pg, &off);
                if (r) { const unsigned char *b = artz_tile_blob(&cache, &f, c); tiles_total++;
                    if (!b || pg >= f.npages || off >= ARTZ_PAGE || memcmp(b, raw + (long)pg * ARTZ_PAGE + off, 8)) { printf("%s tile %u blob mismatch\n", fn, c); bad++; } }
            }
        }
        printf("%s: pages %u, cache hits %u misses %u direct %u errors %u\n", fn, f.npages, cache.hits, cache.misses, cache.direct, cache.errors);
        free(img); free(raw);
    }
    printf("files %d pages inflated %ld (%ld bytes) tiles located %ld BAD %d\n", files, pages_total, bytes_total, tiles_total, bad);
    return bad != 0;
}
