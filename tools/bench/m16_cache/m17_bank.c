/* M17 offline-selected stage banks. Read a stable snapshot of game RAM.
 * The loader still owns allocation, verification and fallback on every use. */
#include <stdint.h>

enum { STOCK = 0, COMBINED = 1, OPENING = 2 };

static unsigned word(const volatile uint8_t *p)
{
    return ((unsigned)p[0] << 8) | p[1];
}

unsigned m17_bank(const volatile uint8_t *ram)
{
    unsigned partner;
    if (ram[0x4113] != 3 || word(ram+0x40b0) != 18 ||
        word(ram+0x40b2) != 36 || word(ram+0x40b4) != 38 ||
        word(ram+0x40d8) != 16 || word(ram+0x40da) != 56)
        return STOCK;
    partner = word(ram+0x40b6);
    if (partner == 40) return COMBINED;
    if (partner == 2) return OPENING;
    return STOCK;
}
