#include <assert.h>
#include <string.h>
#define CARRY_HOST
#define PACK (&pack)
#define OWNER own
#define PAGE(i) pages[i]
#define KEPT(i) (kept == (i))
#define CACHED entries
#define RELEASE(i) release(i)
#define STEP(i) (fallback++, 5)
#define TAKE(i) block
#define OPEN(p) status
#define TABLE(p) ((void)0)
#define SET(p) ((void)0)
#define FORGET() (++forgot)
#define LOADED() (++loaded)
#define IDLE() idle
static unsigned char own[691];
static unsigned short entries[640];
static unsigned pages[691][1024], kept, loaded, forgot, fallback;
static int idle, status, block;
static void release(unsigned owner)
{
    for (unsigned i=0; i<691; i++) if (own[i]==owner) own[i]=0;
}
#include "carry_pack.c"


int main(void)
{
    assert(sizeof(Pack)==456);
    for (int scenario=0; scenario<11; scenario++) {
        memset(own, 0, sizeof own);
        memset(&pack, 0, sizeof pack);
        memset(pages, 0, sizeof pages);
        idle=1; kept=700; loaded=forgot=fallback=0; block=status=0;
        pack.state=2; pack.reg=1; pack.head=8; pack.body=75;
        entries[0]=5; entries[1]=657*16;
        entries[4]=7; entries[5]=656*16;
        for (unsigned i=0; i<83; i++) {
            own[i]=2;
            if (i>=8) pack.pages[i-8]=(U16)(211+i);
            for (unsigned j=0; j<1024; j++) pages[i][j]=i*1024+j+1;
        }
        if (scenario==1) own[620]=3;
        if (scenario==2) kept=654;
        if (scenario==3) pack.pages[74]=0;
        if (scenario==4) pack.ix=~0u;
        carry_save(2);
        assert(entries[0]==5 && entries[4]==((scenario>=1 && scenario<=4)?7:0));
        memset(pages,0,83*sizeof pages[0]);
        memset(&pack,0,sizeof pack);
        pack.reg=pack.state=1;
        if (scenario==5) own[179]=4;
        if (scenario==6) own[638]=5;
        if (scenario==7) idle=0;
        if (scenario==8) block=-1;
        if (scenario==9) status=-1;
        if (scenario==10) kept=42;
        int result=carry_restore(0);
        unsigned count=0;
        for (unsigned i=0; i<691; i++) {
            assert(own[i]!=TEMP_OWNER);
            if (own[i]==2) count++;
        }
        if (scenario) {
            assert(result==5 && fallback==1 && !loaded && !forgot && !count);
            assert(scenario!=1 || own[620]==3);
            assert(scenario!=5 || own[179]==4);
            assert(scenario!=6 || own[638]==5);
            continue;
        }
        assert(result==1 && !fallback && loaded==1 && forgot==1 && count==83 && pack.state==2);
        for (unsigned i=0; i<83; i++) {
            unsigned index=i<8 ? pack.ix+i : (unsigned)pack.pages[i-8]-211;
            assert(index<609 && own[index]==2);
            for(unsigned j=0; j<1024; j++) assert(pages[index][j]==i*1024+j+1);
        }
    }
    return 0;
}
