#ifndef MVC_EFFECT_OPENING_H
#define MVC_EFFECT_OPENING_H
#include "effect_transfer.h"
#if !defined(MVC_FX_ST00) || !MVC_FX_ST00
#error ST00 layout required
#endif

/* Direct ST00 experiment. Only call after the complete file is validated
 * and the VDP2 pack owns the expected layout. Caller owns the safe write
 * interval. Keep the effect hidden until all fixed patterns are ready. */
enum { MVC_FX_NATIVE = 622, MVC_FX_OPENING = MVC_FX_STATIC - MVC_FX_NATIVE };
static inline int mvc_fx_opening_step(volatile uint32_t *vram,
                                      const uint32_t *src, unsigned bytes,
                                      unsigned *done, unsigned limit)
{
    if (!vram || !src || !done || *done >= MVC_FX_OPENING ||
        bytes != MVC_FX_OPENING*128 || !limit || limit > 16) return -1;
    unsigned stop = *done + limit;
    if (stop > MVC_FX_OPENING) stop = MVC_FX_OPENING;
    for (unsigned i = *done; i < stop; ++i) {
        unsigned slot = MVC_FX_NATIVE+i;
        sh2z_copy128(vram + 8u*mvc_fx_character(slot), src + 32*i);
    }
    *done = stop;
    return stop == MVC_FX_OPENING;
}
#endif
