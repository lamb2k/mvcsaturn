#ifndef MVC_EFFECT_COVER_H
#define MVC_EFFECT_COVER_H
#include <stdint.h>

/* ST00 experiment only. Start at zero with the blank map. Feed every
 * accepted foreground write, including writes outside the current view.
 * Clear on stage changes, map resets or lost writes. The two planes must
 * share integer scroll and use normal transparency, without line scroll.
 * Flags are one bit per 8x8 cell from the verified ST00 character data. */
typedef struct {
    uint8_t small[64][8], large[128][16];
} MvcFxCover;

static inline void mvc_cover_write(MvcFxCover *m, const uint8_t *flags,
                                   unsigned addr, uint32_t name)
{
    unsigned pos = addr >> 2, ch = name & 65535u;
    if (addr < 0x4000u) {
        unsigned x = pos & 63u, key = ch - 12288u;
        uint8_t *p = &m->small[pos >> 6][x >> 3];
        unsigned bit = key < 1682u ? (flags[key >> 3] >> (key & 7)) & 1u : 0;
        *p = (uint8_t)((*p & ~(1u << (x & 7))) | (bit << (x & 7)));
    } else if (addr < 0x8000u) {
        unsigned x = (pos & 31u) + ((pos >> 5) & 32u);
        unsigned y = ((pos >> 5) & 31u) + ((pos >> 6) & 32u);
        unsigned key = ch - 4096u, flip = name >> 30;
        unsigned bits = key < 5804u && !(key & 3u) ?
            (flags[211 + (key >> 3)] >> (key & 4u)) & 15u : 0;
        if (flip & 1) bits = ((bits & 5) << 1) | ((bits >> 1) & 5);
        if (flip & 2) bits = ((bits & 3) << 2) | (bits >> 2);
        unsigned shift = (x & 3) * 2, mask = ~(3u << shift);
        uint8_t *a = &m->large[y * 2][x >> 2];
        uint8_t *b = &m->large[y * 2 + 1][x >> 2];
        *a = (uint8_t)((*a & mask) | ((bits & 3) << shift));
        *b = (uint8_t)((*b & mask) | ((bits >> 2) << shift));
    }
}

/* Output rows have one bit per 16x16 display quadrant, relative to the
 * 13x9 rear tile window. Caller uses full demand on unsupported states.
 * Front and middle are true only for planes above the rear. */
static inline void mvc_cover_rows(const MvcFxCover *m, unsigned sx, unsigned sy,
                                  unsigned rx, unsigned ry, int front, int middle,
                                  uint32_t out[18])
{
    for (unsigned i = 0; i < 18; ++i) out[i] = 0;
    rx &= 31;
    ry &= 31;
    /* One clipped projection per column, reused for every foreground row.
     * The 352 pixel view spans at most 45 cells at a fractional origin. */
    uint32_t columns[45];
    unsigned count = 0;
    for (unsigned x = 0; x < 352 + (sx & 7); x += 8) {
        unsigned left = x ? x - (sx & 7) : 0;
        unsigned right = x + 7 - (sx & 7);
        if (right > 351) right = 351;
        columns[count++] = (1u << ((rx + left) >> 4)) | (1u << ((rx + right) >> 4));
    }
    for (unsigned y = 0; y < 224 + (sy & 7); y += 8) {
        unsigned row = (sy + y) >> 3;
        const uint8_t *a = m->small[row & 63];
        const uint8_t *b = m->large[row & 127];
        uint32_t mask = 0;
        unsigned skip = (sx >> 3) & 7u;
        unsigned group = sx >> 6;
        for (unsigned i = 0; i < count; ++group) {
            unsigned bits = (front ? a[group & 7] : 0u)
                          | (middle ? b[group & 15] : 0u);
            unsigned end = i + 8 - skip;
            if (end > count) end = count;
            if (bits == 255u) {
                i = end;
            } else {
                bits >>= skip;
                do {
                    if (!(bits & 1u)) mask |= columns[i];
                    bits >>= 1;
                } while (++i < end);
            }
            skip = 0;
        }
        unsigned top = y ? y - (sy & 7) : 0;
        unsigned bottom = y + 7 - (sy & 7);
        if (bottom > 223) bottom = 223;
        out[(ry + top) >> 4] |= mask;
        out[(ry + bottom) >> 4] |= mask;
    }
}

/* One view per map. Zero-initialize and invalidate on any map reset,
 * lost write or unsupported mode. Never reuse names or pattern slots. */
typedef struct {
    MvcFxCover map;
    uint32_t rows[18];
    uint32_t key;
} MvcFxCoverView;

static inline void mvc_cover_update(MvcFxCoverView *v, const uint8_t *flags,
                                    unsigned addr, uint32_t name)
{
    if (addr < 0x8000u) {
        v->key = 0;
        mvc_cover_write(&v->map, flags, addr, name);
    }
}

static inline int mvc_cover_refresh(MvcFxCoverView *v, unsigned sx, unsigned sy,
                                    unsigned rx, unsigned ry, int front, int middle)
{
    /* Both foreground planes repeat after 1024 pixels. The rear uses
     * coordinates relative to the current 32-pixel window origin. */
    uint32_t key = (sx & 1023u) | ((sy & 1023u) << 10)
                 | ((rx & 31u) << 20) | ((ry & 31u) << 25)
                 | (front ? 0x40000000u : 0) | (middle ? 0x80000000u : 0);
    if (key && v->key == key) return 0;
    mvc_cover_rows(&v->map, sx, sy, rx, ry, front, middle, v->rows);
    v->key = key;
    return 1;
}
#endif
