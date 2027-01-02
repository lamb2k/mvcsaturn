#include <assert.h>
#include "m17_bank.c"

int main(void)
{
    static uint8_t ram[65536];
    unsigned i, k;
    const unsigned offsets[] = {0x40b0,0x40b1,0x40b2,0x40b3,0x40b4,0x40b5,
                                0x40b6,0x40b7,0x40d8,0x40d9,0x40da,0x40db,0x4113};
    assert(m17_bank(ram) == STOCK);
    ram[0x40b1] = 18;
    ram[0x40b3] = 36;
    ram[0x40b5] = 38;
    ram[0x40d9] = 16;
    ram[0x40db] = 56;
    ram[0x4113] = 3;
    for (k = 0; k < 256; k++) {
        ram[0x40b7] = (uint8_t)k;
        assert(m17_bank(ram) == (unsigned)(k == 40 ? COMBINED : k == 2 ? OPENING : STOCK));
    }
    ram[0x40b7] = 2;
    for (i = 0; i < sizeof(offsets)/sizeof(offsets[0]); i++) {
        ram[offsets[i]] ^= 1;
        assert(m17_bank(ram) == STOCK);
        ram[offsets[i]] ^= 1;
    }
    assert(m17_bank(ram) == OPENING);
    return 0;
}
