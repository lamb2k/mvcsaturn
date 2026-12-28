#ifndef MVC_FILL_EXTEND_H
#define MVC_FILL_EXTEND_H

/* MVC615. Caller owns the quiescent scheduler boundary. No outstanding
   reads, pack DMA or table writers may cross either transition. The old
   ring never moves in RAM. Only the owner indices shift by 24 slots.
   Retire before pack admission, tail allocation, demo trim or reset. */
#define MVC_EXTRA_SLOTS 24u
#define MVC_EXTRA_BYTES (MVC_EXTRA_SLOTS * 1024u)
#define MVC_EXT_RESERVE (2048u + 24u * 128u + 512u)

static inline unsigned mvc_extend_begin(unsigned short *owners, unsigned limit,
                                        unsigned capacity, unsigned top,
                                        unsigned tails, unsigned busy)
{
    unsigned i;
    if (limit != 24u || tails || busy || top % 64u || top > capacity ||
        capacity - top < MVC_EXTRA_BYTES + MVC_EXT_RESERVE)
        return 0;
    for (i = 0; i < MVC_EXTRA_SLOTS; ++i) {
        owners[MVC_EXTRA_SLOTS + i] = owners[i];
        owners[i] = 0xffffu;
    }
    return 1;
}

/* base is the ordinary arena size in granules. An entry may already
   point to a newer copy or a stable pack, including on the same page. */
static inline unsigned mvc_extend_end(unsigned short *owners, unsigned next,
                                      unsigned base, const unsigned short *index,
                                      unsigned short *tables)
{
    unsigned i, j;
    for (i = 0; i < MVC_EXTRA_SLOTS; ++i) {
        unsigned key = owners[i];
        if (key != 0xffffu) {
            unsigned ti = index[key >> 6];
            unsigned start = base - (MVC_EXTRA_SLOTS - i) * 16u + 1u;
            if (ti) {
                unsigned short *t = tables + (ti - 1u) * 64u + (key & 63u);
                for (j = 0; j < 16u; ++j)
                    if (t[j] == start + j) t[j] = 0;
            }
        }
        owners[i] = owners[MVC_EXTRA_SLOTS + i];
        owners[MVC_EXTRA_SLOTS + i] = 0xffffu;
    }
    return next < MVC_EXTRA_SLOTS ? 0u : next - MVC_EXTRA_SLOTS;
}
#endif
