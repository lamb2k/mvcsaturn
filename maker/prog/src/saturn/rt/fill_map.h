#ifndef MVC_FILL_MAP_H
#define MVC_FILL_MAP_H

/* The broad trial keeps the full capacity until the index is reset. */
static inline unsigned mvc_fill_limit(unsigned current, unsigned capacity, unsigned mode)
{
    return mode == 8u ? capacity : current;
}

/* MVC-71 diagnostic for mvscur1. Arm only across a direct title to
   stage-one attract transition. Never shrink while mappings are live. */
enum { MVC_IDLE, MVC_TITLE, MVC_DEMO, MVC_READ1, MVC_READ2, MVC_MATCH };
static inline unsigned mvc_demo_phase(unsigned phase, unsigned mode,
                                      unsigned stage, unsigned card)
{
    if (mode == 0u) return MVC_TITLE;
    if (mode != 8u || stage != 1u || card || phase == MVC_IDLE) return MVC_IDLE;
    return phase == MVC_TITLE ? MVC_DEMO : phase;
}

/* Observe completed 1 KiB fills. These are the first three requests
   of the 17-run loop in both MVC-65 and MVC-70. */
static inline unsigned mvc_demo_read(unsigned phase, unsigned sector,
                                     unsigned offset, unsigned bytes)
{
    if (phase < MVC_DEMO) return phase;
    if (bytes == 1024u) {
        if (sector == 2476u && !offset) return MVC_READ1;
        if (phase == MVC_READ1 && sector == 2479u && offset == 1024u) return MVC_READ2;
        if (phase == MVC_READ2 && sector == 2685u && !offset) return MVC_MATCH;
    }
    return MVC_DEMO;
}

/* A demo exit requests retirement. The scheduler calls this only with
   no in-flight lifted read and interrupts masked. A later preload or
   fill can already own an entry, so only clear exact slot references. */
static inline unsigned mvc_demo_trim(unsigned short *owners, unsigned limit,
                                     unsigned keep, unsigned next, unsigned arena,
                                     const unsigned short *index, unsigned short *tables)
{
    unsigned slot;
    for (slot = keep; slot < limit; ++slot) {
        unsigned owner = owners[slot], j, table, first;
        if (owner == 0xffffu) continue;
        table = index[owner >> 6];
        first = owner & 63u;
        if (table) {
            unsigned short *entries = tables + (table - 1u) * 64u + first;
            for (j = 0; j < 16u; ++j)
                if (entries[j] == arena + slot * 16u + j + 1u) entries[j] = 0;
        }
        owners[slot] = 0xffffu;
    }
    return next < keep ? next : 0u;
}

static inline int mvc_demo_leave(unsigned mode, unsigned stage, unsigned card)
{
    return mode != 8u || stage != 1u || card != 0u;
}

/* Only the granules touched by this read must move together. Keep existing
   arena and ring pointers elsewhere. Eviction checks the exact slot owner. */
static inline void mvc_fill_map(unsigned short *table, unsigned first, unsigned count,
                                unsigned base, unsigned lo, unsigned hi)
{
    unsigned j;
    for (j = 0; j < count; ++j) {
        unsigned g = first + j;
        if (!table[g] || (lo <= g && g <= hi))
            table[g] = (unsigned short)(base + j + 1u);
    }
}
#endif
