#ifndef MVC_EFFECT_NAMES_H
#define MVC_EFFECT_NAMES_H
#include <stdint.h>

/* Scroll 3 replacement names after the allocator has pinned every pattern.
 * Single writer. Zero at pack load, map takeover or discarded queue state.
 * Each position is relative to the 13 x 9 overdraw window. Invalidate a
 * position when it leaves the effect, including unknown shadow entries. */
typedef struct {
    uint16_t cell_plus_one;
    uint16_t character[4];
} MvcEffectCell;

typedef struct {
    MvcEffectCell window[13 * 9];
} MvcEffectNames;

/* Slot addresses are VRAM byte offsets in 128-byte units converted to
 * VDP2 character numbers (address >> 5). Inputs below use display order.
 * 'dirty' means the source entry changed, forcing all four writes, as in
 * bg_cell_write. A skipped source must retain the same flips and palette.
 * Do not update this state on speculative passes or failed uploads. */
static inline unsigned mvc_effect_refresh(MvcEffectCell *last, unsigned cell,
                                          const uint16_t character[4], unsigned dirty)
{
    unsigned mask = 0;
    if (dirty || last->cell_plus_one != cell + 1u) {
        mask = 15;
        last->cell_plus_one = (uint16_t)(cell + 1u);
    }
    unsigned bit = 1;
    for (unsigned q = 0; q < 4; ++q, bit += bit) {
        if ((mask & bit) || last->character[q] != character[q]) {
            last->character[q] = character[q];
            mask |= bit;
        }
    }
    return mask;
}

/* Select the source quadrant with q XOR ((attr >> 5) & 3) first.
 * Use the pattern's canonical flips even for shared static patterns. */
static inline uint32_t mvc_effect_name(uint16_t character, uint16_t pattern,
                                       unsigned attr, unsigned bank)
{
    uint32_t flip = (pattern >> 14) ^ ((attr >> 5) & 3u);
    return (flip << 30) | ((uint32_t)bank << 16) | character;
}
#endif
