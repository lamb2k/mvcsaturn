/* Exercise the actual match planner on synthetic SCSP metadata. */
#include <assert.h>
#include <string.h>
#include <stdio.h>
#ifdef NDEBUG
#error Assertions required
#endif
#ifdef _MSC_VER
#define __attribute__(x)
#endif
#define MVC_AUDIO_TEST_DEMAND
#define MVC_AUDIO_STREAM
#define MVC_AUDIO_NW
#include "mvc_audio.c"

static void put16(u8 *p, unsigned v) { p[0] = v >> 8; p[1] = v; }
static void check(unsigned valid, unsigned expected, unsigned fighter, unsigned resume)
{
    Clip clips[4] = {0};
    File files[2] = {0};
    u8 order[] = {0,0,0,1,0,2,0,3}, map[] = {1};
    const u8 boot[] = {255,255,255,255}, fight[] = {0,255,255,255};
    const unsigned lengths[] = {31044,30396,31044,fighter};
    const unsigned offsets[] = {0,31044,61440,0};
    unsigned i;
    memset(&snd_sh,0,sizeof snd_sh);
    nplan = 0;
    clip_table = clips; clip_count = 4; file_table = files;
    order_table = order; char_map = map;
    put16(files[0].count,3); put16(files[1].first,3); put16(files[1].count,1);
    for (i = 0; i < 4; i++) {
        put16(clips[i].file,i==3);
        put16(clips[i].samples,lengths[i]);
        put16(clips[i].density,i==3?100:10);
        put16(clips[i].offset+2,offsets[i]);
    }
    match_plan(boot);
    assert(plan[0].prefix==92484);
    plan[0].pos=valid;
    mark_loaded(&plan[0]);
    match_plan(fight);
    assert(plan[0].prefix==expected && plan[0].taken==(expected==61440?2:3));
    assert(plan[0].pos==resume);
    assert(plan[1].prefix==fighter && plan[1].region==RES_BASE+expected);
    assert(cache_base>=plan[1].region+fighter+SLACK_BYTES);
    assert(cache_base+cache_bytes==STR_LIMIT && cache_bytes>=65536);
    assert(S->clip_addr[2]==(resume==92484?RES_BASE+61440:0));
}
int main(void)
{
    check(0,61440,60000,0);
    check(31044,61440,60000,30720);
    check(61440,61440,60000,61440);
    check(92160,61440,60000,61440);
    check(92160,92484,20000,61440);
#if MVC_AUDIO_KEEP_SHARED
    check(92484,92484,60000,92484);
    check(92484,92484,20000,92484);
#else
    check(92484,61440,60000,61440);
    check(92484,92484,20000,92160);
#endif
    puts("PASS shared plan");
    return 0;
}
