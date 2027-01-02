/* Synthetic checks of the private SH-2 preload's handoff and publication. */
#include <assert.h>
#include <string.h>

static unsigned BASE, CAP, NEXT, PARTIAL, SEQ, LOCAL_SEQ, PENDING, LOAD_OPEN;
static unsigned ADDRESS[648], copies, closes, interrupt;
#ifdef STAGE_PIN_623
enum { count = 3 };
static unsigned char SAMPLES[12447], ram[217600];
#else
enum { count = 2 };
static unsigned char SAMPLES[10351], ram[10352];
#endif
static void CLOSE_STAGE(void);
static void COPY(unsigned int, const unsigned char *, unsigned int);
static void *slots(void);
#define ENTRIES slots()
#include "stage_effects.c"

static Entry entries[24];
static void *slots(void) { return entries; }
static void CLOSE_STAGE(void) { ++closes; }
static void COPY(U a, const B *src, U bytes)
{
    assert(closes == 1 && copies < count && !NEXT && !ADDRESS[422] && !ADDRESS[611]);
    assert(!entries[0].size && !entries[1].size);
#ifdef STAGE_PIN_623
    assert(!ADDRESS[623] && CAP == 217600);
    if (copies == 2) {
        assert(a == 423888 && src == SAMPLES + 10352 && bytes == 2095);
    } else
#endif
    {
        assert(a == BASE + (copies ? 4988 : 0) && src == SAMPLES + (a-BASE));
        assert(bytes == (copies ? 5363u : 4988u));
    }
    memcpy(ram+(a-BASE), src, bytes);
    if (bytes & 1) ram[a-BASE+bytes] = 0;
    if (++copies == interrupt) ++SEQ;
}

static void reset(void)
{
    BASE = 208384; CAP = 217600; SEQ = LOCAL_SEQ = 3;
    NEXT = PARTIAL = PENDING = LOAD_OPEN = copies = closes = interrupt = 0;
    memset(ADDRESS, 0, sizeof(ADDRESS));
    memset(entries, 0, sizeof(entries));
    memset(ram, 0xff, sizeof(ram));
}

int main(void)
{
    U i;
    U *guards[] = { &SEQ, &LOCAL_SEQ, &BASE, &CAP, &NEXT, &PARTIAL,
                    &PENDING, &LOAD_OPEN, &ADDRESS[422], &ADDRESS[611] };
    for (i = 0; i < sizeof(SAMPLES); ++i) SAMPLES[i] = (B)(i*7+9);
    for (i = 0; i < sizeof(guards)/sizeof(*guards); ++i) {
        reset(); ++*guards[i];
        assert(!stage_effects() && closes == 1 && !copies);
    }
    for (i = 0; i < 24; ++i) {
        reset(); entries[i].size = 2;
        assert(!stage_effects() && closes == 1 && !copies && !NEXT);
    }
#ifdef STAGE_PIN_623
    reset(); ADDRESS[623] = 1;
    assert(!stage_effects() && closes == 1 && !copies);
#endif
    for (i = 1; i <= count; ++i) {
        reset(); interrupt = i;
        assert(!stage_effects() && closes == 1 && !NEXT && !ADDRESS[422] && !ADDRESS[611]);
        assert(!entries[0].size && !entries[1].size);
        assert(!ADDRESS[623] && CAP == 217600);
    }
    reset();
    assert(stage_effects() && copies == count && closes == 1 && NEXT == 10352);
    assert(entries[0].clip == 422 && entries[0].addr == BASE && entries[0].size == 4988);
    assert(entries[1].clip == 611 && entries[1].addr == BASE+4988 && entries[1].size == 5364);
    assert(ADDRESS[422] == BASE && ADDRESS[611] == BASE+4988);
    assert(!memcmp(SAMPLES, ram, 10351) && !ram[10351]);
#ifdef STAGE_PIN_623
    assert(CAP == 215504 && ADDRESS[623] == BASE+CAP);
    assert(!memcmp(SAMPLES+10352, ram+CAP, 2095) && !ram[217599]);
    for (i = NEXT; i < CAP; ++i) assert(ram[i] == 0xff);
#endif
    assert(!stage_effects() && closes == 2 && copies == count);
    return 0;
}
