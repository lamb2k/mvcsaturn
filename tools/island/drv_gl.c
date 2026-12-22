/* SH-2 driver for the graphics RAM set-up cycle model (tools/island/gfxcycles.c): the memory the lifted set-up functions touch. The functions themselves are called by symbol from the harness; their callees are empty stubs. */
typedef unsigned char u8;
typedef unsigned int u32;
typedef struct { u32 d[8]; u32 a[8]; u32 ccz, ccn, ccc, ccv, ccx; } Cpu;
Cpu cpustore;
u8 *PAGE[256];
u8 RAMB[0x10000];
u8 *ROMB, *OPB;
u32 irq_pc = 0xffffffffu;
int p_watch;
u8 OBJPG[0x10000];
u8 VRAMPG[0x30000];
u8 ROMPAGES[0x200000];
u32 mvc_opx32(u32 a) { return 0; }
u32 mvc_opx16(u32 a) { return 0; }
u32 mvc_opx8(u32 a) { return 0; }
volatile u32 bad_jump_seen;
void f_badjump(u32 a) { bad_jump_seen = a; for (;;) ; }
void drv_init(void) { }
void drv_run(void) { }
u8 IOPG[256];
u32 IOR8(u32 a) { return 0; }
u32 IOR16(u32 a) { return 0; }
u32 IOR32(u32 a) { return 0; }
void IOW8(u32 a, u32 v) { }
void IOW16(u32 a, u32 v) { }
void IOW32(u32 a, u32 v) { }
