/* lane speed, MVC_ROMD_BLOCK, off by default. Replaces romd_keep9.h: the store of game data (ROMD.BIN) holds whole sectors, packed when they come from the blocks behind the old end of ROMD.BIN (rb/mkblk.py).
 * The main processor waits for every read of game data, and on a console each read costs about 150 ms whatever its size. So a sector the recordings know is not read alone: its block of four sectors holds it and the
 * ones that usually follow, packed. All of them go in the store. A sector nobody recorded, a block with a wrong sum or a ROMD.BIN without blocks: the sector itself, as before, kept unpacked.
 * Two homes as before: the fighters' data area above the loaded files (in fights only) and unowned pages of the art pool, which graphics or a program part may take at any time. Units of 256 bytes, a copy never crosses 4 KB.
 * at: page * 16 + unit for the pool, 0x3000 + unit for the area. key: sector + 1 | (units - 1) << 12 | 0x8000 not packed, 0 = empty. sum: over the units as they were stored.
 * A hit is looked up before disc_suspend and does not touch sp_bounce: the music may be reading into it. After disc_suspend it is free. rk[] is in order of use, newest first; the slave alone uses all of this. */
#ifndef MVC_ROMD_KEEP_H
#define MVC_ROMD_KEEP_H
#include "rb_list.h"
#define RK_N 160u
#ifndef RB_AT
#define RB_AT 3840u      /* the blocks stand in ROMD.BIN behind its own sectors: the loader knows 160 names and all are taken */
#endif
#ifndef ROMG_ARENA
#define ROMG_ARENA 0x027b6000u
#define ROMG_ARENA_BYTES 278528u
#endif
#define RK_AREA 0x3000u
#define RA_PAGES ((ROMG_ARENA_BYTES >> 12) - 1u)      /* the last 4 KB stay free for the tables of rt.c */
#define RK_RAW(a) ((a) | 0x20000000u)
#define RK_FN static __attribute__((noinline, optimize("Os"), section(".blk_d")))
typedef struct { u16 key, at; u32 sum; } RomdKeep;
#define RK_UN(k) (((k) >> 12 & 7u) + 1u)
#define RK_BAD 0xffffu
volatile u32 mvc_romd_keep __attribute__((section(".keep_lw.on"))) = MVC_ROMD_KEEP;
volatile u32 rk_ctr[8] __attribute__((section(".lwbss")));      /* 0 requests served, 1 copies stored, 2 place taken, 3 wrong sum of a copy, 4 no room, 5 requests not served, 6 copies given up for a newer one, 7 blocks read << 16 | blocks with a wrong sum */
static RomdKeep rk[RK_N] __attribute__((section(".lwbss")));
static u32 rb_map[RB_WORDS] __attribute__((section(".blk_s"))) = RB_MAP;
extern volatile u32 ga_top;
RK_FN u32 rk_addr(u32 at) { return RK_RAW(at >= RK_AREA ? ROMG_ARENA + ((at - RK_AREA) << 8) : POOLA(at >> 4) + ((at & 15u) << 8)); }
#ifdef RK_BAD_OWN      /* failing control: pages of parts that run in place count as free */
#define RK_OWNED(o) ((o) && (o) != 0xfeu)
#else
#define RK_OWNED(o) (o)
#endif
#ifdef RK_BAD_TOP      /* failing control: the end of the loaded files is not looked at */
#define RA_FREE(at) 1u
#else
#define RA_FREE(at) (((at) - RK_AREA) << 8 >= UNCACHED(ga_top))
#endif
#ifdef MVC_DATA_RIGHT
static __attribute__((noinline, optimize("Os"), section(".fill_cart")))      /* the room for rk_put's question */
#else
RK_FN
#endif
u32 rk_mine(u32 at) { return at >= RK_AREA ? RA_FREE(at) : !RK_OWNED(pool_own[at >> 4]); }      /* nobody has taken the place */
RK_FN u32 rk_sum(const volatile u32 *s, u32 n) { u32 sum = 0x524f4d44u; do sum = ((sum << 1) | (sum >> 31)) + *s++; while (--n); return sum; }
#ifdef MVC_DATA_RIGHT
#define RK_NOROOM ((void)0)
static u32 part_room(u32 np);      /* ovl_run.h */
#else
#if MVC_COPY_IDLE
#define RK_NOROOM ((void)0)
#else
#define RK_NOROOM rk_ctr[4]++
#endif
#endif
RK_FN u32 rk_find(u32 sec) { u32 i; for (i = 0; i < RK_N && (rk[i].key & 0xfffu) != sec + 1u; i++) ; return i; }
RK_FN void rk_front(u32 i) { RomdKeep e = rk[i]; for (; i; i--) rk[i] = rk[i - 1]; rk[0] = e; }
RK_FN u32 rk_kept(u32 p)      /* a copy of a program part lies on this pool page */
{
#ifdef MVC_OVL_KEEP_H
    u32 e, i; for (e = 0; e < KEEP_N; e++) if (keep[e].g1) for (i = 0; i < KEEP_R; i++) if (p - (keep[e].r[i] >> 4) < (keep[e].r[i] & 15u)) return 1;
#endif
    return 0;
}
RK_FN u32 rk_busy(u32 p) { u32 e; for (e = 0; e < RK_N; e++) if (rk[e].key && (u32)(rk[e].at >> 4) == p) return 1; return rk_kept(p); }      /* for the ending's block: a copy of either kind lies on pool page p */
RK_FN u32 rk_in(u32 at, u32 un)      /* a place for un units in the page that begins at at */
{
    u32 e, m = 0, w = (1u << un) - 1u;
    if (at < RK_AREA ? RK_OWNED(pool_own[at >> 4]) || rk_kept(at >> 4) : *(volatile u8 *)RK_RAW((u32)&RAMB[0x4105]) != 8u) return RK_BAD;
    for (e = 0; e < RK_N; e++) if (rk[e].key && !((rk[e].at ^ at) >> 4)) m |= ((1u << RK_UN(rk[e].key)) - 1u) << (rk[e].at & 15u);
    for (e = 0; e + un <= 16u; e++) if (!(m >> e & w) && rk_mine(at + e)) return at + e;
    return RK_BAD;
}
#if MVC_RK_QUICK      /* lane speed, own switch, off by default: every sector of a block looked through all pages again (on the bench 19 ms a block, 83 at most, while the slave should draw). Now a block goes on where its last sector found room; *cur = pages seen, all of them: the store is full */
RK_FN u32 rk_place(u32 un, u32 *cur)
{
    u32 at, n;
    for (; (n = *cur) < RA_PAGES + pool_n; ++*cur) if ((at = rk_in(n < RA_PAGES ? RK_AREA + (RA_PAGES - 1u - n) * 16u : (RA_PAGES + pool_n - 1u - n) * 16u, un)) != RK_BAD) return at;
    return RK_BAD;
}
#if MVC_COPY_IDLE      /* lane speed, own switch, off by default; needs MVC_RK_QUICK, not with MVC_DATA_RIGHT. Copies of program parts held 25 of the 26 free pages of a fight and were used three times in it, while game data was thrown out and read again. Have more than IDLE_N pieces found no room in a fight without a copy being used in between, the longest unused copy gives way, one at a time.
   Nobody ever runs such a copy: keep_load copies it into a slot, on this processor, to its end, and checks its sum there. Parts that run in place are another table (ovl_run.h); their pages have an owner, and rk_in and rk_mine take only pages without one. rk_ctr[4]: upper half the uses, lower half the pieces without room since */
#ifndef IDLE_N
#define IDLE_N 4u
#endif
#ifndef IDLE_SEC
#define IDLE_SEC ".art_nw"      /* a gap in high RAM */
#endif
static __attribute__((noinline, optimize("Os"), section(IDLE_SEC))) u32 rk_room(u32 un, u32 *cur)      /* rk_place, and once more behind a copy that gave way */
{
    u32 at = rk_place(un, cur), c; Keep *k;
    if (at != RK_BAD || *(volatile u8 *)RK_RAW((u32)&RAMB[0x4105]) != 8u) return at;
    c = rk_ctr[4] + 1u;
    if ((c >> 16) != (keep_ctr[0] & 0xffffu)) c = keep_ctr[0] << 16;
    if ((c & 0xffffu) > IDLE_N) {
        for (k = keep + KEEP_N; k != keep; ) if ((--k)->g1) {
            k->g1 = 0; c &= 0xffff0000u; *cur = 0; at = rk_place(un, cur); break;
        }
    }
    rk_ctr[4] = c;
    return at;
}
#define RK_PLACE(un, full) rk_room(un, full)
#else
#define RK_PLACE(un, full) rk_place(un, full)
#endif
#define RK_FULL(full) (*(full) >= RA_PAGES + pool_n)
#define RK_AGAIN(full) (*(full) = 0)
#else
RK_FN u32 rk_place(u32 un)
{
    u32 p, at;
    for (p = RA_PAGES; p--; ) if ((at = rk_in(RK_AREA + p * 16u, un)) != RK_BAD) return at;
    for (p = pool_n; p--; ) if (!pool_own[p] && (at = rk_in(p * 16u, un)) != RK_BAD) return at;
    return RK_BAD;
}
#define RK_PLACE(un, full) (*(full) ? RK_BAD : rk_place(un))
#define RK_FULL(full) (*(full))
#define RK_AGAIN(full) ((void)0)
#endif
#if MVC_RK_FRESH      /* lane speed, own switch, off by default: a copy that something else has written over (its place is unowned again, or a program part's copy lies there) counted as good, and the fresh piece was thrown away; the next request read the disc again */
#define RK_GOOD(i) (rk_mine(rk[i].at) && rk_sum((const volatile u32 *)rk_addr(rk[i].at), RK_UN(rk[i].key) * 64u) == rk[i].sum)
#else
#define RK_GOOD(i) rk_mine(rk[i].at)
#endif
RK_FN void rk_put(u32 key, const u32 *src, u32 *full)      /* full: this block found the store full already */
{
    u32 i = rk_find((key & 0xfffu) - 1u), j, un = RK_UN(key), at; volatile u32 *d;
    if (i < RK_N && RK_GOOD(i)) { rk_front(i); return; }
    if (i == RK_N) for (i = 0; i < RK_N - 1u && rk[i].key && rk_mine(rk[i].at); i++) ;      /* an empty entry, one whose place is gone, or the oldest */
    rk[i].key = 0;
#if MVC_RK_QUICK
    j = RK_FULL(full);
    at = RK_PLACE(un, full);
#ifdef MVC_DATA_RIGHT
    if (at == RK_BAD && !j && part_room(0)) { RK_AGAIN(full); at = RK_PLACE(un, full); }
#endif
    if (at == RK_BAD) {
#else
    at = *full ? RK_BAD : rk_place(un);
#ifdef MVC_DATA_RIGHT
    if (at == RK_BAD && !*full && part_room(0)) at = rk_place(un);
#endif
    if (at == RK_BAD) {
        *full = 1;
#endif
        for (j = RK_N; j-- && at == RK_BAD; ) if (rk[j].key) { rk[j].key = 0; if (rk_mine(rk[j].at)) { rk_ctr[6]++; at = rk_in(rk[j].at & ~15u, un); } }      /* the longest unused first */
        if (at == RK_BAD) { RK_NOROOM; return; }
    }
    d = (volatile u32 *)rk_addr(at);
    for (j = 0; j < un * 64u; j++) d[j] = src[j];
    rk[i].at = (u16)at; rk[i].sum = rk_sum(src, un * 64u); rk[i].key = (u16)key; rk_front(i); rk_ctr[1]++;
}
#if MVC_RK_HIT      /* lane speed, own switch, off by default: a hit read its packed copy past the cache twice, once in longs for the sum and once byte by byte, unpacked the whole sector and copied byte by byte. Now the lines of the copy are thrown out of this processor's cache first (graphics and the store write the cartridge past it) and read through it, the unpacking stops behind the bytes asked for, and they are copied in longs */
#define RK_LIM , u8 *lim
#define RK_UNTIL lim
RK_FN u32 rk_fresh(const volatile u32 *p, u32 n)      /* the sum of n longs, through the cache */
{
    u32 a = (u32)p & 0x1ffffff0u, e = ((u32)p & 0x1fffffffu) + 4u * n;
#ifndef RK_BAD_STALE      /* without it, a failing control: old lines */
    do *(volatile u32 *)(a | 0x40000000u) = 0; while ((a += 16u) < e);
#endif
    return rk_sum((const volatile u32 *)((u32)p & 0x1fffffffu), n);
}
static __attribute__((noinline, optimize("Os"), section(".keep_lw")))
#else
#define RK_LIM
#define RK_UNTIL e
RK_FN
#endif
void rb_unpack(const volatile u8 *s, u8 *d RK_LIM)      /* pack.py: one sector. A stream that is not ours stops at the end of the sector */
{
    u8 *e = d + 2048; u32 t, n; const u8 *b;
    while (d < RK_UNTIL) {
        t = *s++;
        if (t < 128u) { n = t + 1u; if (n > (u32)(e - d)) return; do *d++ = *s++; while (--n); }
        else {
            n = (t >> 3 & 15u) + 3u; b = d - ((t & 7u) << 8 | *s++) - 1; if (n == 18u) n += *s++;
            if (n > (u32)(e - d)) return;
            do *d++ = *b++; while (--n);
        }
    }
}
RK_FN void rk_whole(u32 key, const volatile u32 *p RK_LIM)      /* the sector of a copy, into rom_tl */
{
    u32 i;
    if (key & 0x8000u) for (i = 0; i < 512u; i++) ((u32 *)rom_tl)[i] = p[i];
#if MVC_RK_HIT
    else rb_unpack((const volatile u8 *)p, rom_tl, lim);
#else
    else rb_unpack((const volatile u8 *)p, rom_tl);
#endif
}
#if MVC_RK_HIT
RK_FN void rk_out(volatile u8 *d, const u8 *s, u32 n)
{
    if (!(((u32)d | (u32)s | n) & 3u)) { volatile u32 *a = (volatile u32 *)d; const u32 *b = (const u32 *)s; n >>= 2; do *a++ = *b++; while (--n); return; }
    do *d++ = *s++; while (--n);
}
#endif
/* 1: the len bytes from byte off of sector sec are at dst. 0: read the disc. The master is told after the last one only */
RK_FN u32 rk_load(u32 sec, u32 off, u32 len, u32 dst)
{
    u32 s, i, n; volatile u32 *p; volatile u8 *d = (volatile u8 *)RK_RAW(dst);
    if (!len) return 0;
    for (s = sec; s <= sec + ((off + len - 1u) >> 11); s++) if (rk_find(s) == RK_N) { rk_ctr[5]++; return 0; }
    for (; len; sec++) {
        i = rk_find(sec); p = (volatile u32 *)rk_addr(rk[i].at); n = 0;
        if (!rk_mine(rk[i].at)) n = 2;
#ifndef RK_BAD_NOSUM      /* without it, a failing control: the sum is not looked at */
#if MVC_RK_HIT
        else if (rk_fresh(p, RK_UN(rk[i].key) * 64u) != rk[i].sum) n = 3;
#else
        else if (rk_sum(p, RK_UN(rk[i].key) * 64u) != rk[i].sum) n = 3;
#endif
#endif
        if (n) { rk[i].key = 0; rk_ctr[n]++; return 0; }
#if MVC_RK_HIT
        n = 2048u - off; if (n > len) n = len;
        rk_whole(rk[i].key, (const volatile u32 *)((u32)p & 0x1fffffffu), rom_tl + off + n);
        rk_front(i);
        rk_out(d, rom_tl + off, n); d += n;
#else
        rk_whole(rk[i].key, p);
        rk_front(i);
        n = 2048u - off; if (n > len) n = len;
        for (i = 0; i < n; i++) *d++ = rom_tl[off + i];
#endif
        len -= n; off = 0;
    }
    rk_ctr[0]++; return 1;
}
RK_FN void rk_store(u32 sec, u32 src, u32 off, u32 len)      /* after a good read from ROMD.BIN: the whole sector stands at src */
{
    u32 full = 0; (void)off; (void)len;
    rk_put((sec + 1u) | 0xf000u, (const u32 *)RK_RAW(src), &full);
}
RK_FN u32 rb_at(u32 sec)      /* the number of its block + 1, 0: nobody recorded it */
{
    u32 i, n = 1;
    if (sec >> 5 >= RB_WORDS || !(rb_map[sec >> 5] >> (sec & 31u) & 1u) || !UNCACHED(mvc_romd_keep)) return 0;
    for (i = 0; i < sec; i++) n += rb_map[i >> 5] >> (i & 31u) & 1u;
    return n;
}
/* After disc_suspend, so sp_bounce is free. 1: the recordings know sec, its block came whole and the master has its answer; the block is in the store, the place asked for last: newest. In the select music's page, the block above is full */
static __attribute__((noinline, optimize("Os"), section(".muspage"))) u32 rb_read(u32 sec, u32 dst, u32 cap)
{
    u32 i, n, off = cap >> 16, len = cap & 0xffffu, full = 0; long r = 0; volatile u8 *d = (volatile u8 *)RK_RAW(dst); const u32 *b = (const u32 *)sp_bounce; const u16 *h = (const u16 *)sp_bounce + 4;
#if RD_GO
    (void)r;
    if (off + len > 2048u || !(n = rb_at(sec)) || rd_go(RB_AT + 4u * n - 4u, sp_bounce, 4)) return 0;
#else
    if (off + len > 2048u || !(n = rb_at(sec)) || d_open("ROMD.BIN", 1) < 0) return 0;
    if (d_seek((long)(RB_AT + 4u * n - 4u)) >= 0) r = d_read(sp_bounce, 4);
    d_close();
    if (r < 8192) return 0;
#endif
    rk_ctr[7] += 0x10000u;
#ifndef RB_BAD_NOSUM      /* without it, a failing control: a wrong byte in a block is not noticed */
    if (rk_sum(b + 1, 2047u) != *b) { rk_ctr[7]++; return 0; }
#endif
    if ((h[0] & 0xfffu) != sec + 1u) return 0;
#if MVC_RK_HIT
    rk_whole(h[0], (const volatile u32 *)b + h[1], rom_tl + off + len);
    if (len) rk_out(d, rom_tl + off, len);
#else
    rk_whole(h[0], (const volatile u32 *)b + h[1]);
    for (i = 0; i < len; i++) d[i] = rom_tl[off + i];
#endif
    ovl_done(1, 0);
    for (i = h[-2]; i--; ) rk_put(h[2u * i], b + h[2u * i + 1u], &full);
    return 1;
}
#endif
