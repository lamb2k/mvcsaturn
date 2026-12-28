#ifndef MVC_HOME_MOVES_H
#define MVC_HOME_MOVES_H
#include "home_pause.h"
/* point: variant = EASY chosen, form = 0.. for the fighters that change */
unsigned home_moves_pages(const MVC_pause_point *p);
void home_moves_name(char *d, unsigned id);
void home_moves_text(MVC_pause_text *t, const MVC_pause_point *p, const MVC_pause_bindings *b,
                     unsigned owner, unsigned page);
#endif
