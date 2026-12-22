#ifndef MVC_EFFECT_CACHE_H
#define MVC_EFFECT_CACHE_H
#include "effect_transfer.h"

/* Experimental ST05. The SER1 writer groups once-used patterns first,
 * then patterns shared by multiple source entries. No runtime sort.
 * Input IDs are SER1 indices or 0x8000 | native slot, as in MvcFxCopy.
 * Single producer. Reset only with native patterns back in VRAM. */
enum { MVC_FX_EMPTY = 0xffff, MVC_FX_PENDING = 0xfffe };
typedef struct {
    uint16_t owner[MVC_FX_SLOTS], where[MVC_FX_DYNAMIC], hand[4];
} MvcFxCache;

/* Host and isolated SH-2 capacity probe only. A larger plan does not
 * grant extra time on the bus. Runtime callers keep their own budgets. */
#if defined(MVC_FX_COLD_PROBE) && MVC_FX_COLD_PROBE
#if !MVC_FX_ST00 || !MVC_FX_WARM
#error Cold probe requires the 352-pattern ST00 opening
#endif
enum { MVC_FX_PLAN_LIMIT = 342 };
#else
enum { MVC_FX_PLAN_LIMIT = 289 };
#endif
typedef struct {
    MvcFxCopy copies[MVC_FX_PLAN_LIMIT];
    uint8_t busy[MVC_FX_SLOTS];
} MvcFxWork;

static inline void mvc_fx_init(MvcFxCache *c)
{
    for (unsigned i = 0; i < MVC_FX_SLOTS; ++i)
        c->owner[i] = i < MVC_FX_STATIC ? (uint16_t)(0x8000u | i) : MVC_FX_EMPTY;
    for (unsigned i = 0; i < MVC_FX_DYNAMIC; ++i) c->where[i] = MVC_FX_EMPTY;
    for (unsigned i = 0; i < 4; ++i) c->hand[i] = 0;
}

static inline unsigned mvc_fx_tier(unsigned owner, unsigned shared)
{
    if (owner == MVC_FX_EMPTY) return 0;
    if (owner & 0x8000u) return 1;
    return owner < shared ? 2 : 3;
}

/* Supply locked slots for every displayed, queued or retained pattern.
 * Preflight name queue capacity first. A failure leaves cache, locks and
 * VRAM unchanged. On success use where[] for dynamic names, native slot
 * numbers for static names. Only consume copies[0..result) on success. */
static inline int mvc_fx_load(MvcFxCache *c, MvcFxWork *w, volatile uint32_t *vram,
                              const MvcFxPool *pool, uint8_t *locked,
                              const uint16_t *need, unsigned length,
                              unsigned shared, unsigned budget)
{
    unsigned n = 0, next = 0;
    uint16_t hands[4];
    if (shared > pool->pattern_count || pool->pattern_count > MVC_FX_DYNAMIC) return -1;
    if (budget > MVC_FX_PLAN_LIMIT) budget = MVC_FX_PLAN_LIMIT;
    for (unsigned j = 0; j < 4; ++j) hands[j] = c->hand[j];
    for (unsigned j = 0; j < MVC_FX_SLOTS; ++j) w->busy[j] = locked[j];
    for (unsigned i = 0; i < length; ++i) {
        unsigned src = need[i];
        if (src & 0x8000u) {
            unsigned j = src & 0x7fffu;
            if (j >= MVC_FX_STATIC) goto fail;
            if (c->owner[j] != src) {
                if (w->busy[j] == 2 && !locked[j]) continue;
                if (w->busy[j] || n == budget) goto fail;
                w->copies[n].slot = (uint16_t)j;
                w->copies[n++].source = (uint16_t)src;
                w->busy[j] = 2;
            } else w->busy[j] = 1;
        } else {
            if (src >= pool->pattern_count) goto fail;
            unsigned j = c->where[src];
            if (j == MVC_FX_PENDING) continue;
            if (j == MVC_FX_EMPTY) {
                if (n == budget) goto fail;
                w->copies[n].slot = MVC_FX_EMPTY;
                w->copies[n++].source = (uint16_t)src;
                c->where[src] = MVC_FX_PENDING;
            } else {
                if (j >= MVC_FX_SLOTS || (w->busy[j] == 2 && !locked[j])) goto fail;
                w->busy[j] = 1;
            }
        }
    }
    while (next < n && w->copies[next].slot != MVC_FX_EMPTY) ++next;
    for (unsigned tier = 0; tier < 4 && next < n; ++tier) {
        /* A native slot always has an owner. Eviction replaces that owner
         * directly, so only the extra slots can be empty. Keep the same
         * circular order, including when a free slot is temporarily pinned. */
        unsigned first = tier ? 0 : MVC_FX_STATIC;
        unsigned j = hands[tier];
        if (j < first) j = first;
        for (unsigned i = first; i < MVC_FX_SLOTS && next < n; ++i) {
            if (j == MVC_FX_SLOTS) j = first;
            if (!w->busy[j] && mvc_fx_tier(c->owner[j], shared) == tier &&
                (j >= MVC_FX_STATIC || mvc_fx_backup(pool, j) < pool->backup_count)) {
                w->copies[next++].slot = (uint16_t)j;
                w->busy[j] = 1;
                hands[tier] = (uint16_t)(j + 1);
                while (next < n && w->copies[next].slot != MVC_FX_EMPTY) ++next;
            }
            ++j;
        }
    }
    if (next != n || !mvc_fx_transfer(vram, pool, locked, w->copies, n, budget)) goto fail;
    for (unsigned i = 0; i < n; ++i) {
        unsigned j = w->copies[i].slot, src = w->copies[i].source;
        unsigned old = c->owner[j];
        if (old < MVC_FX_DYNAMIC) c->where[old] = MVC_FX_EMPTY;
        if (src < MVC_FX_DYNAMIC) c->where[src] = (uint16_t)j;
        c->owner[j] = (uint16_t)src;
    }
    for (unsigned j = 0; j < 4; ++j) c->hand[j] = hands[j];
    return (int)n;
fail:
    for (unsigned i = 0; i < n; ++i) {
        unsigned src = w->copies[i].source;
        if (src < MVC_FX_DYNAMIC) c->where[src] = MVC_FX_EMPTY;
    }
    return -1;
}
#endif
