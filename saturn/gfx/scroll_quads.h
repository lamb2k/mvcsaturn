#ifndef MVC_SCROLL_QUADS_H
#define MVC_SCROLL_QUADS_H

/* Dirty Scroll 3 only. Each record has four big-endian words. Resolve
 * the row once, keeping the legacy path for non-quad pack layouts. */
static inline const u8 *mvc_scroll_row(const SpLayer *l, u32 code)
{
    if (code < l->lo || code > l->hi) return 0;
    const u8 *table = sp_pk + l->ct;
    if (!l->fmt) return table + 8 * (code - l->lo);
    u32 low = 0, high = l->nc;
    while (low < high) {
        u32 mid = low + ((high - low) >> 1);
        const u8 *record = table + mid * 10;
        u32 key = b16(record);
        if (code == key) return record + 2;
        if (code < key) high = mid;
        else low = mid + 1;
    }
    return 0;
}

static inline void mvc_scroll_quads(const SpLayer *l, u32 rr, u32 cc,
                                    u32 ent, u32 *miss)
{
    /* Doubled cell coordinates are even. No pair crosses a 32-name
     * page, so the other three addresses are fixed displacements. */
    u32 plane = (rr >> 5) * 2 + (cc >> 5);
    u32 page = ((rr >> 4) & 1) * 2 + ((cc >> 4) & 1);
    u32 base = l->plane[plane] + page * 4096 + (rr & 15) * 256 + (cc & 15) * 8;
    u32 code = ent >> 16, attr = ent & 65535, flip = (attr >> 5) & 3;
    const u8 *row = l->s3 ? mvc_scroll_row(l, code) : 0;
    u32 bank = l->cram[attr & 31], fallback = 0, logged = 0;
    if (bank == 255) bank = 0;
    for (u32 q = 0; q < 4; ++q) {
        u32 sq = q ^ flip, value;
        u32 e = row ? b16(row + 2 * sq) : 65535;
        if (!l->s3) {
            value = sp_name(l, 2, code, attr, sq, miss);
        } else if (e != 65535) {
            value = (((e >> 14) ^ flip) << 30) | (bank << 16) |
                    (sp_char_addr(l, e & 16383) >> 5);
        } else {
            /* Missing quadrants share the blank entry and diagnostic
             * key. Count all misses, append the key only on first use. */
            if (!logged) {
                sp_log_missing(2, code, attr);
                fallback = (flip << 30) | (bank << 16) | (sp_char_addr(l, 0) >> 5);
                logged = 1;
            }
            ++*miss;
            value = fallback;
        }
        BG_STORE_NAME(base + (q >> 1) * 128 + (q & 1) * 4, value);
    }
}
#endif
