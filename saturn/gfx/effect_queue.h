#ifndef MVC_EFFECT_QUEUE_H
#define MVC_EFFECT_QUEUE_H
#include "effect_cache.h"
#include "effect_names.h"

/* One stage lifetime. Serial zero is reserved for uninitialized state.
 * Do not carry records across a reset or a serial wrap. */
typedef struct {
    uint32_t last[MVC_FX_SLOTS], published, applied, first;
    uint8_t retain[MVC_FX_STATIC];
} MvcFxQueue;

enum { MVC_FX_FIXED = 1, MVC_FX_RETURN = 2 };
typedef union {
    struct {
        MvcFxWork work;
        uint16_t need[469]; /* 117 cells plus the native blank */
        uint8_t locked[MVC_FX_SLOTS];
    } load;
    uint32_t pairs[468][2];
} MvcFxScratch;

/* Pin a preload in a spare slot before the first publication. The guard
 * rejects UINT32_MAX as a real serial, so this lock survives until the
 * first successful record of this slot. Reads of resident patterns are
 * legal while pinned. A refused load leaves the reservation intact. */
static inline int mvc_fx_pin_seed(MvcFxQueue *q, const MvcFxCache *c, unsigned id)
{
    if (q->first || q->published || id >= MVC_FX_DYNAMIC) return 0;
    unsigned slot = c->where[id];
    if (slot < MVC_FX_STATIC || slot >= MVC_FX_SLOTS ||
        c->owner[slot] != id || q->last[slot]) return 0;
    q->last[slot] = UINT32_MAX;
    return 1;
}

/* Repeat only immediately after the previous publication was applied.
 * Caller verifies identical map, window, palette and no new layer writes.
 * Keep load.need intact between calls. A repeat must extend the slot
 * lifetimes even though no names or patterns are uploaded. */
static inline int mvc_fx_repeat(MvcFxQueue *q, const MvcFxCache *c,
                                unsigned serial, unsigned applied,
                                const uint16_t *ids, unsigned count)
{
    if (!q->first || applied != q->published || applied < q->applied ||
        serial != applied + 1u || !serial || serial == UINT32_MAX ||
        !count || count > 469) return 0;
    for (unsigned i = 0; i < count; ++i) {
        unsigned id = ids[i];
        unsigned slot = id & 0x8000u ? id & 0x7fffu : c->where[id];
        q->last[slot] = serial;
    }
    q->published = serial;
    q->applied = applied;
    return 1;
}

/* The first recorded picture may have unknown predecessors. Record
 * native pictures while warming up, but permit no borrowing until the
 * applied serial has passed the first recorded serial. */
static inline int mvc_fx_guard(const MvcFxQueue *q, unsigned serial, unsigned applied,
                               int ordinary, uint8_t *locked)
{
    if (!serial || serial == UINT32_MAX || applied > serial ||
        applied < q->applied || (q->published &&
        (serial < q->published || serial - q->published > 1))) return -1;
    unsigned mask = ordinary ? MVC_FX_FIXED : MVC_FX_FIXED | MVC_FX_RETURN;
    for (unsigned j = 0; j < MVC_FX_SLOTS; ++j)
        locked[j] = (uint8_t)((q->last[j] && q->last[j] >= applied) ||
                    (j < MVC_FX_STATIC && (q->retain[j] & mask)));
    return q->first && applied > q->first;
}

/* Call only after successful placement. Record every attempt including
 * repeated serials. Ordinary means a static view with a bank other than
 * 0 and 31. Resolve IDs before the scratch union changes to name pairs. */
static inline void mvc_fx_record(MvcFxQueue *q, const MvcFxCache *c,
                                 unsigned serial, unsigned applied, int ordinary,
                                 const uint16_t *ids, unsigned count)
{
    if (ordinary)
        for (unsigned j = 0; j < MVC_FX_STATIC; ++j) q->retain[j] &= MVC_FX_FIXED;
    for (unsigned i = 0; i < count; ++i) {
        unsigned src = ids[i];
        unsigned slot = src & 0x8000u ? src & 0x7fffu : c->where[src];
        q->last[slot] = serial;
        if (ordinary && slot < MVC_FX_STATIC) q->retain[slot] |= MVC_FX_RETURN;
    }
    if (!q->first) q->first = serial;
    q->published = serial;
    q->applied = applied;
}

/* Stop effect submissions first. The caller must keep current and queued
 * names locked until quiescent. A zero result with *pending != 0 means
 * wait for the display to release its references. Do not reset ownership
 * until all native bytes are back and the old effect map is retired. */
static inline int mvc_fx_restore_step(MvcFxCache *c, MvcFxScratch *s,
        volatile uint32_t *vram, const MvcFxPool *pool,
        unsigned budget, unsigned *pending)
{
    unsigned n = 0, left = 0;
    if (budget > MVC_FX_PLAN_LIMIT) budget = MVC_FX_PLAN_LIMIT;
    for (unsigned j = 0; j < MVC_FX_STATIC; ++j) {
        unsigned old = c->owner[j];
        if (old == (0x8000u | j)) continue;
        if (old >= MVC_FX_DYNAMIC || c->where[old] != j ||
            mvc_fx_backup(pool, j) >= pool->backup_count) return -1;
        ++left;
        if (n < budget && !s->load.locked[j])
            s->load.need[n++] = (uint16_t)(0x8000u | j);
    }
    if (n && mvc_fx_load(c, &s->load.work, vram, pool, s->load.locked,
                         s->load.need, n, 0, n) != (int)n) return -1;
    *pending = left - n;
    return (int)n;
}
#endif
