/* MvC lane interp: SH-2 side of the cycle model. Linked with the lifted unit or the native unit (two ELFs); the host harness sh2cycles.c runs
 * bridge_run() through the Yabause SH-2 interpreter for each recorded call. Stubs stand for the routines the unit continues into. */
#include "../../saturn/game/mvc_script_interp.h"

u8 *PAGE[256];
u8 RAMB[0x10000];
u8 *ROMB, *OPB;
const u8 *mvc_script_table;
Cpu cpustore;
u8 ROMBUF[0x400000];
u8 JUNKBUF[0x10000];
volatile u32 stub_calls;
volatile u32 which_entry;

void f_1ddf6(void) { stub_calls++; }
void f_1dd2e(void) { stub_calls++; }
void f_1e930(void) { stub_calls++; R->d[0] = 0; }
void f_1e9f8(void) { stub_calls++; }
void f_1eb1c(void) { stub_calls++; R->ccz = (R->d[1] >> 3) & 1; R->ccn = (R->d[1] >> 4) & 1; R->ccv = (R->d[1] >> 5) & 1; }
u32 f_roxl(u32 a, int b, int c, int *d) { return 0; }

#ifdef LIFTED
extern void f_206e0(void), f_206f4(void), f_20760(void), f_207a6(void), f_207be(void), f_207dc(void), f_209f0(void), f_20a10(void);
#define E(n) f_##n
#else
#define E(n) n_##n
#endif
void bridge_init(void) { R = &cpustore;
#ifndef LIFTED
    mvc_script_init();
#endif
}
void bridge_run(u32 k)
{
    R = &cpustore;
    switch (k) {
    case 0: E(206e0)(); break; case 1: E(206f4)(); break; case 2: E(20760)(); break; case 3: E(207a6)(); break;
    case 4: E(207be)(); break; case 5: E(207dc)(); break; case 6: E(209f0)(); break; default: E(20a10)(); break;
    }
}
