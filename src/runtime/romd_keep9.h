/* Copies of what the game read from ROMD.BIN, kept in memory nobody uses (PLAN9). Include after ovl_keep_final.h, inside sat_gfx.c, after rom_tl.
 *
 * Unit: 1 KB of the file, as the fill ring of rt.c asks for it. Two homes:
 *   the fighters' data area (ROMG_ARENA) above the loaded files, at = 0x8000 | KB of the area, in fights only;
 *   unowned pages of the art pool, at = page * 4 + quarter. Graphics or an overlay copy may take such a page at any time.
 *   with RK_HW (base) and RK_HWK (KB): a third one in high RAM, at = 0x4000 | KB. It needs a boot loader that leaves this memory alone, off by default.
 * The slave does every disc read and writes the files, the copies and the fills, one job at a time. ga_top (rt.c) moves when a file is asked for,
 * before its first sector is read, so a copy is never written into a file; a file written over a copy changes its checksum. The last 4 KB of the
 * area stay free for the granule tables that rt.c makes there.
 * The checksum is of the words as they went into the slave's own buffer; only then they go to the destination. All accesses here are uncached,
 * and the master never reads a copy: rt.c reads the destination after its own purge, as after a disc read.
 * A hit is looked up BEFORE disc_suspend: it neither waits for nor throws away a music read. rk[] is in order of use, newest first. */
#ifndef MVC_ROMD_KEEP_H
#define MVC_ROMD_KEEP_H
#ifndef RK_N
#define RK_N 160u      /* as many entries as before: no more low RAM */
#endif
#ifndef ROMG_ARENA      /* as in rom_cfg.h of the linked rt.o; read back from the disc requests */
#define ROMG_ARENA 0x027b6000u
#define ROMG_ARENA_BYTES 278528u
#endif
#define RA_END ((ROMG_ARENA_BYTES - 4096u) >> 10)
#ifndef RK_RAW
#define RK_RAW(a) ((a) | 0x20000000u)
#endif
#ifndef RK_SUM
#define RK_SUM(s, w) ((((s) << 1) | ((s) >> 31)) + (w))
#endif
#define RK_FN static __attribute__((noinline, optimize("Os"), section(".blk_d")))
typedef struct { u16 u1, at; u32 sum; } RomdKeep;      /* u1: unit + 1, 0 empty; RK_WHOLE | sector + 1: both units, in half a pool page */
#define RK_WHOLE 0x8000u
volatile u32 mvc_romd_keep __attribute__((section(".keep_lw.on"))) = MVC_ROMD_KEEP;
volatile u32 rk_ctr[8] __attribute__((section(".lwbss")));      /* 0 reads served, 1 units stored, 2 place taken, 3 checksum failed, 4 no room, 5 reads not served, 6 places given to a newer unit, the longest unused one first, in either home */
static RomdKeep rk[RK_N] __attribute__((section(".lwbss")));
extern volatile u32 ga_top;
#ifdef RK_BAD_TOP      /* failing control: the end of the loaded files is not looked at */
#define RA_LOW() 0u
#else
#define RA_LOW() ((UNCACHED(ga_top) + 1023u) >> 10)
#endif
RK_FN u32 rk_addr(u32 at) { 
#ifdef RK_HW
    if ((at & 0xc000u) == 0x4000u) return RK_RAW(RK_HW + ((at & 0x3fffu) << 10));
#endif
    return RK_RAW(at & 0x8000u ? ROMG_ARENA + ((at & 0x7fffu) << 10) : POOLA(at >> 2) + ((at & 3u) << 10)); }
RK_FN u32 rk_copy(u32 d_, u32 s_, u32 n)      /* n words; the checksum of what was read */
{
    volatile u32 *d = (volatile u32 *)RK_RAW(d_); const volatile u32 *s = (const volatile u32 *)RK_RAW(s_); u32 sum = 0x524f4d44u, w;
    do { w = *s++; *d++ = w; sum = RK_SUM(sum, w); } while (--n);
    return sum;
}
RK_FN u32 rk_kept(u32 p)      /* an overlay copy lies on this pool page */
{
#ifdef MVC_OVL_KEEP_H
    u32 e, i; for (e = 0; e < KEEP_N; e++) if (keep[e].g1) for (i = 0; i < KEEP_R; i++) if (p - (keep[e].r[i] >> 4) < (keep[e].r[i] & 15u)) return 1;
#endif
    return 0;
}
#ifdef RK_HW
#define RK_FIXED(at) ((at) >= 0x4000u)
#define RK_ALWAYS(at) (((at) & 0xc000u) == 0x4000u)
#else
#define RK_FIXED(at) ((at) >= 0x8000u)
#define RK_ALWAYS(at) 0
#endif
RK_FN u32 rk_mine(u32 at) { return RK_ALWAYS(at) ? 1u : at & 0x8000u ? (at & 0x7fffu) >= RA_LOW() : !pool_own[at >> 2]; }      /* nobody has taken the place */
RK_FN u32 rk_find(u32 u) { u32 i, s = RK_WHOLE | ((u >> 1) + 1u); for (i = 0; i < RK_N && rk[i].u1 != u + 1u && rk[i].u1 != s; i++) ; return i; }
RK_FN void rk_front(u32 i) { RomdKeep e = rk[i]; for (; i; i--) rk[i] = rk[i - 1]; rk[0] = e; }
static u32 rk_map[88] __attribute__((section(".blk_s")));      /* 704 pages; beside the code in the 20 KB block */
RK_FN u32 rk_place(u32 whole)      /* whole: a free half page of the pool; else a free unit: the area first, from its end down, then the pool; 0xffff: none */
{
    u32 map[(RA_END + 31u) / 32u], k, e, used; int i;
    if (whole) goto pool;
#ifdef RK_HW
    for (used = e = 0; e < RK_N; e++) if (rk[e].u1 && RK_ALWAYS(rk[e].at)) used |= 1u << (rk[e].at & 31u);
    for (k = 0; k < RK_HWK; k++) if (!((used >> k) & 1u)) return 0x4000u | k;
#endif
    if (*(volatile u8 *)RK_RAW((u32)&RAMB[0x4105]) == 8u) {
        for (k = 0; k < (RA_END + 31u) / 32u; k++) map[k] = 0;
        for (e = 0; e < RK_N; e++) if (rk[e].u1 && rk[e].at >= 0x8000u) { k = rk[e].at & 0x7fffu; map[k >> 5] |= 1u << (k & 31u); }
        for (k = RA_END, e = RA_LOW(); k-- > e;) if (!((map[k >> 5] >> (k & 31u)) & 1u)) return 0x8000u | k;
    }
pool:
    for (k = 0; k < (pool_n + 7u) >> 3; k++) rk_map[k] = 0;      /* four bits a page: its quarters that hold a copy */
    for (e = 0; e < RK_N; e++) if (rk[e].u1 && !RK_FIXED(rk[e].at)) rk_map[rk[e].at >> 5] |= (rk[e].u1 & RK_WHOLE ? 3u : 1u) << (rk[e].at & 31u);
#ifdef MVC_OVL_KEEP_H
    { u32 m[KEEP_MAP]; keep_map(m, KEEP_N); for (k = 0; k < pool_n; k++) if (m[k >> 5] >> (k & 31u) & 1u) rk_map[k >> 3] |= 15u << ((k & 7u) << 2); }
#endif
    for (i = (int)pool_n - 1; i >= 0; i--) {
        if (pool_own[i]) continue;
        used = rk_map[(u32)i >> 3] >> (((u32)i & 7u) << 2);
        if (whole) { if (!(used & 3u)) return 4u * (u32)i; if (!(used & 12u)) return 4u * (u32)i + 2u; continue; }
        for (e = 0; e < 4u; e++) if (!((used >> e) & 1u)) return 4u * (u32)i + e;
    }
    return 0xffffu;
}
/* 1: the len bytes from byte off of sector sec are at dst. 0: read the disc. The master is told after the last unit only. */
RK_FN u32 rk_load(u32 sec, u32 off, u32 len, u32 dst)
{
    u32 a = (sec << 11) + off, e = a + len, i, u, o, n;
    if (!len) return 0;
    for (u = a >> 10; u <= (e - 1u) >> 10; u++) if (rk_find(u) == RK_N) { rk_ctr[5]++; return 0; }
    while (a < e) {
        u = a >> 10; i = rk_find(u); n = 2;
        if (rk_mine(rk[i].at)) {
            n = 3;
            if (rk_copy((u32)rom_tl, rk_addr(rk[i].at), rk[i].u1 & RK_WHOLE ? 512u : 256u) == rk[i].sum) n = 0;
#ifdef RK_BAD_NOSUM      /* failing control: the sum is not looked at */
            n = 0;
#endif
        }
        if (n) { rk[i].u1 = 0; rk_ctr[n]++; return 0; }
        o = a & 1023u; n = 1024u - o; if (n > e - a) n = e - a;
        if (rk[i].u1 & RK_WHOLE) o += (u & 1u) << 10;
        if (n == 1024u && !(dst & 3u)) rk_copy(dst, (u32)rom_tl + o, 256);
        else { volatile u8 *d = (volatile u8 *)RK_RAW(dst); for (i = 0; i < n; i++) d[i] = *(volatile u8 *)RK_RAW((u32)rom_tl + o + i); }
        a += n; dst += n; rk_front(rk_find(u));
    }
    rk_ctr[0]++; return 1;
}
/* After a good read: the units that hold len bytes from byte off of sector sec. src: that sector in memory (rom_tl, or the fill slot BEFORE the master is told). */
RK_FN void rk_store(u32 sec, u32 src, u32 off, u32 len)
{
    u32 u = off >> 10, e = (off + len + 1023u) >> 10, i, j, at, key, n = 256;
    i = rk_find(2u * sec); j = rk_find(2u * sec + 1u);
    if ((at = rk_place(1)) != 0xffffu) {      /* room without giving anything up: the whole sector, for the one asked for and its neighbour */
        if (i < RK_N) rk[i].u1 = 0;
        if (j < RK_N) rk[j].u1 = 0;
        u = 0; e = 1; n = 512;
    }
    for (; u < e; u++) {
        key = n == 512u ? RK_WHOLE | (sec + 1u) : 2u * sec + u + 1u;
        i = n == 512u ? RK_N : rk_find(2u * sec + u);
        if (i == RK_N) for (i = 0; i < RK_N - 1u && rk[i].u1 && rk_mine(rk[i].at); i++) ;      /* an empty entry or one whose place graphics took (its copy is gone), else the oldest */
        if (n != 512u) {
            at = rk[i].u1 && rk_mine(rk[i].at) && (RK_FIXED(rk[i].at) || !rk_kept(rk[i].at >> 2)) ? rk[i].at : 0xffffu;
            rk[i].u1 = 0;
            if (at == 0xffffu) at = rk_place(0);
            if (at == 0xffffu) for (j = RK_N; j--;) if (rk[j].u1 && rk_mine(rk[j].at) && (RK_FIXED(rk[j].at) || !rk_kept(rk[j].at >> 2))) { at = rk[j].at; rk[j].u1 = 0; rk_ctr[6]++; break; }
            if (at == 0xffffu) { rk_ctr[4]++; return; }
        }
        rk[i].at = (u16)at; rk[i].sum = rk_copy(rk_addr(at), src + (n == 512u ? 0u : u << 10), n); rk[i].u1 = (u16)key;
        rk_front(i); rk_ctr[1]++;
    }
}
#endif
