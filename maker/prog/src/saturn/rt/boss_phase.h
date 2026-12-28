#ifndef MVC_BOSS_PHASE_H
#define MVC_BOSS_PHASE_H

/* Diagnostic only. Sample one coherent mvscur1 snapshot per update,
 * including selection and exit. This does not authorize moving any slot. */
enum mvc_boss_phase {
    MVC_BOSS_WAIT, MVC_BOSS_FIRST, MVC_BOSS_REFILL, MVC_BOSS_READY, MVC_BOSS_STOP
};

struct mvc_boss_watch {
    unsigned char phase, body, clock;
};

static inline unsigned mvc_boss_step(struct mvc_boss_watch *s,
    unsigned mode, unsigned live, unsigned players, unsigned wins,
    unsigned stage, unsigned id, unsigned body, unsigned clock,
    unsigned hp1, unsigned hp2)
{
    if (mode != 8u) {
        s->body = s->clock = 0;
        return s->phase = MVC_BOSS_WAIT;
    }
    if (s->phase == MVC_BOSS_STOP) return MVC_BOSS_STOP;
    if (live != 1u || players != 1u || wins != 7u || stage != 9u || id != 34u)
        return s->phase = MVC_BOSS_STOP;
    /* The prior attempt's body and timer can persist during setup. */
    if (s->phase == MVC_BOSS_WAIT && (body != 144u || clock != 0x99u))
        return MVC_BOSS_WAIT;
    if (!(hp1 | hp2) || hp1 > 144u || hp2 > 144u || !body || body > 144u ||
        !clock || clock > 0x99u || (clock & 15u) > 9u)
        return s->phase = MVC_BOSS_STOP;
    if (s->phase == MVC_BOSS_WAIT) {
        s->phase = MVC_BOSS_FIRST;
    } else {
        unsigned drop = s->clock - clock;
        if (drop && drop != ((s->clock & 15u) ? 1u : 7u))
            return s->phase = MVC_BOSS_STOP;
        if (body > s->body) {
            if (s->phase != MVC_BOSS_FIRST || s->body >= 96u || body != 144u)
                return s->phase = MVC_BOSS_STOP;
            s->phase = MVC_BOSS_REFILL;
        } else if (s->phase == MVC_BOSS_REFILL && drop) {
            s->phase = MVC_BOSS_READY;
        }
    }
    s->body = (unsigned char)body;
    s->clock = (unsigned char)clock;
    return s->phase;
}

/* Caller must hold the scheduler mask, outside load and finish. The
 * request clears before cache purge and publication in ovl_finish.
 * Include all contexts, including
 * suspended tasks and any spill slot, in the count of live moved slots.
 * A finished but uncollected request (2) still owns its destination. */
static inline int mvc_boss_layout_idle(unsigned request, unsigned prefetch,
                                       unsigned moved_active)
{
    return !request && prefetch == 0xffffu && !moved_active;
}

/* A withdrawal must survive selection, continue and the next fight if
 * a suspended caller prevents immediate restoration. Do not admit a new
 * split while draining. Confirm actual publication at the caller. */
enum mvc_boss_action {
    MVC_BOSS_HOLD, MVC_BOSS_ENTER, MVC_BOSS_DRAIN, MVC_BOSS_RESTORE
};

static inline unsigned mvc_boss_action(unsigned phase, unsigned split,
    unsigned draining, unsigned idle)
{
    if (split && (draining || phase != MVC_BOSS_READY))
        return idle ? MVC_BOSS_RESTORE : MVC_BOSS_DRAIN;
    if (!split && !draining && phase == MVC_BOSS_READY && idle)
        return MVC_BOSS_ENTER;
    return MVC_BOSS_HOLD;
}

#endif
