/* HUD pull-in agreement harness (lane artfit-hud): compiles the generated saturn/gfx/hud_rule.h on the host and runs hud_frame() on object lists, so tools/gfx/hud_agree.py can compare it with
   the Python rule (tools/gfx/hud_rule.py frame_dx). Input file: records of [u32 mode][u32 n][n * 4 u16 words, the last object being the end marker]; output file: per record [u32 n][n signed bytes]. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hud_rule.h"

int main(int argc, char **argv)
{
    static unsigned short o[0x400 * 4];
    static signed char dxv[0x400];
    FILE *in, *out;
    unsigned int hd[2];
    if (argc != 3) { fprintf(stderr, "usage: hud_agree IN OUT\n"); return 2; }
    in = fopen(argv[1], "rb"); out = fopen(argv[2], "wb");
    if (!in || !out) return 2;
    while (fread(hd, 4, 2, in) == 2) {
        unsigned int n = hd[1];
        if (n > 0x400) return 2;
        memset(o, 0xff, sizeof o);                      /* anything not given is an end marker */
        if (fread(o, 8, n, in) != n) return 2;
        memset(dxv, 0, sizeof dxv);
        hud_frame(o, hd[0], dxv);
        fwrite(&n, 4, 1, out); fwrite(dxv, 1, n, out);
    }
    fclose(out);
    return 0;
}
