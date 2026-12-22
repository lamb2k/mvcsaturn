/* One voluntary stop, one result -> selection -> local fight transition.
 * Only for the fixed Classic profiles of the two-port diagnostic. This
 * borrows the existing slot. It never supplies inputs or authorizes a reset.
 * Invalidate on exit, settings changes, hotplug or any failed observation. */
#ifndef MVC_RETURN_SLOT_H
#define MVC_RETURN_SLOT_H
#include "../c/home_reset.h"
#include "../c/home_training.h"

enum { TAKE_EMPTY, TAKE_STOPPED, TAKE_RESULT, TAKE_SELECT, TAKE_LOAD, TAKE_READY,
       TAKE_CLOSING };
typedef struct {
    uint32_t serial;
    uint16_t count;
    uint8_t side, phase;
} mvc_take;

static inline int mvc_take_stop(mvc_take *t, uint32_t serial, unsigned owner,
    unsigned schema, unsigned side, unsigned count)
{
    *t = (mvc_take){0};
    if (!serial || serial == UINT32_MAX || owner > 1 || side != (owner ^ 1u) ||
        schema != MVC_TRAINING_SLOT_SCHEMA || !count || count > MVC_TRAINING_SAMPLE_LIMIT)
        return 0;
    *t = (mvc_take){serial, (uint16_t)count, (uint8_t)side, TAKE_STOPPED};
    return 1;
}

/* The timeout path clears the losing team's control bytes one delivery
   before mode 12. Permit exactly this edge while the slot is sealed.
   Supply the low control byte at +3 from physical slots in address order. */
static inline int mvc_take_timeout(mvc_take *t, unsigned timer, unsigned humans,
    unsigned p1, unsigned p2, unsigned reserve1, unsigned reserve2)
{
    if (t->phase != TAKE_STOPPED || timer || (humans != 1 && humans != 2) ||
        p1 != (humans & 1u) || p2 != (humans >> 1) || reserve1 != p1 || reserve2 != p2) {
        *t = (mvc_take){0};
        return 0;
    }
    t->phase = TAKE_CLOSING;
    return 1;
}

static inline int mvc_take_transition(mvc_take *t, unsigned mode, unsigned phase)
{
    if (mode == 12 && (t->phase == TAKE_STOPPED || t->phase == TAKE_CLOSING ||
                       t->phase == TAKE_RESULT))
        t->phase = TAKE_RESULT;
    else if (mode == 4 && (t->phase == TAKE_RESULT || t->phase == TAKE_SELECT))
        t->phase = TAKE_SELECT;
    else if (mode == 8 && !phase && (t->phase == TAKE_SELECT || t->phase == TAKE_LOAD))
        t->phase = TAKE_LOAD;
    else {
        *t = (mvc_take){0};
        return 0;
    }
    return 1;
}

/* Only fields actually sampled at 11ef2 and 24748. The caller separately
 * verifies the current setup, loader, controls and outstanding input. */
static inline int mvc_take_open(mvc_take *t, uint32_t serial,
    const mvc_reset_setup *start, const mvc_reset_start_state *now)
{
    if (t->phase != TAKE_LOAD || !t->serial || serial != t->serial+1 ||
        !serial || !start || !now || start->stage != now->stage ||
        start->seed != now->seed || start->update_parity != now->update_parity ||
        start->timer != now->timer) goto drop;
    for (unsigned i = 0; i < 4; ++i) {
        unsigned s = i/2, j = i%2;
        if (start->teams[s][j] != now->teams[s][j] ||
            start->positions[i][0] != now->positions[i][0] ||
            start->positions[i][1] != now->positions[i][1] ||
            start->health[i] != now->health[i]) goto drop;
    }
    for (unsigned s = 0; s < 2; ++s)
        if (start->partners[s] != now->partners[s] ||
            start->uses[s] != now->uses[s] || start->uses[s] != now->reserve_uses[s] ||
            now->point[s] != 2*s || start->meter[s] != now->meter[s]) goto drop;
    t->phase = TAKE_READY;
    return 1;
drop:
    *t = (mvc_take){0};
    return 0;
}

static inline int mvc_take_ready(const mvc_take *t, uint32_t serial, unsigned owner,
    unsigned schema, unsigned side, unsigned count)
{
    return t->phase == TAKE_READY && serial && t->serial && serial == t->serial+1 &&
        owner < 2 && side == (owner ^ 1u) && t->side == side &&
        schema == MVC_TRAINING_SLOT_SCHEMA && count && count == t->count &&
        count <= MVC_TRAINING_SAMPLE_LIMIT;
}
#endif
