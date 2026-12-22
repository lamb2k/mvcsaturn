#ifndef MVC_RAW_REGION_H
#define MVC_RAW_REGION_H
#include "sh2zam/memo_experimental.h"

/* Diagnostic only. The slave owns this single slot. Invalidate it before a
 * granule pack write or a media change. Store before relocation, never after.
 * Mutually exclusive with ROMD retention experiments in the same arena. */
#define MVC_RAW_BYTES (14u * 2048u)
#define MVC_RAW_TAIL (24u * 128u + 512u)
#define MVC_RAW_SPACE (MVC_RAW_BYTES + MVC_RAW_TAIL + 2048u)

typedef struct {
    unsigned key, sectors;
} MvcRawRegion;

static inline void mvc_raw_clear(MvcRawRegion *r)
{
    r->key = 0;
}

static inline int mvc_raw_fits(unsigned arena, unsigned top, unsigned dst,
                              unsigned cap, unsigned bytes, unsigned sectors)
{
    return top && !(top & 63u) && top <= arena && arena - top >= MVC_RAW_SPACE &&
           dst >= 0x200000u && dst < 0x259000u && !(dst & 3u) &&
           cap <= 0x259000u - dst && bytes > cap / 2 && bytes >= 16 && bytes <= cap &&
           bytes <= MVC_RAW_BYTES && sectors == (bytes + 2047u) / 2048u &&
           sectors * 2048u <= cap;
}

static inline int mvc_raw_match(const MvcRawRegion *r, unsigned group, unsigned sectors)
{
    return r->key == group + 1u && r->sectors == sectors;
}

static inline int mvc_raw_copy(void *dst, const void *src, unsigned sectors)
{
    unsigned rows = sectors * 256u;
    return sh2z_memo_copy8_until((uint16_t *)dst, (const uint16_t *)src,
                                  rows, 65536, 65536) == rows;
}
#endif
