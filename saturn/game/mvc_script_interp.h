/* MvC Saturn port, lane interp. Native C for the move-script handlers of the CPS2 main program (68000 0x206e0..0x20a72).
 * Game logic with 68000 addresses; no ROM bytes or tables are copied in. The length table the scan loops index (68000 0x21a30)
 * is read from the program image through mvc_script_table, set once at load (a copy in fast RAM is allowed). */
#ifndef MVC_SCRIPT_INTERP_H
#define MVC_SCRIPT_INTERP_H

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed short s16;
typedef signed int s32;

/* Same register file the lifted code passes between functions (d0..d7, a0..a7, flags). */
typedef struct { u32 d[8]; u32 a[8]; u32 ccz, ccn, ccc, ccv, ccx; } Cpu;
#ifdef HOST
extern Cpu *R;
#else
register Cpu *R __asm__("r14");   /* build with -ffixed-r14, as the lifted code does */
#endif

/* Flat big-endian memory model of the lifter: 256 pages of 64 KB, addressed by the 68000 address. */
extern u8 *PAGE[256];
#define MVC_PTR(a) (PAGE[((u32)(a) >> 16) & 0xff] + ((u32)(a) & 0xffff))

/* Byte census hook (host build with -DBCEN only, tools/host/host_kernel.c bcen): the ROM bytes the unit reads. Empty otherwise. */
#ifdef BCEN
extern void bcen(u32 a, int n);
#define MVC_ROMRD(a, n) bcen((u32)(a), (n))
#else
#define MVC_ROMRD(a, n) ((void)0)
#endif

/* Program-image table of per-opcode script lengths: 128 big-endian words, indexed by the opcode byte (even values only). */
extern const u8 *mvc_script_table;

/* Build the opcode class tables the scans use. Call once after mvc_script_table is set. */
void mvc_script_init(void);

/* Lifted routines the handlers continue into (not replaced). */
extern void f_1ddf6(void), f_1dd2e(void), f_1e930(void), f_1e9f8(void), f_1eb1c(void);

/* Entry points: each one replaces the lifted function of the same address. n_206f4 is reached by a jump from 0x1e0b0,
 * n_20760 from 0x1e0de, the others through the opcode dispatch table at 0x21838 (opcodes 2e, 30/92, 06, 10, 2c, 12/86). */
void n_206e0(void), n_206f4(void), n_20760(void), n_207a6(void), n_207be(void), n_207dc(void), n_209f0(void), n_20a10(void);

#endif
