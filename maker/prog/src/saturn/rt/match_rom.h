#ifndef MVC_MATCH_ROM_H
#define MVC_MATCH_ROM_H
/* Diagnostic slot 62, validated 456-key supplement. Charge all 15 sectors
   plus 24 tail tables and 512 spare bytes. Reserve 64 demand tables after
   charging even pages that may already have primary tables. */
static inline int mvc_match_room(const unsigned char *pk, const unsigned char *done,
                                 unsigned mode, unsigned card, unsigned room,
                                 unsigned tables, unsigned bytes)
{
    return mode == 4 && card == 1 && bytes == 30144u &&
           room >= 30720u + 24u * 128u + 512u && tables >= 55u + 64u &&
           pk[0] == 6 && pk[1] == 12 && pk[2] == 20 && pk[3] == 8 &&
           pk[4] == 51 && pk[5] == 63 &&
           done[6] && done[12] && done[20] && done[8] && done[51] && done[63] &&
           !done[62];
}
#if MVC_MATCH_ROM == 2
/* Slot 61 has 279 keys across 59 pages. Two team slots share ID 24.
   Only the first card of this exact match has a measured starting map. */
static inline int mvc_stage5_room(const unsigned char *pk, const unsigned char *done,
                                  unsigned mode, unsigned card, unsigned room,
                                  unsigned tables, unsigned bytes)
{
    return mode == 4 && card == 1 && bytes == 18432u &&
           room >= 9u * 2048u + 24u * 128u + 512u && tables >= 59u + 64u &&
           pk[0] == 18 && pk[1] == 24 && pk[2] == 24 && pk[3] == 8 &&
           pk[4] == 53 && pk[5] == 63 &&
           done[18] && done[24] && done[8] && done[53] && done[63] &&
           !done[61] && !done[62];
}
#endif
#endif
