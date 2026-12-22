#ifndef MVC_PAUSE_MONO_FONT_H
#define MVC_PAUSE_MONO_FONT_H

#include <stdint.h>

/* For monochrome pause panels only. Keep the separate 4bpp mode font
 * for art with trim. The caller validates characters before drawing. */
typedef struct {
    uint8_t glyph['_' - '!' + 1][8];
} MVC_pause_mono;
_Static_assert(sizeof(MVC_pause_mono) == 504u, "pause glyph budget");

/* Four dots in VDP1 order, high bit first. Pens are already mapped to
 * the selected or normal row. No expanded font or line buffer. */
static inline uint16_t mvc_pause_mono_word(unsigned dots, const uint8_t pens[2])
{
    unsigned word = 0;
    for (unsigned i = 0; i < 4; ++i, dots <<= 1)
        word = (word << 4) | pens[(dots >> 3) & 1u];
    return (uint16_t)word;
}

#endif
