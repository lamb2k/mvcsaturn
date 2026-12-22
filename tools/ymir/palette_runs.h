/* HOST and isolated SH-2 probe only. Both CPUs access the ring through
 * the same uncached alias. Only the producer touches Pack. The owner
 * publishes an end cursor with a successful plot and releases a tail
 * after drain. No direct fallback: on overflow the caller must retain
 * the source change for retry. Input and output cursors count words. */
#ifndef MVC_PROBE_PALETTE_RUNS_H
#define MVC_PROBE_PALETTE_RUNS_H
#include <stdint.h>

enum { PAL_WORDS = 2048, PAL_MASK = PAL_WORDS - 1, PAL_REPEAT = 0x8000 };

typedef struct {
    uint32_t head;
    uint16_t last, header, first, open;
} PalPack;

static inline void pal_seal(PalPack *p)
{
    p->open = 0;
}

/* Preserve every update including duplicate indices. Never extend a
 * published run. Short consecutive runs stay inside one 16-color bank. */
static inline int pal_push(PalPack *p, volatile uint16_t *ring, uint32_t tail,
                           unsigned idx, uint16_t value)
{
    uint32_t head = p->head, used = head - tail;
    unsigned header = p->header;
    unsigned start = header & 2047u, length = ((header >> 11) & 15u) + 1;
    if (used > PAL_WORDS || idx >= 2048u) return 0;
    if (p->open && idx == start + length && (idx >> 4) == (start >> 4)) {
        if ((length == 1 || (header & PAL_REPEAT)) && p->first == value) {
            header |= PAL_REPEAT;
        } else if (!(header & PAL_REPEAT)) {
            if (used == PAL_WORDS) return 0;
            ring[head & PAL_MASK] = value;
            p->head = head + 1;
        } else {
            goto new_run;
        }
        p->header = (uint16_t)(header + 2048u);
        ring[p->last] = p->header;
        return 1;
    }
new_run:
    if (used > PAL_WORDS - 2) return 0;
    p->last = (uint16_t)(head & PAL_MASK);
    p->first = value;
    p->header = (uint16_t)idx;
    ring[(head + 1) & PAL_MASK] = value;
    ring[p->last] = (uint16_t)idx;
    p->head = head + 2;
    p->open = 1;
    return 1;
}

/* The producer has already sealed the input. Never release a partial
 * record. Only use with a verified snapshot of the publication cursors. */
#ifndef PAL_STORE
#define PAL_STORE(dst, index, value) ((dst)[index] = (value))
#endif
static inline int pal_drain(const volatile uint16_t *ring, uint32_t tail,
                            uint32_t end, volatile uint16_t *cram)
{
    if (end - tail > PAL_WORDS) return 0;
    while (tail != end) {
        unsigned h = ring[tail++ & PAL_MASK];
        unsigned count = ((h >> 11) & 15u) + 1, idx = h & 2047u;
        if ((idx & 15u) + count > 16u) return 0;
        if (h & PAL_REPEAT) {
            uint16_t v;
            if (tail == end) return 0;
            v = ring[tail++ & PAL_MASK];
            do { PAL_STORE(cram, idx, v); ++idx; } while (--count);
        } else {
            if (end - tail < count) return 0;
            do {
                uint16_t v = ring[tail++ & PAL_MASK];
                PAL_STORE(cram, idx, v);
                ++idx;
            } while (--count);
        }
    }
    return 1;
}
#endif
