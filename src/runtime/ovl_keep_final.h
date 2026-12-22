/* Disposable overlay copies in unowned pool pages.
 *
 * The slave owns the pool allocator and all overlay disc reads, so it can keep a
 * copy of a loaded group in pages nobody owns. Nothing is reserved: the copy never
 * marks pool_own, and graphics may claim the pages at any time. A hit needs the
 * pages to be unowned now AND the checksum taken at the store to match what was
 * copied back. A page claimed, written and released in between fails the checksum
 * and the group is read from the disc as before.
 * The copy is the relocated image, so a hit in the same slot moves no addresses. */
#ifndef MVC_OVL_KEEP_H
#define MVC_OVL_KEEP_H
#ifndef KEEP_N
#define KEEP_N 32u
#endif
typedef struct { u16 g1, ix, np, pad; u32 nb, base, sum; } Keep;   /* g1: group + 1, 0 empty */
#ifndef KEEP_FN      /* the Saturn build: code and state in low RAM */
#define KEEP_FN static __attribute__((noinline, optimize("Os"), section(".keep_lw")))
#define KEEP_CART static __attribute__((noinline, optimize("Os"), section(".keep_c")))   /* rare: one search per disc read */
#define KEEP_TOP pool_n
#ifndef MVC_OVL_KEEP_START
#define MVC_OVL_KEEP_START MVC_OVL_KEEP
#endif
volatile u32 mvc_ovl_keep __attribute__((section(".keep_lw.on"))) = MVC_OVL_KEEP_START;   /* run time switch (A/B arms poke it) */
volatile u32 keep_ctr[8] __attribute__((section(".lwbss")));   /* 0 hits, 1 stores, 2 pages claimed, 3 checksum failed, 4 no room */
static Keep keep[KEEP_N] __attribute__((section(".lwbss")));
static u32 keep_next __attribute__((section(".lwbss")));
static u32 keep_seen[16] __attribute__((section(".lwbss")));      /* one bit a group: it was read from the disc before */
#endif

static __attribute__((noinline)) u32 keep_copy(volatile u32 *d, const volatile u32 *s, u32 n)
{
    u32 sum = 0, w;
    do { w = *s++; *d++ = w; sum = ((sum << 1) | (sum >> 31)) + w; } while (--n);
    return sum;
}
KEEP_CART u32 keep_owned(const Keep *k) { u32 j; for (j = 0; j < k->np; j++) if (pool_own[k->ix + j]) return 1; return 0; }
static __attribute__((noinline, optimize("Os"))) Keep *keep_find(u32 g) { u32 i; for (i = 0; i < KEEP_N; i++) if (keep[i].g1 == g + 1u) return &keep[i]; return 0; }
/* A run of np free neighbours, from the top down (graphics allocates from the bottom up). -1: none. */
KEEP_CART int keep_run(u32 np)
{
    int i = (int)KEEP_TOP - (int)np; u32 j, e;
again:
    for (; i >= 0; ) {
        for (j = np; j-- > 0; ) if (pool_own[i + j] || pool_pg[i + j] != pool_pg[i] + j) break;
        if (j != 0xffffffffu) { i = pool_own[i + j] ? i + (int)j - (int)np : i - 1; continue; }
        for (e = 0; e < KEEP_N; e++)
            if (keep[e].g1 && (u32)i < (u32)keep[e].ix + keep[e].np && (u32)keep[e].ix < (u32)i + np) { i = (int)keep[e].ix - (int)np; goto again; }
        return i;
    }
    return -1;
}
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
/* 1: the group is in the slot, relocated, its range list published. */
KEEP_FN u32 keep_load(u32 g, u32 dst, u32 cap)
{
    Keep *k = keep_find(g); u32 why = 2;
    if (!k) return 0;
    if (k->nb <= cap && !keep_owned(k)) {
        why = 3;
        if (keep_copy((volatile u32 *)(dst | 0x20000000u), (const volatile u32 *)POOLA(k->ix), (k->nb + 3u) / 4u) == k->sum && ovl_fix(dst, k->nb, dst - k->base)) { keep_ctr[0]++; return 1; }
    }
    k->g1 = 0; keep_ctr[why]++;
    return 0;
}
/* After a good disc read: the relocated group is still in its slot (only the slave rewrites slots). */
/* 1 from the second disc read of a group on. Most groups of a fight are read once: a copy of those would only take the room of something useful. */
KEEP_CART u32 keep_again(u32 g)
{
    u32 *w = &keep_seen[(g >> 5) & 15u], b = 1u << (g & 31u), was = *w & b;
    *w |= b; return was;
}
KEEP_FN void keep_store(u32 g, u32 dst, u32 nb)
{
    Keep *k = keep_find(g); u32 np = (nb + 4095u) / 4096u; int i;
    if (!k) { k = &keep[keep_next]; keep_next = (keep_next + 1u) % KEEP_N; }      /* oldest first */
    k->g1 = 0;
    i = keep_run(np);
    if (i < 0) { keep_ctr[4]++; return; }      /* every failed store also frees one entry: the next ones find room */
    k->ix = (u16)i; k->np = (u16)np; k->nb = nb; k->base = dst;
    k->sum = keep_copy((volatile u32 *)POOLA((u32)i), (const volatile u32 *)(dst | 0x20000000u), (nb + 3u) / 4u);
    k->g1 = (u16)(g + 1u);
    keep_ctr[1]++;
}
#endif
