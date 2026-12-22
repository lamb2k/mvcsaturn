#include <assert.h>
#include <stdio.h>
#include "effect_edge.h"
#ifdef NDEBUG
#error assertions are required
#endif

int main(void)
{
    unsigned comparisons = 0;
    for (unsigned origin = 0; origin < 64; ++origin) {
        unsigned old_y = 63 - origin;
        for (unsigned y = 0; y < 64; ++y)
            for (unsigned x = 0; x < 64; ++x)
                for (unsigned row = 0; row < 9; ++row) {
                    unsigned mask = mvc_effect_edge(origin, old_y, x, y, row);
                    unsigned expected = 0;
                    for (unsigned col = 0; col < 13; ++col) {
                        unsigned xx = (x + col) % 64, yy = (y + row) % 64;
                        if ((xx + 64 - origin) % 64 >= 13 || (yy + 64 - old_y) % 64 >= 9)
                            expected |= 1u << col;
                        ++comparisons;
                    }
                    assert(mask == expected);
                }
    }
    printf("%u cells verified\n", comparisons);
    return 0;
}
