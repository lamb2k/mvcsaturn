/* Replay of MAME-recorded object list copy calls (tools/island/islcap.lua) through the native copy (saturn/game/mvc_objlist.h) (runtime lane 3; HOST replay of MAME records).
   Per call: the native copy runs on the recorded source bytes and destination pointer. Its copied entries must equal the object RAM MAME held when the builder finished, at the same offsets
   (the builder only appends, so entries written by a loop are still there), its end pointer must not pass the next call's start pointer, and the loop's own return values are checked against a
   literal model. usage: islcheck CAPTURE.BIN [...]   exit 1 on any mismatch. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
#include "../../saturn/game/mvc_objlist.h"
static u8 *PAGE[256]; static u8 vram[3][0x10000], obj[0x10000], zero[0x10000];
static u32 be32(const u8 *p) { return (u32)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
int main(int argc, char **argv) {
    long frames = 0, calls = 0, entries = 0, copied = 0, bad = 0, notok = 0; int i;
    for (i = 0; i < 256; i++) PAGE[i] = zero;
    PAGE[0x70] = obj; for (i = 0; i < 3; i++) PAGE[0x90 + i] = vram[i];
    for (int ai = 1; ai < argc; ai++) {
        FILE *f = fopen(argv[ai], "rb"); if (!f) { perror(argv[ai]); return 2; }
        u8 h[8];
        while (fread(h, 1, 8, f) == 8) {
            u32 frame = be32(h), n = be32(h + 4); static u32 head[64], d0w[64], a4[64], base[64]; static u8 *data[64]; static u8 snap[0x2000];
            if (n > 64) { puts("bad record"); return 2; }
            for (u32 k = 0; k < n; k++) {
                u8 c[16]; if (fread(c, 1, 16, f) != 16) return 2;
                head[k] = be32(c); d0w[k] = be32(c + 4); a4[k] = be32(c + 8); base[k] = be32(c + 12);
                u32 sz = (d0w[k] + 1) * 8; data[k] = malloc(sz); if (fread(data[k], 1, sz, f) != sz) return 2;
            }
            if (fread(snap, 1, 0x2000, f) != 0x2000) return 2;
            for (u32 k = 0; k < n; k++) {
                u32 cnt = d0w[k] + 1, o[4], src = base[k], dst = a4[k], pg = (src >> 16) & 3;
                memcpy(vram[pg] + (src & 0xffff), data[k], cnt * 8);
                memset(obj, 0xee, sizeof obj);
                calls++; entries += cnt;
                if (!mvc_isl_objcopy(PAGE, src, dst, cnt, o)) { notok++; printf("frame %u call %u not handled (src %x dst %x n %u)\n", frame, k, src, dst, cnt); continue; }
                /* literal model of the loop on the recorded bytes: copied entries, last entry read */
                u32 want = 0, d1 = 0, d2 = 0; u8 mod[0x10000]; memset(mod, 0xee, sizeof mod);
                for (u32 e = 0; e < cnt; e++) { d1 = be32(data[k] + e * 8); d2 = be32(data[k] + e * 8 + 4); if (d1) { memcpy(mod + (dst & 0xffff) + want * 8, data[k] + e * 8, 8); want++; } }
                int ok = o[0] == src + cnt * 8 && o[1] == dst + want * 8 && o[2] == d1 && o[3] == d2 && !memcmp(obj, mod, sizeof obj);
                /* MAME: the copied bytes are in the finished object RAM at the same place; the end pointer does not pass the next call's start */
                u32 off = (dst & 0xffff) - 0x8000;
                if (off + want * 8 <= 0x2000) { if (memcmp(snap + off, obj + (dst & 0xffff), want * 8)) ok = 0; } else ok = ok && 1;   /* writes above the 8 KB page are dropped by MAME */
                if (k + 1 < n && o[1] > a4[k + 1]) ok = 0;
                copied += want;
                if (!ok) { bad++; if (bad < 6) printf("MISMATCH frame %u call %u head %x n %u dst %x\n", frame, k, head[k], cnt, dst); }
            }
            for (u32 k = 0; k < n; k++) free(data[k]);
            frames++;
        }
        fclose(f);
    }
    printf("frames %ld, calls %ld, entries %ld (copied %ld), not handled %ld, mismatches vs MAME %ld\n", frames, calls, entries, copied, notok, bad);
    return bad || notok;
}
