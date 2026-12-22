/* Which of the four picks are final (lane preload, docs/notes/RUNTIME.md section 67). Shared by the master (mvc_rom_tick, mvc_ovl_tick in rt.c) and the slave (plan_tick in sat_gfx.c).
   The select screen of each player runs a state byte (MAME 0.289: P1 0xff4180, P2 0xff41b0): 1 first pick on the cursor, 2 first pick confirmed (it never changes after), 3 second pick on the cursor,
   4 second pick confirmed, then 5 and up (special partner, mode, speed). The pick words 0xff40b0.. hold the cursor's choice until the confirm, so a pick is final at state 2 (first) or 4 (second), not
   when it sat still for 180 frames. In a one player game P2's state stays 0 and the CPU team is written when the stage card (0xff4160) comes up: mode 4 with a card that has been up for 3 frames, or any
   mode from 8, makes all four final, as before.
   mode: 0xff4105, card: 0xff4160, s1 s2: the two state bytes, cage: frames the card has been up, lo: two flags the caller keeps (1 once a state was seen below 2 since mode 4 began, so a stale state of an
   earlier game is never taken), id: the four pick bytes (P1 first, P1 second, P2 first, P2 second), out: the id of each final pick, 0xff for one that is not. Returns how many are final. */
#ifndef SEL_FINAL_H
#ifndef SEL_CAGE_N
#define SEL_CAGE_N 8u      /* lane loadfin (RUNTIME 74): game frames at the stage card before the CPU team counts as written (was 3: k01 wrote it at 4 or 5) */
#endif
#define SEL_FINAL_H
unsigned int sel_final(unsigned int mode, unsigned int card, unsigned int s1, unsigned int s2, unsigned int cage, unsigned char *lo, const unsigned char *id, unsigned char *out);
#ifdef SEL_FINAL_DEFINE      /* one copy (rt.c) serves the master's ticks and the slave's planner: two inlined copies cost 300 bytes of high RAM */
__attribute__((noinline)) unsigned int sel_final(unsigned int mode, unsigned int card, unsigned int s1, unsigned int s2, unsigned int cage, unsigned char *lo, const unsigned char *id, unsigned char *out)
{
    unsigned int j, n = 0, p, s[2];
    if (mode >= 8) lo[0] = lo[1] = 0;
    if (mode >= 8 || (mode == 4 && card != 0 && cage >= SEL_CAGE_N)) { for (j = 0; j < 4; j++) out[j] = id[j]; return 4; }
    for (j = 0; j < 4; j++) out[j] = 0xffu;
    if (mode != 4) { lo[0] = lo[1] = 0; return 0; }
    s[0] = s1; s[1] = s2;
    for (p = 0; p < 2; p++) {
        if (s[p] < 2u) lo[p] = 1;
        if (!lo[p]) continue;
        if (s[p] >= 2u) { out[2 * p] = id[2 * p]; n++; }
        if (s[p] >= 4u) { out[2 * p + 1] = id[2 * p + 1]; n++; }
    }
    return n;
}
#endif
#endif
