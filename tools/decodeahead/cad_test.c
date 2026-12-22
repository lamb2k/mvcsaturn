/* HOST unit test of the cadence controller (saturn/gfx/cadence.h), the file the console runtime and the dsim model both use. Prints PASS. build: gcc -O1 -Wall -o cad_test cad_test.c */
#include <stdio.h>
#include "../../saturn/gfx/cadence.h"
static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)
int main(void)
{
    Cad c; uint32_t vb, i, hands = 0;
    /* 60 mode, slave always idle: every vblank is handed over, no switch */
    cad_init(&c);
    for (vb = 0; vb < 200; vb++) CHECK(cad_flip(&c, vb, 1) == 1);
    CHECK(c.mode == 0 && c.to30 == 0 && c.miss60 == 0);
    /* two busy vblanks stay under the default 3: still 60; the third within the window switches to 30 and hands nothing that vblank */
    for (i = 0; i < 2; i++) CHECK(cad_flip(&c, vb++, 0) == 0);
    CHECK(c.mode == 0);
    CHECK(cad_flip(&c, vb++, 0) == 0); CHECK(c.mode == 1 && c.to30 == 1);
    /* 30 mode: a hand-off at most every second vblank, slave idle */
    hands = 0; for (i = 0; i < 40; i++) hands += (uint32_t)cad_flip(&c, vb++, 1);
    CHECK(hands == 20); CHECK(c.mode == 1);
    /* the vblank between two hand-offs is the odd one (decode ahead slot), the hand-off vblank is not */
    { uint32_t h = c.last_hand; CHECK(cad_odd(&c, h + 1)); CHECK(!cad_odd(&c, h + 2)); CHECK(cad_slot(&c, h + 2)); CHECK(!cad_slot(&c, h + 1)); CHECK(cad_hold(&c) == 2); }
    /* a slot with the slave busy is a late picture, not a mode change */
    c.last_hand = vb - 2; CHECK(cad_flip(&c, vb++, 0) == 0); CHECK(c.miss30 == 1 && c.mode == 1);
    /* cheap pictures bring 60 back after `need`; one dear picture starts the count again (default penalty) */
    for (i = 0; i < c.need - 1; i++) cad_report(&c, CAD_F / 2, 0);
    CHECK(c.mode == 1); cad_report(&c, CAD_F + 1, 0); CHECK(c.clean == 0);
    for (i = 0; i < c.need - 1; i++) cad_report(&c, CAD_F / 2, 0);
    CHECK(c.mode == 1); cad_report(&c, CAD_F, 0); CHECK(c.mode == 0 && c.to60 == 1);
    /* the decode estimate: half of the decode of the pair is taken off the picture's cost */
    cad_init(&c); c.mode = 1; cad_report(&c, CAD_F * 12 / 10, CAD_F); CHECK(c.clean == 1);     /* 1.2 F - 0.5 F = 0.7 F */
    /* a failed try (back to 30 within p_prob vblanks) doubles the wait; a long 60 stretch puts it back */
    cad_init(&c); c.mode = 0; c.sw_prev = 1; c.vb_mode = 0; c.need = 90;
    for (i = 0; i < 3; i++) cad_flip(&c, i, 0);
    CHECK(c.mode == 1 && c.need == 180);
    c.mode = 0; c.sw_prev = 1; c.vb_mode = 0; for (i = 0; i < 700; i++) cad_flip(&c, 100 + i, 1);
    for (i = 0; i < 3; i++) cad_flip(&c, 900 + i, 0);
    CHECK(c.mode == 1 && c.need == CAD_UP_PICS);
    /* misses spread wider than the window do not add up */
    cad_init(&c); for (vb = 0; vb < 400; vb++) cad_flip(&c, vb, (vb % 40) != 0);
    CHECK(c.mode == 0 && c.miss60 == 10);
    printf(fails ? "FAILED\n" : "PASS\n");
    return fails != 0;
}
