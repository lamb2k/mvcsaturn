/* Diagnostic only. Called with the overlay critical section held after
 * selection, pending read collection and normal slot selection. */
#include "title_slots.h"
#if OVL_NG != 240 || !MVC_TITLE_OVERLAYS
#error "Intro test requires Classic fixed slots and same-group demand join"
#endif
static volatile u8 mvc_intro_overlay = 1;
static __attribute__((section(".cartcode"), noinline)) int mvc_intro_admit(u32 mode, u32 group, u32 slot)
{
    /* In this layout group 20 is title code, group 10 is fighter 28.
     * Wait for intro group 28 to finish and validate the cached slot. */
    if (mode != 8 || group != 10 || slot != 3 || !mvc_intro_overlay ||
        RAMB[0x4008] != 0x99 || ovl_gs[28] >= OVL_NSLOT ||
        sat_ovl_res[ovl_gs[28]] != 28 ||
        sat_ovl_res[slot] != 20 ||
        ovl_act_total(slot)) return 0;
#ifdef SAT_RGNALLOC
    if (sat_rx_on) return 0;
#endif
    /* The caller selected a missing fighter with the handshake free. Group 20 is title only. */
    ovl_pend = group; ovl_pend_s = slot; ovl_pend_ev = sat_ovl_res[slot];
    ovl_pend_t = R16(0xfffffe12u);
    sat_ovl_res[slot] = 0xffffu;
#ifdef OVL_HITS
    ovl_hits[slot] = 0;
#endif
    ovl_issue(group, slot);
    return 1;
}
