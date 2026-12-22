#ifndef MVC_ROMD_LAST_H
#define MVC_ROMD_LAST_H

/* Isolated Classic diagnostic. The slave owns the tag and the 2 KiB
 * rom_tl buffer. One mounted program per boot. Forget before a piece,
 * granule pack, reset, media change or any other possible scratch write.
 * Never treat a submitted read as a completed one. */
#include "sh2zam/memo_experimental.h"

typedef struct {
    unsigned key;  /* zero is empty, including before the first read */
} MvcRomdLast;

static inline void mvc_last_clear(MvcRomdLast *s)
{
    s->key = 0;
}

static inline int mvc_last_valid(unsigned sector, unsigned dst, unsigned cap)
{
    unsigned len = cap & 65535u;
    return sector < 3072u && sector % 3u != 2u &&
           (cap == 1024u || cap == ((1024u << 16) | 1024u) || cap == 2048u) &&
           !(dst & 1023u) && dst >= 0x27fa000u && dst <= 0x2800000u - len;
}

static inline void mvc_last_complete(MvcRomdLast *s, unsigned sector, long seek,
                                     long size, long read_bytes)
{
    mvc_last_clear(s);
    if (sector < 3072u && sector % 3u != 2u && seek == (long)sector &&
        size >= (long)((sector + 1u) * 2048u) && read_bytes == 2048)
        s->key = sector + 1u;
}

/* Consume the old tag on every attempt. A miss must take the normal
 * reader. Reuse may retain the same source across more than one hit. */
static inline int mvc_last_try(MvcRomdLast *s, unsigned enabled, unsigned sector,
                               unsigned dst, unsigned cap, void *target,
                               const void *scratch)
{
    unsigned prior = s->key;
    unsigned rows = (cap & 65535u) >> 3;
    mvc_last_clear(s);
    if (prior != sector + 1u || !enabled || !mvc_last_valid(sector, dst, cap))
        return 0;
    if (sh2z_memo_copy8_until((uint16_t *)target,
        (const uint16_t *)((const unsigned char *)scratch + (cap >> 16)),
        rows, 65536, 65536) != rows) return 0;
    s->key = prior;
    return 1;
}
#endif
