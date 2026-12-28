/* lane opx (docs/notes/lanes/97-opx.md): -DSAT_OPX_DIAG, a measuring build only (never in a release image). Included by rt.c in place of the plain OPX_FIND.
   Every table read (mvc_opx8, 16, 32) is classified and counted: by size, by caller (the return address into the lifted code), whether the real cache of opx_find would hit, and for the others where the
   range is (main list or the group in slot s). Shadow caches of other shapes count what they would have hit on the same reads (main list ranges only). The answer returned is always the one opx_find gives.
   All counters are plain words read at the end of a run (--dumpsym sat_oxg:..., sat_oxg_c:..., sat_oxg_r:...); a vblank handler update can lose a count, which is fine here. */
#define OXG_CN 128u
u32 sat_oxg[96];
/* 0 reads, 1 opx8, 2 opx16, 3 opx32, 4 real cache hit, 5 slow found in main list, 6 slow found in a slot list, 7 slow found nowhere, 8 slow reads that needed the slot lists (main search missed),
   9 slot lists searched by those, 10 ovx builds, 11 ovx builds with ok 0, 12 max ovx entries wanted, 13 last ovx entries, 14 ovx_ok now, 15 caller table full,
   16.. shadow caches: 2 words each (reads of main ranges simulated, hits): 16 and 17 = 64 entries direct (a>>8)&63; 18, 19 = 128; 20, 21 = 256; 22, 23 = 512; 24, 25 = 64 index (a>>8)^(a>>14);
   26, 27 = 256 index (a>>8)^(a>>16); 28, 29 = 2 way 64 sets (a>>8)&63 (LRU); 30, 31 = 2 way 128 sets;  32, 33 = 4 way 64 sets (256 entries); 34, 35 = 128 index (a>>7)&127 (page 128 B);
   36 reads in overlay ranges, 37 of them real cache hits, 38 main range reads, 39 distinct main ranges touched */
struct oxg_c_s { u32 lr; u32 n[4]; };     /* n[0] cache hit, n[1] main list, n[2] slot list, n[3] nowhere */
struct oxg_c_s sat_oxg_c[OXG_CN];
u32 sat_oxg_r[512];       /* reads per main list range (index in the list) */
static struct { u32 lo, en; } oxs0[64], oxs1[128], oxs2[256];     /* the four shadow shapes with one entry per index: 64, 128, 256, 512 direct mapped (shadow 0..3) */
static struct { u32 lo, en; } oxs4[64];     /* shapes 4 and 5 */
static struct { u32 lo, en; } oxw2[128][2];     /* 2 way 128 sets (shape 7 uses the first 64 sets for shape 6), 4 way 64 sets */
static struct { u32 lo, en; } oxw2b[64][2];
static struct { u32 lo, en; } oxs8[64];     /* shape 9 */
static u8 oxw2_l[128], oxw2b_l[64];
static inline void oxs_sim(u32 a, u32 lo, u32 en, u32 *cnt, typeof(oxs8[0]) *t, u32 idx)
{
    cnt[0]++;
    if (a - t[idx].lo < t[idx].en - t[idx].lo) { cnt[1]++; return; }
    t[idx].lo = lo; t[idx].en = en;
}
static void oxg_shadows(u32 a, u32 lo, u32 en)
{
    u32 *g = &sat_oxg[16];
    oxs_sim(a, lo, en, g + 0, oxs0, (a >> 8) & 63u);
    oxs_sim(a, lo, en, g + 2, oxs1, (a >> 8) & 127u);
    oxs_sim(a, lo, en, g + 4, oxs2, (a >> 8) & 255u);
    oxs_sim(a, lo, en, g + 8, oxs4, ((a >> 8) ^ (a >> 14)) & 63u);
    oxs_sim(a, lo, en, g + 18, oxs8, (a >> 7) & 63u);
    {   /* 2 way, 64 sets */
        u32 s = (a >> 8) & 63u, w; g[12]++;
        for (w = 0; w < 2; w++) if (a - oxw2b[s][w].lo < oxw2b[s][w].en - oxw2b[s][w].lo) { g[13]++; oxw2b_l[s] = (u8)w; goto d1; }
        w = oxw2b_l[s] ^ 1u; oxw2b[s][w].lo = lo; oxw2b[s][w].en = en; oxw2b_l[s] = (u8)w;
d1: ;
    }
    {   /* 2 way, 128 sets */
        u32 s = (a >> 8) & 127u, w; g[14]++;
        for (w = 0; w < 2; w++) if (a - oxw2[s][w].lo < oxw2[s][w].en - oxw2[s][w].lo) { g[15]++; oxw2_l[s] = (u8)w; goto d2; }
        w = oxw2_l[s] ^ 1u; oxw2[s][w].lo = lo; oxw2[s][w].en = en; oxw2_l[s] = (u8)w;
d2: ;
    }
}
static const u8 *oxg_search(const u8 *h, u32 a, u32 *idx, u32 *lo, u32 *en)
{
    s32 l = 0, r = (s32)rd32(h) - 1;
    while (l <= r) {
        s32 m = (l + r) >> 1;
        const u8 *e = h + 4 + 12 * m;
        u32 st = rd32(e), n = rd32(e + 4);
        if (a < st) r = m - 1; else if (a >= st + n) l = m + 1;
        else { *idx = (u32)m; *lo = st; *en = st + n; return h + rd32(e + 8) + (a - st); }
    }
    return 0;
}
static const u8 *opx_find_diag(u32 a, u32 lr, u32 sz)
{
    const u8 *p, *q;
    u32 cls, i, idx = 0, lo = 0, en = 0, hit = 0;
    {   /* would the real cache hit (the same test as opx_find) */
#ifdef SAT_OPX_V2
        if (sat_opx_cache_on && (u32)opx_chit(a) > 1u) hit = 1;
#else
        const typeof(opx_c[0]) *e = &opx_c[(a >> 8) & (SAT_OPX_CACHE_N - 1)];
        if (sat_opx_cache_on && a - e->lo < e->len && (e->s == 0xffu || sat_ovl_res[e->s] == e->g)) hit = 1;
#endif
    }
    sat_oxg[0]++; sat_oxg[sz == 1 ? 1 : sz == 2 ? 2 : 3]++;
    q = oxg_search((const u8 *)0x00200000u, a, &idx, &lo, &en);
    if (q) {
        sat_oxg[38]++;
        if (!sat_oxg_r[idx < 512 ? idx : 511]++) sat_oxg[39]++;
        oxg_shadows(a, lo, en);
        cls = hit ? 0 : 1;
    } else {
        u32 s, found = 0, tried = 0;
        for (s = 0; s < OVL_NS_; s++) if (sat_ovl_opx[s] && sat_ovl_res[s] != 0xffffu) {
            tried++;
            if (oxg_search((const u8 *)sat_ovl_opx[s], a, &idx, &lo, &en)) { found = 1; break; }
        }
        sat_oxg[36]++;
        if (hit) sat_oxg[37]++;
        if (!hit) { sat_oxg[8]++; sat_oxg[9] += tried; }
        cls = hit ? 0 : found ? 2 : 3;
    }
    if (cls == 0) sat_oxg[4]++; else sat_oxg[4 + cls]++;
    for (i = 0; i < OXG_CN; i++) {
        u32 j = (((lr >> 1) * 2654435761u) >> 20) + i; j &= OXG_CN - 1u;
        if (sat_oxg_c[j].lr == lr || sat_oxg_c[j].lr == 0) { sat_oxg_c[j].lr = lr; sat_oxg_c[j].n[cls]++; break; }
    }
    if (i == OXG_CN) sat_oxg[15]++;
    p = opx_find(a);
    return p;
}
#define OPX_FIND2(a, n) opx_find_diag(a, (u32)__builtin_return_address(0), n)
