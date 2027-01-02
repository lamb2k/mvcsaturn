/* Compile with MVC_STREAM_LEAD=0 and =1. Synthetic byte pattern only. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#ifdef NDEBUG
#error Assertions required
#endif
#ifdef _MSC_VER
#define __attribute__(x)
#endif
/* The SH-2 section padding directive has no use on the host. */
#define __asm__(...)
#ifndef MVC_STREAM_LEAD
#define MVC_STREAM_LEAD 0
#endif
#define MVC_AUDIO_TEST_DEMAND
#define MVC_AUDIO_STREAM 1
#define MVC_AUDIO_NW 1
#define MVC_STREAM_HANDOFF 1
#define MVC_STR_COMMIT 1
#define STR_STEPF 10u
#define STR_REFILL 20480UL
#include "../../../maker/link12/src/speed/audio/mvc_audio_m7.c"

static u8 area[MVC_AUDIO_BOUNCE];
static long file_size, cursor, requested, short_read;
static int bad_magic, fail_seek, seeks, closed, small_end, batches;
static const unsigned flags = MVC_SVC_SLAVEIDLE | MVC_SVC_IDLE | MVC_SVC_FIGHT;

static long open_test(const char *name)
{
    assert(!strcmp(name, str_id == 45 ? "MUS2D.BIN" : "MUS12.BIN"));
    cursor = 0;
    return file_size;
}
static u8 pattern(long offset)
{
    return (u8)(offset * 37 + (offset >> 11));
}
static long read_test(void *dst, long count)
{
    long i, n = count * 2048;
    u8 *p = dst;
    assert(dst == area && count > 0 && n <= (long)bounce_bytes);
    if (!cursor) {
        requested = count;
        memset(p, 0, 2048);
        if (!bad_magic) memcpy(p, "MUS1", 4);
        p[6] = 62; p[7] = 128;
        if (small_end) p[22] = 8;
        else p[21] = 1;
        if (short_read) n = short_read;
    }
    for (i = cursor ? 0 : 2048; i < n; i++)
        p[i] = pattern((cursor - 1) * 2048 + i);
    cursor += count;
    return n;
}
static long seek_test(long sector)
{
    seeks++;
    cursor = sector;
    return fail_seek ? -1 : 0;
}
static void close_test(void) { closed++; }
static long begin_test(void *dst, long count)
{
    assert(cursor == 1 + (long)str_fpos / 2048);
    assert(count == (batches ? 2 : 10));
    batches++;
    assert(read_test(dst, count) == count * 2048);
    return 0;
}
static long poll_test(void) { return 1; }
static void stop_test(void) { assert(0); }
static const MvcAudioDisc disc = {
    open_test, read_test, seek_test, close_test, NULL, begin_test, poll_test, stop_test
};

static void reset_test(void)
{
    memset(test_ram, 0, sizeof test_ram);
    memset(test_slots, 0, sizeof test_slots);
    memset((void *)mvc_audio_sstat, 0, sizeof mvc_audio_sstat);
    memset(area, 0xa5, sizeof area);
    bounce = area; bounce_bytes = sizeof area;
    file_size = 65536 + 2048;
    cursor = requested = short_read = 0;
    bad_magic = fail_seek = seeks = closed = small_end = batches = 0;
    begun = 0;
    mvc_audio_vb = 100;
    str_last_step = str_fpos = str_wtot = 0;
    str_id = 45;
    str_on = str_open = str_pend = cd_audio = 0;
}
static void check_fill(int lead)
{
    long i;
    assert(bounce == area && str_on == 1 && str_open && !mvc_audio_sstat[21]);
    assert(str_wtot == (lead ? 4096u : 0u) && str_fpos == str_wtot);
    while (str_wtot < STR_PRE) {
        assert(!mvc_audio_sstat[21] && str_on == 1 && batches < 2);
        mvc_audio_vb += 3;
        assert(!str_step(&disc, flags) && str_pend);
        mvc_audio_vb++;
        assert(str_step(&disc, flags) && !str_pend);
    }
    assert(str_on == 2 && mvc_audio_sstat[21] == 1 && mvc_audio_sstat[3] == 12);
    assert(batches == (lead ? 1 : 2) && cursor == 13 && !closed);
    assert(str_wtot == STR_PRE && str_fpos == STR_PRE && bounce == area);
    for (i = 0; i < (long)STR_PRE; i += 2)
        assert(test_ram[(STR_LIMIT + i) / 2] == (pattern(i) << 8 | pattern(i + 1)));
}
int main(void)
{
    reset_test();
    assert(!str_step(&disc, flags & ~MVC_SVC_FIGHT) && !requested);
    assert(str_step(&disc, flags) && requested == (MVC_STREAM_LEAD ? 3 : 1));
    check_fill(MVC_STREAM_LEAD);

    /* Reopen after another loader takes the handle before the first refill. */
    reset_test();
    assert(str_step(&disc, flags));
    str_release(&disc);
    assert(!str_open && closed == 1 && !str_pend);
    mvc_audio_vb += 3;
    assert(!str_step(&disc, flags) && str_pend && seeks == 1);
    assert(cursor == (MVC_STREAM_LEAD ? 13 : 11));
    mvc_audio_vb++;
    assert(str_step(&disc, flags) && !str_pend);
    assert(str_wtot == (MVC_STREAM_LEAD ? STR_PRE : 20480u));

    reset_test(); str_id = 0x12;
    assert(str_step(&disc, flags) && requested == 1);
    check_fill(0);
    reset_test(); file_size = 4096;
    assert(str_step(&disc, flags) && requested == 1);
    reset_test(); bounce_bytes = 2048;
    assert(str_step(&disc, flags) && requested == 1);
    reset_test(); short_read = 1024;
    assert(str_step(&disc, flags) && closed && !str_on && !str_id);
    reset_test(); bad_magic = 1;
    assert(str_step(&disc, flags) && closed && !str_on && !str_id);
#if MVC_STREAM_LEAD
    reset_test(); short_read = 4096;
    assert(str_step(&disc, flags) && seeks == 1 && cursor == 1);
    check_fill(0);
    reset_test(); small_end = 1;
    assert(str_step(&disc, flags) && seeks == 1 && cursor == 1 && !str_wtot);
    reset_test(); short_read = 4096; fail_seek = 1;
    assert(str_step(&disc, flags) && closed && !str_on && !str_id);
#endif
    printf("stream startup passed, MVC_STREAM_LEAD=%d\n", MVC_STREAM_LEAD);
    return 0;
}
