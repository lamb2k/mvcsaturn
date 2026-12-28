#ifndef MVC_LOADIND_H
#define MVC_LOADIND_H
#include "gfx/sat_vdp1.h"

/* Padding after each VDP1 command table, before the next table or texture pool. */
#define LOADIND_LIST 0x7e00u
#define LOADIND_TEXTURE 0xfe00u
void loadind_boot_resume(void);
void loadind_boot_finish(void);
void loadind_init(SatVdp1 *v, unsigned sprite_bank);
void loadind_record(SatVdp1 *v, volatile uint8_t *end);
int loadind_release(SatVdp1 *v);
void loadind_idle(SatVdp1 *v);
#endif
