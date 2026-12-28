/* Scroll cell compare with dirty tracking (lane bakebg, 2026-11-17). Header only, included by saturn/gfx/sat_gfx.c (slave) and by the host and SH-2 model checks (tools/bakebg).
   The old loops compared every visible cell of the three scroll maps (1,881 cells, about 104,000 cycles, 22 percent of a tick) against a shadow of the names last written, on every picture, although nothing
   changed in 90 percent of the pictures. Now the master marks the 128 byte granule (32 map cells) of every store into the stage map pages (sat_bgd, set after the store, by the I/O write path, by the
   lifted stores at the sites tools/bakebg/bg_sites.py found in the MAME captures, and by the native fill and tile loops). The slave keeps one bit a map cell per layer (bg_pend: this cell may differ from
   its shadow). A bit is set by a marked granule, by a new pack, by a change of the layer's map page (the stage double buffers and the effect maps) and for a layer whose page is not tracked; it is cleared
   only when the cell has been compared. So a cell that was written while it was out of the window is compared when it scrolls in. Only the visible cells of the words that have a bit set are compared.
   Order of the master's stores: cell first, then the granule byte, then sat_bgd_any. The slave clears sat_bgd_any, then the granule bytes it takes (byte stores), then reads cells. A store that lands
   after the clear sets the byte again for the next picture. The shadow is indexed by the map index (the CPS2 map RAM order: column of 32, 16 or 8 cells, row groups of 64 columns), a bijection of the
   old row and column index.
   The includer defines before this header: u8, u16, u32 types, SpLayer, spl[3], sp_shadow[3][4096], VRAMP(), SNAP_REG, sp_name(), V2VRAM, sat_gfxdbg and the macros BG_NAMES_WRITTEN(), BG_STORE_NAME(addr, val). */
#ifndef SAT_BGCELLS_H
#define SAT_BGCELLS_H
#ifndef BG_STAT
#define BG_STAT(x, n) ((void)0)     /* the host check counts here (tools/bakebg/bgcheck.c) */
#endif

extern volatile u8 sat_bgd[768];         /* one byte a 128 byte granule of graphics RAM 0x908000..0x91ffff (offset >> 7), set by the master */
extern volatile u32 sat_bgd_any;         /* set by the master after any mark, cleared by the slave before it takes the bytes */
static u32 bg_pend[3][128] __attribute__((section(".lwbss")));   /* per layer, bit k of word w = map index 32 w + k may differ from sp_shadow */
static u32 bg_base[3];                   /* map page of the last picture, 0xffffffff = none */

#define BG_TRACKED(b) ((b) == 0x8000u || (b) == 0xc000u || (b) == 0x10000u || (b) == 0x1c000u)
static void bg_all(u32 L) { u32 w; for (w = 0; w < 128; w++) bg_pend[L][w] = 0xffffffffu; }
static void bg_reset(void) { u32 L; for (L = 0; L < 3; L++) { bg_all(L); bg_base[L] = 0xffffffffu; } }

/* the old loop's name writes of one changed cell (rr, cc: row and column of the 64 x 64 map) */
static void bg_cell_write(const SpLayer *l, u32 L, u32 rr, u32 cc, u32 ent, u32 *miss)
{
    if (L == 0) { BG_STORE_NAME(l->plane[0] + (rr * 64 + cc) * 4, sp_name(l, L, ent >> 16, ent & 0xffff, 0, miss)); }
    else if (L == 1) { BG_STORE_NAME(l->plane[(rr >> 5) * 2 + (cc >> 5)] + ((rr & 31) * 32 + (cc & 31)) * 4, sp_name(l, L, ent >> 16, ent & 0xffff, 0, miss)); }
    else {
        u32 q, attr = ent & 0xffff, fx = (attr >> 5) & 1, fy = (attr >> 6) & 1;
        for (q = 0; q < 4; q++) {
            u32 qy = q >> 1, qx = q & 1, R = rr * 2 + qy, C = cc * 2 + qx, sq = ((qy ^ fy) << 1) | (qx ^ fx), plane = (R >> 6) * 2 + (C >> 6), page = (((R & 63) >> 5) * 2 + ((C & 63) >> 5));
            BG_STORE_NAME(l->plane[plane] + page * 0x1000u + ((R & 31) * 32 + (C & 31)) * 4, sp_name(l, L, ent >> 16, attr, sq, miss));
        }
    }
}

/* before the three layers of a picture: base[L] = the map page offset of each layer (CPS-A word 1 + L, << 8, & 0x3ffff). Sets the bits of a layer that changed its page or whose page is not tracked, and takes the
   marked granules of the tracked pages into the bits. */
static void bg_prepare(const u32 *base)
{
    u32 L, k, j;
    for (L = 0; L < 3; L++) {
        if (!BG_TRACKED(base[L]) || base[L] != bg_base[L]) { bg_all(L); BG_STAT(allbits, 1); }
        bg_base[L] = base[L];
    }
    if (!sat_bgd_any) return;
    sat_bgd_any = 0;
    for (L = 0; L < 3; L++) {
        volatile u32 *d;
        if (!BG_TRACKED(base[L]) || (L == 1 && base[1] == base[0]) || (L == 2 && (base[2] == base[0] || base[2] == base[1]))) continue;   /* one pass a page */
        d = (volatile u32 *)(sat_bgd + ((base[L] - 0x8000u) >> 7));
        for (k = 0; k < 32; k++) {
            if (!d[k]) continue;
            for (j = 0; j < 4; j++) {
                u32 g = 4 * k + j;
                if (!((volatile u8 *)d)[g]) continue;
                ((volatile u8 *)d)[g] = 0;
                BG_STAT(drained, 1);
                bg_pend[L][g] = 0xffffffffu;
                if (L == 0 && base[1] == base[0]) bg_pend[1][g] = 0xffffffffu;
                if (L == 0 && base[2] == base[0]) bg_pend[2][g] = 0xffffffffu;
                if (L == 1 && base[2] == base[1]) bg_pend[2][g] = 0xffffffffu;
            }
        }
    }
}

/* the compare and the name writes of one layer for the picture whose top left is at world pixel (wx, wy): the visible cells of every column chunk (32, 16 or 8 cells of one column) that has a bit set.
   One body for the three layers, inlined with constants (the SH-2 has no variable shift): cs = log2 of the chunk length (5, 4, 3), cell = pixels a cell, ncol and nrow = the window in cells.
   The rows of the window fall into at most two chunks of a column: those two row segments are worked out once (mask of their rows in the chunk, for each position of the column in the 32 bit word). */
typedef struct { u32 ch, so, n, mk[4]; } BgSeg;
static inline __attribute__((always_inline)) void bg_layer(u32 L, u32 wx, u32 wy, const u32 cs, const u32 cell, const u32 ncol, const u32 nrow)
{
    const SpLayer *l = &spl[L];
    const u32 crow = 1u << cs, cpw = 32u >> cs, cmask = cpw - 1u, wsh = cs + 1u;
    u32 c0 = (wx / cell) & 63, r0 = (wy / cell) & 63, c, r = 0, ns = 0, s, miss = 0;
    const u32 *map = (const u32 *)VRAMP(((u32)SNAP_REG[1 + L] << 8) & 0x3ffffu);
    u32 *pend = bg_pend[L], *sh = sp_shadow[L];
    BgSeg seg[2];
    while (r < nrow) {
        u32 rr = (r0 + r) & 63, so = rr & (crow - 1u), n = crow - so, m;
        if (n > nrow - r) n = nrow - r;
        m = (n >= 32u ? 0xffffffffu : ((1u << n) - 1u)) << so;
        seg[ns].ch = rr >> cs; seg[ns].so = so; seg[ns].n = n;
        seg[ns].mk[0] = m; seg[ns].mk[1] = cpw > 1 ? m << crow : 0; seg[ns].mk[2] = cpw > 2 ? m << (2 * crow) : 0; seg[ns].mk[3] = cpw > 2 ? m << (3 * crow) : 0;
        ns++; r += n;
    }
    for (c = 0; c < ncol; c++) {
        u32 cc = (c0 + c) & 63, wb = cc >> (5u - cs), sel = cc & cmask;
        for (s = 0; s < ns; s++) {
            u32 w = wb + (seg[s].ch << wsh), mk = seg[s].mk[sel];
            BG_STAT(probes, 1);
            if (pend[w] & mk) {
                u32 k, n = seg[s].n, so = seg[s].so, i = (cc << cs) + (seg[s].ch << (cs + 6)) + so, rr = (seg[s].ch << cs) + so;
                BG_STAT(chunks, 1); BG_STAT(cells, n);
                for (k = 0; k < n; k++) {
                    u32 ent = map[i + k];
                    if (ent == sh[i + k]) continue;
                    sh[i + k] = ent;
                    BG_NAMES_WRITTEN();
                    bg_cell_write(l, L, rr + k, cc, ent, &miss);
                }
                pend[w] &= ~mk;
            }
        }
    }
    sat_gfxdbg.scroll_missing += miss;
}
#ifdef SAT_BGCHECK
/* in situ check (build.py --bgcheck): the visible cells of the layer that differ from the map after the tracked compare and whose granule has no mark. The master may write a cell after the slave compared it, before its mark is
   set: such a cell shows for one picture. A cell that is never marked shows in every picture. */
static u32 bg_check(u32 L, u32 wx, u32 wy)
{
    const u32 cell = L == 0 ? 8u : (L == 1 ? 16u : 32u), crow = L == 0 ? 32u : (L == 1 ? 16u : 8u), cs = L == 0 ? 5u : (L == 1 ? 4u : 3u);
    u32 ncol = L == 0 ? 46u : (L == 1 ? 24u : 13u), nrow = L == 0 ? 30u : (L == 1 ? 16u : 9u), c0 = (wx / cell) & 63, r0 = (wy / cell) & 63, c, r, miss = 0;
    u32 base = ((u32)SNAP_REG[1 + L] << 8) & 0x3ffffu;
    const u32 *map = (const u32 *)VRAMP(base);
    for (c = 0; c < ncol; c++) for (r = 0; r < nrow; r++) {
        u32 cc = (c0 + c) & 63, rr = (r0 + r) & 63, idx = (rr & (crow - 1u)) + (cc << cs) + ((rr >> cs) << (cs + 6));
        if (map[idx] == sp_shadow[L][idx]) continue;
        if (BG_TRACKED(base) && sat_bgd[((base - 0x8000u) >> 7) + (idx >> 5)]) continue;
        miss++;
    }
    return miss;
}
#endif

#ifndef SAT_BGNET_OFF
/* Safety net (lane bgsafe, RUNTIME 48): a slow rolling full compare that ignores the marks. Every picture it compares the visible cells of a few MAP rows of each scroll layer with the map and fixes any cell
   that differs, so a store the hooks did not mark is corrected within one sweep. Picture t (counted per layer pass) takes map row t mod BGN_PERIOD of every layer, and the rows BGN_PERIOD..63 on the first pictures of
   the sweep (64 rows in 60 pictures: row 60..63 ride with the pictures 0..3). A row outside the window costs nothing. Absolute map rows, so a scrolling window cannot dodge the sweep for a cell that stays on screen
   for one sweep. bg_net_fix counts the cells it had to fix (sat_gfxdbg.bg_net_fix): a nonzero count means a store site is missing from the list. */
#ifndef BGN_PERIOD
#define BGN_PERIOD 60u
#endif
static u32 bg_net_t;
static inline __attribute__((always_inline)) void bg_net_row(u32 L, u32 wx, u32 wy, u32 rr, const u32 cs, const u32 cell, const u32 ncol, const u32 nrow)
{
    const SpLayer *l = &spl[L];
    const u32 crow = 1u << cs, c0 = (wx / cell) & 63, r0 = (wy / cell) & 63;
    u32 c, miss = 0, rel = (rr - r0) & 63;
    const u32 *map = (const u32 *)VRAMP(((u32)SNAP_REG[1 + L] << 8) & 0x3ffffu);
    u32 *sh = sp_shadow[L];
    u32 rb = (rr & (crow - 1u)) + ((rr >> cs) << (cs + 6));
    if (rel >= nrow) return;
    for (c = 0; c < ncol; c++) {
        u32 cc = (c0 + c) & 63, i = rb + (cc << cs), ent = map[i];
        if (ent == sh[i]) continue;
        sh[i] = ent;
        BG_NAMES_WRITTEN();
        bg_cell_write(l, L, rr, cc, ent, &miss);
        sat_gfxdbg.bg_net_fix++;
#ifdef SAT_BGCHECK
        { u32 base = ((u32)SNAP_REG[1 + L] << 8) & 0x3ffffu; if (!BG_TRACKED(base) || !sat_bgd[((base - 0x8000u) >> 7) + (i >> 5)]) sat_gfxdbg.bg_net_unm++; }   /* a fix with no mark on its granule: a missed store, or a store whose mark is still to come (a race) */
#endif
    }
    sat_gfxdbg.scroll_missing += miss;
}
/* once a picture, after the tracked compare (and the in situ check): wx[L], wy[L] = the window origin of each layer */
static void bg_net(const u32 *wx, const u32 *wy)
{
    u32 t = bg_net_t, r = t % BGN_PERIOD;
    bg_net_t = t + 1u;
    bg_net_row(0, wx[0], wy[0], r, 5, 8, 46, 30); bg_net_row(1, wx[1], wy[1], r, 4, 16, 24, 16); bg_net_row(2, wx[2], wy[2], r, 3, 32, 13, 9);
    if (r < 64u - BGN_PERIOD) { r += BGN_PERIOD; bg_net_row(0, wx[0], wy[0], r, 5, 8, 46, 30); bg_net_row(1, wx[1], wy[1], r, 4, 16, 24, 16); bg_net_row(2, wx[2], wy[2], r, 3, 32, 13, 9); }
    sat_gfxdbg.bg_net_pics++;
}
#endif
static void bg_cells(u32 L, u32 wx, u32 wy)
{
    if (L == 0) bg_layer(0, wx, wy, 5, 8, 46, 30);
    else if (L == 1) bg_layer(1, wx, wy, 4, 16, 24, 16);
    else bg_layer(2, wx, wy, 3, 32, 13, 9);
}

#endif
