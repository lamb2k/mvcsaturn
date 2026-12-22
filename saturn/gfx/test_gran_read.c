#include <assert.h>
#include <stdio.h>
#include <string.h>

static unsigned char source[294912], buffer[294912], sector_buffer[2048];
static unsigned offset, calls, fail_at;
static long fault;

static long d_read(void *dst, long sectors)
{
    unsigned bytes = (unsigned)sectors * 2048u;
    assert(sectors >= 1 && sectors <= 16 && offset + bytes <= sizeof source);
    if (++calls == fail_at) return fault;
    memcpy(dst, source + offset, bytes);
    offset += bytes;
    return (long)bytes;
}
#include "gran_read.h"

static void run(unsigned n, unsigned room, unsigned fail, long code)
{
    long error = 0;
    unsigned i;
    int ok;
    offset = calls = 0;
    fail_at = fail;
    fault = code;
    memset(buffer, 0xa5, sizeof buffer);
    ok = mvc_gran_read(buffer + 64, n, room, sector_buffer, &error);
    if (fail) {
        assert(!ok && error == code && calls == fail);
        assert(!memcmp(source, buffer + 64, offset));
        assert(buffer[64 + offset] == 0xa5);
    } else {
        assert(ok && offset == (n + 2047u) / 2048u * 2048u);
        assert(!memcmp(source, buffer + 64, n));
        if (room >= offset) assert(calls == (n + 32767u) / 32768u);
        else assert(calls == (n / 2048u + 15u) / 16u + (n % 2048u != 0));
    }
    for (i = 0; i < 64; ++i) assert(buffer[i] == 0xa5);
    for (i = room > n ? room : n; i < n + 2048; ++i) assert(buffer[64 + i] == 0xa5);
}

int main(void)
{
    unsigned i;
    for (i = 0; i < sizeof source; ++i) source[i] = (unsigned char)(i * 37 + i / 2048);
    for (i = 0; i <= 286720; i += 64) {
        unsigned rounded = (i + 2047u) & ~2047u;
        run(i, 0, 0, 0);
        if (rounded) run(i, rounded - 1, 0, 0);
        run(i, rounded, 0, 0);
    }
    run(53760, 53824, 1, -1);
    run(53760, 53824, 2, 20479);
    run(53760, 53824, 3, 2047);
    run(1, 0, 1, 0);
    run(32769, 0, 0, 0);
    run(53760, 55296, 2, 22527);
    /* Negative control for the stage-9 file, which has only 64 spare bytes. */
    offset = calls = fail_at = 0;
    memset(buffer, 0xa5, sizeof buffer);
    assert(d_read(buffer, 16) == 32768 && d_read(buffer + 32768, 11) == 22528);
    assert(buffer[53760 + 64] != 0xa5);
    puts("4481 sizes, direct and bounded tails, 5 faults, odd tail and sector overrun control passed");
    return 0;
}
