/* Part 2 of the probe: tile decode cost (lane probe, 2026-11-15). Original code except lzdec.h (AvP's deflate decoder, copied).
   Codecs: copy (CPU and SCU DMA), LZ4 style byte LZ, raw deflate (AvP's loader codec), and a per-row tile scheme.
   Source = a compressed block resident in high RAM, in the cart through the cache, or in the cart cache-through.
   Destination = a high RAM buffer (decode) and then VDP1 VRAM (copy). Cycles per 128 byte tile from the free running timer.
   All tiles are synthetic (tools/probe/gen_tiles.py). */
#include "probe.h"
#include "lzdec.h"
#include "decoders.h"

#define DECBUF ((u8 *)0x06080000)          /* 64 KB */
#define TILE_VRAM (V1_VRAM + 0x20000u)     /* the tile area the VDP1 test draws from */

static LzCtx zctx;

static void dec_unit(u32 codec, const u8 *src, u8 *dst, u32 raw)
{
    switch (codec) {
    case 0: memcpy32(dst, src, raw); break;
    case 1: lz4_dec(src, dst, raw); break;
    case 2: zctx.swp = (const lz8 *)0; zctx.scr = (const lz8 *)0; lz_inflate(&zctx, src, dst, dst + raw); break;
    default: row_dec(src, dst); break;
    }
}

static u32 per_tile(u32 ticks, u32 tiles) { return ticks == 0xFFFFFFFFu ? 0xFFFFFFFFu : (u32)(((unsigned long long)ticks * FRT_DIV) / tiles); }
static void ovf_clear(void) { volatile u8 x = R8(FRT_FTCSR); (void)x; R8(FRT_FTCSR) = 0; }
static int ovf_seen(void) { return (R8(FRT_FTCSR) & 2) != 0; }

/* decode every unit of an entry `reps` times from `base`; tile count returned through *tiles */
static void run_entry(const PEnt *e, const u8 *base, u32 reps, u32 to_vdp1)
{
    const u32 *idx = (const u32 *)(base + e->idx_off);
    const u8 *blob = base + e->blob_off;
    u32 nu = e->codec ? e->nunits : 128, ub = (e->codec ? e->unit : 1) * 128, r, u;
    for (r = 0; r < reps; r++)
        for (u = 0; u < nu; u++) {
            const u8 *s = e->codec ? blob + idx[u] : blob + u * 128;
            dec_unit(e->codec, s, DECBUF, ub);
            if (to_vdp1) memcpy32((void *)(TILE_VRAM + u * ub), DECBUF, ub);
        }
}
static u32 time_entry(const PEnt *e, const u8 *base, u32 reps, u32 to_vdp1)
{
    /* chunk = about 32 tiles of units, cycling through the set; reps is unused now (the timer sums chunks to about 90 ms) */
    const u32 *idx = (const u32 *)(base + e->idx_off);
    const u8 *blob = base + e->blob_off;
    u32 nu = e->codec ? e->nunits : 128, utiles = e->codec ? e->unit : 1, ub = utiles * 128, per = 32 / utiles, best = 0xFFFFFFFFu; int i;
    (void)reps;
    for (i = 0; i < 2; i++) {
        u32 ticks, n, pos = 0, tiles_per_chunk = per * utiles, v;
        cache_purge();
        TIME_CHUNKS(ticks, n, {
            u32 k;
            for (k = 0; k < per; k++) {
                const u8 *s = e->codec ? blob + idx[pos] : blob + pos * 128;
                dec_unit(e->codec, s, DECBUF, ub);
                if (to_vdp1) memcpy32((void *)(TILE_VRAM + pos * ub), DECBUF, ub);
                if (++pos == nu) pos = 0;
            }
        });
        v = (u32)(((unsigned long long)ticks * FRT_DIV) / ((unsigned long long)n * tiles_per_chunk));
        if (v < best) best = v;
    }
    return best;
}
static int verify_entry(const PEnt *e, const PEnt *raw, const u8 *base)
{
    const u32 *idx = (const u32 *)(base + e->idx_off);
    const u8 *blob = base + e->blob_off, *rawp = base + raw->blob_off;
    u32 nu = e->codec ? e->nunits : 128, ub = (e->codec ? e->unit : 1) * 128, u, i;
    for (u = 0; u < nu; u++) {
        const u32 *a, *b;
        dec_unit(e->codec, e->codec ? blob + idx[u] : blob + u * 128, DECBUF, ub);
        a = (const u32 *)DECBUF; b = (const u32 *)(rawp + u * ub);
        for (i = 0; i < ub / 4; i++) if (a[i] != b[i]) return 0;
    }
    return 1;
}

/* SCU DMA, level 0, direct mode, start now: A-bus or work RAM to VDP1 VRAM */
static int scu_dma(u32 src, u32 dst, u32 bytes)
{
    u32 n = 0;
    SCU(SCU_IST) = ~(1u << 11);
    SCU(0x14) = 0x00000007;           /* D0MD: direct, factor 7 (start by D0EN) */
    SCU(0x0C) = 0x00000101;           /* D0AD: read add 4, write add 2 (B-bus target) */
    SCU(0x00) = src; SCU(0x04) = dst; SCU(0x08) = bytes;
    SCU(0x10) = 0x00000101;           /* enable and start */
    while (!(SCU(SCU_IST) & (1u << 11))) if (++n > 4000000) return 0;
    return 1;
}
static u32 time_dma(u32 src, u32 dst, u32 bytes, u32 reps, int *ok)
{
    u32 best = 0xFFFFFFFFu; int i;
    (void)reps;
    for (i = 0; i < 2; i++) {
        u32 ticks, n, v;
        cache_purge();
        TIME_CHUNKS(ticks, n, { if (!scu_dma(src, dst, bytes)) *ok = 0; });
        v = (u32)(((unsigned long long)ticks * FRT_DIV) / ((unsigned long long)n * (bytes / 128)));
        if (v < best) best = v;
    }
    return best;
}

void tile_tests(void)
{
    const PEnt *t = (const PEnt *)(pdata_hw + 8);
    u32 n = pdata_n(), e, k;
    int dma_ok = 1;
    /* copy pdata into the cart (cache-through writes) */
    { extern const u8 pdata_end[] __asm__("_pdata_end"); memcpy32((void *)NOCACHE(CART), pdata_hw, (u32)(pdata_end - pdata_hw)); }
    cache_purge();
    for (e = 0; e < n; e++) {
        const PEnt *raw = 0; u32 b = 0x2000 + 8 * e, reps;
        for (k = 0; k < n; k++) if (t[k].codec == 0 && t[k].set == t[e].set) raw = &t[k];
        reps = t[e].codec == 0 ? 16 : t[e].codec == 3 ? 16 : t[e].codec == 1 ? 4 : 2;
        rec(b + 4, (u32)verify_entry(&t[e], raw, pdata_hw) && verify_entry(&t[e], raw, PDATA_CART_NC));
        rec(b + 0, time_entry(&t[e], pdata_hw, reps, 0));
        rec(b + 1, time_entry(&t[e], PDATA_CART, reps, 0));
        rec(b + 2, time_entry(&t[e], PDATA_CART_NC, reps, 0));
        { const u32 *idx = (const u32 *)(pdata_hw + t[e].idx_off);
          rec(b + 3, t[e].codec ? idx[t[e].nunits] - idx[0] : 16384); }   /* compressed bytes of the set, without index and slack */
        rec(b + 5, time_entry(&t[e], pdata_hw, reps > 2 ? 2 : reps, 1));
    }
    /* copy and DMA baselines, tiles of the mix set from the raw entry */
    {
        const PEnt *raw = 0; const u8 *hw, *ct;
        for (k = 0; k < n; k++) if (t[k].codec == 0 && t[k].set == 0) raw = &t[k];
        hw = pdata_hw + raw->blob_off; ct = PDATA_CART + raw->blob_off;
        {
            u32 i, best; u16 t0, t1;
#define CPU_COPY(ID, SRC, DST, N) do { best = 0xFFFFFFFFu; for (i = 0; i < 3; i++) { cache_purge(); t0 = FRT_NOW(); \
                for (k = 0; k < (N); k++) memcpy32((void *)((DST) + k * 128), (const u8 *)(SRC) + k * 128, 128); t1 = FRT_NOW(); \
                { u32 d = frt_delta(t0, t1); if (d < best) best = d; } } rec((ID), per_tile(best, (N))); } while (0)
            CPU_COPY(0x2F01, hw, TILE_VRAM, 128);                       /* CPU, high RAM to VDP1 VRAM */
            CPU_COPY(0x2F02, ct, TILE_VRAM, 128);                       /* CPU, cart cached to VDP1 VRAM */
            CPU_COPY(0x2F03, NOCACHE((u32)ct), TILE_VRAM, 128);         /* CPU, cart cache-through to VDP1 VRAM */
            CPU_COPY(0x2F04, hw, (u32)DECBUF, 128);                     /* CPU, high RAM to high RAM */
        }
        memcpy32((void *)NOCACHE((u32)0x06090000), hw, 16384);
        rec(0x2F05, time_dma((u32)hw, TILE_VRAM, 16384, 4, &dma_ok));            /* DMA batch, high RAM to VDP1 VRAM, per tile */
        rec(0x2F06, time_dma(CART + raw->blob_off, TILE_VRAM, 16384, 4, &dma_ok));   /* DMA batch, cart to VDP1 VRAM */
        {   /* single tile DMAs, 128 of them */
            u32 i2, best = 0xFFFFFFFFu; int j;
            for (j = 0; j < 3; j++) {
                u16 t0, t1;
                cache_purge(); ovf_clear(); t0 = FRT_NOW();
                for (i2 = 0; i2 < 128; i2++) if (!scu_dma((u32)hw + i2 * 128, TILE_VRAM + i2 * 128, 128)) dma_ok = 0;
                t1 = FRT_NOW();
                { u32 d = frt_delta(t0, t1); if (d < best) best = d; }
            }
            rec(0x2F07, per_tile(best, 128));
        }
        /* read back the last DMA into VDP1 VRAM and compare with the source */
        {
            const volatile u32 *v = (const volatile u32 *)TILE_VRAM; const u32 *s = (const u32 *)hw; u32 i;
            for (i = 0; i < 128 * 32; i++) if (v[i] != s[i]) { dma_ok = 0; break; }
        }
        rec(0x0007, (u32)dma_ok);
    }
}
