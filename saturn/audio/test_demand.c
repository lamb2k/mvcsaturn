/* HOST regression for step_demand. In a VS developer terminal, from scratch:
 * cl /std:c11 /TC path/to/saturn/audio/test_demand.c && test_demand.exe
 * Fake only the hardware aliases and GFS. No game data needed. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#ifdef NDEBUG
#error This test requires assertions
#endif
#ifdef _MSC_VER
#define __attribute__(x)
#endif
#define MVC_AUDIO_TEST_DEMAND
/* Add /DMVC_TEST_STREAM for the stopped-track regression. The default
 * driver reproduces the collision. Add /DMVC_STREAM_HANDOFF=1 for the fix. */
#ifdef MVC_TEST_STREAM
#define MVC_AUDIO_STREAM
#define MVC_AUDIO_NW
#endif
#include "mvc_audio.c"

#ifdef MVC_TEST_STREAM
static int handle, ready, stopped, polls, busy_polls;
static u8 buffer[2048];

static long open_track(const char *name)
{
    assert(!strcmp(name, "MUS14.BIN"));
    if (handle) return -1;
    handle = 1;
    return 4096;
}
static long read_header(void *dst, long n)
{
    assert(handle && n == 1);
    memset(dst, 0, 2048);
    memcpy(dst, "MUS1", 4);
    return 2048;
}
static void close_track(void) { assert(handle); handle = 0; }
static long poll_read(void) { assert(handle); return ++polls <= busy_polls ? 0 : ready; }
static void stop_read(void) { assert(handle); stopped++; }
static const MvcAudioDisc disc = {
    open_track, read_header, NULL, close_track, NULL, NULL, poll_read, stop_read
};

/* Negative control. An external disc owner bypasses the queued-clip
 * scheduler. Keep this observation separate from the clip collision test. */
static void test_external_release(int result, int delay, int replace)
{
    u32 drops = mvc_audio_sstat[23], reads = mvc_audio_stats.reads;
    u32 steps = mvc_audio_sstat[2];
    str_on = 2; str_id = 20; str_open = str_pend = handle = 1;
    str_end = 65536; str_wtot = str_fpos = 8192;
    str_pend_n = sizeof(buffer); str_pend_secs = 1;
    ready = result; busy_polls = delay; polls = stopped = 0;
    if (replace) assert(music_start(21));
    memset(buffer, 0x5a, sizeof(buffer));
    test_ram[(STR_LIMIT + 8192) / 2] = 0;
    mvc_audio_release(&disc);
    assert(polls == delay + 1 && stopped == (result < 0));
    assert(!handle && !str_pend && !str_open);
    assert(str_id == (replace ? 21 : 20) && str_on == (replace ? 0 : 2));
    /* Give the shared buffer to a new owner and release again. */
    memset(buffer, 0xa5, sizeof(buffer));
    mvc_audio_release(&disc);
    assert(polls == delay + 1 && stopped == (result < 0));
    assert(str_wtot == 8192 && str_fpos == 8192);
    assert(mvc_audio_stats.reads == reads && mvc_audio_sstat[2] == steps);
    assert(mvc_audio_sstat[23] == drops + 1);
    assert(test_ram[(STR_LIMIT + 8192) / 2] == 0);
    busy_polls = 0;
}

#if defined(MVC_AUDIO_YIELD_REFILL) && MVC_AUDIO_YIELD_REFILL
static void test_refill(unsigned flags, int result)
{
    u32 steps = mvc_audio_sstat[2], sectors = mvc_audio_sstat[3];
    u32 reads = mvc_audio_stats.reads, drops = mvc_audio_sstat[23];
    str_on = 2; str_id = 20; str_open = str_pend = handle = 1;
    str_end = 65536; str_wtot = str_fpos = 8192;
    str_pend_n = sizeof(buffer); str_pend_secs = 1; str_pend_vb = VB;
    str_vb0 = VB; str_rate = 16000;
    ready = polls = stopped = 0;
    S->req[0] = 135;
    memset(buffer, 0x5a, sizeof(buffer));
    test_ram[(STR_LIMIT + 8192) / 2] = 0;
    mvc_audio_service(&disc, flags & ~MVC_SVC_SLAVEIDLE);
    mvc_audio_service(&disc, flags & ~MVC_SVC_IDLE);
    mvc_audio_service(&disc, flags & ~MVC_SVC_DISC);
    assert(!polls && handle && str_pend && S->req[0] == 135);
    assert(!mvc_audio_service(&disc, flags));
    assert(polls == 1 && handle && str_pend && mvc_audio_more);
    assert(S->req[0] == 135 && mvc_audio_stats.reads == reads);
    ready = result;
    assert(mvc_audio_service(&disc, flags));
    assert(polls == 2 && !str_pend && mvc_audio_more && S->req[0] == 135);
    assert(!S->clip_addr[135] && mvc_audio_sstat[23] == drops);
    assert(stopped == (result < 0) && handle == (result > 0));
    assert(mvc_audio_stats.reads == reads + (result > 0));
    assert(mvc_audio_sstat[2] == steps + (result > 0));
    assert(mvc_audio_sstat[3] == sectors + (result > 0));
    assert(str_wtot == 8192 + (result > 0 ? sizeof(buffer) : 0));
    assert(test_ram[(STR_LIMIT + 8192) / 2] == (result > 0 ? 0x5a5a : 0));
    S->req[0] = NOCLIP;
}
#endif

int main(void)
{
    unsigned flags = MVC_SVC_DISC | MVC_SVC_FIGHT | MVC_SVC_SLAVEIDLE | MVC_SVC_IDLE;
    int i;
    for (i = 0; i < MAX_REQ; ++i) S->req[i] = NOCLIP;
    S->tab_ready = bound_s = 1;
    mvc_audio_music_block = 2;
    last_frame = VB = 100;
    bounce = buffer;
    str_on = 2; str_id = 25; str_open = handle = 1;
    S->mus[0] = MUS_STOP; S->mus_w = 1;
    mvc_audio_service(&disc, 0);
    assert(!str_on && !str_id && handle);
#if defined(MVC_STREAM_HANDOFF) && MVC_STREAM_HANDOFF
    assert(mvc_audio_more);
    mvc_audio_service(&disc, flags);
    assert(!handle && !mvc_audio_more);
#endif
    S->mus[1] = 20; S->mus_w = 2;
    mvc_audio_service(&disc, flags);
#if defined(MVC_STREAM_HANDOFF) && MVC_STREAM_HANDOFF
    assert(str_on == 1 && str_id == 20 && handle && !mvc_audio_sstat[18]);
    for (i = 1; i >= -1; i -= 2) {
        ready = polls = stopped = 0;
        str_on = 2; str_id = 25; str_pend = 1; str_last_step = VB - STR_GAP;
        assert(music_start(20));
        mvc_audio_service(&disc, flags & ~MVC_SVC_IDLE);
        assert(handle && !polls);
        mvc_audio_service(&disc, flags);
        assert(handle && polls == 1 && str_pend && mvc_audio_more);
        ready = i;
        mvc_audio_service(&disc, flags);
        assert(!handle && polls == 2 && !str_pend && stopped == (i < 0));
        assert(!mvc_audio_sstat[2] && mvc_audio_sstat[18] == (unsigned)(i < 0));
        mvc_audio_service(&disc, flags);
        assert(str_on == 1 && str_id == 20 && handle);
    }
    puts("PASS stream switch, idle scheduling and pending reads");
#else
    assert(!str_id && !str_on && handle && mvc_audio_sstat[18] == 1);
    puts("PASS reproduced old handle conflict");
#endif
#if defined(MVC_AUDIO_YIELD_REFILL) && MVC_AUDIO_YIELD_REFILL
    test_refill(flags, 1);
    test_refill(flags, -1);
    puts("PASS pending music and clip collision");
#endif
    test_external_release(1, 0, 0);
    test_external_release(1, 3, 0);
    puts("OBSERVED external release discarded immediate and delayed completions");
    test_external_release(-1, 2, 0);
    test_external_release(1, 2, 1);
    puts("PASS failed and superseded reads, buffer reuse and repeated release");
    return 0;
}
#else

static u8 scratch[MVC_AUDIO_BOUNCE];
static Clip clip;
static File file;
static long cursor, file_size, closed, cut;

static long open_file(const char *name)
{
    assert(!strcmp(name, "SND22.BIN"));
    return file_size;
}
static long seek_file(long sector) { cursor = sector * 2048; return 0; }
static void close_file(void) { closed++; }
static long read_file(void *dst, long sectors)
{
    long count = file_size - cursor, i;
    if (cut < 0) return -1;
    if (count > sectors * 2048) count = sectors * 2048;
    else count -= cut;
    assert(count >= 0 && count <= (long)bounce_bytes);
    for (i = 0; i < count; i++) ((u8 *)dst)[i] = (u8)(cursor + i);
    cursor += count;
    return count;
}

static void check(unsigned start, unsigned size, long length, long short_by,
                  unsigned capacity, int expected)
{
    const MvcAudioDisc disc = {open_file, read_file, seek_file, close_file, 0};
    unsigned i;
    memset(&snd_sh, 0, sizeof(snd_sh));
    memset(cache_ent, 0, sizeof(cache_ent));
    memset(test_ram, 0xdd, sizeof(test_ram));
    memset(scratch, 0xa5, sizeof(scratch));
    for (i = 0; i < MAX_REQ; i++) S->req[i] = NOCLIP;
    S->req[0] = 0;
    begun = 1; /* Skip the hardware CD pause. */
    cache_next = 0;
    closed = 0;
    cut = short_by;
    file_size = length;
    bounce = scratch;
    bounce_bytes = capacity;
    clip_table = &clip;
    file_table = &file;
    memcpy(file.name, "SND22", 5);
    clip.samples[0] = (u8)(size >> 8);
    clip.samples[1] = (u8)size;
    for (i = 0; i < sizeof(clip.offset); i++) clip.offset[sizeof(clip.offset) - 1 - i] = (u8)(start >> (i * 8));

    assert(step_demand(&disc) == 1);
    assert(closed == 1 && S->req[0] == NOCLIP);
    assert((S->clip_addr[0] != 0) == expected);
    if (!expected) {
        assert(!cache_ent[0].size);
        return;
    }
    for (i = 0; i < size; i++) {
        u16 word = test_ram[(S->clip_addr[0] + i) / 2];
        assert((u8)(i % 2 ? word : word >> 8) == (u8)(start + i));
    }
    assert(test_ram[(S->clip_addr[0] + size + 1) / 2] == 0xdddd);
}

int main(void)
{
    /* Last clip ends one byte before EOF. A missing pad byte is harmless. */
    check(118874, 16379, 135254, 0, 20480, 1);
    check(118874, 16379, 135254, 1, 4096, 1);
    check(118874, 16379, 135254, 2, 4096, 0);
    check(118874, 16379, 135254, -1, 20480, 0);
    check(170, 1878, 2048, 0, 2048, 1);
    check(170, 1878, 2048, 1, 2048, 0);
    check(0, 4096, 4096, 0, 2048, 1);
    check(0, 4096, 4096, 1, 2048, 0);
    puts("PASS demand reads, partial sectors, truncation and errors");
    return 0;
}
#endif
