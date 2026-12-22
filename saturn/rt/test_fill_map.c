#include <assert.h>
#include <stdio.h>
#include "fill_map.h"

static void test_exit(void)
{
    unsigned short owners[24], index[1024] = {0}, tables[128];
    unsigned i, cursor;
    assert(!mvc_demo_leave(8, 1, 0));
    assert(mvc_demo_leave(0, 1, 0) && mvc_demo_leave(4, 1, 0));
    assert(mvc_demo_leave(8, 1, 1) && mvc_demo_leave(8, 7, 0));
    for (cursor = 0; cursor < 24; ++cursor) {
        for (i = 0; i < 24; ++i) owners[i] = 0xffffu;
        index[1023] = 2; index[1] = 1;
        owners[15] = 64u;
        owners[16] = 1023u * 64u + 48u;
        owners[17] = 128u; /* table absent */
        owners[18] = 64u + 32u; /* first granule of a cross-page tail */
        owners[23] = 64u + 16u;
        for (i = 0; i < 128; ++i) tables[i] = 0;
        for (i = 0; i < 16; ++i) {
            tables[i] = (unsigned short)(4353 + 15 * 16 + i);
            tables[112+i] = (unsigned short)(4353 + 16 * 16 + i);
            tables[16+i] = (unsigned short)(4353 + 23 * 16 + i);
        }
        tables[32] = 4353 + 18 * 16;
        tables[113] = 20; /* preload */
        tables[18] = 4353 + 3 * 16 + 2; /* remapped to a retained slot */
        assert(mvc_demo_trim(owners, 24, 16, cursor, 4352, index, tables)
               == (cursor < 16 ? cursor : 0));
        for (i = 16; i < 24; ++i) assert(owners[i] == 0xffffu);
        assert(owners[15] == 64 && !tables[32]);
        for (i = 0; i < 16; ++i) {
            assert(tables[i] == 4353 + 15 * 16 + i);
            assert(tables[112+i] == (i == 1 ? 20u : 0u));
            assert(tables[16+i] == (i == 2 ? 4403u : 0u));
        }
    }
}

int main(void)
{
    unsigned short t[64], old[64];
    unsigned lo, hi, i, trials = 0;
    unsigned limit = 16;
    unsigned phase = mvc_demo_phase(MVC_IDLE, 0, 0, 0);
    test_exit();
    assert(phase == MVC_TITLE);
    assert(mvc_demo_phase(MVC_IDLE, 8, 1, 0) == MVC_IDLE);
    assert(mvc_demo_phase(mvc_demo_phase(phase, 4, 1, 0), 8, 1, 0) == MVC_IDLE);
    assert(mvc_demo_phase(phase, 8, 1, 1) == MVC_IDLE);
    assert(mvc_demo_phase(phase, 8, 7, 0) == MVC_IDLE);
    phase = mvc_demo_phase(phase, 8, 1, 0);
    assert(phase == MVC_DEMO);
    assert(mvc_demo_read(phase, 2685, 0, 1024) == MVC_DEMO);
    phase = mvc_demo_read(phase, 2476, 0, 1024);
    assert(phase == MVC_READ1);
    assert(mvc_demo_read(phase, 2479, 0, 1024) == MVC_DEMO);
    assert(mvc_demo_read(phase, 2479, 1024, 0) == MVC_DEMO);
    phase = mvc_demo_read(phase, 2479, 1024, 1024);
    assert(mvc_demo_phase(phase, 8, 1, 0) == MVC_READ2);
    assert(mvc_demo_phase(phase, 8, 1, 2) == MVC_IDLE);
    assert(mvc_demo_read(phase, 2685, 0, 1024) == MVC_MATCH);

    for (i = 0; i < 256; ++i) {
        limit = mvc_fill_limit(limit, 24, i);
        assert(limit == (i < 8 ? 16u : 24u));
    }
    assert(mvc_fill_limit(limit, 24, 0) == 24);
    assert(mvc_fill_limit(16, 24, 0) == 16);
    for (lo = 0; lo < 64; ++lo) {
        for (hi = lo; hi <= lo + 1 && hi < 64; ++hi) {
            unsigned start = lo & ~15u, stop = (hi | 15u) + 1;
            for (i = 0; i < 64; ++i)
                t[i] = old[i] = (unsigned short)(i % 3 == 0 ? 0 : i % 3 == 1 ? i + 1 : 4600 + i);
            for (i = start; i < stop; i += 16)
                mvc_fill_map(t, i, 16, 4480 + i - start, lo, hi);
            for (i = 0; i < 64; ++i) {
                unsigned unit = 4481 + i - start;
                unsigned write = i >= start && i < stop && (!old[i] || (lo <= i && i <= hi));
                assert(t[i] == (write ? unit : old[i]));
                if (i >= start && i < stop && t[i] == unit) t[i] = 0;
                assert(t[i] == (write ? 0 : old[i]));
            }
            ++trials;
        }
    }
    printf("%u mapping and eviction cases passed\n", trials);
    return 0;
}
