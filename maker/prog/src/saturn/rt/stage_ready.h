#ifndef MVC_STAGE_READY_H
#define MVC_STAGE_READY_H
/* First-match two-pad traces show card 1 with both sides selecting for
   over 1000 updates before card 3 sets the stage. In solo play the other
   state stays zero and stage zero can be real. Keep other paths unchanged
   until we have traces for them. This only vetoes speculative stage loads. */
static inline int mvc_stage_pending(unsigned mode, unsigned card,
                                    unsigned p1, unsigned p2)
{
    return mode == 4 && card == 1 && p1 == 11 && p2 >= 1 && p2 <= 11;
}

/* Entries are [sector, bytes]. Each blob occupies whole 64-byte granules. */
static inline int mvc_stage_risk(const unsigned dir[64][2], unsigned free_bytes)
{
    unsigned i, first = dir[48][1];
    if (first > free_bytes) return 1;
    for (i = 49; i < 58; ++i)
        if (dir[i][1] > free_bytes - first) return 1;
    return 0;
}
#endif
