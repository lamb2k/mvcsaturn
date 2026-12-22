/* Input on stdin is the verified ST00 payload (81 sectors), followed
 * by the raw image and preload. Run with assertions enabled. */
#include "effect_staged.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#ifdef NDEBUG
#error assertions required
#endif
static MvcFxStaged state;
static lz8 run[MVC_FX_RUN_BYTES], preload[MVC_FX_PRELOAD];
static lz8 expected[MVC_FX_RAW + MVC_FX_PRELOAD];

int main(void)
{
    lz8 *p = run + sizeof run - MVC_FX_PACKED;
    assert(fread(p,1,MVC_FX_PACKED,stdin)==MVC_FX_PACKED);
    assert(fread(expected,1,sizeof expected,stdin)==sizeof expected);
    assert(getchar()==EOF);
    lz8 size = p[2];
    p[2] = 255;
    assert(mvc_fx_staged_step(&state,run,preload)==-1);
    p[2] = size;
    state.output = MVC_FX_RUN_BYTES-MVC_FX_PACKED;
    assert(mvc_fx_staged_step(&state,run,preload)==-1);
    state.output = MVC_FX_RAW-1;
    assert(mvc_fx_staged_step(&state,run,preload)==-1);
    state.output = 0;
    state.input = 20480;
    assert(mvc_fx_staged_step(&state,run,preload)==-1);
    state.input = 0;
    for (unsigned i=0;i<120;i++)
        assert(mvc_fx_staged_step(&state,run,preload)==(i==119));
    assert(mvc_fx_staged_step(&state,run,preload)==-1);
    assert(state.input==MVC_FX_PACKED && state.output==sizeof expected);
    assert(!memcmp(expected,run,MVC_FX_RAW));
    assert(!memcmp(expected+MVC_FX_RAW,preload,sizeof preload));
    printf("verified %u bytes %u steps state %zu\n",state.output,state.step,sizeof state);
    return 0;
}
