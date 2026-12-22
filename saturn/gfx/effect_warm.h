#ifndef MVC_EFFECT_WARM_H
#define MVC_EFFECT_WARM_H
#include "effect_view.h"
#if !MVC_FX_WARM || !MVC_FX_ST00
#error Requires opening-only ST00 layout
#endif

/* Single producer, stable snapshot, caller owns a safe transfer interval.
 * Use only the last confirmed applied serial. Protect all published views
 * and the entire prospective crop. This never publishes names or advances
 * the queue. Rebuild the actual view and locks at publication even if the
 * camera is unchanged. A stale prediction can only warm unused slots. */
static inline int mvc_fx_warm(MvcFxCache *cache, const MvcFxQueue *q,
                              MvcFxScratch *s, volatile uint32_t *vram,
                              const MvcFxPool *pool, unsigned shared,
                              unsigned count, unsigned limit)
{
    uint16_t selected[32];
    unsigned missing = 0;
    if (!limit || limit > 32 || !count || count > 469) return -1;
    if (!q->published || !q->first || q->applied <= q->first) return 0;
    uint8_t *locked = s->load.locked;
    if (mvc_fx_guard(q, q->published, q->applied, 0, locked) != 1) return -1;
    for (unsigned i = 0; i < count; ++i) {
        unsigned id = s->load.need[i];
        if (i && id <= s->load.need[i-1]) return -1;
        if (id & 0x8000u) {
            unsigned slot = id & 0x7fffu;
            if (slot >= MVC_FX_STATIC) return -1;
            if (cache->owner[slot] != id) return 0;
            locked[slot] = 1;
        } else {
            if (id >= MVC_FX_DYNAMIC) return -1;
            unsigned slot = cache->where[id];
            if (slot == MVC_FX_EMPTY) {
                if (missing < limit) selected[missing] = (uint16_t)id;
                ++missing;
            } else {
                if (slot >= MVC_FX_SLOTS || cache->owner[slot] != id) return -1;
                locked[slot] = 1;
            }
        }
    }
    if (missing <= 289) return 0;
    if (limit > missing - 289) limit = missing - 289;
    return mvc_fx_load(cache, &s->load.work, vram, pool, locked,
                       selected, limit, shared, limit);
}
#endif
