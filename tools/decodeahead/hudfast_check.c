/* lane slavecost: HOST check that the fast HUD rule of saturn/gfx/hud_rule.h (rows of the mode picked once, early out on the code span, multiply and shift in place of the division) gives the same shift for every object
   as the old loop (-DSAT_HUDFAST_OFF), on every picture of the recorded routes (tools/gfx/dh_tap.lua traces, any game mode). The header is included twice with the names renamed.
   usage: hudfast_check trace.dh[.gz] ...   exit 0 when no picture differs. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#define hud_frame hud_frame_slow
#define hud_class hud_class_slow
#define hud_side hud_side_slow
#define hud_ramp_dx hud_ramp_dx_slow
#define hud_ent hud_ent_slow
#define SAT_HUDFAST_OFF
#include "hud_rule.h"
#undef SAT_HUDFAST_OFF
#undef HUD_RULE_H
#undef hud_frame
#undef hud_class
#undef hud_side
#undef hud_ramp_dx
#undef hud_ent
#undef HUD_SHIFT
#undef HUD_CENTRE
#undef HUD_WIDTH
#undef HUD_CROP
#undef HUD_R0
#undef HUD_R1
#undef HUD_REACH
#undef HUD_MAXB
#undef HUD_NENT
#undef HUD_DM
#undef HUD_DS
#include "hud_rule.h"
static uint32_t rd32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static uint16_t rd16(const uint8_t *p) { return (uint16_t)(p[0] | p[1] << 8); }
int main(int argc, char **argv)
{
    static unsigned short o[0x400 * 4 + 8];
    static signed char d1[0x400], d2[0x400];
    unsigned long pics = 0, bad = 0, objs = 0, shifted = 0; int a;
    for (a = 1; a < argc; a++) {
        char cmd[700]; FILE *f; uint8_t *buf = NULL; size_t n = 0, cap = 1 << 20, p = 0; unsigned long rb = 0, rp = 0;
        int gz = strlen(argv[a]) > 3 && !strcmp(argv[a] + strlen(argv[a]) - 3, ".gz");
        if (gz) { snprintf(cmd, sizeof cmd, "gzip -dc '%s'", argv[a]); f = popen(cmd, "r"); } else f = fopen(argv[a], "rb");
        if (!f) { perror(argv[a]); return 2; }
        buf = malloc(cap);
        for (;;) { size_t r; if (n + (1 << 20) > cap) { cap *= 2; buf = realloc(buf, cap); } r = fread(buf + n, 1, 1 << 20, f); if (!r) break; n += r; }
        if (gz) pclose(f); else fclose(f);
        while (p + 16 <= n) {
            unsigned mode = rd16(buf + p + 8), nobj = rd16(buf + p + 12), i; p += 16 + 4 * 22 + 4;
            if (nobj > 0x400 || p + (size_t)nobj * 8 > n) break;
            memset(o, 0xff, sizeof o);
            for (i = 0; i < nobj * 4; i++) o[i] = rd16(buf + p + 2 * i);
            p += (size_t)nobj * 8;
            memset(d1, 0, sizeof d1); memset(d2, 0, sizeof d2);
            hud_frame_slow(o, mode, d1); hud_frame(o, mode, d2);
            pics++; rp++;
            if (memcmp(d1, d2, sizeof d1)) { bad++; rb++; }
            objs += nobj; for (i = 0; i < nobj; i++) shifted += d1[i] != 0;
        }
        free(buf);
        printf("%s: %lu pictures, %lu differ\n", argv[a], rp, rb);
    }
    printf("pictures %lu objects %lu shifted objects %lu pictures that differ %lu -> %s\n", pics, objs, shifted, bad, bad ? "DIFFERENT" : "IDENTICAL");
    return bad != 0;
}
