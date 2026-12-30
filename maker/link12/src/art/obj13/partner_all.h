#ifndef MVC_PARTNER_ALL_H
#define MVC_PARTNER_ALL_H
/* Art of all the Special Partners, for either side, at most two files a match.
   Region 64 + n is partner n (game word 0xff40d8 / 0xff40da = 4 * n), file MX80 + n. Each file holds only the
   tiles that MX30 does not supply (or that another file hides with a blank), and never a blank, so the renderer asks these files first and needs no list
   of blank exceptions. */
#define REG_PARTNER0 64u
static inline unsigned mvc_partner_region(unsigned mode, unsigned card, unsigned word)
{
    unsigned n = word >> 2;
    if (!(mode == 8 || (mode == 4 && card)) || (word & 3u) || n >= 20u) return 0xffu;
    return REG_PARTNER0 + n;
}
#endif
