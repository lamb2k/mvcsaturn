/* Host-only. Compile with a generated pool_fixture.h containing the
 * unchanged pool_run through pool_free_pages from sat_gfx.c. */
#include <assert.h>
#include <string.h>
#include <stdint.h>
#define MVC_FX_ST00 1
#include "effect_queue.h"
typedef unsigned u32;
typedef unsigned char u8;
static u32 pool_n;
static uint16_t pool_pg[704];
static u8 pool_own[704], saved[704];
#include "pool_fixture.h"
#include "effect_lease.h"

static void span(unsigned start, unsigned count)
{
    while (count--) pool_pg[pool_n++] = (uint16_t)start++;
}

int main(void)
{
    MvcSt00Lease l = {0}, other = {0};
    assert(360064+486*128+2*MVC_FX_STATIC <= MVC_ST00_RESIDENT*4096);
    assert(57856+sizeof(MvcFxCache)+sizeof(MvcFxQueue)+sizeof(MvcFxScratch)
           +sizeof(MvcEffectNames)+8 <= MVC_ST00_SETUP*4096);
    span(211,47); span(272,105); span(890,13);
    for (unsigned i = 0; i < pool_n; ++i) {
        pool_own[i] = (u8)(1+i%11);
        memcpy(saved,pool_own,sizeof saved);
        assert(!mvc_st00_reserve(&l) && !l.held);
        assert(!memcmp(saved,pool_own,sizeof saved));
        pool_own[i] = 0;
    }
    assert(mvc_st00_reserve(&l) && l.resident==47 && l.setup==0 && l.io==20);
    assert(pool_free_pages()==31);
    memcpy(saved,pool_own,sizeof saved);
    assert(!mvc_st00_reserve(&l) && !mvc_st00_reserve(&other));
    assert(!mvc_st00_release(&l,1,0) && !memcmp(saved,pool_own,sizeof saved));
    assert(!mvc_st00_release(&l,0,1) && pool_free_pages()==41);
    assert(pool_one(2)==20);
    assert(mvc_st00_release(&l,0,0) && pool_free_pages()==164 && pool_own[20]==2);
    assert(!mvc_st00_release(&l,0,0));
    pool_release(2);
    for (unsigned k=0; k<3; ++k) {
        pool_n=0;
        if (k) span(0,104);
        if (k==2) span(110,20);
        while (pool_n<165) span(150+2*pool_n,1);
        memcpy(saved,pool_own,sizeof saved);
        assert(!mvc_st00_reserve(&l) && !memcmp(saved,pool_own,sizeof saved));
    }
    return 0;
}
