/* Synthetic fixed-slot tests. Compile for 32-bit pointers, with assertions. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
typedef uint16_t u16;
typedef unsigned char u8;
typedef char require_32_bit_pointers[sizeof(void *) == sizeof(u32) ? 1 : -1];

#define SH_HOST
#define MVC_BOSS_GIVE 1
#define MVC_PART_ROOM 1
#define __attribute__(x)
#define LIVE16(a) (a)
#define SH_ADDR(a) ((volatile u32 *)(a))
#define FIGHT_BYTE mode
#define UNCACHED(x) (x)
static u32 mode, keep_seen[16], keep_ctr[8], sh_base[4], ovl_sbase[4];
static u16 sat_ovl_res[4], mvc_ovl_gneed16[240];
static const u32 sh_size[4] = {53248, 43792, 42992, 40544};
static u32 slots[4][15000], expected[4][15000], sample[9302];
static unsigned published, reject, expected_length;

static u32 keep_copy(volatile u32 *out, const volatile u32 *in, u32 n) {
    u32 sum = 0;
    assert(n);
    while (n--) {
        u32 word = *in++;
        *out++ = word;
        sum = ((sum << 1) | (sum >> 31)) + word;
    }
    return sum;
}
static u32 ovl_fix(u32 destination, u32 length, u32 delta) {
    assert(destination == sh_base[2] && length == expected_length && !delta);
    if (reject) return 0;
    published++;
    return 1;
}
#include "slot_copy.h"

static void reset(void) {
    memset(keep_seen, 0, sizeof keep_seen);
    memset(keep_ctr, 0, sizeof keep_ctr);
    memset(slots, 0x55, sizeof slots);
    for (unsigned i = 0; i < 4; ++i)
        sh_base[i] = ovl_sbase[i] = (u32)slots[i];
    sat_ovl_res[0] = 6;
    sat_ovl_res[1] = 1;
    sat_ovl_res[2] = 65535;
    sat_ovl_res[3] = 19;
    mvc_ovl_gneed16[6] = 42992 / 16;
    mvc_ovl_gneed16[1] = 21744 / 16;
    mvc_ovl_gneed16[19] = 32992 / 16;
    for (unsigned i = 0; i < sizeof sample / 4; ++i)
        sample[i] = 0xacf01234u * i + 13;
    memcpy(slots[2], sample, sizeof sample);
    memcpy(expected, slots, sizeof slots);
    mode = 8;
    expected_length = sizeof sample;
    published = reject = 0;
}
static void save(void) {
    assert(!shadow(161, sh_base[2], sizeof sample, 1));
}
static u32 get(void) {
    return shadow(161, sh_base[2], sh_size[2], 0);
}
static void replace_first_copy(void) {
    reset();
    expected_length = 20340;
    assert(!shadow(233, sh_base[2], expected_length, 1));
    assert(SH_ID == 234 && SH_BYTES == expected_length);
    memcpy(expected[0] + 42992 / 4, sample, 10256);
    memcpy(expected[1] + 21744 / 4, sample + 10256 / 4, expected_length - 10256);
    assert(!memcmp(slots, expected, sizeof slots));
    /* A refused replacement must preserve the old copy and its metadata. */
    sat_ovl_res[3] = 65535;
    save();
    assert(SH_ID == 234 && !memcmp(slots, expected, sizeof slots));
    sat_ovl_res[3] = 19;
    memset(slots[2], 0, expected_length);
    assert(shadow(233, sh_base[2], sh_size[2], 0));
    assert(!memcmp(slots, expected, sizeof slots));
    expected_length = sizeof sample;
    slots[2][0] ^= 1;
    save();
    assert(SH_ID == 162 && !shadow(233, sh_base[2], sh_size[2], 0));
    memset(slots[2], 0, sizeof sample);
    assert(get() && published == 2 && slots[2][0] == (sample[0] ^ 1));
    assert(!memcmp(slots[2] + 1, sample + 1, sizeof sample - 4));
}
int main(void) {
    replace_first_copy();
    reset();
    save();
    assert(SH_ID == 162 && SH_BYTES == sizeof sample);
    memcpy(expected[0] + 42992 / 4, sample, 10256);
    memcpy(expected[1] + 21744 / 4, sample + 10256 / 4, 22048);
    memcpy(expected[3] + 32992 / 4, sample + 32304 / 4, 4904);
    assert(!memcmp(slots, expected, sizeof slots));
    for (unsigned i = 0; i < 9; ++i) {
        memset(slots[2], 0, sizeof sample);
        assert(get() && !memcmp(slots, expected, sizeof slots));
    }
    assert(published == 9 && keep_ctr[0] == 9);
    assert(!shadow(161, sh_base[2], sizeof sample - 1, 0));
    assert(!shadow(161, sh_base[1], sh_size[1], 0));
    assert(!shadow(160, sh_base[2], sh_size[2], 0));
    for (unsigned i = 0; i < 4; ++i) {
        reset();
        save();
        if (i == 0) slots[0][42992 / 4] ^= 1;
        if (i == 1) slots[1][21744 / 4] ^= 1;
        if (i == 2) slots[3][32992 / 4] ^= 1;
        if (i == 3) reject = 1;
        assert(!get() && !published && !SH_ID && keep_ctr[3] == 1);
    }
    for (unsigned i = 0; i < 6; ++i) {
        reset();
        if (i == 0) mode = 7;
        if (i == 1) sat_ovl_res[0] = 240;
        if (i == 2) mvc_ovl_gneed16[6] = 3000;
        if (i == 3) ovl_sbase[0] += 16;
        if (i == 4) mvc_ovl_gneed16[1] = 0;
        if (i == 5) mvc_ovl_gneed16[6] = 4000;
        save();
        assert(!SH_ID && !memcmp(slots, expected, sizeof slots));
    }
    reset();
    save();
    mode = 28;
    assert(!get());
    mode = 8;
    mvc_ovl_gneed16[2] = mvc_ovl_gneed16[1];
    sat_ovl_res[1] = 2;
    assert(!get() && !published);
    puts("Slot copy checks passed");
    return 0;
}
