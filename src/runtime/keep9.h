/* Disposable copies of program parts in unowned pool pages, form 9 (lane speed). Replaces ovl_keep_final.h.
 *
 * As before: the slave alone owns the pool, the copies and every disc read; a copy never marks pool_own, graphics may take its pages at
 * any time; a hit needs every page unowned now AND the checksum over the whole copy as it was at the store.
 * New: a copy may lie in up to three runs of neighbouring pages (chosen on recorded page maps, REPORT.md "Slow fights"); the table is in order of use, newest first; an older copy goes only when that
 * makes the room, the longest unused first, and nothing is dropped when it does not. A copy used
 * within the last KEEP_HOLD requests is not dropped: two parts in turn with room for one would else push each other out for ever. The entry is as long as before (20 bytes).
 * Switch 2 keeps the old rule in full (one run, table filled in turn, one entry lost at every store), for A/B arms from one saved point. */
#ifndef MVC_OVL_KEEP_H
#define MVC_OVL_KEEP_H
#ifndef KEEP_N
#define KEEP_N 32u
#endif
#define KEEP_R 3u
#define KEEP_HOLD 12u
typedef struct { u16 g1, nb; u32 base, sum; u16 r[KEEP_R], t; } Keep;   /* g1: group + 1, 0 empty; nb: bytes (largest part 43,792); r: first pool index << 4 | pages, 0 none; t: keep_ctr[7] at the last use */
#ifndef KEEP_FN      /* the Saturn build */
#define KEEP_FN static __attribute__((noinline, optimize("Os"), section(".keep_lw")))      /* ovl_run.h uses it too */
#define KEEP_HI static __attribute__((noinline, optimize("Os"), section(".blk_k")))      /* high RAM 0x0600f1c0.., the free part of the speed lane's block (BLOCK-20K.txt) */
#if MVC_BOSS_GIVE
#define KEEP_NEW
#else
#define KEEP_NEW if (mvc_ovl_keep != 2u)
#endif
#define KEEP_CART static __attribute__((noinline, optimize("Os"), ROOM_SEC(".keep_c")))
#ifndef MVC_OVL_KEEP_START
#define MVC_OVL_KEEP_START MVC_OVL_KEEP
#endif
volatile u32 mvc_ovl_keep __attribute__((section(".keep_lw.on"))) = MVC_OVL_KEEP_START;   /* run time switch: 0 off, 1 on, 2 the old rule of ovl_keep_final.h */
volatile u32 keep_ctr[8] __attribute__((section(".lwbss")));   /* 0 hits, 1 stores, 2 pages claimed, 3 checksum failed, 4 no room, 5 copies in more than one run, 6 copies dropped for room, 7 requests looked up here (all that do not run in place) */
static Keep keep[KEEP_N] __attribute__((section(".lwbss")));
static u32 keep_next __attribute__((section(".lwbss")));      /* old rule only */
static u32 keep_seen[16] __attribute__((section(".lwbss")));      /* one bit a group: it was read from the disc before */
#endif
static __attribute__((noinline)) u32 keep_copy(volatile u32 *d, const volatile u32 *s, u32 n)
{
    u32 sum = 0, w;
    do { w = *s++; *d++ = w; sum = ((sum << 1) | (sum >> 31)) + w; } while (--n);
    return sum;
}
static __attribute__((noinline, optimize("Os"))) Keep *keep_find(u32 g) { u32 i; for (i = 0; i < KEEP_N; i++) if (keep[i].g1 == g + 1u) return &keep[i]; return 0; }
KEEP_CART u32 keep_owned(const Keep *k) { const u16 *r = k->r; u32 i, j, n; for (i = KEEP_R; i--; r++) for (j = *r >> 4, n = *r & 15u; n--; j++) if (pool_own[j]) return 1; return 0; }
/* Runs for np pages from the top down (graphics allocates from the bottom up), at most `most` of them into r: the first run that holds the rest, else the longest there is.
   m: one bit a page that must stay (a kept copy). 0: no room. */
KEEP_HI u32 keep_room(u32 *m, u32 np, u32 most, u16 *r)
{
    while (np && most--) {
        u32 n = 0, bi = 0, bn = 0; int i;
        for (i = (int)pool_n; i-- > 0; ) {
            if (pool_own[i] || (m[(u32)i >> 5] >> (i & 31) & 1u)) n = 0;
            else {
                if (n && pool_pg[i] + 1u != pool_pg[i + 1]) n = 0;
                if (++n > bn) { bn = n; bi = (u32)i; if (n == np) break; }
            }
        }
        if (!bn) return 0;
        np -= bn; *r++ = (u16)(bi << 4 | bn);
        while (bn--) { m[bi >> 5] |= 1u << (bi & 31u); bi++; }
    }
    return !np;
}
#define KEEP_MAP 22u      /* 704 pages */
KEEP_HI void keep_map(u32 *m, u32 n)      /* the pages of the first n entries */
{
    u32 i, j, c; const Keep *k = keep;
    for (i = 0; i < KEEP_MAP; i++) m[i] = 0;
    for (; n--; k++) if (k->g1) for (i = 0; i < KEEP_R; i++) for (j = k->r[i] >> 4, c = k->r[i] & 15u; c--; j++) m[j >> 5] |= 1u << (j & 31u);
}
KEEP_HI int keep_run(u32 np) { u32 m[KEEP_MAP]; u16 r; keep_map(m, KEEP_N); return keep_room(m, np, 1, &r) ? (int)(r >> 4) : -1; }      /* ovl_run.h: neighbours only, no copy is dropped */
/* Footer (last 8 bytes): u16 code bytes, u16 relocation count, u32 offset of the range list (0 none). Adds delta to every position, publishes the range list. 0: bad footer. */
static __attribute__((noinline, optimize("Os"))) u32 ovl_fix(u32 dst, u32 nb, u32 delta)
{
    volatile u8 *d = (volatile u8 *)(dst | 0x20000000u); u32 f = *(volatile u32 *)(d + nb - 8u), oo = *(volatile u32 *)(d + nb - 4u), nr = f & 0xffffu;
    volatile u16 *p = (volatile u16 *)(d + (f >> 16));
    if ((f >> 16) + 2u * nr + 8u > nb || oo > nb) return 0;
    if (delta) for (; nr; nr--) { volatile u16 *w = (volatile u16 *)(d + *p++); u32 v = (((u32)w[0] << 16) | w[1]) + delta; w[0] = (u16)(v >> 16); w[1] = (u16)v; }
    UNCACHED(sat_ovl_opxa) = oo ? dst + oo : 0;
    return 1;
}
KEEP_HI u32 keep_move(const u16 *r, u32 at, u32 nb, u32 back)      /* the copy (back: into the slot), run by run; one sum of all */
{
    u32 sum = 0, n;
    at |= 0x20000000u;
    for (; nb; nb -= n, at += n, r++) {
        u32 p = POOLA(*r >> 4);
        n = (*r & 15u) << 12; if (n > nb) n = nb;
        sum = (sum << 5 | sum >> 27) ^ keep_copy((volatile u32 *)(back ? at : p), (const volatile u32 *)(back ? p : at), (n + 3u) >> 2);
    }
    return sum;
}
KEEP_HI void keep_front(Keep *k) { Keep e = *k; for (; k != keep; k--) *k = k[-1]; *k = e; }
/* 1: the group is in the slot, relocated, its range list published. */
KEEP_HI u32 keep_load(u32 g, u32 dst, u32 cap)
{
    Keep *k = keep_find(g); u32 why = 2;
    keep_ctr[7]++;
#if MVC_END_BLOCK
    if (!k) { if (RAMB[0x4105] == 28u && !(sel_whole((u32)k) >> 16 & 1u)) { k = (Keep *)blk_load(dst); __asm__("" : "+r" (k)); } return (u32)k; }      /* the ending: end_block.h */
#else
    if (!k) return 0;
#endif
    if (k->nb <= cap && !keep_owned(k)) {
        why = 3;
        if (keep_move(k->r, dst, k->nb, 1) == k->sum && ovl_fix(dst, k->nb, dst - k->base)) { keep_ctr[0]++; k->t = (u16)keep_ctr[7]; KEEP_NEW keep_front(k); return 1; }
    }
    k->g1 = 0; keep_ctr[why]++;
    return 0;
}
#if MVC_PART_ROOM      /* lane speed, own switch, off by default; needs MVC_BOSS_GIVE. A part whose copy found no room was read from the disc again and again (45 times in a row on sa1) while old parts that run in place and were not asked for in a long time held 24 to 34 pages. Now, when a part is refused that was also the part read from the disc before, the idle part unused for the longest time, at least ROW_AGE requests, gives its pages back (ovl_run.h, ovr_give), in every fight. The last fight keeps its own rule beside it */
#define PART_ROW keep_seen[15]      /* the last two parts read from the disc, 16 bits each: the unused half of the table (240 parts, 512 bits) */
#ifndef ROW_AGE
#define ROW_AGE 13u      /* one more than KEEP_HOLD */
#endif
#endif
/* 1 from the second disc read of a group on. Most groups of a fight are read once: a copy of those would only take the room of something useful. */
KEEP_CART u32 keep_again(u32 g)
{
    u32 *w = &keep_seen[(g >> 5) & 15u], b = 1u << (g & 31u), was = *w & b;
    *w |= b;
#if MVC_PART_ROOM
    PART_ROW = PART_ROW << 16 | g;
#endif
    return was;
}
#if MVC_BOSS_GIVE      /* lane speed, own switch, off by default; needs MVC_SEL_MUSIC (its page holds the body) */
/* The last fight only (stage 9). Onslaught calls eight small parts every update, one for each cartridge slot; a ninth puts them all out. With few empty pages the eight have copies, which are never old enough to go, and the ninth comes from the disc every time, while pages of parts that run in place and were not asked for in a long time lie idle.
   When copies are refused in a row (the GIVE_TURN-th refusal, never more than GIVE_GAP requests between two), the idle part unused for the longest time, at least GIVE_AGE requests, gives its pages back (ovl_run.h) and the search starts again. */
#define GIVE_TURN 6u
#define GIVE_GAP 24u
#ifndef GIVE_AGE
#define GIVE_AGE 50u
#endif
#define GIVE_FN static __attribute__((noinline, optimize("Os"), section(".muspage")))
static u32 ovr_give(void);
#ifdef MVC_DATA_RIGHT
static u32 part_room(u32 np);
#endif
static u16 give_n __attribute__((section(".lwbss"))), give_t __attribute__((section(".lwbss")));      /* refusals in a row; keep_ctr[7] at the last one */
#ifdef GIVE_BAD_STAGE      /* failing control: in every fight */
#define GIVE_STAGE 1
#else
#if MVC_CRAWL_GIVE      /* lane speed, own switch, off by default; needs MVC_BOSS_GIVE. In every fight: four fighters and two shared big parts want four places in a double team super; with few empty pages the copies are refused and the same parts come from the disc again and again (M10 on). Asked in the page (ovr_give), .blk_k has no room */
#define GIVE_STAGE 1
#define GIVE_LAST (RAMB[0x4113] == 9u)
#ifndef GIVE_AGAIN
#define GIVE_AGAIN 3u
#endif      /* refusals of a part that was among the last four refused ones, GIVE_GAP requests apart at the most */
static u32 give_4 __attribute__((section(".hwbss_e")));      /* the last four refused parts, a byte each */
#else
#if MVC_PART_ROOM
#define GIVE_STAGE 1
#else
#define GIVE_STAGE (RAMB[0x4113] == 9u)
#endif
#endif
#endif
KEEP_FN u32 give_room(void) { return sel_whole(0) == SM_OK ? ovr_give() : 0; }      /* the page's sum is looked at before every call */
#endif
/* After a good disc read: the relocated group is still in its slot (only the slave rewrites slots). */
KEEP_HI void keep_store(u32 g, u32 dst, u32 nb)
{
    Keep *k = keep_find(g); u32 m[KEEP_MAP], n, j; u16 r[KEEP_R];
#if MVC_BOSS_GIVE      /* the old rule (switch 2) is left out: makes the room */
    enum { old = 0 };
#else
    u32 old = mvc_ovl_keep == 2u;
#endif
    if (k) k->g1 = 0;
#ifdef MVC_DATA_RIGHT
    if (!part_room((nb + 4095u) >> 12)) return;
#endif
    if (old) { k = &keep[keep_next]; keep_next = (keep_next + 1u) % KEEP_N; k->g1 = 0; }
    else for (n = 0; n < KEEP_N; n++) if (keep[n].g1 && keep_owned(&keep[n])) keep[n].g1 = 0;      /* graphics took a page: that copy is gone */
    for (n = KEEP_N; ; ) {      /* all copies stay; else without the last one, the last two .. in order of use */
        for (j = 0; j < KEEP_R; j++) r[j] = 0;
        keep_map(m, n);
        if (keep_room(m, (nb + 4095u) >> 12, old ? 1u : KEEP_R, r)) break;
        while (n && !keep[n - 1u].g1) n--;
        if (old || !n-- || (u16)(keep_ctr[7] - keep[n].t) <= KEEP_HOLD) {
#if MVC_BOSS_GIVE
            if (GIVE_STAGE && give_room()) { n = KEEP_N; continue; }
#endif
            keep_ctr[4]++; return;
        }
    }
    if (!old) {
        for (j = n; j < KEEP_N; j++) if (keep[j].g1) { keep[j].g1 = 0; keep_ctr[6]++; }
        for (k = keep; k < keep + KEEP_N - 1 && k->g1; k++) ;      /* an empty entry, else the oldest */
    }
    k->g1 = (u16)(g + 1u); k->nb = (u16)nb; k->base = dst; k->t = (u16)keep_ctr[7];
    for (j = 0; j < KEEP_R; j++) k->r[j] = r[j];
    k->sum = keep_move(r, dst, nb, 0);
    if (!old) keep_front(k);
    keep_ctr[1]++; if (r[1]) keep_ctr[5]++;
}
#endif
