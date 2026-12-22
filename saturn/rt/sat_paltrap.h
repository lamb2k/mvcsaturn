/* Palette dirty marks, the small form (lane palfit, docs/notes/lanes/85-palfit.md). Included by the lifted chunks (lift68k.py header, -DSAT_PALTRAP) and by rt.c. The mark of a store is a trap instruction, 2 bytes, against a call (about 11
   bytes with its literal and argument moves): trapa #32 marks the group of a byte or word store at the address in r0, #33 the groups of a long store, #34 the groups of a run of r1 bytes (a movem). The vector stubs are in ctx.S
   and call the same C functions as the call form (rt.c sat_pald_m1, sat_pald_m4, sat_pald_markn). The asm clobbers nothing but memory (the stub keeps every register), and the memory clobber keeps it in front of the store that follows. */
#ifndef SAT_PALTRAP_H
#define SAT_PALTRAP_H
#define PALD_T1(a) __asm__ volatile("trapa #32" : : "z"((u32)(a)) : "memory")
#define PALD_T4(a) __asm__ volatile("trapa #33" : : "z"((u32)(a)) : "memory")
#define PALD_TN(a, n) do { register u32 n_ __asm__("r1") = (u32)(n); __asm__ volatile("trapa #34" : : "z"((u32)(a)), "r"(n_) : "memory"); } while (0)
#endif
