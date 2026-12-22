#ifndef MVC_ATTRACT_ART_H
#define MVC_ATTRACT_ART_H
#include <stdint.h>

/* Count game updates, independent of how often the slave draws.
   The extended trial needs the matching supplemental MX31. */
#ifndef MVC_ATTRACT_UPDATES
#define MVC_ATTRACT_UPDATES 360u
#endif
#if MVC_ATTRACT_UPDATES < 1 || MVC_ATTRACT_UPDATES > 65535
#error MVC_ATTRACT_UPDATES must fit the 16-bit game counter
#endif

/* Only the direct title -> demo transition may borrow an already loaded
   title pack. Never start an extra read, or keep a file a fighter needs
   room for. The game counter wraps at 16 bits. */
typedef struct {
    uint16_t start;
    uint8_t armed, active;
} AttractArt;

static inline int attract_keep(AttractArt *a, unsigned mode, unsigned gf,
                               int ready, int waiting)
{
    if (mode != 8) {
        a->armed = mode == 0;
        a->active = 0;
        return 0;
    }
    if (a->armed) {
        a->armed = 0;
        a->start = (uint16_t)gf;
        a->active = 1;
    }
    if (!ready || waiting || (uint16_t)(gf - a->start) >= MVC_ATTRACT_UPDATES)
        a->active = 0;
    return a->active;
}
#endif
