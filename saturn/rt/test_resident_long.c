#include <stdint.h>
#include <stdio.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#include "resident_long.h"

static u16 index_map[1024], tables[128];
static u8 arena[8*64];

int main(void)
{
    u32 cases = 0, hits = 0, page, i, j, off, result;
    for (i = 0; i < sizeof arena; i++) arena[i] = (u8)(i * 37 + i / 64);
    for (page = 0; page <= 1023; page += 341) {
        for (i = 0; i <= 10; i++) for (j = 0; j <= 10; j++) {
            for (off = 0; off < 4096; off++) {
                u32 g = off >> 6, a = 0xab000000u | (page << 12) | off;
                int expected = off % 64 == 62 && g < 63 && i && j &&
                    i <= 8 && j <= 8 && i != j && j != i + 1;
                index_map[page] = 2;
                tables[64 + g] = (u16)i;
                if (g < 63) tables[65 + g] = (u16)j;
                result = 0x11223344;
                if (mvc_resident_long(a, index_map, tables, arena, 2, sizeof arena, &result) != expected) return 1;
                if (expected) {
                    u32 p = i * 64 - 2, q = j * 64 - 64;
                    u32 high = arena[p]*256u + arena[p+1], low = arena[q]*256u + arena[q+1];
                    if (result != high*65536u + low) return 2;
                    ++hits;
                } else if (result != 0x11223344) return 3;
                ++cases;
            }
        }
    }
    tables[64] = 1;
    tables[65] = 3;
    for (i = 0; i <= 3; i++) {
        index_map[0] = (u16)i;
        if (mvc_resident_long(0x40003e, index_map, tables, arena, 2, 512, &result)) return 4;
        if (mvc_resident_long(62, index_map, tables, arena, 2, 191, &result)) return 5;
    }
    printf("%u cases %u resident\n", (unsigned)cases, (unsigned)hits);
    return hits != 12348;
}
