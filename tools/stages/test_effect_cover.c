/* Host-only. Compare projected rear demand with a per-pixel reference.
 * Compile this file as C11 with optimizations enabled. */
#include "../../saturn/gfx/effect_cover.h"
#include <stdio.h>
#include <string.h>

static uint32_t seed = 795;
static uint32_t sample(void)
{
    seed = seed * 1664525u + 1013904223u;
    return seed >> 8;
}

static int check(const MvcFxCover *map, unsigned sx, unsigned sy,
                 unsigned rx, unsigned ry, unsigned layers)
{
    uint32_t actual[18], expected[18] = {0};
    mvc_cover_rows(map, sx, sy, rx, ry, layers & 1, layers & 2, actual);
    for (unsigned y = 0; y < 224; ++y) {
        unsigned row = (sy + y) / 8;
        for (unsigned x = 0; x < 352; ++x) {
            unsigned col = (sx + x) / 8;
            unsigned bit = 1u << (col % 8);
            if ((layers & 1) && (map->small[row % 64][col / 8 % 8] & bit))
                continue;
            if ((layers & 2) && (map->large[row % 128][col / 8 % 16] & bit))
                continue;
            expected[((ry % 32) + y) / 16] |= 1u << (((rx % 32) + x) / 16);
        }
    }
    if (memcmp(actual, expected, sizeof actual) == 0) return 0;
    fprintf(stderr, "Mismatch at %u,%u rear %u,%u layers %u\n", sx, sy, rx, ry, layers);
    return 1;
}

static int check_cache(void)
{
    MvcFxCoverView v = {0};
    uint8_t flags[937] = {1};
    if (!mvc_cover_refresh(&v, 0, 0, 0, 0, 1, 0)) return 1;
    if (mvc_cover_refresh(&v, 1024, 1024, 32, 32, 1, 0)) return 1;
    if (!(v.rows[0] & 1u)) return 1;
    for (unsigned y = 0; y < 2; ++y)
        for (unsigned x = 0; x < 2; ++x)
            mvc_cover_update(&v, flags, (y * 64 + x) * 4, 12288);
    if (!mvc_cover_refresh(&v, 0, 0, 0, 0, 1, 0) || (v.rows[0] & 1u)) return 1;
    if (!mvc_cover_refresh(&v, 0, 0, 0, 0, 0, 1) || !(v.rows[0] & 1u)) return 1;
    flags[211] = 15;
    mvc_cover_update(&v, flags, 0x4000, 4096);
    if (!mvc_cover_refresh(&v, 0, 0, 0, 0, 0, 1) || (v.rows[0] & 1u)) return 1;
    mvc_cover_update(&v, flags, 0x8000, 0);
    if (mvc_cover_refresh(&v, 0, 0, 0, 0, 0, 1)) return 1;
    if (!mvc_cover_refresh(&v, 512, 0, 0, 0, 0, 1) || !(v.rows[0] & 1u)) return 1;
    if (!mvc_cover_refresh(&v, 512, 512, 0, 0, 0, 1)) return 1;
    if (!mvc_cover_refresh(&v, 512, 512, 1, 0, 0, 1)) return 1;
    if (!mvc_cover_refresh(&v, 512, 512, 1, 1, 0, 1)) return 1;
    return 0;
}

int main(void)
{
    if (check_cache()) return 1;
    MvcFxCover map;
    for (unsigned mode = 0; mode < 4; ++mode) {
        for (unsigned i = 0; i < sizeof map; ++i)
            ((unsigned char *)&map)[i] = (unsigned char)(mode < 2 ? mode * 255 : sample());
        for (unsigned x = 0; x < 64; ++x) {
            for (unsigned layers = 0; layers < 4; ++layers) {
                for (unsigned j = 0; j < 4; ++j) {
                    unsigned sy = 992 + sample() % 64;
                    unsigned ry = sample() % 32;
                    if (check(&map, 960 + x, sy, (x + j * 7) % 32, ry, layers))
                        return 1;
                }
            }
        }
    }
    puts("4096 exposure masks match the pixel reference");
    return 0;
}
