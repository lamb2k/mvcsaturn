#include <stdint.h>
#include <assert.h>
#include <stdio.h>
typedef uint32_t u32;
typedef uint8_t u8;
static int starts, polls, stops, result;
static char buffer[40960];
static long snd_nwbegin(void *p, long n) {
    assert(p == buffer && n == 20);
    ++starts;
    return result;
}
static long snd_nwpoll(void) { ++polls; return result; }
static void snd_nwstop(void) { ++stops; }
#include "overlay_async.h"
int main(void) {
    for (unsigned mask=0; mask<512; mask++) {
        mvc_ovl_async = !(mask & 1);
        assert(mvc_ovl_can_start(10+(mask&2),0x24e8e0+(mask&4),40544+(mask&8),
            38948+(mask&16),mask&32?1:165,185*2048-!!(mask&64),
            8+(mask&128),8+(mask&256)) == !mask);
    }
    result = -1;
    assert(mvc_ovl_step(buffer,20)<0 && !mvc_ovl_pending && !stops);
    for(int finish=-1;finish<=1;finish+=2) {
        result=0;
        assert(!mvc_ovl_step(buffer,20) && mvc_ovl_pending);
        for(int i=0;i<600;i++) assert(!mvc_ovl_step(buffer,20) && mvc_ovl_pending);
        result=finish;
        assert(mvc_ovl_step(buffer,20)==finish && !mvc_ovl_pending);
    }
    assert(starts==3 && polls==1202 && stops==1);
    puts("PASS overlay admission, startup failure, pending, stop and completion");
}
