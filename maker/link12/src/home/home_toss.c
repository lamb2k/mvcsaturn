/* home_toss.c (HOME, off by default: HOME_TOSS): RESTART's black without its disc reads. At a fight's start the arcade draws for the point fighter's side (0x1920), and one side needs ROMD.BIN sectors
 * that are only in memory when that side has come up before. While the pause menu stands open they are fetched, one at a time, and entered into the fill ring the ordinary way.
 * Runs on the main CPU inside home_boundary's wait, interrupts open: the menu goes on. A sector goes into the interrupt fill buffer (IQB, rt.c) without waiting for it; the next
 * ordinary read of its address (mvc_rfx, no disc) copies it into the ring, as after a fill made in the interrupt. Nothing else asks for the disc on this CPU while the game stands;
 * the ticks of the vblank leave a busy handshake alone. Lies in the select music's page: entered only through toss_gate (sat_gfx.c), which adds the page up first. */
#include "home_api.h"
#define PG __attribute__((noinline, section(".muspage"), optimize("Os")))
#define PR __attribute__((section(".muspage_r")))
#define QUIET 4u                /* fields without a button before a read may begin (coordinator, 28 Dec) */
#ifdef TOSS_HALF
/* No read unless the stream has in hand: the level at which its refill starts (the driver's own constants, STR_BEGIN from the build), one whole read and one refill, each counted as the longest read of this pause (4 fields at
 * first; the emulator needs up to 4 without a refill and 8 with one, a slow drive 18), and 4 fields. 267 samples a field (16,000 Hz) */
#ifndef STR_BEGIN
#error STR_BEGIN must be given: STR_RING - STR_MARGIN - one refill, from the driver
#endif
#define MUSIC (s32)(STR_BEGIN + (2u * lng + 4u) * 267u)
#else
#define MUSIC 24000             /* samples the stream must have in hand: a refill begins at 20,480 free */
#endif
#ifndef TOSS_IQB
#error TOSS_IQB must be given: IQB_BASE of the linked rt.o
#endif
extern volatile u32 home_freeze, match_raw, sat_ovl_req, sat_ovl_g, sat_ovl_dst, sat_ovl_cap, sat_ovl_ok, sat_ld_hold_on, mvc_audio_sstat[32];
extern u32 sat_dk[8];
extern u8 *mvc_rfx(u32, u32);
extern void sat_fatal(u32, u32);
#ifdef TOSS_HALF
/* one word a sector: fighter 15..14, halves wanted 13..12 (1 = first KB, 2 = second), sector 11..0. Only the halves the start scene reads take a slot of the ring (nearly always one), so both fighters' sectors fit.
 * The likely ones (every second draw) stand first, then those of every fourth */
static const u8 toss_who[4] PR = {0x04, 0x10, 0x12, 0x1c};
static const u16 toss_sec[] PR = {
#ifdef TOSS_NONE
    0       /* not used: this disc reads no sector here. The list itself is not published */
#else
#error the list of sectors is not in these sources
#endif
};
#ifdef TOSS_NONE     /* the queue of presses alone: no sector, the loop goes away */
#define TOSS_N 0u
#else
#define TOSS_N (sizeof(toss_sec) / sizeof(toss_sec[0]))
#endif
#else
static const u16 toss_of[4] PR = {0x0402, 0x1007, 0x1205, 0x1c08};      /* fighter, sectors */
static const u16 toss_sec[22] PR = {
#error this form needs a list of sectors that is not in these sources
};
/* the sectors of fighter id into q from n on. Table order: both sides mixed at the end, so that what the ring cannot take (12 sectors) is missing on neither side alone */
PG static u32 toss_put(u16 *q, u32 n, u32 id)
{
    u32 i, k = 0, c;
    for (i = 0; i < 4u; i++, k += c) {
        c = toss_of[i] & 255u;
        if (toss_of[i] >> 8 == id) for (u32 j = 0; j < c; j++) q[n++] = toss_sec[k + j];
    }
    return n;
}
#endif
extern volatile u32 mvc_audio_vb;
#ifdef HOME_KEYQ
struct home_kq { void (*fn)(void); u32 was, gap, n, q[12]; };
extern struct home_kq *volatile sat_gfx_ev[64][3];
extern void toss_key(void);
#define KQ sat_gfx_ev[38][0]
#endif
#define NOW UNCACHED(mvc_audio_vb)      /* counted in every real vblank, also in a pause (sat_vblank, before the game's part), as long as sound is on; without sound nothing is ever read. NOT sat_dbg.vblanks: that counts the interrupts the game takes and stands still here (t2: no read ever began) */
__attribute__((externally_visible)) PG void toss_pre(void)
{
#ifdef TOSS_HALF
    u32 i, t = NOW, a, sr, w, id0, id1, e, lng = 4;
#else
    u16 q[16]; u32 n, i, t = NOW, a, sr, w;
#endif
    if (RAMB[0x4104] || RAMB[0x4105] != 8u) return;
#ifdef TOSS_HALF
    id0 = RAMB[0x40b1]; id1 = RAMB[0x40b5];
#ifdef HOME_KEYQ
    struct home_kq kq; kq.fn = toss_key; kq.was = kq.gap = kq.n = 0;      /* was = 0: what is held now is no new press */
    KQ = &kq;
#endif
    for (i = 0; i < TOSS_N && home_freeze; ) {
        e = toss_sec[i]; w = toss_who[e >> 14];
        if (w != id0 && w != id1) { i++; continue; }
#define SEC (e & 0xfffu)
#else
    i = RAMB[0x40b1]; a = RAMB[0x40b5];
    n = toss_put(q, 0, i);                  /* player 1 first. Recorded (j2): between YES and the start scene's own reads there is no other fill, so all 24 slots hold */
    if (i != a) n = toss_put(q, n, a);
    if (n > 12u) n = 12u;
    for (i = 0; i < n && home_freeze; ) {
#define SEC q[i]
#endif
        if (match_raw != 0xffffffffu) { t = NOW; continue; }
        if (NOW - t < QUIET || UNCACHED(sat_ld_hold_on)) continue;
        if (UNCACHED(mvc_audio_sstat[0]) && (s32)(UNCACHED(mvc_audio_sstat[12]) - UNCACHED(mvc_audio_sstat[13])) < MUSIC) continue;
        __asm__ volatile ("stc sr,%0\n\tldc %1,sr" : "=&r"(sr) : "r"(0xf0) : "memory");
        if (UNCACHED(sat_ovl_req) || !home_freeze) { __asm__ volatile ("ldc %0,sr" : : "r"(sr) : "memory"); continue; }
        sat_dk[7] = 0;
        UNCACHED(sat_ovl_g) = 0x2000u | SEC; UNCACHED(sat_ovl_dst) = TOSS_IQB; UNCACHED(sat_ovl_cap) = 2048u;
        UNCACHED(sat_ovl_ok) = 0; UNCACHED(sat_ovl_req) = 1;
        __asm__ volatile ("ldc %0,sr" : : "r"(sr) : "memory");
#ifdef TOSS_HALF
        t = NOW;
#endif
        for (a = NOW, w = 0; UNCACHED(sat_ovl_req) != 2u; ) {
            if (++w > 0x20000000u) sat_fatal(0xe8, SEC);      /* as the runtime's own waits (SPEED) */
            if (home_freeze) a = NOW;
            else if (NOW != a) __asm__ volatile ("ldc %0,sr" : : "r"(0xf0) : "memory");      /* the game goes on: its interrupt may come two fields later and must not find the handshake in use */
        }
        __asm__ volatile ("ldc %0,sr" : : "r"(0xf0) : "memory");
        a = UNCACHED(sat_ovl_ok);
        UNCACHED(sat_ovl_req) = 0;
        R8(0xfffffe92) = 0x11;      /* purge: the slave wrote the buffer behind the cache */
        if (a == 1u) {
            u32 p = SEC / 3u, k = (SEC - 3u * p) << 1;      /* first run of the sector */
#ifdef TOSS_HALF
            u32 h = e >> 12 & 3u;
            if (h == 2u) { u32 *d = (u32 *)TOSS_IQB; k++; for (a = 0; a < 256u; a++) d[a] = d[a + 256u]; }      /* only the second KB: to the front, where the runtime takes a run from */
            sat_dk[7] = ((p << 2 | k) << 1 | (h == 3u)) + 1u | 0x80000000u;
            a = p << 12 | k << 10;
            /* every 64 byte piece: one that is there already (loaded with the fighter) does not reach the fill code, and the pieces behind it would stay missing (sector 913 on t3). The first missing one enters the whole run */
            for (w = a + (h == 3u ? 2048u : 1024u); a < w; a += 64u) mvc_rfx(a, 2);
            sat_dk[7] = 0;      /* all there before: nothing may be entered later in this one's name */
#else
            sat_dk[7] = ((p << 2 | k) << 1 | 1u) + 1u | 0x80000000u;
            a = p << 12 | k << 10;
            mvc_rfx(a, 2); mvc_rfx(a + 1024u, 2);
#endif
        }
        __asm__ volatile ("ldc %0,sr" : : "r"(sr) : "memory");
#ifdef TOSS_HALF
        if (NOW - t > lng) lng = NOW - t;
#endif
        i++; t = NOW - QUIET + 1u;      /* the sound driver and the picture have their turn */
    }
#ifdef HOME_KEYQ
    while (home_freeze) __asm__ volatile ("nop" : : : "memory");      /* the queue serves the whole pause */
    KQ = 0;
#endif
}
