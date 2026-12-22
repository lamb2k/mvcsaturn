#define MVC_FX_ST00 1
#include "effect_opening.h"
#include <assert.h>
#include <string.h>
#ifdef NDEBUG
#error assertions required
#endif
static uint32_t src[452*32], vram[0x80000/4], expected[0x80000/4];
int main(void)
{
    for (unsigned i=0; i<452*32; i++) src[i]=0x85a3u*(i+7u);
    for (unsigned step=1; step<=16; ++step) {
        unsigned done=0;
        memset(vram,0xad,sizeof vram);
        memset(expected,0xad,sizeof expected);
        assert(mvc_fx_opening_step(vram,src,sizeof src,&done,0)==-1);
        assert(mvc_fx_opening_step(vram,src,sizeof src,&done,17)==-1);
        assert(mvc_fx_opening_step(vram,src,sizeof src-1,&done,step)==-1);
        assert(!done && !memcmp(expected,vram,sizeof vram));
        while (done<452) {
            unsigned start=done, end=start+step;
            if (end>452) end=452;
            int result=mvc_fx_opening_step(vram,src,sizeof src,&done,step);
            assert(done==end && result==(end==452));
            memcpy(expected+0x6df00/4+32*start,src+32*start,128*(end-start));
            assert(!memcmp(expected,vram,sizeof vram));
        }
        assert(mvc_fx_opening_step(vram,src,sizeof src,&done,step)==-1);
    }
    return 0;
}
