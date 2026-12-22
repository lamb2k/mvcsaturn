/* fullart lane, extended by artfit-dec: entry points of the SH-2 model for mvt5.c (compiled -m2 -mb -O2, linked at 0x06000100 by tools/codec/model/model.ld). r4 = Mvt5 struct, r5 = image / code / count, r6 = table block / output.
   m_begin = mvt5_open_begin, m_step = mvt5_open_step (n units), m_tile = mvt5_tile. The whole file is one contiguous image in the model (no page map). */
#include "mvt5.h"
int m_open(Mvt5 *m, const unsigned char *im, unsigned char *tab) { int r = mvt5_open(m, im, tab); mvt5_set_pages(m, 0, 0, 100000u); return r; }
int m_begin(Mvt5 *m, const unsigned char *im, unsigned char *tab) { int r = mvt5_open_begin(m, im, tab); mvt5_set_pages(m, 0, 0, 100000u); return r; }
int m_step(Mvt5 *m, unsigned n) { return mvt5_open_step(m, n); }
int m_tile(Mvt5 *m, unsigned code, unsigned char *dst) { return mvt5_tile(m, code, dst); }
