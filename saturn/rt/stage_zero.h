#ifndef MVC_STAGE_ZERO_H
#define MVC_STAGE_ZERO_H
/* A zero stage may be provisional. Preserve only an already approved
   zero through the original selection commit, with a new card and one
   advance of the five-bit stage index in the same snapshot. Keep this
   independent of the card age used to qualify the CPU's fighter picks.
   'ready' is the ordinary zero-stage decision before this exception.
   Call once per planner snapshot, including pending and exit states. */
typedef struct {
    unsigned char card, index, eligible, committed;
} mvc_stage_zero;

enum { MVC_ZERO_SELECTED = 1, MVC_ZERO_FIGHT = 2 };

static inline int mvc_stage_keep_zero(mvc_stage_zero *s, unsigned mode,
    unsigned stage, unsigned card, unsigned index, int ready, int pending)
{
    if (stage || !card || card > 255 || index > 31 || pending ||
        (mode != 4 && mode != 8)) {
        s->eligible = s->committed = 0;
        return 0;
    }
    if (mode == 4 && s->committed == MVC_ZERO_FIGHT)
        s->committed = 0;
    if (card != s->card || index != s->index) {
        s->committed = (unsigned char)(mode == 4 && s->eligible &&
            card != s->card && index == ((s->index + 1u) & 31u) ? MVC_ZERO_SELECTED : 0);
    }
    if (mode == 8 && s->committed) s->committed = MVC_ZERO_FIGHT;
    s->eligible = (unsigned char)(mode == 4 && ready && !s->committed);
    s->card = (unsigned char)card;
    s->index = (unsigned char)index;
    return s->committed != 0;
}
#endif
