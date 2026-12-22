/* Host oracle for the optional dictionary path. Input is generated locally
 * from the private asset pool. Row IDs are big endian on disc. */
#include <stdio.h>
#include <string.h>
#define MVC_FX_ROWS 1
#include "effect_view.h"
#define CHECK(e) do { if (!(e)) return __LINE__; } while (0)
static uint32_t dict[4096*2], raw[MVC_FX_DYNAMIC*32], vram[0x80000/4], backup[MVC_FX_STATIC*32];
static uint16_t ids[16*MVC_FX_DYNAMIC];
static uint8_t locks[MVC_FX_SLOTS];

int main(void)
{
    unsigned rows, packed, total;
    CHECK(scanf("%u %u %u", &rows, &packed, &total)==3 && getchar()=='\n');
    CHECK(rows && rows<=4096 && packed && packed<total && total<=MVC_FX_DYNAMIC);
    CHECK(fread(dict, 8, rows, stdin)==rows);
    for (unsigned i=0; i<16*packed; ++i) {
        int hi=getchar(), lo=getchar();
        CHECK(hi>=0 && lo>=0);
        ids[i]=(uint16_t)((hi<<8)|lo);
    }
    CHECK(fread(raw,128,total-packed,stdin)==total-packed);
    MvcFxPool pool={raw,backup,NULL,total,MVC_FX_STATIC,dict,ids,packed};
    CHECK(mvc_fx_rows_valid(&pool,rows));
    unsigned last=16*packed-1;
    uint16_t saved=ids[last];
    ids[last]=(uint16_t)rows;
    CHECK(!mvc_fx_rows_valid(&pool,rows));
    ids[last]=saved;
    MvcFxCopy plan[2]={{0,0},{1,(uint16_t)packed}};
    locks[1]=1;
    memset(vram,0x55,sizeof vram);
    CHECK(!mvc_fx_transfer(vram,&pool,locks,plan,2,2));
    CHECK(!locks[0] && locks[1] && vram[8*mvc_fx_character(0)]==0x55555555);
    locks[1]=0;
    for (unsigned i=0;i<total;++i) {
        uint32_t expected[32];
        CHECK(fread(expected,128,1,stdin)==1);
        plan[0].slot=(uint16_t)(i%MVC_FX_SLOTS);
        plan[0].source=(uint16_t)i;
        CHECK(mvc_fx_transfer(vram,&pool,locks,plan,1,1));
        CHECK(!locks[plan[0].slot]);
        CHECK(!memcmp(vram+8*mvc_fx_character(plan[0].slot),expected,128));
    }
    CHECK(getchar()==EOF);
    for (unsigned i=0;i<MVC_FX_STATIC;++i) {
        for (unsigned j=0;j<32;++j) backup[32*i+j]=0xfeed0000u+32*i+j;
        plan[0]=(MvcFxCopy){(uint16_t)i,(uint16_t)(0x8000u|i)};
        CHECK(mvc_fx_transfer(vram,&pool,locks,plan,1,1));
        CHECK(!locks[i]);
    }
    for (unsigned i=0;i<MVC_FX_STATIC;++i)
        CHECK(!memcmp(vram+8*mvc_fx_character(i),backup+32*i,128));
    size_t body=rows*8+packed*32+(total-packed)*128+MVC_FX_STATIC*128+
                MVC_FX_CODES*8+MVC_FX_CODES/8+32;
    size_t sum=body+8192+sizeof(MvcFxCache)+sizeof(MvcFxQueue)+
               sizeof(MvcFxScratch)+sizeof(MvcEffectNames);
    printf("patterns %u body %zu with code and state %zu\n",total,body,sum);
    CHECK(sum<=104*4096);
    return 0;
}
