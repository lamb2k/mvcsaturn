#ifndef MVC_FILL_VICTIM_H
#define MVC_FILL_VICTIM_H

/* First-in, first-out copies of displaced 1 KiB ROM runs. These bytes
 * are never published through the granule index. A hit exchanges the
 * retiring slot and its saved copy. Only a miss advances the cursor.
 * The caller owns both buffers under the same lock as the ring. */
#define MVC_VICTIMS 16u
#define MVC_VICTIM_BYTES (MVC_VICTIMS * 1024u)
#define MVC_VICTIM_TAIL (24u * 128u + 512u)
#define MVC_VICTIM_MIN (MVC_VICTIM_BYTES + MVC_VICTIM_TAIL + 2048u)

typedef struct {
    unsigned short key[MVC_VICTIMS];
    unsigned count, next;
} MvcVictims;

static inline void mvc_victim_reset(MvcVictims *v)
{
    v->count = v->next = 0;
}

/* Leave space for a rounded final sector and every tail table.
 * Invalidate on a new pack before any of its bytes can touch the store. */
static inline int mvc_victim_room(unsigned capacity, unsigned top)
{
    return top && !(top & 63u) && top <= capacity &&
           capacity - top >= MVC_VICTIM_MIN;
}

static inline int mvc_victim_exchange(MvcVictims *v, volatile unsigned *saved,
                                      volatile unsigned *slot,
                                      unsigned old, unsigned want)
{
    unsigned i, j, hit;
    if ((old | want) & ~0xfff0u) return 0;
    for (i = 0; i < v->count && v->key[i] != want; ++i) {}
    hit = i < v->count;
    if (!hit) {
        i = v->next;
        v->next = (i + 1u) % MVC_VICTIMS;
        if (v->count < MVC_VICTIMS) ++v->count;
    }
    saved += i * 256u;
    for (j = 0; j < 256u; ++j) {
        unsigned displaced = slot[j];
        if (hit) slot[j] = saved[j];
        saved[j] = displaced;
    }
    v->key[i] = (unsigned short)old;
    return (int)hit;
}
#endif
