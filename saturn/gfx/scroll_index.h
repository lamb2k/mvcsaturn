#ifndef MVC_SCROLL_INDEX_H
#define MVC_SCROLL_INDEX_H
#include <stdint.h>

/* Append-only diagnostic log. Five bytes per four 10-bit indices, zero
 * means empty. Index 1023 never needs encoding because the log is full
 * immediately after that insertion. Zero the index when clearing the log.
 * Single writer, same lifetime as the associated 1024-entry log. */
typedef struct {
    uint8_t low[1024], high[256];
} MvcScrollIndex;

static inline unsigned mvc_scroll_record(MvcScrollIndex *idx, unsigned int *log,
                                         unsigned n, uint32_t key)
{
    if (n >= 1024) return n;
    unsigned h = (key * 2654435769u) >> 22;
    for (;;) {
        unsigned shift = 2 * (h & 3);
        unsigned entry = idx->low[h] | (((idx->high[h >> 2] >> shift) & 3u) << 8);
        if (!entry) {
            log[n++] = key;
            if (n < 1024) {
                idx->low[h] = (uint8_t)n;
                idx->high[h >> 2] |= (uint8_t)((n >> 8) << shift);
            }
            return n;
        }
        if (log[entry - 1] == key) return n;
        h = (h + 1) & 1023;
    }
}
#endif
