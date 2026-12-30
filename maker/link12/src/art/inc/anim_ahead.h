/* anim_ahead.h (speed lane): the scroll 1 animation of stage 3, written ahead.
   Included by sat_gfx.c after sat_bgcells.h. Stage 3 turns a full-screen scroll 1 picture every 6 game frames: map page 0x9080 half 0, half 1,
   page 0x91c0 half 0, half 1 (the halves are 256 lines apart in one 512 line map). VDP2 holds one page, so each turn rewrote about 420 names in
   one picture: 3,750 ticks of build where 1,370 are usual, more than a field. That one picture in three kept the picture control in its 30 mode.
   The half that is not shown is free: it takes the next picture, AN_COLS columns a picture. sp_shadow stays "the name in VDP2" for every cell.
   A cell written from the page that is NOT the current one gets its bg_pend bit again, so the ordinary compare puts it right should it come into
   the window on the current page. A wrong guess of the next picture costs time only: the ordinary compare runs as before. */
#ifndef ANIM_AHEAD_H
#define ANIM_AHEAD_H
#ifndef AN_COLS
#define AN_COLS 16u          /* 46 columns in 3 pictures: a turn is 3 pictures in the 30 mode, 6 at 60 */
#endif
#ifndef AN_SEC
#define AN_SEC static __attribute__((noinline, optimize("Os"), section(".blk_k")))
#endif
#ifndef AN_VAR
#define AN_VAR __attribute__((section(".lwbss")))      /* 0 at start */
#endif
#if MVC_LOW_ROOM
__asm__(".global _mvc_anim_off\n\t.set _mvc_anim_off, _sat_gfx_ev + 384");      /* word 0 of low_room.h: the name stays for the test poke */
#define mvc_anim_off LR(0)      /* 0: on, 1: off. Read past the cache */
#define an_key LR(1)
#define an_col LR(2)
#else
volatile u32 mvc_anim_off AN_VAR;      /* 0: on, 1: off (test poke). Read past the cache */
static u32 an_key AN_VAR, an_col AN_VAR;
#endif
#ifndef AN_OFF
#define AN_OFF (*(volatile u32 *)((u32)&mvc_anim_off | 0x20000000u))
#endif
AN_SEC void anim_ahead(void)
{
    u32 wx = (u32)SNAP_REG[6] + 80u, wy = (u32)SNAP_REG[7] + 16u;      /* window origin of scroll 1 as given to bg_cells */
    u32 b = ((u32)SNAP_REG[1] << 8) & 0x3ffffu, half = (wy >> 8) & 1u, nb = half ? b ^ 0x14000u : b, c0 = (wx >> 3) & 63u, r0 = ((wy >> 3) + 32u) & 63u, k, r, miss = 0;
    const SpLayer *l = &spl[0];
    const u32 *map = (const u32 *)VRAMP(nb);
    u32 *sh = sp_shadow[0];
    if (sp_stage != 3u || SNAP_ST[0] != 8u || AN_OFF || (b != 0x8000u && b != 0x1c000u)) return;
    k = b | half | 2u;
    if (k != an_key) { an_key = k; an_col = 0; }
    for (k = 0; k < AN_COLS && an_col < 46u; k++, an_col++) {
        u32 cc = (c0 + an_col) & 63u;
        for (r = 0; r < 30u; r++) {
            u32 rr = (r0 + r) & 63u, w = cc + ((rr & 32u) << 1), i = (w << 5) + (rr & 31u), ent = map[i];
            if (ent == sh[i]) continue;
            sh[i] = ent;
            BG_NAMES_WRITTEN();
            bg_cell_write(l, 0, rr, cc, ent, &miss);
#ifndef AN_BREAK
            if (nb != b) bg_pend[0][w] = 0xffffffffu;
#endif
        }
    }
    sat_gfxdbg.scroll_missing += miss;
}
#endif
