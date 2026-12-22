/* lane fastcodec: entry points of the SH-2 model for mvt6.c (compiled -m2 -mb -O2, linked at 0x06000100 by tools/codec/model/model.ld). r4 = Mvt6 struct, r5 = image / code, r6 = RAM block / output.
   m_begin = mvt6_open (and the page map of one contiguous image), m_tile = mvt6_tile. The whole file is one contiguous image in the model (no page map). */
#include "mvt6.h"
int m_begin(Mvt6 *m, const unsigned char *im, unsigned char *ram) { int r = mvt6_open(m, im, ram); mvt6_set_pages(m, 0, 0, 100000u); return r; }
int m_tile(Mvt6 *m, unsigned code, unsigned char *dst) { return mvt6_tile(m, code, dst); }
