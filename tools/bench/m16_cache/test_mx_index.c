#include <assert.h>
#include <stdio.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
#include "mx_index.h"

static void word(unsigned char *p, unsigned int n)
{
    p[0] = (unsigned char)(n >> 8);
    p[1] = (unsigned char)n;
}

static void exercise(unsigned char *sector)
{
    struct mx_index cache;
    unsigned int i, first, bytes, blank = 0;
    unsigned char copy[2048];
    assert(sizeof(cache) == 212);
    memcpy(copy, sector, sizeof(copy));
    mx_reset(&cache);
    first = 999;
    assert(!mx_lookup(&cache, 1, "MX79.BIN", MX_BYTES, 0, &first));
    assert(mx_remember(&cache, 1, "MX79.BIN", MX_BYTES, copy, sizeof(copy)));
    memset(copy, 0xff, sizeof(copy));
    for (i = 0; i < MX_ENTRIES; ++i) {
        first = 999;
        bytes = mx_lookup(&cache, 1, "MX79.BIN", MX_BYTES, i, &first);
        assert(bytes == 2048u * mx_be16(sector + 10 + 4*i));
        if (bytes) assert(first == mx_be16(sector + 8 + 4*i));
        else {
            assert(first == 999);
            ++blank;
        }
    }
    assert(blank > 0);
    first = 999;
    assert(!mx_lookup(&cache, 0, "MX79.BIN", MX_BYTES, 0, &first));
    assert(!mx_lookup(&cache, 2, "MX79.BIN", MX_BYTES, 0, &first));
    assert(!mx_lookup(&cache, 1, "MX78.BIN", MX_BYTES, 0, &first));
    assert(!mx_lookup(&cache, 1, "MX79.BINX", MX_BYTES, 0, &first));
    assert(!mx_lookup(&cache, 1, "MX79.BIN", MX_BYTES - 1, 0, &first));
    assert(!mx_lookup(&cache, 1, "MX79.BIN", MX_BYTES, MX_ENTRIES, &first));
    assert(first == 999);
    cache.entry[0][1] = 65535;
    assert(!mx_lookup(&cache, 1, "MX79.BIN", MX_BYTES, 0, &first));
    assert(!mx_remember(&cache, 1, "MX79.BIN", MX_BYTES, sector, 2047));
    assert(!mx_lookup(&cache, 1, "MX79.BIN", MX_BYTES, 1, &first));
    assert(!mx_remember(&cache, 0, "MX79.BIN", MX_BYTES, sector, 2048));
    assert(!mx_remember(&cache, 1, "MX79.BIN", MX_BYTES, NULL, 2048));
    assert(!mx_remember(&cache, 1, "SC04.BIN", MX_BYTES, sector, 2048));
    for (i = 0; i < 6; ++i) {
        memcpy(copy, sector, sizeof(copy));
        copy[i] ^= 1;
        assert(!mx_remember(&cache, 1, "MX79.BIN", MX_BYTES, copy, 2048));
    }
    memcpy(copy, sector, sizeof(copy));
    word(copy + 12, 2);
    assert(!mx_remember(&cache, 1, "MX79.BIN", MX_BYTES, copy, 2048));
    memcpy(copy, sector, sizeof(copy));
    word(copy + 10, 65535);
    assert(!mx_remember(&cache, 1, "MX79.BIN", MX_BYTES, copy, 2048));
    memcpy(copy, sector, sizeof(copy));
    word(copy + 10 + 4*(MX_ENTRIES-1), 1);
    assert(!mx_remember(&cache, 1, "MX79.BIN", MX_BYTES, copy, 2048));
    assert(!cache.generation);
    printf("%u entries, %u empty, %u bytes of cache\n", MX_ENTRIES, blank, (unsigned int)sizeof(cache));
}

int main(int argc, char **argv)
{
    unsigned char header[2048] = {'M', 'V', 'B', 'O'};
    unsigned int i;
    word(header + 4, MX_ENTRIES);
    for (i = 0; i < 50; ++i) {
        word(header + 8 + 4*i, 2+i);
        word(header + 10 + 4*i, 1);
    }
    word(header + 8 + 4*51, 52);
    word(header + 10 + 4*51, 292);
    exercise(header);
    if (argc == 1) return 0;
    if (argc != 2 || strcmp(argv[1], "--header")) return 2;
#ifdef _WIN32
    if (_setmode(_fileno(stdin), _O_BINARY) == -1) return 2;
#endif
    if (fread(header, 1, sizeof(header), stdin) != sizeof(header) || getchar() != EOF) return 2;
    exercise(header);
    return 0;
}
