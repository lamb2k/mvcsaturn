#if defined(_MSC_VER) && !defined(_CRT_SECURE_NO_WARNINGS)
#define _CRT_SECURE_NO_WARNINGS /* read-only fixture */
#endif
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "pause_live.h"
#include "font.h"
#ifdef _MSC_VER
#pragma warning(push)
#pragma warning(disable:4312) /* target register addresses, host fixture */
#endif
#include "sat_vdp1.h"
#ifdef _MSC_VER
#pragma warning(pop)
#endif

static MVC_pause_live live;
static MVC_live_sample sample;
static MVC_home_poll poll;
static MVC_pause_moves_request req;
static MVC_mode_pause_spans patch;
static SatVdp1 v;
static uint16_t regs[16], cram[2048], words[MVC_MODE_TABLE_BYTES / 2];
static uint8_t video[2 * MVC_MODE_TABLE_BYTES];
static uint32_t memo[2][MVC_MODE_MEMO], calls, ticks;
static uint16_t delivered[2];
static uint32_t now(void) { return ++ticks; }
static unsigned side, offline, plots, matrices;
static const uint8_t token[] = {MVC_PAUSE_TOKEN_LP};
static const MVC_pause_move fake[] = {
    {"TEST", token, 1, MVC_PAUSE_KIND_SPECIAL, 0, 0}
};
static const MVC_pause_move_set sets[] = {
    {{2,0,0}, 0, 1, fake}, {{4,0,0}, 0, 1, fake}
};
enum { START=0x800, A=0x400, B=0x100, X=0x40, DOWN=0x2000, RIGHT=0x8000 };
static enum mvc_live_result feed(unsigned held, unsigned other)
{
    const uint16_t a = (uint16_t)~(side ? other : held);
    const uint16_t b = (uint16_t)~(side ? held : other);
    const uint8_t bytes[] = {0xf1,2,(uint8_t)(a>>8),(uint8_t)a,0xf1,2,(uint8_t)(b>>8),(uint8_t)b};
    uint8_t reply[8];
    unsigned len = 0;
    for (unsigned i=0;i<2;i++) {
        if (offline & (1u<<i)) reply[len++]=0xf0;
        else {memcpy(reply+len,bytes+i*4,4); len+=4;}
    }
    uint32_t id = mvc_home_poll_begin(&poll, 1, 0);
    assert(id && mvc_home_poll_finish(&poll,1,id,1,0xc0,reply,len,&sample.raw,&sample.connected)
           == MVC_HOME_POLL_BUSY);
    assert(mvc_home_poll_finish(&poll,1,id,0,0xc0,reply,len,&sample.raw,&sample.connected)
           == MVC_HOME_POLL_OK);
    assert(mvc_home_poll_finish(&poll,1,id,0,0xc0,reply,len,&sample.raw,&sample.connected)
           == MVC_HOME_POLL_STALE);
    sample.started = v.started;
    sample.shown = v.shown;
    sample.since = v.since;
    delivered[0] = delivered[1] = 0x1234;
    ++calls;
    enum mvc_live_result r = mvc_live_poll(&live,&sample,&req,delivered);
    if (r != MVC_LIVE_PLAY) assert(delivered[0] == 0x1234 && delivered[1] == 0x1234);
    return r;
}
static uint16_t big(const uint8_t *p) { return (p[0]<<8) | p[1]; }
static unsigned build(unsigned count, unsigned flags)
{
    const unsigned base = v.table[v.cur];
    uint8_t *table = video + base;
    /* Pinned kit uses big-endian byte stores under SAT_HOST. Convert to
     * host uint16_t for the same interface as real big-endian VDP1 VRAM. */
    volatile uint8_t *native = sat_v1_clear(sat_v1_cmd(&v),352,224);
    for (unsigned i=0;i<count*32;i++) native[i] = (uint8_t)((i+1u)&255u);
    sat_v1_end(&v,native+count*32);
    const unsigned end = 96+count*32;
    assert(big(table+end) == 0x8000);
    memset(table+MVC_MODE_LOADER,0x5a,512);
    for (unsigned i=0;i<sizeof words/2;i++) words[i]=big(table+i*2);
    uint32_t *cm=memo[v.cur];
    memset(cm,0,sizeof memo[0]);
    memset(cram,0,sizeof cram);
    unsigned ok=mvc_live_draw(words,sizeof words,base,count,flags,cm,cram+95*16,
                               &font,&live.text,&patch);
    for(unsigned i=0;i<sizeof words/2;i++){
        if (!ok || i*2<end || i*2>=MVC_MODE_LOADER) assert(words[i]==big(table+i*2));
        table[2*i]=(uint8_t)(words[i]>>8);
        table[2*i+1]=(uint8_t)(words[i]&255);
    }
    for(unsigned i=0;i<2048;i++) assert(!!cram[i] == (ok && i>95*16 && i<=95*16+4));
    unsigned rows=mvc_pause_text_commands(&live.text);
    for(unsigned i=0;i<MVC_MODE_MEMO;i++)
        assert(cm[i] == (ok && i>=count && i<=count+rows ? UINT32_MAX : 0u));
    if(ok){
        assert(patch.memo_first<=512 && patch.memo_count<=512-patch.memo_first);
        assert(cram[1521]==0x7fff && cram[1522]==0x03ff &&
               cram[1523]==0x0421 && cram[1524]==0x7fe0);
        assert(patch.end==end+rows*32 && big(table+patch.end)==0x8000);
        for(unsigned i=0;i<rows;i++){
            uint8_t *cmd=table+end+i*32;
            assert(big(cmd+6)==0xe5f0);
            unsigned src=big(cmd+8)*8;
            assert(src>=base+MVC_MODE_TAIL && src<base+MVC_MODE_LOADER);
        }
    }
    return ok;
}
static void show(unsigned count)
{
    const uint32_t gen=live.request;
    MVC_pause_text expected=live.text;
    assert(gen && !build(count,1) && !build(count,2) && !build(count,7) && !build(1000,3));
    assert(build(count,3));
    assert(mvc_live_ack(&live,gen-1,MVC_PLOT_OK,v.started+1)==MVC_LIVE_ERROR);
    assert(mvc_live_ack(&live,gen,MVC_PLOT_OK,v.started)==MVC_LIVE_ERROR);
    assert(mvc_live_ack(&live,gen,MVC_PLOT_RETRY,v.started)==MVC_LIVE_DRAW);
    assert(feed(A,0)==MVC_LIVE_HOLD && live.request==gen);
    /* Rebuild the native list after a failed plot, including its old END. */
    assert(build(count,3));
    regs[SAT_VDP1_EDSR/2]=0;
    assert(sat_v1_plot(&v)); ++plots;
    assert(mvc_live_ack(&live,gen,MVC_PLOT_OK,v.started)==MVC_LIVE_HOLD);
    assert(mvc_live_ack(&live,gen,MVC_PLOT_OK,v.started)==MVC_LIVE_ERROR);
    sat_v1_vblank(&v);
    assert(v.started!=v.shown && feed(0,0)==MVC_LIVE_HOLD);
    assert(feed(DOWN,0)==MVC_LIVE_HOLD && !live.request);
    sat_v1_vblank_ended(&v,1);
    for(int j=0;j<3 && v.started!=v.shown;j++) {
        assert(feed(0,0)==MVC_LIVE_HOLD);
        sat_v1_vblank_ended(&v,1);
    }
    assert(v.started==v.shown && v.since==0);
    assert(feed(0,0)==MVC_LIVE_HOLD);
    assert(feed(DOWN,0)==MVC_LIVE_HOLD && !live.request);
    /* Held since before the page was on screen: never an edge. */
    sat_v1_vblank_ended(&v,1);
    assert(feed(DOWN,0)==MVC_LIVE_HOLD);
    assert(feed(DOWN,0)==MVC_LIVE_HOLD && !live.request);
    assert(feed(0,0)==MVC_LIVE_HOLD && !live.request);
    assert(!memcmp(&live.text,&expected,sizeof expected));
}
static void clean(void)
{
    uint32_t gen=live.request;
    assert(gen && live.clean && !live.text.row[0][0]);
    assert(feed(0,0)==MVC_LIVE_HOLD);
    assert(mvc_live_ack(&live,gen,MVC_PLOT_OK,v.started)==MVC_LIVE_ERROR);
    assert(mvc_live_ack(&live,gen,MVC_PLOT_RETRY,v.started)==MVC_LIVE_DRAW);
    assert(!build(19,3));
    assert(sat_v1_plot(&v)); ++plots;
    assert(mvc_live_ack(&live,gen,MVC_PLOT_OK,v.started)==MVC_LIVE_HOLD);
    assert(mvc_live_ack(&live,gen,MVC_PLOT_OK,v.started)==MVC_LIVE_ERROR);
    assert(feed(0,0)==MVC_LIVE_HOLD && live.clean);
    for(int j=0;j<4 && v.started!=v.shown;j++) sat_v1_vblank_ended(&v,1);
    assert(v.started==v.shown && v.since==0);
    assert(feed(0,0)==MVC_LIVE_HOLD && live.clean);
    sat_v1_vblank_ended(&v,1);
    assert(feed(0,0)==MVC_LIVE_HOLD && !live.clean && !live.timeouts);
}
static void drain_matrix(void)
{
    for(unsigned cap=1;cap<=4;cap++) for(unsigned depth=0;depth<=cap;depth++)
    for(unsigned quiet=0;quiet<2;quiet++) {
        sample=(MVC_live_sample){.openers=3,.safe=1};
        poll=(MVC_home_poll){0};
        assert(mvc_live_init(&live,NULL));
        assert(feed(0,0)==MVC_LIVE_PLAY);
        unsigned n=depth,age=depth?depth-1:0,h=0,passes=0;
        do {
            sample.older=(uint8_t)n;
            sample.safe=(uint8_t)(passes>0);
            assert(feed(START|A,0)==MVC_LIVE_DRAIN && !live.request);
            if(n && ++age>=cap) {h++;n--;age=n&&age?age-1:0;}
            if(n && quiet) {h++;n--;age=n&&age?age-1:0;}
            assert(++passes<=cap);
        } while(n);
        assert(h==depth);
        sample.older=0; sample.safe=1;
        assert(feed(0,0)==MVC_LIVE_DRAW && live.state.owner==side);
        assert(mvc_live_ack(&live,live.request,MVC_PLOT_REFUSED,v.started)==MVC_LIVE_DRAW);
        const uint32_t gen=live.request;
        if (quiet) {
            for (unsigned i=0;i<62;i++) assert(feed(0,0)==MVC_LIVE_HOLD && live.request==gen);
            assert(mvc_live_ack(&live,gen,MVC_PLOT_RETRY,v.started)==MVC_LIVE_HOLD);
        } else {
            assert(mvc_live_ack(&live,gen,MVC_PLOT_REFUSED,v.started)==MVC_LIVE_HOLD);
            for (unsigned i=0;i<59;i++) assert(feed(0,0)==MVC_LIVE_HOLD && live.clean);
        }
        assert(feed(0,0)==MVC_LIVE_HOLD && !live.clean && live.timeouts==1);
        assert(mvc_live_ack(&live,gen,MVC_PLOT_OK,v.started+1)==MVC_LIVE_ERROR);
        assert(feed(A,0)==MVC_LIVE_HOLD && feed(0,A)==MVC_LIVE_HOLD);
        assert(feed(0,0)==MVC_LIVE_PLAY && delivered[0]==0xffff && delivered[1]==0xffff);
        ++matrices;
    }
}
static void timeout(int pending)
{
    sample=(MVC_live_sample){.openers=3,.safe=1};
    poll=(MVC_home_poll){0};
    assert(mvc_live_init(&live,NULL));
    assert(feed(0,0)==MVC_LIVE_PLAY);
    assert(feed(START,0)==MVC_LIVE_DRAW);
    uint32_t key=live.request,serial=v.started;
    if (!pending) {
        ++v.started; /* isolated lost completion */
        assert(mvc_live_ack(&live,key,MVC_PLOT_OK,v.started)==MVC_LIVE_HOLD);
    }
    for (unsigned j=0;j<59;j++) {
        assert(feed(0,0)==MVC_LIVE_HOLD && !live.clean);
        if(pending)assert(mvc_live_ack(&live,key,MVC_PLOT_RETRY,serial)==MVC_LIVE_DRAW);
    }
    if (pending) {
        assert(feed(A,0)==MVC_LIVE_HOLD && live.request==key);
        assert(mvc_live_ack(&live,key,MVC_PLOT_RETRY,serial)==MVC_LIVE_DRAW);
    } else {
        assert(feed(A,0)==MVC_LIVE_DRAW);
        v.started=serial;
    }
    assert(live.clean && live.request && live.request!=key && live.timeouts==1);
    assert(mvc_live_ack(&live,key,MVC_PLOT_OK,serial+1)==MVC_LIVE_ERROR);
    assert(mvc_live_ack(&live,live.request,MVC_PLOT_REFUSED,serial)==MVC_LIVE_HOLD);
    for(int j=0;j<60;j++) assert(feed(0,0)==MVC_LIVE_HOLD);
    assert(live.timeouts==2 && !live.clean);
    assert(feed(0,A)==MVC_LIVE_HOLD && feed(0,0)==MVC_LIVE_PLAY);
    assert(delivered[0]==65535 && delivered[1]==65535);
}
static void one(void)
{
    sample=(MVC_live_sample){.openers=3,.safe=1};
    poll=(MVC_home_poll){0};
    assert(mvc_live_init(&live,NULL));
    assert(feed(0,0)==MVC_LIVE_PLAY && sample.connected==3);
    assert(feed(X,0)==MVC_LIVE_PLAY && delivered[side]==(uint16_t)~X);
    for (int i=4;i>0;--i){
        sample.older=(uint8_t)i;
        assert(feed(START|A,0)==MVC_LIVE_DRAIN && !live.request);
    }
    sample.older=0;
    sample.safe=0;
    assert(feed(START,0)==MVC_LIVE_DRAIN);
    sample.safe=1;
    assert(feed(0,0)==MVC_LIVE_DRAW && live.state.owner==side);
    assert(strstr(live.text.row[1],"> RESUME"));
    uint32_t old=live.request;
    assert(build(0,3) && sat_v1_plot(&v)); ++plots;
    assert(mvc_live_ack(&live,old,MVC_PLOT_OK,v.started)==MVC_LIVE_HOLD);
    for(int j=0;j<4;j++) sat_v1_vblank_ended(&v,1);
    /* A competing draw must never be mistaken for the requested menu. */
    assert(!build(1000,3) && sat_v1_plot(&v)); ++plots;
    for(int j=0;j<4;j++) sat_v1_vblank_ended(&v,1);
    assert(feed(0,0)==MVC_LIVE_DRAW && live.request!=old);
    assert(mvc_live_ack(&live,old,MVC_PLOT_OK,v.started)==MVC_LIVE_ERROR);
    show(0);
    for (int j=0;j<120;j++) assert(feed(0,0)==MVC_LIVE_HOLD && !live.request && !live.wait);
    assert(feed(0,DOWN)==MVC_LIVE_HOLD && !live.request);
    assert(feed(DOWN,0)==MVC_LIVE_DRAW && strstr(live.text.row[2],"> MOVE LIST"));
    show(511);
    assert(feed(A,0)==MVC_LIVE_DRAW && live.state.pages==2);
    assert(strstr(live.text.row[1],"TEST") && strstr(live.text.row[3],"TAG OUT"));
    assert(strstr(live.text.row[4],"HOLD Z+C"));
    show(512);
    assert(feed(RIGHT,0)==MVC_LIVE_DRAW && live.state.page==1);
    assert(strstr(live.text.row[1],"PARTNER ASSIST") && strstr(live.text.row[2],"Y+B"));
    show(520);
    req.point[side].form=1;
    assert(feed(0,0)==MVC_LIVE_DRAW && strstr(live.text.row[2],"NOT AVAILABLE"));
    show(37);
    req.point[side].form=0;
    assert(feed(0,0)==MVC_LIVE_DRAW && live.state.page==0 && live.state.pages==2);
    show(25);
    req.facing[side]=MVC_PAUSE_FACING_LEFT;
    assert(feed(0,0)==MVC_LIVE_DRAW);
    show(15);
    req.profile[side]=1;
    assert(feed(A,0)==MVC_LIVE_DRAW && strstr(live.text.row[2],"NOT AVAILABLE"));
    show(41);
    req.profile[side]=0;
    assert(feed(0,0)==MVC_LIVE_DRAW && live.state.pages==2);
    show(23);
    assert(feed(B,0)==MVC_LIVE_DRAW);
    show(13);
    req.point[side].form=0;
    assert(feed(DOWN,0)==MVC_LIVE_DRAW && strstr(live.text.row[3],"> CONTROLS"));
    show(32);
    assert(feed(A,0)==MVC_LIVE_DRAW && strstr(live.text.row[1],"LP X"));
    show(53);
    assert(feed(B,0)==MVC_LIVE_DRAW);
    show(11);
    assert(feed(B,0)==MVC_LIVE_DRAW && live.state.screen==MVC_PAUSE_SCREEN_RELEASE);
    clean();
    /* Play resumes with buttons down. Attacks wait for their own release,
     * the stick does not. */
    sample.safe=0;
    assert(feed(A|START,X|DOWN)==MVC_LIVE_HOLD);
    sample.safe=1;
    assert(feed(A|START,X|DOWN)==MVC_LIVE_PLAY && delivered[side]==0xffff && delivered[1u-side]==(uint16_t)~DOWN);
    assert(feed(A|START,X)==MVC_LIVE_PLAY && delivered[side]==0xffff && delivered[1u-side]==0xffff);
    assert(feed(0,0)==MVC_LIVE_PLAY && delivered[0]==0xffff && delivered[1]==0xffff);
    assert(feed(A,0)==MVC_LIVE_PLAY && delivered[side]==(uint16_t)~A);
    assert(feed(START,0)==MVC_LIVE_DRAW && !build(1000,3));
    assert(mvc_live_ack(&live,live.request,MVC_PLOT_REFUSED,v.started)==MVC_LIVE_DRAW);
    clean();
    assert(feed(START,0)==MVC_LIVE_HOLD && feed(0,A)==MVC_LIVE_HOLD);
    assert(feed(0,0)==MVC_LIVE_PLAY && delivered[side]==0xffff);
    offline=1u<<(1u-side);
    assert(feed(0,X)==MVC_LIVE_PLAY && sample.connected==(1u<<side));
    offline=0;
    assert(feed(0,X)==MVC_LIVE_PLAY && delivered[1u-side]==0xffff && sample.connected==(1u<<side));
    assert(feed(0,0)==MVC_LIVE_PLAY && sample.connected==3);
    assert(feed(0,X)==MVC_LIVE_PLAY && delivered[1u-side]==(uint16_t)~X);
    sample.older=1;
    assert(feed(START|8,0)==MVC_LIVE_DRAIN);
    sample.older=0;
    sample.openers=0;
    assert(feed(START|8,0)==MVC_LIVE_PLAY && delivered[side]==0xffff);
    assert(feed(0,0)==MVC_LIVE_PLAY);
    assert(feed(START|8,0)==MVC_LIVE_PLAY && delivered[side]==(uint16_t)~(START|8));
}
/* An attack held from before the pause to after it, by either pad. */
static void carry(unsigned mine, unsigned keep)
{
    const unsigned h=mine ? X : 0, o=mine ? 0 : X, p=mine ? side : 1u-side;
    sample=(MVC_live_sample){.openers=3,.safe=1};
    poll=(MVC_home_poll){0};
    assert(mvc_live_init(&live,NULL));
    assert(feed(0,0)==MVC_LIVE_PLAY && feed(h,o)==MVC_LIVE_PLAY && delivered[p]==(uint16_t)~X);
    assert(feed(h|START,o)==MVC_LIVE_DRAW);
    for (unsigned page=0;page<2;page++) {
        const uint32_t gen=live.request;
        if (!page) assert(build(0,3)); else assert(live.clean && !build(0,3));
        assert(sat_v1_plot(&v)); ++plots;
        assert(mvc_live_ack(&live,gen,MVC_PLOT_OK,v.started)==MVC_LIVE_HOLD);
        for(int j=0;j<5;j++) sat_v1_vblank_ended(&v,1);
        if (page) break;
        for(int j=0;j<3;j++) assert(feed(keep ? h : 0,keep ? o : 0)==MVC_LIVE_HOLD && !live.request);
        assert(feed(h|B,o)==MVC_LIVE_DRAW);
    }
    unsigned n=0;
    while (feed(h|B,o)==MVC_LIVE_HOLD) assert(++n<4);
    assert(delivered[p]==(keep ? (uint16_t)~X : 0xffffu) && delivered[1u-p]==0xffff);
    assert(feed(h,o)==MVC_LIVE_PLAY && delivered[p]==(keep ? (uint16_t)~X : 0xffffu));
    assert(feed(0,0)==MVC_LIVE_PLAY && delivered[p]==0xffff);
    assert(feed(h,o)==MVC_LIVE_PLAY && delivered[p]==(uint16_t)~X);
}
int main(void)
{
    sat_v1_init(&v,video,regs,0,0x8000,352,224,now);
    sat_v1_vblank(&v);
    v.started=v.shown=UINT32_MAX-1;
    req.sets=sets;req.set_count=2;
    req.shared=mvc_pause_classic_shared;req.shared_count=2;
    for(unsigned i=0;i<2;i++){
        req.point[i]=sets[i].context;
        assert(mvc_pause_bindings_default(&req.bindings[i])==MVC_PAUSE_OK);
    }
    for(side=0;side<2;side++) {sat_v1_set_hold(&v,2+side);drain_matrix();timeout(0);timeout(1);one();for(unsigned i=0;i<4;i++)carry(i&1u,i>>1);}
    assert(v.started==v.shown && plots==50 && matrices==56);
    printf("HOST two owners %u polls %u plots %u queues live=%zu patch=%zu font=%zu\n",
           calls,plots,matrices,sizeof live,sizeof patch,sizeof font);
}
