#include "home_api.h"
#include "pause_live.h"
#include "home_moves.h"

_Static_assert(sizeof(u32)==sizeof(uint32_t) && _Alignof(u32)==_Alignof(uint32_t),"memo ABI");
#define HV(x) UNCACHED(box.x)
#define WAKE() (R16(0x21000000u)=0xffff)
extern volatile u32 sat_ld_hold_on,sat_loadind_frames,sat_loadind_closing;

#ifdef HOME_KEYS
extern uint32_t keys_pads(uint32_t);
extern void keys_prompts(MVC_pause_bindings *);
#endif
static MVC_home_poll pad;
static MVC_pause_live live;
#ifdef HOME_KEYQ
struct home_kq { void (*fn)(struct home_kq *, MVC_live_sample *, MVC_pause_live *); u32 was, gap, n, q[12]; };
extern struct home_kq *sat_gfx_ev[64][3];
#define KQ sat_gfx_ev[38][0]      /* word 18 of low_room.h; only the master uses it */
#endif
static MVC_pause_moves_request context;
static MVC_live_sample sample;
static u32 token, last, fresh, scene, initialized;
volatile u32 home_freeze;
volatile u32 home_parked;
/* Each side of this exchange has one writer. Never access cached aliases
 * of the mailbox. The slave purges at wake before reading immutable text. */
struct home_box {
    u32 request, hide, clean, done, result, started, menu;
} __attribute__((aligned(16)));
static struct home_box box;
volatile u32 home_trace[16];
volatile u32 home_drawing;
static u32 verdict, serial;
static u32 start_latch;
#ifdef HOME_MENU_TAP
/* Presses in the main menu that come while the CPU waits for the disc (interrupts off, pads polled) or before the page is drawn again after the last press
 * (HOME, 30 Dec, second form). tap_poll, at every poll: the first new press is kept. tap_gate, at the interrupt, gives what menu_tick is shown, and only
 * menu_tick: a kept press is shown when the page is up, for one step; if the menu still has that button down, it is shown released first.
 * No page asked for (menu closed): nothing is kept. Active high in here. */
static struct { u32 tap,was,out,keep; } mt;
/* keep: the press shown last left the same page standing (UP/DOWN) or the page is up and nothing was pressed: then the next press may wait for the page.
 * After any other press nothing is kept until the new page is up: a press never reaches a page the player has not seen. */
__attribute__((optimize("Os"),noinline)) void tap_poll(void)
{
    const u32 down=~sample.raw;
    start_latch|=down&0x08000800u;
    if (!mt.tap && mt.keep) mt.tap=down&~mt.was;
    mt.was=down;
}
__attribute__((section(".stage_lw"),optimize("Os"),noinline)) u32 tap_gate(void)
{
    volatile struct home_box *b=(volatile struct home_box *)((u32)&box|0x20000000u);
    const u32 t=mt.tap, q=b->request; u32 down;
    sample.raw&=~start_latch; start_latch=0;
    down=~sample.raw;
    if (!q) mt.tap=mt.keep=0;
    else if (b->done==q && sample.shown==b->started && sample.since) {
        if (t) {
            down&=mt.out&~t;
            if (!(t&mt.out)) { down|=t; mt.tap=0; }
        }
        mt.keep=!(down&~mt.out&~0x30003000u);
    }
    mt.out=down;
    return ~down;
}
#endif

void home_response(u32 busy)
{
    fresh=0;
    if (!token || busy) return;
    u8 raw[8];
    for (unsigned i=0;i<8;i++) raw[i]=R8(0x20100021u+i*2u);
    unsigned n=raw[0]==0xf0u ? 1u : 4u;
    n+=raw[n]==0xf0u ? 1u : 4u;
    fresh=mvc_home_poll_finish(&pad,1,token,0,R8(0x20100061u),raw,n,
                               &sample.raw,&sample.connected)==MVC_HOME_POLL_OK;
    token=0;
#ifndef HOME_MENU_TAP     /* diagnostic, read by no test: pays for tap_poll */
    home_trace[0]+=fresh;
#endif
#ifdef HOME_MENU_TAP
    if (fresh) tap_poll();
#else
    if (fresh) start_latch|=~sample.raw&0x08000800u;     /* a START seen by any poll (also one in a disc wait) reaches the next gate even if released by then */
#endif
}
void home_begin(void)
{
    token=mvc_home_poll_begin(&pad,1,0);
}
void home_video(SatVdp1 *v, u32 fight)
{
#ifndef HOME_MENU_TAP     /* diagnostic, read by no test: pays for tap_poll */
    home_trace[10]=UNCACHED(v->shown);
#endif
    sample.started=UNCACHED(v->started);
    sample.shown=UNCACHED(v->shown);
    sample.since=UNCACHED(v->since);
    scene=fight;
#ifndef HOME_MENU_TAP     /* diagnostic, read by no test: pays for tap_poll */
    home_trace[1]++;
    if (home_parked) home_trace[11]++;
#endif
}

/* Classic routes are fixed. Read the stable team only at the safe park.
 * Unknown form is never treated as base. This path names the actor only. */
volatile u32 home_identity[2];
static void snapshot_actor(unsigned side)
{
    const u8 *p=RAMB+0x40c8+8*side;
    const unsigned first=0x3000+side*0x400;
    unsigned slot=first;
    u8 id=0;
    if (!RAMB[0x4104] && RAMB[0x4105]==8 &&
        (!p[0] || p[0]==255) && p[1]==255 &&
        (!p[4] || p[4]==255) && p[5]==255) {
        slot=((unsigned)p[2]<<8)|p[3];
        if ((slot==first || slot==first+0x800) &&
            (((unsigned)p[6]<<8)|p[7])==(slot^0x800)) {
            u8 actor=RAMB[slot+0x53];
            if (mvc_pause_fighter_valid(actor)) id=actor;
        }
    }
    home_identity[side]=id ? (slot<<8)|id : 0;
    context.point[side]=(MVC_pause_point){id,0,0};
    if (id) {       /* EASY mode, and the current form of Ryu and Zangief */
        context.point[side].variant=RAMB[slot+0x2b9]!=0;
        u32 form=id==0x12 ? RAMB[slot+0x385]/2u : id==0x1a ? RAMB[slot+0xeb]/2u : 0;
        context.point[side].form=(u8)(form<(id==0x12 ? 3u : 2u) ? form : 0);
    }
}
static void team_page(void)
{
    unsigned owner=live.state.owner;
    if (live.clean || live.state.screen!=MVC_PAUSE_SCREEN_MOVES ||
        owner>1 || !context.point[owner].fighter) return;
#ifdef MVC_HOME_REMATCH
    home_moves_text(&live.text,&context.point[owner],&context.bindings[owner],owner,live.state.page);
#endif
    home_trace[13]++;
}
static void publish(void)
{
    team_page();
    HV(clean)=live.clean;
    HV(done)=0;
    HV(request)=live.request;
    home_trace[5]++;
    WAKE();
}
static void receive(void)
{
    u32 q=HV(request);
    if (!q) return;
    if (HV(done)!=q) { WAKE();return; }
    u32 result=HV(result), started=HV(started);
#ifndef HOME_MENU_TAP     /* diagnostic, read by no test: pays for tap_poll */
    home_trace[14]=result;
    home_trace[15]=started;
#endif
    HV(request)=0;
    enum mvc_live_result a=mvc_live_ack(&live,q,result,started);
    if (a==MVC_LIVE_DRAW) publish();
    if (a==MVC_LIVE_ERROR) home_trace[12]++;
    home_trace[6]++;
}
/* The game has its own all-codes byte in program ROM (0xc8, zero on the board): with it set, each secret fighter is one step off the
 * edge of the select grid for either player's cursor. Only that one read is redirected here. Chosen in GAME OPTION (home_menu.c). */
u8 home_secrets;
extern volatile u32 match_open,match_raw;
extern volatile u8 match_req;
extern u8 practice_on;
extern u32 practice_pads(u32), practice_tape(u32);
extern u8 home_tape;
char *home_text(void) { return live.text.row[0]; }
u8 *mvc_home_secret(u32 a,u32 n)
{
    (void)a;(void)n;
    return &home_secrets;
}
extern u32 menu_tick(u32 raw,u32 seen,u32 good,u32 parked,u32 *own);
extern void menu_dark(u32 on);
extern volatile u8 *menu_draw(volatile u8 *vram,u32 base,volatile u8 *end,u32 count,u32 *memo);
extern volatile u8 *meter_menu(volatile u8 *vram,u32 base,volatile u8 *end,u32 count,u32 *memo,const char *rows,u32 down);
#ifdef HOME_MENU_SND
/* The arcade's select sounds in HOME's own pages: pad 0 or 1, ok 0 = cursor (0x31, P2 0x34; the arcade's f_d3f5a), 1 = confirm (0x32, 0x35; f_d3f68).
 * The game's own queue (0xffa7d8) is emptied by its interrupt handler (0xc54), which gets nothing while HOME holds the game, and it takes nothing
 * outside a game (0x4100). So the block of 16 bytes goes straight to the driver, as that handler writes it; the driver looks at it in every field.
 * Interrupts off: the handler writes the same block. */
extern volatile u32 sat_snd_on; extern void mvc_audio_io_write8(unsigned long,unsigned long);
__attribute__((noinline,optimize("Os"),section(".menu_text"))) void home_snd(u32 pad,u32 ok)
{
    u32 sr,a;
    if (!sat_snd_on) return;
    __asm__ volatile ("stc sr,%0\n\tldc %1,sr" : "=&r"(sr) : "r"(0xf0) : "memory");
    for (a=0x618001u;a<=0x61801fu;a+=2) mvc_audio_io_write8(a,a==0x618003u ? 0x31u+3u*pad+ok : a==0x61800fu ? 0x10u : 0);
    __asm__ volatile ("ldc %0,sr" : : "r"(sr) : "memory");
}
#endif
static u32 menu_seq=0x40000000u;
static u8 dimmed;
void home_menu_request(void)
{
    HV(clean)=0; HV(menu)=1; HV(done)=0; HV(request)=++menu_seq;
    WAKE();
}
u32 home_menu_ready(void)
{
    const u32 q=HV(request);
    if (HV(done)!=q) { WAKE(); return 0; }
    if (HV(result)!=MVC_PLOT_OK) { home_menu_request(); return 0; }
    return sample.shown==HV(started) && sample.since;
}
u32 home_menu_pad(u32 raw) { return mvc_pause_menu_from_saturn((u16)raw); }
void home_menu_release(void)
{
    HV(request)=0; HV(menu)=0; HV(hide)=0;
    RAMB[0x4101]=0;      /* nobody plays yet: a demo fight leaves 3 here, and STARTING would press no START */
    home_freeze=0;
}
/* A Start admitted on a field interrupts no task body. Block NEW queue
 * entries, and let older entries finish under the original cap policy.
 * The scheduler parks at the end of a pass before a freeze can be safe. */
static int irq_gate(u32 queued)
{
    u32 good=fresh;
    fresh=0;
#ifdef HOME_MENU_TAP
    const u32 seen=good ? tap_gate() : 0;
#else
    if (good) { sample.raw&=~start_latch; start_latch=0; }
#endif
#ifdef MVC_HOME_REMATCH
    if (good) match_raw=sample.raw;
    if (match_open) {       /* the offer owns both pads, and the game gets them back when all is released */
        initialized=0;
        if (match_open==2u && good && sample.raw==0xffffffffu) match_open=0;
        sat_pad_raw=0xffffffffu;
        return 0;
    }
#endif
    {
        u32 own=0;
#ifndef HOME_MENU_TAP
#define seen sample.raw
#endif
#ifdef HOME_MENU_SND
        /* the menu's own object is full (0x06011800): the sound is made here, when a press changed the page or closed it */
        static u32 was,held; const u32 q=menu_seq,b=good ? ~seen&~held : 0;
        if (good) held=~seen;
#endif
        const u32 raw=menu_tick(sat_pad_raw,seen,good,home_parked,&own);
#ifdef HOME_MENU_SND
        if (b && was==2u && (own!=2u || menu_seq!=q)) { const u32 p=!(b&0xffffu); home_snd(p,(b>>16*p&0x0e00u)!=0); }
        was=own;
#endif
        if (own) {
            initialized=0;
            sat_pad_raw=raw;
            if (own==2u) home_freeze=1;
            return own==2u;
        }
    }
#ifndef HOME_MENU_TAP
#undef seen
#endif
    if (!home_freeze && (RAMB[0x4104] || RAMB[0x4105]!=8 || !scene)) {
        initialized=0;
#ifdef MVC_HOME_REMATCH
        if (practice_on && RAMB[0x4105]) {
            static u32 routed=0xffffffffu;
            if (good) routed=practice_pads(sample.raw);
            sat_pad_raw=routed;
        }
#endif
        return 0;
    }
    if (home_parked) receive();
    if (!good) {
        if (home_freeze) return 1;
        if (initialized) sat_pad_raw=last;
        return 0;
    }
    if (!initialized) {
        uint16_t held[2]={mvc_pause_menu_from_saturn((u16)sample.raw),
                        mvc_pause_menu_from_saturn((u16)(sample.raw>>16))};
        if (!mvc_live_init(&live,held)) return 0;
#ifndef HOME_KEYS
        for(unsigned i=0;i<2;i++) mvc_pause_bindings_default(&context.bindings[i]);
#endif
        initialized=1;
    }
    sample.openers=(RAMB[0x4104] || RAMB[0x4105]!=8 || !scene || RAMB[0x4102]) ? 0 : RAMB[0x4101]&3u;   /* m2i: 0x4102 is set from a join until the challenger select: no pause over HERE COMES A NEW CHALLENGER */   /* Start on a pad that is not in the fight still joins, as in the original */
    if (home_parked && live.state.screen==MVC_PAUSE_SCREEN_PENDING) {
        snapshot_actor(0);
        snapshot_actor(1);
    }
    sample.safe=home_parked!=0;
    sample.older=(u8)queued;
    uint16_t out[2];
#ifdef HOME_KEYS
    if (home_parked) keys_prompts(context.bindings);
#endif
#ifdef HOME_KEYQ      /* home_toss.c's loop has its queue on the stack and gives its address here while the pause menu is open; the code lies in the music page */
    { struct home_kq *k=KQ; if (k) k->fn(k,&sample,&live); }
#endif
    enum mvc_live_result result=mvc_live_poll(&live,&sample,&context,out);
    home_trace[2]=live.state.screen;
    /* m2i: home_trace[3] (live.state.owner, diagnostic) left out too, for the same reason */
#ifndef HOME_KEYQ
    __asm__ volatile ("nop\n\tnop");      /* m2i: 4 bytes, so home_irq is exactly m2h's size and no HOME address moves */
#endif
    /* m2i: home_trace[4] (live.timeouts, diagnostic) left out to pay for the 0x4102 test below, so home_irq keeps its size */
    if (result==MVC_LIVE_PLAY) {
        last=((u32)out[1]<<16)|out[0];
#ifdef HOME_KEYS
        last=keys_pads(last);
#endif
#ifdef MVC_HOME_REMATCH
        last=practice_pads(last);
#endif
        sat_pad_raw=last;
        if (home_freeze) {
            if (dimmed) { dimmed=0; menu_dark(0); }
#ifndef HOME_KEYQ     /* read by nothing */
            home_trace[7]++;
#endif
            HV(hide)=0;
            home_freeze=0;
        }
        return 0;
    }
#ifndef HOME_KEYQ     /* read by nothing */
    if (result==MVC_LIVE_ERROR) home_trace[12]++;
#endif
    if (result==MVC_LIVE_DRAW) {
        if (!dimmed && !live.clean) { dimmed=1; menu_dark(1); }
#ifdef HOME_MENU_SND
        else { const u32 o=live.state.owner&1u; home_snd(o,(~sample.raw>>16*o&0x0e00u)!=0); }
#endif
        publish();
    }
    home_freeze=1;
    return home_freeze!=0;
}
/* For rt.c: the low byte is how long a queued game interrupt may wait for a quiet pass, the top bit says: queue nothing. */
u32 home_in = 0xffffffffu;      /* what the pads gave and what the game got at the last field (home_nested) */
u32 home_out;
extern void home_push(u32) __attribute__((weak)); extern void title_black(u32 whole); extern u32 title_art(void); extern volatile u8 black; extern u32 art_at;
/* pad.token goes on by one with every read of the pads: once in each field, by the vblank interrupt or, in a disc read with the interrupts off, by home_wait. So it counts what the player waits. */
__attribute__((noinline, section(".hwtail"), optimize("Os"))) static void title_field(void)      /* see title_black, home_match.c */
{
    static u32 last;
    volatile struct home_box *const b=(volatile struct home_box *)((u32)&box|0x20000000u);
    u32 k=black,n=pad.token-last;
    last+=n;
    if (!k) return;
    if (n>1u) black=k>n ? k-n+1u : 1u;      /* fields in which nobody came by count too */
    if (!art_at && title_art()) art_at=sample.started+2u;
    const u32 q=b->request;
    title_black((art_at && (int)(sample.shown-art_at)>=0) || (q && b->done==q && b->result==MVC_PLOT_OK && sample.shown==b->started && sample.since));
}
/* For menu_tick, while the menu is wanted: the menu parks the game, and nothing is drawn again under it. So it opens when the art is in, at the latest 60 fields
 * (not updates: these run slowly while the drive reads) after the title's countdown has reached 92, where it opened before.
 * A long disc wait can leave a field uncounted: up to about 65 (ART). START pressed in a title whose countdown is at 92 or less already: at is old, the menu opens at once, as before. */
__attribute__((externally_visible, noinline, section(".hwtail"), optimize("Os"))) u32 title_go(void)
{
    static u32 at;
    const u32 now=pad.token;
    if (*(volatile u16 *)(RAMB+0x266e)>92u) { at=now; return 0; }
    return now-at>=60u || title_art();
}
int home_irq(u32 queued)
{
    const u32 good=fresh;
    const int paused=irq_gate(queued);
    title_field();      /* once in each field, also when the game gets no interrupt */
#ifdef MVC_HOME_REMATCH
    if (home_tape) {
        if (paused || queued>1u) return (int)0x8000007fu;   /* never force one into a running update, drop the vblank instead */
        sat_pad_raw=practice_tape(sat_pad_raw);
        home_push(sat_pad_raw);
        return 0x7f;
    }
#endif
    if (paused) return (int)0x80000002u;
    if (good) { home_in=sample.raw; home_out=sat_pad_raw; home_push(sat_pad_raw); }
    return 2;
}
extern u32 sat_iq_n;
void home_boundary(void)
{
    if (sat_iq_n || UNCACHED(sat_ld_hold_on) || UNCACHED(sat_ovl_req) ||
        UNCACHED(sat_loadind_frames) || UNCACHED(sat_loadind_closing) ||
        UNCACHED(sat_dbg.gfx_handed)!=UNCACHED(sat_dbg.gfx_done)) return;
    HV(hide)=1;
    home_parked=1;
#ifndef HOME_KEYQ     /* diagnostic, read by nothing: pays for the call */
    home_trace[8]=*(const u16 *)(RAMB+0x448a);
#endif
    __asm__ volatile ("ldc %0,sr" : : "r"(0u) : "memory");
#ifdef HOME_TOSS      /* RESTART's start pieces while the pause menu is open (home_toss.c): resident gate, the body in the music page */
    { extern void toss_gate(void); toss_gate(); }
#endif
    while (home_freeze) __asm__ volatile ("nop":::"memory");
    __asm__ volatile ("ldc %0,sr" : : "r"(0xf0u) : "memory");
#ifdef HOME_KEY_DROP      /* presses from before the pause go (home_match.c) */
    { extern void keys_end(u32); keys_end(0xffffffffu); }
#endif
    home_parked=0;
#ifndef HOME_TOSS      /* diagnostic, read by nothing: pays for the call */
    home_trace[9]=*(const u16 *)(RAMB+0x448a);
#endif
}
/* Called only from the idle path after purging the slave cache. */
u32 home_claim(void)
{
    u32 q=HV(request);
    if (!q || HV(done)==q) return HV(hide) ? 1u : 0u;
    home_drawing=q;
    verdict=MVC_PLOT_RETRY;
    return 2u;
}
volatile u8 *home_append(SatVdp1 *v,volatile u8 *end,u32 count,u32 *memo)
{
    const u32 offer=UNCACHED(match_open)==1u, base=v->table[v->cur];
    volatile u8 *to;
    if (!home_drawing && !offer) return end;
    if (home_drawing && HV(clean)) {
        verdict=MVC_PLOT_OK;
        return end;
    }
    if (!home_palette_free() || end!=v->vram+base+96+32*count) { verdict=MVC_PLOT_REFUSED; return end; }
    to=home_drawing && HV(menu) ? menu_draw(v->vram,base,end,count,memo) :
        meter_menu(v->vram,base,end,count,memo,home_drawing ? live.text.row[0] : (const char *)((u32)live.text.row[0]|0x20000000u),
                  home_drawing ? 0 : 48u);     /* the offer stands below the game's own WINS, MAX COMBO and BEST TIME lines */
    verdict=to==end ? MVC_PLOT_REFUSED : MVC_PLOT_OK;
    return to;
}
void home_plotted(SatVdp1 *v,int ok)
{
    if (!home_drawing) return;
    if (!ok) verdict=MVC_PLOT_RETRY;
    serial=UNCACHED(v->started);
}
void home_complete(u32 key)
{
    (void)key;
    HV(result)=verdict;
    HV(started)=serial;
    HV(done)=home_drawing;
    home_drawing=0;
}

