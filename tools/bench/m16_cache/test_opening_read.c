/* Synthetic test of the opening transfer and publication order. */
#include <assert.h>
#include <string.h>

static unsigned int BASE, CAP, NEXT, PARTIAL, ADDRESS[648], SPACE;
static unsigned int SEQ, LOCAL_SEQ;
static volatile unsigned char stream_state[4] = {0, 2, 0, 0};
#define PENDING stream_state[0]
static unsigned char LOAD_OPEN;
static unsigned int closed_stage, opened, seeks, reads, closed, copies;
static int fail;
#ifdef OPENING_EXTENDED
enum { count = 3, total = 14668, limit = 14336 };
#else
enum { count = 2, total = 9304, limit = 10240 };
#endif
static unsigned char raw[limit], ram[total], *BUFFER;
static void CLOSE_STAGE(void);
static int OPEN(const char *);
static int SEEK(int);
static int READ(unsigned char *, int);
static void CLOSE(void);
static void COPY(unsigned int, const unsigned char *, unsigned int);
static void *get_slots(void);
#define ENTRIES get_slots()
#include "opening_read.c"
static Entry slots[24];
static void *get_slots(void) { return slots; }

static void CLOSE_STAGE(void) { ++closed_stage; }
static int OPEN(const char *name)
{
    assert(closed_stage == 1 && !strcmp(name, "SND06.BIN"));
    ++opened;
    return fail == 1 ? -1 : 0;
}
static int SEEK(int n)
{
    assert(opened == 1 && n == 2);
    ++seeks;
    return fail == 2 ? -1 : 0;
}
static int READ(B *b, int n)
{
#ifdef OPENING_EXTENDED
    if (reads == 1) {
        assert(seeks == 1 && n == 7 && b == raw && copies == 2 && !closed);
        ++reads;
        if (fail == 6) ++SEQ;
        return fail == 5 ? 14335 : 14336;
    }
#endif
    assert(seeks == 1 && n == 5 && b == raw);
    ++reads;
    if (fail == 4) ++SEQ;
    return fail == 3 ? 10239 : 10240;
}
static void CLOSE(void) { ++closed; }
static void COPY(U a, const B *src, U bytes)
{
    static const U offsets[] = {0, 4316, 9304}, starts[] = {814, 5130, 8258};
    static const U lengths[] = {4315, 4988, 5363};
    assert(copies < count && !NEXT && !ADDRESS[481] && !ADDRESS[422] && !ADDRESS[611]);
    assert(!slots[0].size && !slots[1].size && !slots[2].size);
    assert(a == BASE + offsets[copies] && src == raw + starts[copies]);
    assert(bytes == lengths[copies]);
    memcpy(ram + (a - BASE), src, bytes);
    if (bytes & 1) ram[a - BASE + bytes] = 0;
    ++copies;
}

static void init(void)
{
    closed_stage = opened = seeks = reads = closed = copies = 0;
    SEQ = LOCAL_SEQ = 3;
    BASE = 207872; CAP = 218112; SPACE = 20480;
    NEXT = PARTIAL = PENDING = LOAD_OPEN = 0;
    BUFFER = raw;
    memset(slots, 0, sizeof(slots));
    memset(ADDRESS, 0, sizeof(ADDRESS));
}

int main(void)
{
    U i;
    for (i = 0; i < sizeof(raw); ++i) raw[i] = (B)(i * 11 + 3);
    for (fail = 1; fail <= 4; ++fail) {
        init();
        assert(!opening_read() && closed_stage == 1 && opened == 1);
        assert(closed == (U)(fail != 1) && !copies && !NEXT);
        assert(!ADDRESS[481] && !ADDRESS[422] && !slots[0].size && !slots[1].size);
    }
#ifdef OPENING_EXTENDED
    for (fail = 5; fail <= 6; ++fail) {
        init();
        assert(!opening_read() && reads == 2 && copies == 2 && closed == 1);
        assert(!NEXT && !ADDRESS[481] && !ADDRESS[422] && !ADDRESS[611]);
        assert(!slots[0].size && !slots[1].size && !slots[2].size);
    }
    init();
    ADDRESS[611] = 32;
    assert(!opening_read() && !opened);
#endif
    fail = 0;
    for (i = 0; i < 13; ++i) {
        init();
        switch (i) {
        case 0: NEXT = 2; break;
        case 1: PARTIAL = 1; break;
        case 2: PENDING = 1; break;
        case 3: LOAD_OPEN = 1; break;
        case 4: slots[23].size = 2; break;
        case 5: SEQ = 2; break;
        case 6: LOCAL_SEQ = 2; break;
        case 7: ++BASE; break;
        case 8: --CAP; break;
        case 9: BUFFER = 0; break;
        case 10: SPACE = limit - 1; break;
        case 11: ADDRESS[481] = 32; break;
        case 12: ADDRESS[422] = 32; break;
        }
        assert(!opening_read() && closed_stage == 1 && !opened && !copies);
    }
    init();
    assert(opening_read() && copies == count && NEXT == sizeof(ram) && closed == 1);
    assert(ADDRESS[481] == BASE && ADDRESS[422] == BASE + 4316);
    assert(slots[0].clip == 481 && slots[0].addr == BASE && slots[0].size == 4316);
    assert(slots[1].clip == 422 && slots[1].addr == BASE + 4316 && slots[1].size == 4988);
    assert(!memcmp(ram, raw + 814, 4315) && !ram[4315]);
    assert(!memcmp(ram + 4316, raw + 5130, 4988));
#ifdef OPENING_EXTENDED
    assert(ADDRESS[611] == BASE + 9304 && slots[2].addr == ADDRESS[611]);
    assert(slots[2].clip == 611 && slots[2].size == 5364);
    assert(!memcmp(ram + 9304, raw + 8258, 5363) && !ram[14667]);
#endif
    assert(!opening_read() && opened == 1 && copies == count);
    return 0;
}
