#ifndef MVC_EFFECT_VIEW_H
#define MVC_EFFECT_VIEW_H
#include "effect_queue.h"

/* ST00 uses sorted five-word records for both tables, ignoring present.
 * ST05 sparse native records are five big-endian halfwords each. On SH-2
 * they can be read directly from the validated, halfword-aligned table.
 * The dense table contains only effect codes. Holes fall back to native
 * lookup even when the code lies within one of the dense ranges. */
typedef struct {
    const uint16_t *native, *effect;
    const uint8_t *present;
    unsigned records;
} MvcFxTable;

static inline const uint16_t *mvc_fx_words(const MvcFxTable *t, unsigned code,
                                           unsigned *effect)
{
#if defined(MVC_FX_ST00) && MVC_FX_ST00
#if defined(MVC_FX_RUN_LOOKUP) && MVC_FX_RUN_LOOKUP
    /* ST00 moving Scroll 3 run. The sorted pack can change, so a hint
     * is usable only when the record itself confirms the key. */
    unsigned rel = code - 0x0f50u;
    if (rel < 861u && rel + 24u < MVC_FX_CODES) {
        const uint16_t *hint = t->effect + 5u * (rel + 24u);
        if (hint[0] == code) {
            *effect = 1;
            return hint + 1;
        }
    }
#endif
    unsigned start = 0, end = MVC_FX_CODES;
    while (start < end) {
        unsigned mid = (start + end) >> 1;
        const uint16_t *p = t->effect + 5*mid;
        if (code == p[0]) {
            *effect = 1;
            return p + 1;
        }
        if (code < p[0]) end = mid;
        else start = mid + 1;
    }
#else
    static const uint8_t bits[8] = {1,2,4,8,16,32,64,128};
    unsigned i = code >= 3920u ? code - 3920u + 16u :
                 code >= 2304u && code < 2320u ? code - 2304u : MVC_FX_CODES;
    if (i < MVC_FX_CODES && (t->present[i >> 3] & bits[i & 7])) {
        *effect = 1;
        return t->effect + 4*i;
    }
#endif
    unsigned lo = 0, hi = t->records;
    while (lo < hi) {
        unsigned mid = (lo + hi) >> 1;
        const uint16_t *p = t->native + 5*mid;
        if (code == p[0]) {
            *effect = 0;
            return p + 1;
        }
        if (code < p[0]) hi = mid;
        else lo = mid + 1;
    }
    return 0;
}

/* Reuse the uninitialized transfer list as a pattern bitmap. Use a byte
 * pointer so no aliasing or target endianness assumptions are needed.
 * The caller owns the stable Scroll 3 shadow until names are emitted. */
/* Optional exact 352x224 effect window. Integer scroll only. Native
 * stage cells keep their full guard. Q is in display order before flips. */
static inline unsigned mvc_fx_visible(unsigned col, unsigned row, unsigned q,
                                      unsigned dx, unsigned dy)
{
    unsigned x = 32*col + 16*(q & 1), y = 32*row + 16*(q >> 1);
    return x + 16 > dx && x < dx + 352 && y + 16 > dy && y < dy + 224;
}

/* Optional for one stable publication only. Each token stores a record
 * index, table bit and four display-order visibility bits. Never reuse
 * after a failed prepare, shadow mutation, camera move or table swap. */
typedef struct { uint16_t cell[9*13]; } MvcFxPrepared;

static inline const uint16_t *mvc_fx_prepared_words(const MvcFxTable *t,
        unsigned token, unsigned *effect)
{
    *effect = (token >> 11) & 1;
#if defined(MVC_FX_ST00) && MVC_FX_ST00
    if (*effect) return t->effect + 5*(token & 2047) + 1;
#else
    if (*effect) return t->effect + 4*(token & 2047);
#endif
    return t->native + 5*(token & 2047) + 1;
}

static inline unsigned mvc_fx_window_mask(unsigned col, unsigned row,
                                          unsigned dx, unsigned dy)
{
    unsigned x = col*32, y = row*32;
    unsigned h = (x+16 > dx && x < dx+352 ? 5u : 0u) |
                 (x+32 > dx && x+16 < dx+352 ? 10u : 0u);
    unsigned v = (y+16 > dy && y < dy+224 ? 3u : 0u) |
                 (y+32 > dy && y+16 < dy+224 ? 12u : 0u);
    return h & v;
}

static inline int mvc_fx_prepare_exposed(MvcFxScratch *s, const MvcFxTable *table,
                              const uint32_t *shadow, unsigned x, unsigned y,
                              unsigned *ordinary, unsigned exact, unsigned dx, unsigned dy,
                              MvcFxPrepared *prepared, const uint32_t *exposed)
{
    static const uint8_t bits[8] = {1,2,4,8,16,32,64,128};
    enum { DYN = (MVC_FX_DYNAMIC+7)/8, SIZE = DYN+(MVC_FX_STATIC+7)/8 };
    uint8_t *seen = (uint8_t *)(void *)s->load.work.copies;
    unsigned n = 0, dynamic = 0, normal = 0;
    for (unsigned i = 0; i < SIZE; ++i) seen[i] = 0;
    seen[DYN] = 1;
    for (unsigned row = 0; row < 9; ++row) {
        unsigned r = (y + row) & 63;
        unsigned base = (r & 7) + ((r & 56) << 6);
        for (unsigned col = 0; col < 13; ++col) {
            unsigned c = (x + col) & 63;
            uint32_t ent = shadow[base + 8*c];
            unsigned effect, bank = ent & 31;
            const uint16_t *words = mvc_fx_words(table, ent >> 16, &effect);
            if (!words) return -1;
            unsigned mask = 15;
            if (prepared) {
                unsigned index;
                if (!effect) index = (unsigned)(words - 1 - table->native)/5;
#if defined(MVC_FX_ST00) && MVC_FX_ST00
                else index = (unsigned)(words - 1 - table->effect)/5;
#else
                else index = (unsigned)(words - table->effect)/4;
#endif
                if (index >= 2048) return -1;
                if (effect && exact) mask = mvc_fx_window_mask(col, row, dx, dy);
                if (effect && exact && exposed) {
                    unsigned top = exposed[2*row] >> (2*col);
                    unsigned bottom = exposed[2*row+1] >> (2*col);
                    mask &= (top & 3u) | ((bottom & 3u) << 2);
                }
                prepared->cell[row*13+col] = (uint16_t)(index | (effect<<11) | (mask<<12));
            }
            if (bank && bank != 31) normal = 1;
            for (unsigned q = 0; q < 4; ++q) {
                unsigned word = words[q], key = word & 8191;
                if (prepared ? !(mask & bits[q ^ ((ent >> 5) & 3)]) :
                    effect && exact && !mvc_fx_visible(col, row, q ^ ((ent >> 5) & 3), dx, dy))
                    continue;
                if (!effect || (word & 8192)) {
                    if ((word & 16383) >= MVC_FX_STATIC && !effect) return -1;
                    if (key >= MVC_FX_STATIC) return -1;
                    seen[DYN + (key >> 3)] |= bits[key & 7];
                } else {
                    if (key >= MVC_FX_DYNAMIC) return -1;
                    dynamic = 1;
                    seen[key >> 3] |= bits[key & 7];
                }
            }
        }
    }
    for (unsigned i = dynamic ? 0 : DYN; i < SIZE; ++i) {
        unsigned flags = seen[i];
        if (!flags) continue;
        unsigned id = i < DYN ? i*8 : 0x8000u + (i-DYN)*8;
        do {
            if (flags & 1) s->load.need[n++] = (uint16_t)id;
            ++id;
            flags >>= 1;
        } while (flags);
    }
    *ordinary = normal && !dynamic;
    return (int)n;
}

static inline int mvc_fx_prepare_window(MvcFxScratch *s, const MvcFxTable *table,
                              const uint32_t *shadow, unsigned x, unsigned y,
                              unsigned *ordinary, unsigned exact, unsigned dx, unsigned dy,
                              MvcFxPrepared *prepared)
{
    return mvc_fx_prepare_exposed(s, table, shadow, x, y, ordinary, exact, dx, dy,
                                  prepared, 0);
}

static inline int mvc_fx_view_window(MvcFxScratch *s, const MvcFxTable *table,
                              const uint32_t *shadow, unsigned x, unsigned y,
                              unsigned *ordinary, unsigned exact, unsigned dx, unsigned dy)
{
    return mvc_fx_prepare_window(s, table, shadow, x, y, ordinary, exact, dx, dy, 0);
}

static inline int mvc_fx_view(MvcFxScratch *s, const MvcFxTable *table,
                              const uint32_t *shadow, unsigned x, unsigned y,
                              unsigned *ordinary)
{
    return mvc_fx_view_window(s, table, shadow, x, y, ordinary, 0, 0, 0);
}
#endif
