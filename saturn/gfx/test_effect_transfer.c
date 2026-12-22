#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "effect_transfer.h"
#include "effect_names.h"
#ifdef MVC_TEST_CACHE
#include "effect_cache.h"
#ifdef MVC_TEST_QUEUE
#include "effect_queue.h"
static MvcFxQueue queue;
static MvcFxScratch temp;
#ifdef MVC_TEST_VIEW
#include "effect_view.h"
static uint16_t native[262*5], dense[MVC_FX_CODES*4];
static uint8_t present[MVC_FX_CODES/8];
static uint32_t shadow[4096];
static MvcFxTable table = {native,dense,present,262};
#endif
#endif
#endif
#ifdef NDEBUG
#error assertions are required
#endif

static uint32_t vram[0x80000 / 4], expected[0x80000 / 4];
static uint32_t art[MVC_FX_DYNAMIC*32], backup[MVC_FX_STATIC*32];
static uint16_t index_map[MVC_FX_STATIC];
static uint8_t locked[MVC_FX_SLOTS], before[MVC_FX_SLOTS];
static MvcFxCopy plan[MVC_FX_SLOTS];
static MvcFxPool pool = {art, backup, index_map, MVC_FX_DYNAMIC, MVC_FX_STATIC};

static unsigned get(void)
{
    unsigned x;
    assert(scanf("%u", &x) == 1);
    return x;
}
static void reject(unsigned budget)
{
    memcpy(before, locked, sizeof locked);
    assert(!mvc_fx_transfer(vram, &pool, locked, plan, 2, budget));
    assert(!memcmp(before, locked, sizeof locked));
    assert(!memcmp(vram, expected, sizeof vram));
}
static void check(void)
{
    plan[0] = (MvcFxCopy){908, 0};
    plan[1] = (MvcFxCopy){909, 1};
    reject(1);
    locked[909] = 3;
    reject(2);
    locked[909] = 0;
    plan[1].slot = 908;
    reject(2);
    plan[1].slot = 964;
    reject(2);
    plan[1] = (MvcFxCopy){0, MVC_FX_DYNAMIC};
    reject(2);
    plan[1].source = 0x8001;
    reject(2);
    plan[1].source = 0x8000;
    index_map[0] = 0xffff;
    reject(2);
    index_map[0] = 0;
    pool.backup_index = NULL;
    pool.backup_count--;
    reject(2);
    pool.backup_count++;
    pool.backup_index = index_map;
}

#ifdef MVC_TEST_CACHE
static MvcFxCache cache, snapshot;
static MvcFxWork work;
static uint16_t need[MVC_FX_SLOTS];

static void deny(unsigned n, unsigned budget)
{
    snapshot = cache;
    memcpy(before, locked, sizeof locked);
    assert(mvc_fx_load(&cache, &work, vram, &pool, locked, need, n, 1, budget) == -1);
    assert(!memcmp(&snapshot, &cache, sizeof cache));
    assert(!memcmp(before, locked, sizeof locked));
    assert(!memcmp(vram, expected, sizeof vram));
}
#ifdef MVC_TEST_QUEUE
static void retry_check(void)
{
    /* Synthetic occupancy from the Stage 5 refusal. The 23 resident
     * requests and 289 new patterns are disjoint from both prior views. */
    static MvcFxQueue history;
    history.first = 2638;
    history.applied = 2640;
    history.published = 2641;
    for (unsigned i = 0; i < 707; ++i)
        history.last[i] = i < 312 ? 2640 : 2641;
    for (unsigned i = 0; i < 289; ++i) need[i] = (uint16_t)i;
    for (unsigned i = 0; i < 23; ++i) need[289+i] = (uint16_t)(0x8000u | (707+i));
    mvc_fx_init(&cache);
    assert(mvc_fx_guard(&history,2642,2640,0,locked)==1);
    deny(312,289);
    assert(mvc_fx_guard(&history,2642,2641,0,locked)==1);
    assert(mvc_fx_load(&cache,&work,vram,&pool,locked,need,312,1,289)==289);
    for (unsigned i = 312; i < 730; ++i) {
        assert(cache.owner[i] == (0x8000u | i));
        assert(!memcmp(vram+8*mvc_fx_character(i),backup+32*i,128));
    }
    for (unsigned i = 0; i < 289; ++i) {
        unsigned slot = cache.where[i];
        assert(slot < MVC_FX_SLOTS && cache.owner[slot] == i);
        assert(!memcmp(vram+8*mvc_fx_character(slot),art+32*i,128));
    }
    memset(locked,0,sizeof locked);
    memcpy(vram,expected,sizeof vram);
}
#endif
static void cache_check(void)
{
    mvc_fx_init(&cache);
    need[0] = 0;
    need[1] = 1;
    deny(2, 1);
    need[1] = MVC_FX_DYNAMIC;
    deny(2, 2);
    memset(locked, 1, sizeof locked);
    deny(1, 1);
    locked[0] = 0;
    index_map[0] = 0xffff;
    deny(1, 1);
    index_map[0] = 0;
    need[1] = 0x8000;
    deny(2, 2);
    memset(locked, 0, sizeof locked);
    cache.owner[0] = 1;
    cache.where[1] = 0;
    locked[0] = 2;
    deny(2, 2);
    locked[0] = 0;
    need[0] = 1;
    deny(2, 2);
    need[0] = 0x8000;
    need[1] = 1;
    deny(2, 2);
    mvc_fx_init(&cache);
    need[0] = need[1] = 0;
    assert(mvc_fx_load(&cache,&work,vram,&pool,locked,need,2,1,1)==1);
    assert(cache.where[0]==908 && cache.owner[908]==0);
    /* Wrap at the end of the empty tail, then revisit a released slot. */
    cache.hand[0] = MVC_FX_SLOTS - 1;
    locked[909] = 1;
    need[0] = 1;
    need[1] = 2;
    assert(mvc_fx_load(&cache,&work,vram,&pool,locked,need,2,1,2)==2);
    assert(cache.where[1]==963 && cache.where[2]==910);
    locked[909] = 0;
    memset(locked+911,1,MVC_FX_SLOTS-911);
    need[0] = 3;
    assert(mvc_fx_load(&cache,&work,vram,&pool,locked,need,1,1,1)==1);
    assert(cache.where[3]==909);
    memset(locked,0,sizeof locked);
    memcpy(vram, expected, sizeof vram);
    mvc_fx_init(&cache);
}
#endif

int main(void)
{
    memset(vram, 0xa5, sizeof vram);
    memset(expected, 0xa5, sizeof expected);
    unsigned steps = get(), total = 0, peak = 0, refs = 0, restores = 0;
#ifdef MVC_TEST_CACHE
    unsigned shared = get();
#endif
    assert(steps && steps < 2000);
    for (unsigned i = 0; i < MVC_FX_SLOTS; ++i) {
        unsigned ch = get();
        assert(ch == mvc_fx_character(i));
        if (i >= MVC_FX_STATIC) continue;
        index_map[i] = (uint16_t)i;
        for (unsigned j = 0; j < 32; ++j)
            expected[8*ch+j] = vram[8*ch+j] = backup[32*i+j] = get();
    }
    for (unsigned i = 0; i < MVC_FX_DYNAMIC; ++i)
        for (unsigned j = 0; j < 32; ++j) art[32*i+j] = get();
    check();
#ifdef MVC_TEST_CACHE
#ifdef MVC_TEST_QUEUE
    retry_check();
#endif
    cache_check();
    pool.backup_index = NULL;
    fprintf(stderr, "cache %zu workspace %zu\n", sizeof cache, sizeof work);
#ifdef MVC_TEST_QUEUE
    fprintf(stderr, "queue %zu scratch %zu\n", sizeof queue, sizeof temp);
    assert(sizeof art + MVC_FX_CODES*8 + MVC_FX_CODES/8 + 32 +
           sizeof backup + 8192 + sizeof cache + sizeof queue +
           sizeof temp + sizeof(MvcEffectNames) <= 104*4096);
#ifdef MVC_TEST_VIEW
    for (unsigned j=0; j<MVC_FX_CODES*4; ++j) dense[j]=(uint16_t)get();
    for (unsigned j=0; j<sizeof present; ++j) present[j]=(uint8_t)get();
    assert(get()==262);
    for (unsigned j=0; j<262*5; ++j) native[j]=(uint16_t)get();
    unsigned unused;
    for (unsigned j=0; j<MVC_FX_CODES; ++j) {
        unsigned code = j < 16 ? 2304+j : 3920+j-16;
        const uint16_t *words = mvc_fx_words(&table,code,&unused);
        if (present[j/8] & (1u << (j%8))) assert(words==dense+4*j && unused);
        else assert(!words || !unused);
    }
    for (unsigned j=0; j<262; ++j) {
        assert(mvc_fx_words(&table,native[j*5],&unused)==native+5*j+1 && !unused);
    }
    memset(shadow,0xff,sizeof shadow);
    assert(mvc_fx_view(&temp,&table,shadow,0,0,&unused)==-1);
#endif
    unsigned fixed = get(), warm = get();
    while (fixed--) {
        unsigned slot = get();
        assert(slot < MVC_FX_STATIC);
        queue.retain[slot] = MVC_FX_FIXED;
    }
    while (warm--) {
        unsigned serial = get(), applied = get(), len = get();
        assert(len <= 469 && !mvc_fx_guard(&queue,serial,applied,0,locked));
        for (unsigned j = 0; j < len; ++j) {
            unsigned slot = get();
            assert(slot < MVC_FX_STATIC);
            need[j] = (uint16_t)(slot | 0x8000u);
        }
        mvc_fx_record(&queue,&cache,serial,applied,0,need,len);
    }
    assert(mvc_fx_guard(&queue,queue.published+2,queue.applied,0,locked) < 0);
    assert(mvc_fx_guard(&queue,queue.published,queue.published+1,0,locked) < 0);
#endif
#endif
    for (unsigned i = 0; i < steps; ++i) {
        unsigned pins = get(), count = get(), names = get();
        assert(pins <= MVC_FX_SLOTS && count <= 289 && names <= 468);
        memset(locked, 0, sizeof locked);
        while (pins--) {
            unsigned slot = get();
            assert(slot < MVC_FX_SLOTS && !locked[slot]);
            locked[slot] = 1;
        }
        memcpy(before, locked, sizeof locked);
#ifdef MVC_TEST_CACHE
        unsigned len = get();
        assert(len <= MVC_FX_SLOTS);
        for (unsigned j = 0; j < len; ++j) need[j] = (uint16_t)get();
#ifdef MVC_TEST_QUEUE
        unsigned serial = get(), applied = get(), ordinary = get();
        assert(len <= 469);
#ifdef MVC_TEST_VIEW
        unsigned x=get(), y=get(), observed=0;
        memset(shadow,0xff,sizeof shadow);
        for (unsigned row=0; row<9; ++row)
            for (unsigned col=0; col<13; ++col) {
                unsigned r=(row+y)%64, c=(col+x)%64;
                shadow[(r/8)*512+c*8+r%8]=get();
            }
        int found=mvc_fx_view(&temp,&table,shadow,x,y,&observed);
        assert(found==(int)len && observed==ordinary);
        assert(!memcmp(temp.load.need,need,len*sizeof(need[0])));
        ordinary=observed;
#else
        memcpy(temp.load.need,need,len*sizeof(need[0]));
#endif
        assert(mvc_fx_guard(&queue,serial,applied,ordinary,temp.load.locked)==1);
        assert(!memcmp(before,temp.load.locked,sizeof before));
        int result = mvc_fx_load(&cache,&temp.load.work,vram,&pool,temp.load.locked,
                                 temp.load.need,len,shared,289);
        assert(result == (int)count);
        assert(!memcmp(before,temp.load.locked,sizeof before));
        work = temp.load.work;
        mvc_fx_record(&queue,&cache,serial,applied,ordinary,temp.load.need,len);
        {
            static MvcFxQueue again, recorded;
            again = recorded = queue;
            assert(!mvc_fx_repeat(&again,&cache,serial+1,serial-1,temp.load.need,len));
            assert(!mvc_fx_repeat(&again,&cache,serial+2,serial,temp.load.need,len));
            assert(!mvc_fx_repeat(&again,&cache,serial+1,serial,temp.load.need,0));
            assert(!memcmp(&again,&queue,sizeof again));
            assert(mvc_fx_repeat(&again,&cache,serial+1,serial,temp.load.need,len));
            mvc_fx_record(&recorded,&cache,serial+1,serial,ordinary,temp.load.need,len);
            assert(!memcmp(&again,&recorded,sizeof again));
        }
        memset(temp.pairs,0xa5,sizeof temp.pairs);
#else
        int result = mvc_fx_load(&cache,&work,vram,&pool,locked,need,len,shared,289);
#endif
        assert(result == (int)count);
        for (unsigned j = 0; j < len; ++j) {
            unsigned k = need[j], slot = k & 0x8000u ? k & 32767u : cache.where[k];
            assert(slot < MVC_FX_SLOTS && cache.owner[slot] == k);
            assert(!memcmp(vram + 8*mvc_fx_character(slot),
                           k & 0x8000u ? backup+32*slot : art+32*k, 128));
        }
        for (unsigned j = 0; j < MVC_FX_DYNAMIC; ++j)
            assert(cache.where[j] == MVC_FX_EMPTY ||
                   (cache.where[j] < MVC_FX_SLOTS && cache.owner[cache.where[j]] == j));
#endif
        for (unsigned j = 0; j < count; ++j) {
            unsigned slot = get(), src = get(), ch = get();
            assert(slot < MVC_FX_SLOTS && ch == mvc_fx_character(slot));
            assert(src < MVC_FX_DYNAMIC || (slot < MVC_FX_STATIC && src == (slot | 0x8000u)));
            plan[j] = (MvcFxCopy){(uint16_t)slot, (uint16_t)src};
            if (src & 0x8000u) ++restores;
            memcpy(expected+8*ch, src & 0x8000u ? backup+32*slot : art+32*src, 128);
        }
#ifdef MVC_TEST_CACHE
        assert(!memcmp(plan, work.copies, count*sizeof(plan[0])));
#else
        assert(mvc_fx_transfer(vram, &pool, locked, plan, count, 289));
#endif
        assert(!memcmp(locked, before, sizeof locked));
        assert(!memcmp(vram, expected, sizeof vram));
        for (unsigned j = 0; j < names; ++j) {
            unsigned slot = get(), word = get(), attr = get(), bank = get();
            unsigned name = get(), src = get();
            assert(slot < MVC_FX_SLOTS && bank < 128 && word < 65536);
            assert(name == mvc_effect_name((uint16_t)mvc_fx_character(slot),
                                           (uint16_t)word, attr, bank));
            assert(src < MVC_FX_DYNAMIC || (slot < MVC_FX_STATIC && src == (slot | 0x8000u)));
            assert(!memcmp(vram + 8*(name & 65535u), src & 0x8000u ? backup+32*slot : art+32*src, 128));
        }
        refs += names;
        total += count;
        if (peak < count) peak = count;
    }
    unsigned surplus;
    assert(scanf("%u", &surplus) == EOF && !ferror(stdin));
    printf("steps %u copies %u peak %u restores %u names %u\n", steps,total,peak,restores,refs);
    return 0;
}

