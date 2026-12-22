#ifndef PROBE_H
#define PROBE_H
#include "hw.h"
#include "vdp2_cfg.h"
void rec(u32 id, u32 val);
void tput(int col, int row, const char *s, int pal);
void tclear(void);
int vblank_now(void);
void wait_vblank_in(void);
void placement_tests(void);
void tile_tests(void);
void vdp1_tests(void);

typedef struct { u32 codec, unit, set, nunits, idx_off, blob_off, blob_len, rsum; } PEnt;   /* pdata.bin entry, see tools/probe/gen_tiles.py */
extern const u8 pdata_hw[] __asm__("_pdata");
static inline u32 pdata_n(void) { return ((const u32 *)pdata_hw)[1]; }
#define PDATA_CART ((const u8 *)0x02400000)
#define PDATA_CART_NC ((const u8 *)0x22400000)

typedef struct { const char *name; u32 n; u32 mode; u32 chars; u32 cells; } VCase;   /* mode 0 one bank, 1 nineteen banks, 2 lookup table */
extern const VCase vcases[];
extern const int NVCASE;
#endif
