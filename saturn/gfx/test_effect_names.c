#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "effect_names.h"

#ifdef NDEBUG
#error assertions are required
#endif

static MvcEffectNames cache;

static void check(void)
{
    MvcEffectCell cell = {0};
    uint16_t chars[] = {0, 4, 8, 12};
    assert(sizeof(cache) == 1170);
    assert(mvc_effect_refresh(&cell, 0, chars, 0) == 15);
    assert(mvc_effect_refresh(&cell, 0, chars, 0) == 0);
    chars[1] = 0x3ffc;
    chars[3] = 0;
    assert(mvc_effect_refresh(&cell, 0, chars, 0) == 10);
    assert(mvc_effect_refresh(&cell, 4095, chars, 0) == 15);
    assert(mvc_effect_refresh(&cell, 4095, chars, 1) == 15);
    cell.cell_plus_one = 0;
    assert(mvc_effect_refresh(&cell, 4095, chars, 0) == 15);
    for (unsigned a = 0; a < 4; ++a)
        for (unsigned f = 0; f < 4; ++f) {
            uint16_t p = (uint16_t)((f << 14) | 0x3fff);
            assert(mvc_effect_name(0x3ffc, p, (a << 5) | 31, 127)
                   == (((a ^ f) << 30) | 0x007f3ffcu));
        }
}

/* Optional decimal replay on stdin. Lines hold window position, cell,
 * dirty flag, attribute, bank, expected mask, four source pattern words,
 * four display character numbers and four expected 32-bit names.
 * Cell 4096 invalidates a position (only the first two fields). */
static int replay(void)
{
    unsigned pos, cell, dirty, attr, bank, expected, word[4], value, count = 0, extra = 0;
    uint16_t chr[4];
    int n;
    while ((n = scanf("%u%u", &pos, &cell)) != EOF) {
        assert(n == 2 && pos < 117 && cell <= 4096);
        MvcEffectCell *last = &cache.window[pos];
        if (cell == 4096) {
            last->cell_plus_one = 0;
            continue;
        }
        assert(scanf("%u%u%u%u", &dirty, &attr, &bank, &expected) == 4);
        assert(dirty <= 1 && attr < 65536 && bank < 128 && expected <= 15);
        for (unsigned i = 0; i < 4; ++i)
            assert(scanf("%u", &word[i]) == 1 && word[i] <= 65535);
        for (unsigned i = 0; i < 4; ++i) {
            assert(scanf("%u", &value) == 1 && value < 16384 && !(value & 3));
            chr[i] = (uint16_t)value;
        }
        unsigned mask = mvc_effect_refresh(last, cell, chr, dirty);
        assert(mask == expected);
        for (unsigned q = 0; q < 4; ++q) {
            unsigned sq = q ^ ((attr >> 5) & 3);
            assert(scanf("%u", &value) == 1);
            if (mvc_effect_name(chr[q], (uint16_t)word[sq], attr, bank) != value) return 2;
            if (!dirty && (mask & (1u << q))) ++extra;
        }
        ++count;
    }
    assert(!ferror(stdin) && count);
    printf("cells %u extra %u\n", count, extra);
    return 0;
}

int main(int argc, char **argv)
{
    check();
    if (argc == 2 && !strcmp(argv[1], "--replay")) return replay();
    else assert(argc == 1);
    return 0;
}

