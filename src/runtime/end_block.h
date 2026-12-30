/* end_block.h (speed lane, MVC_END_BLOCK, off by default): what every ending reads piece by piece in its black opening (program parts and sectors of program data) lies side by side in BLK.BIN, in the order it is asked for, in BK_LISTS pieces of BK_SECS sectors.
   A piece is read into neighbouring pool pages where no copy lies (if there are any), and its contents are entered in the two stores where they stand: parts in keep[] (keep9.h; page aligned, one run, linked for OVL_LINK1), sectors of ROMD.BIN in rk[] (romd_keep9.h; whole, in half a page). From then on the stores' rules hold: graphics may take a page at any time, the sum finds it.
   A piece is read at the first request for one of its parts, once an ending (its bit in SM_MODE goes with the screen). Head sector of a piece: magic | piece, entries, 0, 0; per entry (u16) group or 0x8000 | sector, place in sectors, words, 0. The slave alone runs this, out of the summed page (keep_load looks). */
#ifndef END_BLOCK_H
#define END_BLOCK_H
#include "low_room.h"
#include "sel_mus.h"
SM_RES(b) static u32 sel_whole(u32 w);
u32 blk_load(u32 dst);      /* the request on the table (sat_ovl_g, sat_ovl_cap). 1: the part is in the slot, as after a copy */
#endif
#ifdef END_BLOCK_BODY
#include "blk_list.h"      /* written with BLK.BIN by mkblk.py: BK_SECS (even), BK_LIST: the groups, a piece ends with 0xff, all with 0xfe */
#define BK_NP (BK_SECS / 2u)
#define BK_BIT(c) (0x2000000u << (c))
#ifndef BK_TOP
#define BK_TOP 96u      /* the store gives parts pages of their own from the top down and does not look for data copies there: the block stays below, while there is room */
#endif
MPAGE static u32 blk_place(u32 not)      /* a run of BK_NP neighbours that nobody owns (not 15: and where no copy lies), the highest below the top BK_TOP pages, else the lowest: first index + 1 */
{
    u32 i, n = 0, at = 0;
#if !MVC_ROMD_BLOCK
    rk_place(1);      /* leaves rk_map: four bits a page, not 0 where a copy of either kind lies */
#endif
    for (i = 0; i < pool_n; i++) {
        if (
#ifndef BK_BAD_OWN      /* failing control: over graphics' pages */
            pool_own[i]
#else
            0
#endif
#if MVC_ROMD_BLOCK
            || (not && rk_busy(i))
#else
            || (rk_map[i >> 3] >> ((i & 7u) << 2) & not)
#endif
           ) n = 0;
        else if (n && pool_pg[i] != pool_pg[i - 1u] + 1u) n = 1;
        else n++;
        if (n >= BK_NP && (!at || i + BK_TOP < pool_n)) at = i + 2u - BK_NP;
    }
    return at;
}
MPAGE static u32 blk_read(u32 c, u32 b)
{
    static const char name[8] __attribute__((section(".muspage_r"))) = "BLK.BIN";
    long r = 0;
    disc_suspend();
    if (d_open(name, 2) >= 2048 && d_seek((long)(c * BK_SECS)) >= 0) r = d_read((void *)b, (long)BK_SECS);
    d_close();
    return r >= (long)(BK_SECS << 11) && *(u32 *)b == (BK_MAGIC | c);
}
MPAGE u32 blk_load(u32 dst)
{
    static const u8 list[] __attribute__((section(".muspage_r"))) = { BK_LIST };
    u32 g = UNCACHED(sat_ovl_g), c = 0, at, b, n; const u8 *l = list; const u16 *p;
#if MVC_CRED_YIELD      /* lane art: this page is whole (keep_load has just summed it), cred_rest in it may be entered in this ending */
    LR(40) |= 1u;
#endif
    for (; *l != g; l++) { if (*l == 0xffu) c++; else if (*l == 0xfeu) return 0; }
    if (g >= 0xfeu || SM_MODE & BK_BIT(c)) return 0;
    if (!(at = blk_place(15u)) && !(at = blk_place(0)) && (!ovr_yield() || !(at = blk_place(0)))) return 0;      /* else over old copies: their sums find it; else the pages of parts that no slot runs from. No room yet: the next part may find some */
    SM_MODE |= BK_BIT(c);
    b = POOLA(--at) | 0x20000000u;
    if (!blk_read(c, b)) return 0;
    p = (const u16 *)(b + 16u);
    for (n = ((u32 *)b)[1]; n--; p += 4) {
        u32 id = p[0], s = p[1];
#ifdef BK_BAD_SEC      /* failing control: the next sector */
        s++;
#endif
        if (id & 0x8000u) {
            RomdKeep *e; u32 i;
            id &= 0x7fffu;
#if MVC_ROMD_BLOCK
            i = rk_find(id); if (i == RK_N) i--;      /* its older copy, or the oldest entry, gives way */
            e = &rk[i];
            e->at = (u16)(16u * at + 8u * s);
            e->sum = rk_sum((const volatile u32 *)(b + (s << 11)), 512u);
            e->key = (u16)((id + 1u) | 0xf000u);
            rk_front(i);
#else
            while ((i = rk_find(2u * id)) < RK_N || (i = rk_find(2u * id + 1u)) < RK_N) rk[i].u1 = 0;      /* an older copy may lie under this piece */
            e = &rk[RK_N - 1u];      /* the oldest gives way */
            e->at = (u16)(4u * at + 2u * s);
            e->sum = rk_copy((u32)rom_tl, b + (s << 11), 512u);
            e->u1 = (u16)(RK_WHOLE | (id + 1u));
            rk_front(RK_N - 1u);
#endif
        } else {
            Keep *k = keep_find(id); u32 nb = (u32)p[2] << 2, a = b + (s << 11);
            if (!k) k = &keep[KEEP_N - 1u];
            k->g1 = (u16)(id + 1u); k->nb = (u16)nb; k->base = OVL_LINK1; k->t = (u16)keep_ctr[7];
            k->r[0] = (u16)((at + (s >> 1)) << 4 | (nb + 4095u) >> 12); k->r[1] = k->r[2] = 0;
#if MVC_PART_SUM      /* the sum from the disc, when the directory is in: a wrong word is found at the first use, as in any copy */
            if (!(k->sum = OVL_SUM(id)))
#endif
            k->sum = keep_copy((volatile u32 *)a, (const volatile u32 *)a, (nb + 3u) >> 2);
            keep_front(k);
        }
    }
    return keep_load(g, dst, UNCACHED(sat_ovl_cap));
}
#endif
