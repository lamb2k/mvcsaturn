/* sel_mus_snd.h: the driver's side (at the end of mvc_audio.c). The two calls that the graphics make come here first; the driver behind them is unchanged and knows nothing of the tune: str_on stays 0.
   Reading: ten sectors a time into the bounce buffer, only on the slave's idle calls and when the driver has nothing to do (mvc_audio_more as it has just set it). The file is open only while a read is on its
   way (GFS has one handle); in that time, some fields, the driver behind is not called, so nobody can open over it, and a call that opens a file comes through mvc_audio_release, which stops the read: what it
   brought is dropped and read again later. That costs the tune nothing, it plays out of the cart.
   Playing: the ring and the slot of the fight music, 11,025 Hz, filled from the cart, 4 KB a call. The reader is taken from the slot's call address alone (units of 4,096 samples), so it is never ahead of the truth. */
extern u32 sat_gfx_ev[64][3];
#include "low_room.h"
#include "sel_mus.h"
#define SM_STEP 10u
#if MVC_SEL_EARLY        /* lane speed, off by default: the tune starts sooner; the smallest values that hold at all twelve drive settings (g3c) */
#define SM_START 11u        /* 20 KB are in the cart */
#define SM_PRE 12288u
#else
#define SM_START 41u        /* next sector of the file (0 the head) when the ring may be filled: 7.4 s are in the cart */
#define SM_PRE 45056u       /* samples in the ring at the first tone */
#endif
#define SM_TOTAL ((str_end + 4095u) >> 11)      /* sectors of the file with its head */
#define SM_BASE(g) u32 *g = &SM_W(8); __asm__("" : "+r" (g))      /* one address for all eight words */
#define GW(k) g[(k) - 8]
#define SM_MARK (-127L)      /* a small constant, no literal. SM_LAST: always the buffer's last long but for a short last piece, past the cache */
#define SM_LAST(n) (*(volatile long *)((u32)(bounce + (n) * 2048u - 4u) | 0x20000000u))
/* the read on its way: it has just ended (r its status) or it is stopped (r 0). A whole one goes to the cart, an error gives the tune up */
MPAGE void sm_got(const MvcAudioDisc *d, u32 *g, long r)
{
    u32 n = GW(10), i, k = GW(9); u32 *t; const u32 *s = (const u32 *)bounce;
    if (!n) return;
    GW(10) = 0;
#if MVC_BOUNCE_OWN
    if (r > 0 && SM_LAST(n) == SM_MARK) r = 0;      /* whole, says the library, but its last long never came: read again */
#endif
    if (r <= 0) { d->nwstop(); for (i = 4000000UL; !d->nwpoll() && --i; ) ; }      /* closed only after the stop is confirmed */
    d->close(); mvc_audio_disc_end();
    if (r <= 0) { if (r) sel_give(); return; }
    GW(9) = k + n;
    for (n += --k; k < n; k += 2u) {
        if (!(t = (u32 *)sel_page(k >> 1))) return;      /* the pages went to somebody else in the meantime: sel_gate says so */
        for (i = 1024; i--; ) *t++ = *s++;
    }
}
MPAGE1 static inline void sm_read(const MvcAudioDisc *d, u32 *g)
{
    static const char name[10] __attribute__((section(".muspage_r"))) = "MUS02.BIN";
    const u32 *h = (const u32 *)bounce; u32 k = GW(9), n;
    mvc_audio_disc_begin();
    if (d->open(name) < 0) goto bad;
    if (!k) {
        if (d->read(bounce, 1) < 2048 || h[5] > SM_PAGES * 4096u || !sel_take()) goto bad;
        str_pitch = h[2]; str_ls = h[4]; str_end = h[5]; GW(9) = k = 1;
    } else if (d->seek((long)k) < 0) goto bad;
    n = SM_TOTAL - k; if (n > SM_STEP) n = SM_STEP;
#if MVC_BOUNCE_OWN
    SM_LAST(n) = SM_MARK;
#endif
    if (d->nwbegin(bounce, (long)n) < 0) goto bad;
    GW(10) = n;
    return;
bad: d->close(); mvc_audio_disc_end(); sel_give();
}
/* the ring: one piece a call */
MPAGE1 static inline void sm_ring(u32 *g, u32 ok)
{
    volatile u16 *t = &SLOT(STR_SLOT, 0); u32 u = GW(15), w = GW(14), p = GW(13), n, a, on = GW(11);
    if (on) {
        t[(0x25B00408UL - 0x25B00240UL) / 2] = (u16)(STR_SLOT << 11);
        n = (t[(0x25B00408UL - 0x25B00240UL) / 2] >> 7) & 0xfu;
        if (n < 15u) GW(15) = u += (n - u) & 0xfu;
        u = (u - (u >> 4)) << 12;      /* the reader is here or up to 4,095 samples further */
        if (on == 1u && (!ok || (long)(w - u) < 12288)) { GW(8) |= SM_DONE; GW(11) = on = STR_TL; GW(12) = VB; }      /* a pick, or the disc did not keep up: out while there is tune in the ring */
        if (on > 1u) {
#ifndef SM_BAD_FADE        /* failing control: cut off */
            n = VB - GW(12); GW(12) = VB;      /* 1.5 dB a field, 7.5 dB a call at most: a load that holds the slave for 0.4 s makes steps, not a cut */
            GW(11) = on += (n > 5u ? 5u : n) * 4u;
            if (on < STR_TL + 108u) { t[6] = (u16)on; return; }
#endif
            t[0] = (u16)(PCM8 | LOOP_NORMAL | (STR_LIMIT >> 16) | KEY_EXECUTE); GW(11) = 0; return;
        }
    } else if (GW(9) < SM_START || !ok) return;
    a = w % STR_RING;
    n = 4096u - (p & 4095u);
    if (n > STR_RING - a) n = STR_RING - a;
    if (n > str_end - p) n = str_end - p;
    if (w + n <= u + STR_RING - 4096u && p + n <= (GW(9) - 1u) << 11) {
        u32 q = sel_page(p >> 12); if (!q) return;
        scsp_copy(STR_LIMIT + a, (const u8 *)(q + (p & 4095u)), n);
        GW(14) = w += n; p += n; GW(13) = p == str_end ? str_ls : p;
    }
    if (!on && w >= SM_PRE) {
        static const u16 v[11] __attribute__((section(".muspage_r"))) = { (u16)STR_LIMIT, 0, (u16)STR_RING, 0x001fu | 1u << 5, 0x001fu, STR_TL, 0, 0, 0, 0, (u16)(7u << 13) };
        const u16 *q = v + 11; volatile u16 *y = t + 12;
        __asm__("" : "+r" (q));      /* a table and a loop: half the size of eleven stores */
        do *--y = *--q; while (y != t + 1);
        t[8] = (u16)str_pitch;
        t[0] = (u16)(PCM8 | LOOP_NORMAL | (STR_LIMIT >> 16) | KEY_ON | KEY_EXECUTE);
        GW(11) = 1;
    }
}
#if MVC_PICK_CALL
/* lane speed, off by default: the fighter's or helper's name called at a pick (class 0, 0x80 and up) is a clip on the disc, and the loads of the picked files left it no idle moment: M10 plays none of them */
MPAGE u32 pk_waits(void)
{
    const Key *k, *e; const Play *p; u32 i, j, c, w, n = 0;
    if (!bound_s) return 0;
    e = key_table + key_count;
    for (i = 0; i < MAX_REQ; i++)
        if ((c = S->req[i]) != NOCLIP && !S->clip_addr[c])
            for (k = key_table; k < e && !k->slot; k++)
                if (k->id >= 0x80u && be16(((const Seg *)((const u8 *)key_table - 32 + be16(k->off)))->clip) == c) {
                    n = 1;
                    for (p = play, j = MAX_PLAYS; j--; p++) {      /* the master's list, past the cache */
                        const Play *q = (const Play *)((u32)p | 0x20000000u);
                        if (q->used && q->clip == c && (long)(w = VB - q->due + 8u) > 30 && w * (735u * (1024u + (q->pitch & 1023u)) >> (26u - (q->pitch >> 11 & 15u))) >= be16(cp(c)->samples)) { S->req[i] = NOCLIP; n = 0; }      /* over in the arcade by the time it is read (8 fields; the rule of wait_clip): asked for again every field, taken back every field, given up by the master */
                    }
                    if (n) return 1;
                    break;
                }
    return 0;
}
#endif
MPAGE int sm_service(const MvcAudioDisc *d, unsigned flags)
{
    SM_BASE(g); 
#ifdef SM_SLOW_IDLE
    u32 ok = sel_gate(), due = ok;
#else
    u32 due = sel_gate(), ok = due & 1u;
#endif
    int used; long r;
#if MVC_PICK_CALL
    if ((u8)GW(8) == 4u && !ok && pk_waits() && (used = pk_go(flags)) != 0) return used;
#endif
    if (!ok) {
        sm_got(d, g, 0);
        if (GW(9)) { GW(9) = 0; sel_give(); }      /* once: the search is long */
        if (!GW(11)) GW(13) = GW(14) = GW(15) = 0;
    } else if (GW(10) && (r = d->nwpoll()) != 0) { sm_got(d, g, r); return 1; }
    sm_ring(g, ok);
    if (GW(10)) return 0;
    used = mvc_audio_service0(d, flags);
    if (ok && !used && !mvc_audio_more && (flags & 13u) == 13u && (!GW(9) || GW(9) < SM_TOTAL) && !d->preempt()) sm_read(d, g);      /* 13: DISC, IDLE, SLAVEIDLE */
#ifdef SM_SLOW_IDLE       /* control: g1's form */
    if (((u8)GW(8) & 0xfcu) != 8u) mvc_audio_more = 1;      /* every vblank outside a fight: the screens must be seen in their order */
#else
    mvc_audio_more |= due | GW(14);      /* every vblank while the tune is due, loads, plays, fades and until its words are cleared (14 is not 0 while it sounds); else as without it */
#endif
    if (
#if MVC_PICK_CALL
        (u8)GW(8) != 4u &&
#endif
        !(due | GW(9) | GW(10) | GW(11) | GW(14))) GW(8) &= ~SM_OK;      /* over and quiet: the gate no longer comes here */
    return used;
}
