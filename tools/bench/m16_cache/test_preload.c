/* Synthetic standalone host test. No game data, files or emulator required. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "preload.c"

#ifdef NDEBUG
#error Assertions must be enabled for the preload tests
#endif

static void put16(U8 *p, U n) {
    p[0] = (U8)(n >> 8);
    p[1] = (U8)n;
}

static void put32(U8 *p, U n) {
    put16(p, n >> 16);
    put16(p + 2, n);
}

static void entry(U8 *p, U key, U lo, U hi, U len, U offset) {
    put16(p, key);
    put16(p + 2, lo);
    put16(p + 4, hi);
    put16(p + 6, len);
    put32(p + 8, offset);
}

static void seal(U8 *p, U size) {
    put32(p + 12, crc(p + 16, size - 16));
}

int main(void) {
    enum { Count = 4, Payload = 16 + 12 * Count, Size = Payload + 3 * 2048 + 4 };
    U8 block[Size] = {0}, live[35], out[4162], scratch[2050];
    U i, count;
    assert(sizeof(U) == 4);
    assert(crc((const U8 *)"123456789", 9) == 0xcbf43926u);
    memset(live, 1, sizeof(live));
    memset(out, 0x55, sizeof(out));
    memset(scratch, 0x55, sizeof(scratch));
    memcpy(block, "P024", 4);
    put32(block + 4, Count);
    put32(block + 8, Size - 16);
    for (i = 0; i < 3; ++i) {
        entry(block + 16 + i * 12, 40 + i, 0, 2048, 2048, Payload + i * 2048);
        memset(block + Payload + i * 2048, (int)(40 + i), 2048);
    }
    /* A single literal followed by a distance-one copy of seven bytes. */
    entry(block + 52, 43, 5, 13, 4, Size - 4);
    block[Size - 3] = 43;
    block[Size - 2] = 0xa0;
    seal(block, Size);
    count = verify25(block, Size);
    assert(count == Count);
    assert(!verify25(block, Size - 1));
    block[Payload] ^= 1;
    assert(!verify25(block, Size));
    block[Payload] ^= 1;

#define READ(key, off, len) fetchbank(block, Size, count, live, key, off, len, out + 1, scratch + 1)
    assert(READ(40, 2047, 4097));
    assert(out[1] == 40 && out[2] == 41 && out[2050] == 42 && out[4097] == 42);
    assert(out[4098] == 0x55);
    assert(READ(40, 0, 4160));
    assert(!READ(40, 0, 4161));
    assert(!READ(40, 0, 0));
    assert(!READ(40, 2048, 1));
    assert(!READ(39, 0, 1));
    assert(!READ(43, 4, 1));
    assert(!READ(43, 12, 2));
    assert(READ(43, 5, 8));
    for (i = 1; i <= 8; ++i) assert(out[i] == 43);
    /* Valid directory and CRC, but the compressed back-reference is impossible. */
    block[Size - 1] = 3;
    seal(block, Size);
    assert(verify25(block, Size) == count && !READ(43, 5, 8));
    block[Size - 1] = 0;
    seal(block, Size);
    assert(verify25(block, Size) == count);

    /* Revoke before reuse. Key 41 straddles the two pages. */
    live[1] = 0;
    memset(block + 4096, 0xcc, Size - 4096);
    assert(READ(40, 0, 2048));
    assert(!READ(40, 2047, 2));
    assert(!READ(41, 0, 1));
    assert(!READ(42, 0, 1));
    live[0] = 0;
    memset(block, 0xcc, 4096);
    assert(!READ(40, 0, 1));
    assert(out[0] == 0x55 && out[4161] == 0x55);
    assert(scratch[0] == 0x55 && scratch[2049] == 0x55);
    puts("Preload reader tests passed");
    return 0;
}
