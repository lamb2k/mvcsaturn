#ifndef MVC_ASSIST_ROM_H
#define MVC_ASSIST_ROM_H
/* ROMG entry 62. The verified 3072-byte blob touches at most 14 pages.
   Charge two full sectors, 24 potential tail tables and 512 bytes spare.
   Leave 64 primary tables for subsequent demand. Never displace a base pack. */
static inline int mvc_assist_room(unsigned mode, unsigned timer, unsigned p1, unsigned p2,
                                  unsigned room, unsigned tables, unsigned bytes)
{
    return mode == 8 && timer == 0x99 && (p1 == 0x20 || p2 == 0x20)
        && bytes == 3072 && room >= 4096 + 24 * 128 + 512 && tables >= 14 + 64;
}
#if MVC_JIN_ROM
/* Slot 61. Five sectors and 28 pages, same spare margins as Arthur.
   Only the two starters (pick indices 0 and 2) justify preloading now.
   Pack 36 already contains every key in this supplement. */
static inline int mvc_jin_room(const unsigned char *pk, unsigned mode, unsigned timer,
                               unsigned room, unsigned tables, unsigned bytes)
{
    unsigned i, jin = 0;
    for (i = 0; i < 4; i++) {
        if (pk[i] == 36) return 0;
        if ((i == 0 || i == 2) && pk[i] == 24) jin = 1;
    }
    return jin && mode == 8 && timer == 0x99 && room >= 13824 && tables >= 92 && bytes == 9216;
}
#endif
#endif
