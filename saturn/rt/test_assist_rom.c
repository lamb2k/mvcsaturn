#include <assert.h>
#include "assist_rom.h"

int main(void)
{
    unsigned a, b;
    for (a = 0; a < 88; a += 4)
        for (b = 0; b < 88; b += 4)
            assert(mvc_assist_room(8, 0x99, a, b, 7680, 78, 3072) ==
                   (a == 32 || b == 32));
    assert(!mvc_assist_room(4, 0x99, 32, 0, 7680, 78, 3072));
    assert(!mvc_assist_room(8, 0x98, 32, 0, 7680, 78, 3072));
    assert(!mvc_assist_room(8, 0x99, 32, 0, 7679, 78, 3072));
    assert(!mvc_assist_room(8, 0x99, 32, 0, 7680, 77, 3072));
    assert(!mvc_assist_room(8, 0x99, 32, 0, 7680, 78, 0));
    assert(!mvc_assist_room(8, 0x99, 32, 0, 7680, 78, 3073));
    return 0;
}
