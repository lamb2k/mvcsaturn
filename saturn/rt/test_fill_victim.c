/* C11 tests for the private ROM fill experiment. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "fill_victim.h"

_Static_assert(sizeof(unsigned) == 4 && sizeof(unsigned short) == 2, "word size");
static unsigned area[2 + MVC_VICTIM_BYTES/4], ring[258];

static void pattern(unsigned key)
{
    unsigned i;
    for (i = 0; i < 256; ++i) ring[i+1] = (key << 16) ^ (i * 131u);
}

static void check(unsigned key)
{
    unsigned i;
    for (i = 0; i < 256; ++i) assert(ring[i+1] == ((key << 16) ^ (i * 131u)));
    assert(area[0] == 1 && area[1+MVC_VICTIM_BYTES/4] == 2);
    assert(ring[0] == 3 && ring[257] == 4);
}

int main(void)
{
    MvcVictims v = {0};
    unsigned i;
    volatile unsigned *saved = area+1, *slot = ring+1;
    area[0] = 1;
    area[1+MVC_VICTIM_BYTES/4] = 2;
    ring[0] = 3;
    ring[257] = 4;
    assert(mvc_victim_room(278528u, 278528u-MVC_VICTIM_MIN));
    assert(!mvc_victim_room(278528u, 278528u-MVC_VICTIM_MIN+64u));
    assert(!mvc_victim_room(278528u, 0));
    assert(!mvc_victim_room(278528u, 65));
    assert(!mvc_victim_room(278528u, 0xffffffc0u));
    pattern(0);
    assert(!mvc_victim_exchange(&v, saved, slot, 65535u, 16));
    assert(!mvc_victim_exchange(&v, saved, slot, 0, 65536u));
    assert(!mvc_victim_exchange(&v, saved, slot, 3, 16));
    assert(!mvc_victim_exchange(&v, saved, slot, 0, 17));
    assert(!v.count && !v.next);
    check(0);
    for (i = 0; i <= MVC_VICTIMS; ++i) {
        pattern(i*16);
        assert(!mvc_victim_exchange(&v, saved, slot, i*16, 65520));
        check(i*16);
    }
    assert(v.next == 1 && v.count == MVC_VICTIMS);
    pattern(65520);
    assert(mvc_victim_exchange(&v, saved, slot, 65520, 16));
    check(16);
    assert(v.next == 1 && v.count == MVC_VICTIMS);
    assert(mvc_victim_exchange(&v, saved, slot, 16, 65520));
    check(65520);
    assert(!mvc_victim_exchange(&v, saved, slot, 65520, 0));
    check(65520);
    mvc_victim_reset(&v);
    assert(!mvc_victim_exchange(&v, saved, slot, 65520, 32));
    check(65520);
    puts("victim exchange and bounds OK");
    return 0;
}
