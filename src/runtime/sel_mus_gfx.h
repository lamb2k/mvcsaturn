/* sel_mus_gfx.h: the pool's side (in sat_gfx.c behind pool_own). The music's pages count as free for everybody and go the moment anybody finds no other: every decision of the loader is the one it takes without the music. */
#include "sel_mus.h"
#if MVC_PAGE_ROOM      /* lane speed, own switch, off by default: two helpers move out of the music's page, which is full. Resident code: may be called at any time */
#define SM_OUT(s) __attribute__((noinline, section(s), optimize("Os")))
#else
#define SM_OUT(s) MPAGE
#endif
SM_OUT(".blk_d") static u32 sel_sweep(u32 from, u32 to, u32 most)      /* the first pages of an owner get another; returns how many */
{
    u8 *p = pool_own; u32 i, n = 0;
    for (i = pool_n; i-- && n < most; p++) if (*p == from) { n++; *p = (u8)to; }
    return n;
}
#define sel_count(give) sel_sweep(SM_OWN, (give) ? 0u : SM_OWN, 999u)
MPAGE u32 sel_give(void) { SM_MODE |= SM_DONE; return sel_count(1); }
SM_RES(a) static u32 sel_yield(void)      /* somebody finds no page: the music's go first, and this visit stays silent even if there were none */
{
#ifndef SM_BAD_YIELD      /* failing control: the music keeps its pages */
    u32 n;
    SM_MODE |= SM_DONE;
    if (SM_GOT && (n = sel_count(1))) return n;
#endif
    return ovr_yield();
}
SM_RES(b) static u32 sel_idle(void)
{
    u32 n = ovr_idle();
#ifndef SM_BAD_IDLE       /* failing control: the loader sees fewer free pages */
    if (SM_GOT) n += sel_count(0);      /* no tune, no pages */
#endif
    return n;
}
MPAGE u32 sel_take(void)      /* called with none taken */
{
    if (sel_sweep(0, 0, 999u) < SM_PAGES + 64u) return 0;      /* 64: the graphics of the screen itself */
    return sel_sweep(0, SM_OWN, SM_PAGES);
}
SM_OUT(".text") u32 sel_page(u32 k)
{
    const u8 *o = pool_own; const u16 *p = pool_pg; u32 i;
    for (i = pool_n; i--; p++) if (*o++ == SM_OWN && !k--) return 0x22400000u + ((u32)*p << 12);      /* POOLA past the cache */
    return 0;
}
MPAGE u32 sel_gate(void)      /* 1: somebody chooses, the tune may be read and played, 2: not yet, but the driver must be called on, 0: over */
{
    u32 w = SM_MODE, m;
    for (m = 0; m < 2u; m++) {      /* the player's first pick is open. The byte of the last fight can still be there when the screen opens: only a player seen with an open pick can have picked */
        if (SNAP_SEL[m] == 1u) w |= SM_SEEN << m;
#ifndef SM_BAD_PICK       /* failing control: a pick is not seen */
        else if (SNAP_SEL[m] > 1u && w & SM_SEEN << m) w |= SM_DONE;
#endif
    }
    SM_MODE = w;
#ifdef SM_NEVER           /* test arm: the tune is never due */
    return 0;
#endif
    m = w & 0xffffu;
    if ((m != 4u && m != 0x1004u) || w & SM_DONE) return 0;      /* the select screen from the title (0) or after a continue (16), nobody has picked */
    return w >> 17 & 3u ? 1u : 2u;
}
/* the driver's two entries: resident. The page is entered only while SM_OK stands */
int mvc_audio_service0(const MvcAudioDisc *d, unsigned flags), sm_service(const MvcAudioDisc *d, unsigned flags), mvc_audio_release0(const MvcAudioDisc *d);
void sm_got(const MvcAudioDisc *d, u32 *g, long r);
SM_RES(b) static u32 sel_whole(u32 w)      /* a select screen opens that may have the tune: the page's sum (HOME's: turn left by one, add), about a millisecond, once a visit */
{
    const u32 *p = (const u32 *)SM_PAGE; u32 v = 0x484d454eu, n = 1023u;
    do v = (v << 1 | v >> 31) + *p++; while (--n);
    return w | (v == *p ? SM_OK : SM_DONE);
}
SM_RES(a) int mvc_audio_service(const MvcAudioDisc *d, unsigned flags)
{
    u32 *g = &SM_MODE, w = *g, m = SNAP_ST[0];
    if (m != (w & 0xffu)) {      /* a new screen: also takes the marks away */
#if MVC_BK_KEEP      /* lane speed: end_block.h looks at the live mode and may have read its first piece before this step sees the ending: those marks (bits 25 on, set in mode 28 only) stay when the new screen is 28, and go with the next one */
        w = m | (w & 0xffu) << 8 | (w & (m == 28u ? 0x1f000000u : SM_OK));      /* a fade goes on */
#else
        w = m | (w & 0xffu) << 8 | (w & SM_OK);      /* a fade goes on */
#endif
#if MVC_PICK_CALL
        if (m == 4u) w = sel_whole(w);
#else
        if (w == 4u || w == 0x1004u) w = sel_whole(w);
#endif
        *g = w;
    }
    return (w & SM_OK ? sm_service : mvc_audio_service0)(d, flags);
}
SM_RES(c) int mvc_audio_release(const MvcAudioDisc *d) { if (SM_PEND) sm_got(d, &SM_MODE, 0); return mvc_audio_release0(d); }
#ifdef HOME_TOSS      /* HOME: the main CPU, from the pause (home_boundary). The body lies in the page: only when it adds up */
extern void toss_pre(void);
SM_RES(c) void toss_gate(void) { if (sel_whole(0) & SM_OK) toss_pre(); }
#endif
