/* Synthetic dry run of the six-effect transfer. */
#include <assert.h>
#include <string.h>

static unsigned int BASE, CAP, NEXT, PARTIAL, SPACE, SEQ, LOCAL_SEQ, PENDING, LOAD_OPEN;
static unsigned int ADDRESS[648], opens, reads, closes, copies, stage, fail;
static unsigned char piece[16384], *BUFFER, scsp[425984];
static void CLOSE_STAGE(void) { ++stage; }
static int OPEN(const char *name)
{
    assert(stage == 1 && !strcmp(name, "SND06.BIN"));
    ++opens;
    return fail == 1 ? -1 : 0;
}
static int SEEK(int pos)
{
    assert(pos == 2 && opens == 1);
    return fail == 2 ? -1 : 0;
}
static int READ(unsigned char *buf, int n)
{
    assert(reads < 3 && n == (reads ? 7 : 8) && buf == piece && !closes);
    memset(buf, (int)++reads, (unsigned)n*2048);
    if (fail == 5+reads) ++SEQ;
    return n*2048 - (fail == 2+reads);
}
static void CLOSE(void) { ++closes; }
static void COPY(unsigned int, const unsigned char *, unsigned int);
static void *get_slots(void);
#define ENTRIES get_slots()
#include "match_opening.c"
static Entry slots[24];
static void *get_slots(void) { return slots; }

static void unpublished(void)
{
    U i;
    assert(!NEXT && CAP == 218112);
    for (i = 0; i < 648; ++i) assert(!ADDRESS[i]);
    for (i = 0; i < 24; ++i) assert(!slots[i].size);
}

static void COPY(U addr, const B *source, U n)
{
#ifdef M16_PIN_PAIR
    static const U offsets[] = {0, 210652, 208448, 9304, 210164, 216016, 20856};
    static const U sizes[] = {9304, 5364, 1716, 11552, 488, 2096, 13494};
    static const U src[] = {0, 9304, 14668, 0, 13648, 11552, 0};
#else
    static const U offsets[] = {0, 14668, 216016, 26220};
    static const U sizes[] = {14668, 11552, 2096, 13494};
    static const U src[] = {0, 0, 11552, 0};
#endif
    unpublished();
    assert(copies < sizeof(src)/sizeof(src[0]) && addr == BASE + offsets[copies] && n == sizes[copies]);
    assert(addr+n <= sizeof(scsp) && source == piece+src[copies]);
    memcpy(scsp+addr, source, n);
    if (fail == 9 && copies+1 == sizeof(src)/sizeof(src[0])) ++LOCAL_SEQ;
    ++copies;
}

static void init(void)
{
    SEQ = LOCAL_SEQ = 3;
    BASE = 207872; CAP = 218112; SPACE = 20480; BUFFER = piece;
    NEXT = PARTIAL = PENDING = LOAD_OPEN = 0;
    opens = reads = closes = copies = stage = 0;
    memset(slots, 0, sizeof(slots));
    memset(ADDRESS, 0, sizeof(ADDRESS));
    memset(scsp, 0, sizeof(scsp));
}

int main(void)
{
#ifdef M16_PIN_PAIR
    static const U clips[] = {481, 422, 301, 329, 611, 612};
    static const U sizes[] = {4316, 4988, 11552, 13494};
#else
    static const U clips[] = {481, 422, 611, 301, 329};
    static const U sizes[] = {4316, 4988, 5364, 11552, 13494};
#endif
    U i, pos = 0;
    for (fail = 1; fail <= 9; ++fail) {
        init();
        assert(!match_opening() && stage == 1 && opens == 1 && closes == (U)(fail != 1));
        unpublished();
    }
    fail = 0;
    for (i = 0; i < 10+sizeof(clips)/sizeof(clips[0]); ++i) {
        init();
        switch (i) {
        case 0: ++CAP; break;
        case 1: ++BASE; break;
        case 2: ++PENDING; break;
        case 3: ++NEXT; break;
        case 4: ++PARTIAL; break;
        case 5: ++LOAD_OPEN; break;
        case 6: SPACE = 16383; break;
        case 7: slots[23].size = 2; break;
        case 8: ADDRESS[623] = 32; break;
        case 9: ++LOCAL_SEQ; break;
        default: ADDRESS[clips[i-10]] = 32; break;
        }
        assert(!match_opening() && stage == 1 && !opens);
    }
    init();
    assert(match_opening() && reads == 3 && closes == 1);
    for (i = 0; i < sizeof(sizes)/sizeof(sizes[0]); ++i) {
        assert(slots[i].clip == clips[i] && slots[i].size == sizes[i]);
        assert(ADDRESS[clips[i]] == BASE+pos && slots[i].addr == BASE+pos);
        pos += sizes[i];
    }
#ifdef M16_PIN_PAIR
    assert(copies == 7 && NEXT == pos && pos == 34350 && CAP == 208448 && !slots[4].size);
    assert(ADDRESS[612] == BASE+CAP && ADDRESS[611] == ADDRESS[612]+2204);
    assert(ADDRESS[623] == ADDRESS[611]+5364 && ADDRESS[623]+2096 == sizeof(scsp));
#else
    assert(copies == 4 && NEXT == pos && pos == 39714 && CAP == 216016 && !slots[5].size);
    assert(ADDRESS[623] == BASE+CAP && ADDRESS[623]+2096 == sizeof(scsp));
#endif
    for (i = 0; i < sizeof(scsp); ++i) {
#ifdef M16_PIN_PAIR
        U expected = i < BASE ? 0 : i < BASE+9304 ? 1 : i < BASE+20856 ? 2 :
                     i < BASE+NEXT ? 3 : i < ADDRESS[612] ? 0 : i < ADDRESS[612]+1716 ? 1 :
                     i < ADDRESS[611] ? 2 : i < ADDRESS[623] ? 1 : 2;
#else
        U expected = i < BASE ? 0 : i < BASE+14668 ? 1 : i < BASE+26220 ? 2 :
                     i < BASE+NEXT ? 3 : i < ADDRESS[623] ? 0 : 2;
#endif
        assert(scsp[i] == expected);
    }
    return 0;
}
