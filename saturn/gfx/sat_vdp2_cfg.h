/* (copied from saturn/probe) VDP2 display set-up of the probe: NBG3 only (text, 1 x 1 cells, 16 colours, one word names), no reduction.
   Cycle words and layout follow AvP's no-reduction pattern (the AvP repo, saturn/gfx/sat_vdp2_cfg.h, same owner): the layers that are not enabled keep their reads, which is legal.
     A0  2 3 1 f | 6 7 f e   NBG3 names at T1, NBG3 cells at T5, CPU at T7 (no access at T6)
     A1  0 f 4 f | f f f e   B0 and B1  5 f f f | e e e e
   VRAM: font cells 0x00000 (char n at n * 32), NBG3 map 0x1E000 (one 64 x 64 page, 8 KB). */
#ifndef PROBE_VDP2_CFG_H
#define PROBE_VDP2_CFG_H
#define SAT_V2_RAMCTL 0x1300
#define SAT_V2_CHCTLB 0x0000
#define SAT_V2_PNC3 0x8000
#define SAT_V2_PLSZ 0x0000
#define SAT_V2_MPAB3 0x0F0F
#define SAT_V2_MPCD3 0x0F0F
#define SAT_CYC_A0L 0x231F
#define SAT_CYC_A0U 0x67FE
#define SAT_CYC_A1L 0x0F4F
#define SAT_CYC_A1U 0xFFFE
#define SAT_CYC_B0L 0x5FFF
#define SAT_CYC_B0U 0xEEEE
#define SAT_CYC_B1L 0x5FFF
#define SAT_CYC_B1U 0xEEEE
#endif
