/* Disposable copies of single ROMD sectors in unowned pool pages (same rules as ovl_keep_final.h; include after it, inside sat_gfx.c, after rom_tl).
 *
 * The slave owns the pool allocator and every disc read. A copy never marks pool_own: graphics or an overlay copy may take the page at
 * any time. A hit needs the page unowned now AND the stored checksum to match what was copied back; anything else is read from the disc
 * as before. The lookup runs BEFORE disc_suspend, so a hit neither waits for nor throws away a music read, and opens no file.
 * rk[] is kept in order of use: the first entry is the newest, the last one is replaced. Two sectors to a 4 KB page. */
#ifndef MVC_ROMD_KEEP_H
#define MVC_ROMD_KEEP_H
#ifndef RK_N
#ifdef MVC_ROMD_PIECE
#define RK_N 160u      /* 80 pages: a four-secret fight goes round about 30 pieces and 90 single sectors */
#else
#define RK_N 48u
#endif
#endif
typedef struct { u16 s1, at; u32 sum; } RomdKeep;      /* s1: sector + 1, 0 empty; at: pool index * 2 + half */
#ifndef RK_RAW
#define RK_RAW(a) ((a) | 0x20000000u)
#endif
#define RK_FN static __attribute__((noinline, optimize("Os"), section(".keep_lw")))
#define RK_HI static __attribute__((noinline, optimize("Os")))      /* high RAM: fill_poll moved to low RAM makes the room */
volatile u32 mvc_romd_keep __attribute__((section(".keep_lw.on"))) = MVC_ROMD_KEEP;      /* run time switch (A/B arms poke it) */
volatile u32 rk_ctr[8] __attribute__((section(".lwbss")));      /* 0 hits, 1 stores, 2 page taken, 3 checksum failed, 4 no room, 5 misses, 6 and 7 pieces and pairs served / read */
#ifdef RK_TAIL      /* the longer table goes after everything else and the old one leaves its space, so nothing in low RAM moves */
u8 rk_gap[48u * sizeof(RomdKeep)] __attribute__((section(".lwbss"), aligned(4)));
static RomdKeep rk[RK_N] __attribute__((section(".lwbss_tail")));
#else
static RomdKeep rk[RK_N] __attribute__((section(".lwbss")));
#endif

RK_HI u32 rk_copy(u32 d_, u32 s_, u32 n)      /* n words; the checksum of what was read */
{
    volatile u32 *d = (volatile u32 *)d_; const volatile u32 *s = (const volatile u32 *)s_; u32 sum = 0x524f4d44u, w;
    do { w = *s++; *d++ = w; sum = ((sum << 1) | (sum >> 31)) + w; } while (--n);
    return sum;
}
#define RK_ADDR(at) (POOLA((at) >> 1) + 2048u * ((at) & 1u))
/* Newest first: entry i moves to the front. */
RK_HI void rk_front(u32 i) { RomdKeep e = rk[i]; for (; i; i--) rk[i] = rk[i - 1]; rk[0] = e; }
/* A half page nobody uses, from the top down; 0xffff: none. */
RK_HI u32 rk_place(void)
{
    int i; u32 e, used;
    for (i = (int)pool_n - 1; i >= 0; i--) {
        if (pool_own[i]) continue;
#ifdef MVC_OVL_KEEP_H
        for (e = 0; e < KEEP_N; e++) if (keep[e].g1 && (u32)i - keep[e].ix < keep[e].np) break;
        if (e < KEEP_N) { i = keep[e].ix; continue; }
#endif
        for (used = e = 0; e < RK_N; e++) if (rk[e].s1 && (rk[e].at >> 1) == (u32)i) used |= 1u << (rk[e].at & 1u);
        if (used != 3u) return 2u * (u32)i + (used & 1u);
    }
    return 0xffffu;
}
/* 1: len bytes at off of sector sec are at dst. 0: read the disc. */
RK_FN u32 rk_load(u32 sec, u32 off, u32 len, u32 dst)
{
    u32 i, j, why = 2;
    for (i = 0; i < RK_N && rk[i].s1 != sec + 1u; i++) ;
    if (i == RK_N) { rk_ctr[5]++; return 0; }
    if (!pool_own[rk[i].at >> 1]) {
        u32 sum = rk_copy((u32)rom_tl, RK_RAW(RK_ADDR(rk[i].at)), 512);
        why = 3;
#ifdef RK_BAD_NOSUM      /* the failing control of the test */
        sum = rk[i].sum;
#endif
        if (sum == rk[i].sum) {
            volatile u8 *d = (volatile u8 *)RK_RAW(dst);
            if (!((off | len | dst) & 3u) && len) rk_copy(RK_RAW(dst), (u32)rom_tl + off, len / 4u);
            else for (j = 0; j < len; j++) d[j] = rom_tl[off + j];
            rk_front(i); rk_ctr[0]++; return 1;
        }
    }
    rk[i].s1 = 0; rk_ctr[why]++;
    return 0;
}
#ifdef MVC_ROMD_PIECE
/* An overlay copy lies on this page. */
RK_FN u32 rk_kept(u32 p)
{
#ifdef MVC_OVL_KEEP_H
    u32 e; for (e = 0; e < KEEP_N; e++) if (keep[e].g1 && p - keep[e].ix < keep[e].np) return 1;
#endif
    return 0;
}
/* len bytes (more than one sector) from the start of sector sec, all of them kept: 1. Nothing is told to the master before the last sector is right. */
RK_FN u32 rk_many(u32 sec, u32 len, u32 dst)
{
    u32 i, s, n = (len + 2047u) >> 11;
    if (UNCACHED(mvc_romd_keep) < 2u) return 0;
    for (s = sec; s < sec + n; s++) {
        for (i = 0; i < RK_N && rk[i].s1 != s + 1u; i++) ;
        if (i == RK_N) { rk_ctr[7]++; return 0; }
    }
    for (s = sec; len; s++) { n = len > 2048u ? 2048u : len; if (!rk_load(s, 0, n, dst)) { rk_ctr[7]++; return 0; } dst += n; len -= n; }
    rk_ctr[6]++; return 1;
}
#endif
/* After a good one sector read. src: rom_tl (the slave's own, so the master may already go on), or the fill slot BEFORE the master is told. */
RK_FN void rk_store(u32 sec, u32 src)
{
    u32 i, at;
    for (i = 0; i < RK_N - 1u && rk[i].s1; i++) ;      /* an empty entry, else the oldest */
#ifdef MVC_ROMD_PIECE      /* a piece shares sectors with the fills: one entry a sector. A full table gives the oldest entry's own place again */
    { u32 j; for (j = 0; j < RK_N; j++) if (rk[j].s1 == sec + 1u) { i = j; break; } }
    at = rk[i].s1 && !pool_own[rk[i].at >> 1] && !rk_kept(rk[i].at >> 1) ? rk[i].at : 0xffffu;
    rk[i].s1 = 0;
    if (at == 0xffffu)
#else
    rk[i].s1 = 0;
#endif
    at = rk_place();
    if (at == 0xffffu) { rk_ctr[4]++; return; }
    rk[i].at = (u16)at;
    rk[i].sum = rk_copy(RK_ADDR(at), src, 512);
    rk[i].s1 = (u16)(sec + 1u);
    rk_front(i); rk_ctr[1]++;
}
#endif
