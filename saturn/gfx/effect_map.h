#ifndef MVC_EFFECT_MAP_H
#define MVC_EFFECT_MAP_H
#include "effect_view.h"

/* ST00 two-word names, four 2x2-page planes. Input coordinates are
 * 32-pixel cells. Quadrants never cross the page containing the cell. */
static inline unsigned mvc_fx_map_base(unsigned r, unsigned c)
{
    unsigned plane = (r >> 5) * 2 + (c >> 5);
    unsigned page = ((r >> 4) & 1) * 2 + ((c >> 4) & 1);
    return 0x8000u + plane * 16384u + page * 4096u +
           (r & 15u) * 256u + (c & 15u) * 8u;
}

/* Build one cell in display order after successful placement. Caller
 * owns the unchanged shadow, prepared tokens and cache until commit.
 * For dirty cells substitute selected names into the original four
 * writes. For clean cells enqueue the selected names as extra writes.
 * Invisible quadrants keep original writes and invalidate prior IDs.
 * Stage history locally until the whole submission is admitted. */
static inline int mvc_fx_map_cell(MvcEffectCell *next, uint32_t values[4],
        const MvcFxTable *table, const MvcFxCache *cache, unsigned token,
        unsigned ent, unsigned bank, unsigned cell, unsigned dirty)
{
    if (bank >= 128 || cell >= 4096) return -1;
    if (!(token & 2048u)) {
        next->cell_plus_one = 0;
        return 0;
    }
    unsigned fx, visible = token >> 12;
    const uint16_t *row = mvc_fx_prepared_words(table, token, &fx);
    uint16_t chars[4];
    unsigned bits = visible;
    for (unsigned j = 0; j < 4; ++j, bits >>= 1) {
        if (!(bits & 1)) {
            chars[j] = 0xffffu;
            continue;
        }
        unsigned src = row[j ^ ((ent >> 5) & 3)], id = src & 8191u;
        unsigned slot, owner;
        if (src & 8192u) {
            if (id >= MVC_FX_STATIC) return -1;
            slot = id;
            owner = 0x8000u | id;
        } else {
            if (id >= MVC_FX_DYNAMIC) return -1;
            slot = cache->where[id];
            owner = id;
        }
        if (slot >= MVC_FX_SLOTS || cache->owner[slot] != owner) return -1;
        chars[j] = (uint16_t)mvc_fx_character(slot);
        values[j] = mvc_effect_name(chars[j], (uint16_t)src, ent, bank);
    }
    return (int)(visible & mvc_effect_refresh(next, cell, chars, dirty));
}
#endif
