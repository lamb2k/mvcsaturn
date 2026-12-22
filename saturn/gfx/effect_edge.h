#ifndef MVC_EFFECT_EDGE_H
#define MVC_EFFECT_EDGE_H
#include <stdint.h>

/* Row mask for the 13 by 9 Scroll 3 window. Coordinates are cells, not
 * pixels. Bit i means the cell at (x+i, y+dy) was outside the preceding
 * window. Check these cells against the borrowed-slot bitmap even when
 * sp_shadow has not changed. Source edits still need normal dirty checks.
 * After an unknown view or map change check the whole window. */
static inline uint16_t mvc_effect_edge(unsigned old_x, unsigned old_y,
                                       unsigned x, unsigned y, unsigned dy)
{
    /* Constant masks avoid SH-2 variable-shift library calls. */
    static const uint16_t low[13] = {
        0, 1, 3, 7, 15, 31, 63, 127, 255, 511, 1023, 2047, 4095
    };
    unsigned dx = (x - old_x) & 63u;
    if (((y + dy - old_y) & 63u) >= 9u) return 0x1fffu;
    if (!dx) return 0;
    if (dx < 13u) return (uint16_t)(0x1fffu ^ low[13u - dx]);
    if (dx > 51u) return low[64u - dx];
    return 0x1fffu;
}
#endif
