/* Compile on the host with assertions enabled. No disc or game files. */
#include <assert.h>
#include <string.h>
#if defined(_MSC_VER) && !defined(__clang__)
#define __attribute__(x)
#endif
#include "stage_read.c"

static U stage[8192], pool[18432], arena[5120], top;
static H map[691];
static B owner[691];
static Tag tags[160];
static Copy copies[32];
static int calls, bad, short_at;
static U reference;

static int transfer(volatile U *dst, int n)
{
    int i;
    assert(calls < 3 && top == 274432);
    assert(dst == (calls == 0 ? stage : calls == 1 ? pool : arena));
    assert(n == (calls == 0 ? 16 : calls == 1 ? 35 : 7));
    for (i = 620; i < 638; ++i) assert(owner[i] == 0xfd);
    assert(!tags[0].key && tags[1].key && !tags[2].key && tags[3].key);
    for (i = 0; i < n*512; ++i) dst[i] = (U)(i+calls+1);
    if (++calls == bad) dst[n*512-1] ^= 1;
    return calls == short_at ? n*2048-1 : n*2048;
}

static int run(void)
{
    calls = 0;
    return deliver(stage, 16, transfer, pool, arena, &top, owner, map, tags, copies, reference);
}

static void setup(void)
{
    int i;
    top = 252160;
    memset(owner, 0, sizeof(owner));
    memset(copies, 0, sizeof(copies));
    memset(pool, 0x55, sizeof(pool));
    memset(arena, 0x55, sizeof(arena));
    for (i = 0; i < 691; ++i) map[i] = (H)(211+i);
    for (i = 0; i < 4; ++i) tags[i].key = 1;
    tags[0].at = 637*16;
    tags[1].at = 638*16;
    tags[2].at = 0x342f;
    tags[3].at = 0x3430;
    owner[619] = owner[638] = 9;
    bad = short_at = 0;
}

int main(void)
{
    int i, j;
    assert(sizeof(Copy) == 20 && sizeof(Tag) == 8 && sizeof(U) == 4);
    for (i = 0; i < 3; ++i) {
        int size = (i == 0 ? 16 : i == 1 ? 35 : 7)*512;
        for (j = 0; j < size; ++j)
            reference = (reference*2u + (reference >> 31)) + (U)(j+i+1);
    }
    setup();
    assert(run() == 32768 && calls == 3 && top == 274432);
    for (i = 35*512; i < 36*512; ++i) assert(!pool[i]);
    for (i = 7*512; i < 10*512; ++i) assert(!arena[i]);
    assert(run() < 0 && !calls);
    for (i = 1; i <= 3; ++i) {
        for (j = 0; j < 2; ++j) {
            setup();
            if (j) bad = i; else short_at = i;
            assert(run() < 0 && calls == (j ? 3 : i) && top == 252160);
            assert(owner[619] == 9 && owner[638] == 9);
            for (int k = 620; k < 638; ++k) assert(!owner[k]);
        }
    }
    setup();
    owner[620] = 3;
    assert(run() < 0 && !calls && owner[620] == 3);
    setup();
    map[637]++;
    assert(run() < 0 && !calls && top == 252160);
    setup();
    copies[31].group = 1;
    copies[31].run[2] = 619*16+2;
    assert(run() < 0 && !calls && !owner[637]);
    copies[31].run[2]--;
    assert(run() == 32768);
    return 0;
}
