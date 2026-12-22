#ifndef MVC_MONO_PANEL_H
#define MVC_MONO_PANEL_H

#include "mono_font.h"
#include "../c/home_modes.h"

enum {
    MVC_MONO_IDLE = 1, MVC_MONO_BANK95 = 2,
    MVC_MONO_READOUT = 4, MVC_MONO_FLAGS = 7
};

typedef struct {
    uint16_t end, texture_bytes, command_offset, command_bytes, memo_first, memo_count;
} MVC_pause_mono_spans;

/* Caller owns the idle back bank and its 512 memo entries. Require a
 * fresh native list with its END at 0x60 + count * 32. Base is 0 or
 * 0x8000. Inputs and outputs must be disjoint and stable throughout.
 * Refusal leaves bank, memo and spans untouched. On success register
 * spans->end with the plotter. The caller supplies bank 95 colors. */
MVC_pause_status mvc_pause_mono_commit(volatile uint16_t *bank, uint32_t capacity,
    uint32_t base, uint32_t count, uint32_t flags, uint32_t *memo,
    const MVC_pause_mono *font, const MVC_pause_text *text, MVC_pause_mono_spans *spans);

#endif
