/* lane opx (docs/notes/lanes/97-opx.md), -DSAT_OPX_V2: the table read lookup of the lifted code (mvc_opx8, 16, 32), replacing the cache, page index and merged slot array of lanes master and mastercpu.
   Included by rt.c after opx_look. Same answer as the plain searches (main list first, then the loaded slots' lists in slot order): -DSAT_OPX_CHECK compares every read with them.

   Measured on k01 (diag build, 892,771 reads in one fight): only 119 main list ranges are ever read, 27 of them for 90 percent; the 64 entry direct mapped cache missed 14.5 percent (conflicts, not capacity: 128 entries
   direct 7.8 percent, 2 way 128 entries 3.0); the merged slot array (ovx, 128 entries of 20 bytes) overflowed on 18 of 21 builds, so every slot list read that missed the cache did a second search of the main list and about
   5.4 searches of slot lists (3,100 cycles, 5.2 a tick on k01). Here:
   - the cache is 64 sets of 2 ways, 12 bytes an entry (lo, delta, then length 16 bits, bit 15 main list, else slot 7 bits and group 8 bits): 1,536 bytes, the way to fill is the one not filled last;
   - the merged slot array is gone (2,560 bytes of high RAM and its signature compare); a read that is in no cache entry asks the main list through the page index (kept), and goes to the slot lists only when the page
     index says the main list does not hold it (no second search of the main list);
   - an entry whose range is longer than 65,535 bytes holds the part of it around the address read (exact: it is a sub range of the range found).
   The version protocol of the old cache is kept unchanged: an update runs with interrupts masked and counts sat_cache_ver; a reader takes the count, reads the fields between compiler barriers and uses them only when the
   count is the same afterwards. A slot entry is only valid while the slot holds the group it was found in. */
#if !defined(SAT_OPX_CACHE) || !defined(SAT_OVL) || defined(OVL_NOPX)
#error SAT_OPX_V2 needs SAT_OPX_CACHE, SAT_OVL and group range lists
#endif
u8 sat_opx_cache_on = SAT_OPX_CACHE;
u8 sat_opx_pg_on = 1;
#define OPXC_SETS 64u
volatile u32 sat_cache_ver;      /* (global: the assembler entry points of SAT_OPX_LEAN read it) */
struct sat_opx_c_s { u32 lo, d, w; };
struct sat_opx_c_s sat_opx_c[OPXC_SETS * 2u] __attribute__((aligned(16)));     /* w = length << 16 | 0x8000 (the main list) or length << 16 | slot << 8 | group (slot under 128): 24 bytes a set */
#define opx_c sat_opx_c
static u8 opx_cw[OPXC_SETS];                /* per set: the way the next fill takes */
static inline u32 cache_lock(void);
static inline void cache_unlock(u32 sr);
static inline u32 opx_ld32(const u8 *p) { return ((u32)p & 3u) ? rd32(p) : *(const u32 *)p; }
#define OPXPG_SH 10
#define OPXPG_N 1024u
static u16 opxpg_i[OPXPG_N];                /* page of 1 KB of the 68000 address space: the number of the first main list range whose end is past the page start */
static u32 opxpg_cnt;
static volatile u8 opxpg_ready;             /* 0 not built, 1 usable, 2 the list reaches past 1 MB: not used */
static void opxpg_build(void)
{
    const u8 *h = (const u8 *)0x00200000u;
    u32 n = opx_ld32(h), i = 0, p, ok = 1;
    for (p = 0; p < OPXPG_N; p++) {
        u32 b = p << OPXPG_SH;
        while (i < n && opx_ld32(h + 4 + 12 * i) + opx_ld32(h + 8 + 12 * i) <= b) i++;
        opxpg_i[p] = (u16)(i < n ? i : 0xffffu);
    }
    if (n && opx_ld32(h + 4 + 12 * (n - 1)) + opx_ld32(h + 8 + 12 * (n - 1)) > (OPXPG_N << OPXPG_SH)) ok = 0;
    opxpg_cnt = n;
    __asm__ volatile ("" ::: "memory");
    opxpg_ready = (u8)(ok ? 1 : 2);
}
/* the range of the main list that holds a: its entry (start, length, offset), or 0 */
static inline const u8 *opxpg_main(u32 a)
{
    const u8 *h = (const u8 *)0x00200000u, *e;
    u32 i = a >> OPXPG_SH, n = opxpg_cnt;
    if (i >= OPXPG_N) return 0;
    i = opxpg_i[i];
    if (i == 0xffffu) return 0;
    e = h + 4 + 12 * i;
    for (;;) {
        u32 st = *(const u32 *)e;
        if (a < st) return 0;
        if (a - st < *(const u32 *)(e + 4)) return e;
        if (++i >= n) return 0;
        e += 12;
    }
}
#ifdef SAT_OPX_CHECK
extern u32 sat_opxck[8];
#endif
static inline void opx_cfill(u32 a, u32 st, u32 n, const u8 *b, u32 s, u32 g)
{
    u32 set = (a >> 8) & (OPXC_SETS - 1u), lo = st, len = n, sr;
    typeof(opx_c[0]) *c;
    if (s != 0xffu && (g > 0xffu || s > 0x7fu)) return;     /* a slot or group number that does not fit the entry: not cached */
    if (len > 0xffffu) { if (a - st >= 0x8000u) lo = a - 0x8000u; len = st + n - lo; if (len > 0xffffu) len = 0xffffu; }
    sr = cache_lock();
    c = &opx_c[set * 2u + opx_cw[set]]; opx_cw[set] ^= 1u;
    sat_cache_ver++; c->lo = lo; c->d = (u32)b - st; c->w = len << 16 | (s == 0xffu ? 0x8000u : (s << 8 | g));
#ifdef SAT_OPX_CHECK
    sat_opxck[3]++;
#ifdef SAT_OPX_BREAK
    if (sat_opxck[3] == (SAT_OPX_BREAK)) c->d += 4u;
#endif
#endif
    cache_unlock(sr);
}
static const u8 *opx_look_c(const u8 *h, u32 a, u32 s, u32 g)
{
    s32 lo = 0, hi = (s32)rd32(h) - 1;
    while (lo <= hi) {
        s32 m = (lo + hi) >> 1;
        const u8 *e = h + 4 + 12 * m;
        u32 st = rd32(e), n = rd32(e + 4);
        if (a < st) hi = m - 1; else if (a >= st + n) lo = m + 1;
        else {
            const u8 *b = h + rd32(e + 8);
            if (sat_opx_cache_on) opx_cfill(a, st, n, b, s, g);
            return b + (a - st);
        }
    }
    return 0;
}
/* the cache: the entry pointer (a hit), 0 (neither way holds a), 1 (an update ran while the entry was read: ask again) */
static inline const u8 *opx_chit(u32 a)
{
    const typeof(opx_c[0]) *e = &opx_c[((a >> 8) & (OPXC_SETS - 1u)) << 1];
    u32 v = sat_cache_ver, lo, d, w, i;
    __asm__ volatile ("" ::: "memory");
    for (i = 0; i < 2u; i++, e++) {
        lo = e->lo; d = e->d; w = e->w;
        __asm__ volatile ("" ::: "memory");
        if (sat_cache_ver != v) return (const u8 *)1;
        if (a - lo < (w >> 16) && ((w & 0x8000u) || sat_ovl_res[(w >> 8) & 0x7fu] == (w & 0xffu))) return (const u8 *)(d + a);
    }
    return 0;
}
static __attribute__((noinline)) const u8 *opx_find_slow(u32 a)
{
    const u8 *p;
    u32 s, t;
    if (sat_opx_cache_on) {
        for (t = 0; t < 3u; t++) { p = opx_chit(a); if (p != (const u8 *)1) break; }
        if ((u32)p > 1u) return p;     /* (a hit here: the version changed under the first try) */
    }
    if (sat_opx_pg_on) {
        if (!opxpg_ready) opxpg_build();
        if (opxpg_ready == 1) {
            const u8 *me = opxpg_main(a);
            if (me) {
                u32 st = *(const u32 *)me;
                const u8 *b = (const u8 *)0x00200000u + *(const u32 *)(me + 8);
                if (sat_opx_cache_on) opx_cfill(a, st, *(const u32 *)(me + 4), b, 0xffu, 0);
                return b + (a - st);
            }
            goto slots;     /* the main list does not hold a: no second search of it */
        }
    }
    p = opx_look_c((const u8 *)0x00200000u, a, 0xffu, 0);
    if (p) return p;
slots:
    for (s = 0; s < OVL_NS_; s++) if (sat_ovl_opx[s] && sat_ovl_res[s] != 0xffffu) { p = opx_look_c((const u8 *)sat_ovl_opx[s], a, s, sat_ovl_res[s]); if (p) return p; }
    sat_dbg.opx_miss = a;
    return 0;
}
static inline const u8 *opx_find(u32 a)
{
    if (sat_opx_cache_on) {
        const u8 *p = opx_chit(a);
        if ((u32)p > 1u) return p;
    }
    return opx_find_slow(a);
}
