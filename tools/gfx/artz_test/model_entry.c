/* artz lane: entry points of the CPU-only SH-2 model (compiled -m2 -mb -O2, linked at 0x06000100 by model.ld of tools/codec/model). r4 = compressed page, r5 = output, r6 = work area. */
#include "../../../saturn/codec/artz.h"
#include "sat_lzdec.h"
long m_artz(const unsigned char *src, unsigned char *dst, ArtzWork *w) { return artz_inflate(src, dst, 4096, w); }
long m_kit(const unsigned char *src, unsigned char *dst, LzCtx *z) { z->swp = 0; z->scr = 0; return lz_inflate(z, src, dst, dst + 4096); }
