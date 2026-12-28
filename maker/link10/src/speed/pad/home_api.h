#ifndef MVC_PRIVATE_HOME_H
#define MVC_PRIVATE_HOME_H
#include "sat_rt.h"
#include "gfx/sat_vdp1.h"
#if !defined(SAT_PAD2) || !defined(SAT_IRQQ) || defined(SAT_READOUT) || defined(SAT_CMDMEMO_OFF)
#error unsupported_home_configuration
#endif
extern volatile u32 home_freeze, home_parked, home_drawing;
void home_response(u32 busy);
int home_palette_free(void);
void home_begin(void);
int home_irq(u32 queued);
void home_boundary(void);
void home_video(SatVdp1 *v, u32 fight);
u32 home_claim(void);
volatile u8 *home_append(SatVdp1 *v, volatile u8 *end, u32 count, u32 *memo);
void home_plotted(SatVdp1 *v, int ok);
void home_complete(u32 key);
#endif
