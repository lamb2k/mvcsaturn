/* C11 HOST verifier for palette_runs.h. Feed only MVC828 captures already
 * accepted by palette_queue.py. A low cursor starts near UINT32_MAX to
 * exercise counter wrap independently of the original queue positions. */
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#ifdef NDEBUG
#error assertions required
#endif

/* Reference data is uncompressed. A pair of words can encode 16 writes. */
enum { MAX_WRITES = 2048 * 8 };
static uint16_t expected[MAX_WRITES][2];
static unsigned seen, writes;
static void store(volatile uint16_t *dst, unsigned idx, uint16_t value)
{
    assert(seen < writes);
    assert(expected[seen][0] == idx && expected[seen][1] == value);
    dst[idx] = value;
    ++seen;
}
#define PAL_STORE(dst,index,value) store(dst,index,value)
#include "palette_runs.h"

static uint16_t ring[PAL_WORDS], colors[2048];
static void negative(void)
{
    PalPack p = {0};
    unsigned i;
    for (i = 0; i < 1024; ++i)
        assert(pal_push(&p, ring, 0, i * 2, (uint16_t)i));
    assert(!pal_push(&p, ring, 0, 2047, 0xffff));
    assert(!pal_push(&p, ring, 0, 0, 1));
    assert(p.head == PAL_WORDS);
    for (i = 0; i < 1024; ++i)
        assert(ring[2*i] == 2*i && ring[2*i+1] == i);
    assert(!pal_drain(ring, 0, 2049, colors));
    assert(!pal_drain(ring, 0, 1, colors));
    ring[0] = 0x880f;
    assert(!pal_drain(ring, 0, 2, colors));
    ring[0] = 0x8000;
    assert(!pal_drain(ring, 0, 1, colors));
}

static void replay(FILE *stream)
{
    uint32_t v[18], serial = 0, peak = 0, total = 0, applies = 0;
    PalPack p = {0};
    uint32_t tail = UINT32_MAX - 4u, end = tail;
    unsigned sealed = 0;
    size_t n;
    int pending = 0;
    p.head = tail;
    writes = seen = 0;
    while ((n = fread(v, 1, sizeof v, stream)) != 0) {
        assert(n == sizeof v);
        if (pending && v[7] == serial) {
            assert(pal_drain(ring, tail, end, colors));
            assert(seen == sealed);
            writes -= sealed;
            memmove(expected, expected+sealed, writes*sizeof *expected);
            seen = 0;
            tail = end;
            pending = 0;
        }
        if (v[2] == 0x060a4394u) {
            assert(writes < MAX_WRITES && v[3] < 2048);
            expected[writes][0] = (uint16_t)v[3];
            expected[writes++][1] = (uint16_t)v[4];
            assert(pal_push(&p, ring, tail, v[3], (uint16_t)v[4]));
            ++total;
            if (p.head-tail > peak) peak = p.head-tail;
        } else if (v[2] == 0x060a3d2cu) {
            assert(!pending);
            pal_seal(&p);
            end = p.head;
            serial = v[16];
            sealed = writes;
            pending = 1;
            ++applies;
        }
    }
    assert(feof(stream) && !ferror(stream) && applies && total);
    assert(p.head == end);
    if (pending) {
        assert(pal_drain(ring, tail, end, colors));
        assert(seen == sealed && sealed == writes);
    } else assert(!writes);
    printf("%u %u %u\n", (unsigned)total, (unsigned)peak, (unsigned)applies);
}

int main(int argc, char **argv)
{
    int i;
    negative();
    if (argc < 2) return 2;
    for (i = 1; i < argc; ++i) {
        FILE *stream = fopen(argv[i], "rb");
        if (!stream) return 2;
        replay(stream);
        fclose(stream);
    }
    return 0;
}
