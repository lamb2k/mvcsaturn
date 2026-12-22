/* Private title experiment, called with interrupts masked, before gl_want.
 * Slot 60 is exclusive until the first confirmed pick or attract exit.
 * An outstanding CD transfer must finish even when its result is stale. */
#include "title_slots.h"
#if OVL_NG != 240 || ROMG_FILL_U != 16 || ROMG_FILL_N < 4
#error "Title preload needs the measured overlay layout and fill ring"
#endif
#ifndef MVC_TITLE_COLD
#define MVC_TITLE_COLD __attribute__((section(".cartcode"), noinline))
#endif

#if MVC_TITLE_OVERLAYS
/* A link-matched diagnostic can turn this byte off before boot. */
static volatile u8 mvc_title_overlays = 1;
static MVC_TITLE_COLD void mvc_title_issue(void)
{
    u32 g, v, s;
    if (!mvc_title_overlays || ovl_pend != 0xffffu || rf_pend != 0xffffu ||
        UNCACHED(sat_ovl_req) || gl_state) return;
#ifdef SAT_RGNALLOC
    if (sat_rx_on) return;
#endif
    if (gl_done[60] == 2) { g = 21; v = 2; }
    else if (gl_done[60] == 3 && sat_ovl_res[2] == 21) { g = 69; v = 11; }
    else return;
    if (sat_ovl_res[v] != 0xffffu || ovl_act_total(v) ||
        mvc_ovl_gkind[g] != ovl_skind[v] ||
        (u32)mvc_ovl_gneed16[g]*16u > ovl_ssz[v]) return;
    for (s = 0; s < OVL_NS_; ++s)
        if (sat_ovl_res[s] == g) return;
    ovl_pend = g; ovl_pend_s = v; ovl_pend_ev = 0xffffu;
    ovl_pend_t = R16(0xfffffe12u);
    ovl_issue(g, v);
    ++gl_done[60];
}
#endif

static MVC_TITLE_COLD void mvc_title_tick(u32 mode, u32 picks)
{
    u32 i, prev = 0, pages = 0;
    const u16 *keys = (const u16 *)(ROMG_ARENA + 8u);
    int title = !mode && !picks && !gl_rst && !rom_q_req &&
                sat_ovl_res[3] == 20 && sat_ovl_res[10] == 27;
    if (gl_done[60]) {
        /* Keep selection data until the ordinary match lists take over.
         * Clearing a live index is the scheduler's responsibility. */
        if (gl_done[60] >= 2 && (picks || (mode && mode != 4))) gl_rst = 1;
#if MVC_TITLE_OVERLAYS
        else if (title) mvc_title_issue();
#endif
        return;
    }
    if (gl_state) {
        if (gl_ent != 60) return;
        if (gl_state == 1) {
            if (UNCACHED(sat_ovl_req) != 2u) return;
            gl_finish_read();
            if (gl_state == 1) return;
        }
        if (gl_state != 2 || !title || gl_base || gl_n != 271 ||
            fl_own[2] != 320 || fl_own[3] != 336 ||
            gl_dof != 576 || gl_k || gt_n + 11u > ROMG_NT) goto cancel;
        /* Preflight all keys before the first write. Demand reads may
         * have populated the ring while this request was pending. */
        for (i = 0; i < 271; ++i) {
            u32 key = keys[i], p = key >> 6, ti = sat_gt_idx[p];
            if (key <= prev || (ti && gt_tab[(ti-1u)*64u + (key & 63u)])) goto cancel;
            if (!i || p != (prev >> 6)) ++pages;
            prev = key;
        }
        if (pages != 11) goto cancel;
        gl_enter();  /* 271 keys fit a single 384-key pass */
        gl_done[60] = 2;
        return;
cancel:
        gl_done[60] = 1;
        gl_state = 0;
        sat_gran[7] = ga_top = 0;
        return;
    }
    if (!title || sat_gran[9] || ga_top || gt_n + 11u > ROMG_NT ||
#ifdef SAT_ROMG_TAIL_TABLES
        gl_tail_count ||
#endif
        ROMG_ARENA_BYTES < 18432u || rom_gdir[60][1] != 17920u ||
        rom_gdir[60][0] >= 0x4000u || !fl_init ||
        fl_own[2] != 320 || fl_own[3] != 336 ||
        rf_pend != 0xffffu || ovl_pend != 0xffffu || UNCACHED(sat_ovl_req)) return;
    gl_ent = 60;
    gl_base = 0;
    sat_gran[7] = ga_top = 18432;
    UNCACHED(sat_ovl_g) = 0x4000u | rom_gdir[60][0];
    UNCACHED(sat_ovl_dst) = ROMG_ARENA;
    UNCACHED(sat_ovl_cap) = 17920;
    UNCACHED(sat_ovl_ok) = 0;
    UNCACHED(sat_ovl_req) = 1;
    gl_state = 1;
}
