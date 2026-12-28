#include "pause_live.h"
#ifdef MVC_HOME_REMATCH
#include "home_moves.h"
#ifdef HOME_KEYS
int keys_edit(unsigned owner, unsigned edge);
void keys_text(char *t, unsigned owner);
#endif
#endif
#ifdef MVC_HOME_REMATCH
extern uint8_t home_caps(void);
extern int practice_edit(unsigned edge);
extern void practice_text(char *t);
extern volatile uint8_t match_req;
#define CAPS home_caps()
#else
#define CAPS 0
#endif

int mvc_live_init(MVC_pause_live *live, const uint16_t held[2])
{
    if (!live) return 0;
    *live = (MVC_pause_live){0};
    if (mvc_pause_init(&live->state, CAPS, held) != MVC_PAUSE_OK) return 0;
    live->state.through = 1;
    return 1;
}

static enum mvc_live_result draw(MVC_pause_live *l, uint32_t serial)
{
    l->plotted = 0;
    l->request = mvc_home_pause_gate_request(&l->gate, serial);
    return l->request ? MVC_LIVE_DRAW : MVC_LIVE_ERROR;
}

static enum mvc_live_result retire(MVC_pause_live *l, uint32_t started)
{
    if (draw(l, started) != MVC_LIVE_DRAW ||
        !mvc_home_pause_gate_leave(&l->gate, 0)) return MVC_LIVE_ERROR;
    l->clean = 1;
    l->wait = 0;
    l->text = (MVC_pause_text){0};
    return MVC_LIVE_DRAW;
}

static enum mvc_live_result abort_page(MVC_pause_live *l, uint32_t started)
{
    if (mvc_pause_init(&l->state, CAPS, 0) != MVC_PAUSE_OK) return MVC_LIVE_ERROR;
    l->pad = (MVC_home_classic){0};
    return retire(l, started);
}

static int changed(MVC_pause_live *l, const MVC_pause_moves_request *c)
{
    const unsigned i = l->state.owner;
    uint8_t key[14] = {0};
    int dirty = 0;
    if (c && i < 2) {
        key[0] = 1;
        key[1] = c->point[i].fighter;
        key[2] = c->point[i].variant;
        key[3] = c->point[i].form;
        key[4] = c->profile[i];
        key[5] = c->facing[i];
        key[6] = c->bindings[i].tag;
        key[7] = c->bindings[i].partner;
        for (unsigned j=0; j<6; ++j) key[8+j] = c->bindings[i].attack[j];
    }
    for (unsigned j=0; j<sizeof key; ++j) {
        dirty |= l->key[j] ^ key[j];
        l->key[j] = key[j];
    }
    return dirty;
}

static enum mvc_live_result poll_live(MVC_pause_live *live, const MVC_live_sample *s,
                                    const MVC_pause_moves_request *context, uint16_t out[2], int *seen)
{
    MVC_pause_decision d;
    uint16_t raw[2];
    if (!live || !s || !out || s->older > 4 || s->safe > 1 ||
        s->connected > 3 || s->openers > 3) return MVC_LIVE_ERROR;
    MVC_pause_state *p = &live->state;
    const uint8_t old = p->screen, row = p->index, page = p->page;
    /* Poll here consumes a live sample, never a delayed game IRQ. The
     * sample in hand was acquired before this field's frame change.
     * Drain that sample even when neutral so it cannot rearm the page. */
    if (live->clean) {
        if (s->older) return MVC_LIVE_ERROR;
        if (live->wait < 60) ++live->wait;
        /* Never release or reuse a list still owned by the slave. */
        if (live->request) return MVC_LIVE_HOLD;
        if (!(live->plotted && live->gate.serial == s->shown && s->since)) {
            if (live->wait < 60) return MVC_LIVE_HOLD;
            if (live->timeouts < 255) ++live->timeouts;
        }
        live->clean = live->plotted = 0;
        return MVC_LIVE_HOLD; /* fresh neutral required on a later poll */
    }
    if (old >= MVC_PAUSE_SCREEN_MENU && old != MVC_PAUSE_SCREEN_RELEASE) {
        if (s->older) return MVC_LIVE_ERROR;
        /* Only charge a missing or superseded plot. An open page may be
         * read indefinitely. A RETRY still requires the slave's release. */
        if (live->request || (live->plotted &&
            (s->started != live->gate.serial || s->shown != live->gate.serial || !s->since))) {
            if (live->wait < 60) ++live->wait;
            if (live->request) return MVC_LIVE_HOLD;
            if (live->wait >= 60) {
                if (live->timeouts < 255) ++live->timeouts;
                return abort_page(live, s->started);
            }
        } else live->wait = 0;
        if (old == MVC_PAUSE_SCREEN_MOVES && changed(live, context)) {
            goto repaint;
        }
        if (live->plotted) {
            if (s->started != live->gate.serial) return draw(live, s->started);
            if (s->shown != live->gate.serial || !s->since) return MVC_LIVE_HOLD;
            (void)mvc_home_pause_gate_shown(&live->gate, live->gate.generation, s->shown, 1);
        }
    }
    *seen = 1;
    MVC_home_pause_result r = mvc_home_classic_step(&live->pad, &live->gate, p,
        s->raw, s->connected, s->safe && !s->older, s->openers, &d, raw);
    if (r == MVC_HOME_PAUSE_ERROR) return MVC_LIVE_ERROR;
    if (r == MVC_HOME_PAUSE_GATED) return MVC_LIVE_HOLD;
    if (r == MVC_HOME_PAUSE_DELIVERED) {
        /* Filling the queue with PENDING samples would prevent it ever
         * becoming empty. Finish only previously admitted game work. */
        if (p->screen == MVC_PAUSE_SCREEN_PENDING) return MVC_LIVE_DRAIN;
        out[0] = raw[0];
        out[1] = raw[1];
        return MVC_LIVE_PLAY;
    }
    if (p->screen == MVC_PAUSE_SCREEN_RELEASE)
        return retire(live, s->started);
#ifdef MVC_HOME_REMATCH
    if (d.intent >= MVC_PAUSE_INTENT_RESTART) { /* the main task takes the request at the next game update */
        match_req = d.intent == MVC_PAUSE_INTENT_RESTART ? 1 : d.intent == MVC_PAUSE_INTENT_CHARACTER_SELECT ? 2 : 4;
        return abort_page(live, s->started);
    }
#ifdef HOME_KEYS
    if (p->screen == MVC_PAUSE_SCREEN_CONTROLS && d.menu_edges && keys_edit(p->owner, d.menu_edges)) goto repaint;
#endif
    if (p->screen == MVC_PAUSE_SCREEN_PRACTICE && d.menu_edges) {
        const int changed_ = practice_edit(d.menu_edges);
        if (changed_ == 2) { match_req = 1; return abort_page(live, s->started); }
        if (changed_) goto repaint;
    }
#endif
    if (p->screen == old && p->index == row && p->page == page) return MVC_LIVE_HOLD;
    if (d.intent == MVC_PAUSE_INTENT_LOAD_MOVES) {
        (void)changed(live, context);
    }
repaint: ;
    /* Missing or stale rows render the explicit unavailable page. */
#ifdef MVC_HOME_REMATCH
    if (p->screen == MVC_PAUSE_SCREEN_MOVES) {   /* the driver writes the list over this page */
        p->pages = (uint8_t)home_moves_pages(&context->point[p->owner]);
        if (p->page >= p->pages) p->page = 0;
    }
    if (mvc_pause_render_current(p, NULL, context, &live->text) != MVC_PAUSE_OK) return MVC_LIVE_ERROR;
    if (p->screen == MVC_PAUSE_SCREEN_PRACTICE) practice_text(live->text.row[0]);
#ifdef HOME_KEYS
    if (p->screen == MVC_PAUSE_SCREEN_CONTROLS) keys_text(live->text.row[0], p->owner);
#endif
#else
    MVC_pause_moves_view view;
    if (p->screen==MVC_PAUSE_SCREEN_MOVES) {
        uint8_t current=p->page;
        if (mvc_pause_moves_open(p,context,&view)==MVC_PAUSE_OK)
            p->page=current<p->pages ? current : (uint8_t)(p->pages-1);
    }
    if (mvc_pause_render_current(p,p->screen==MVC_PAUSE_SCREEN_MOVES ? &view : NULL,
                                 context,&live->text)!=MVC_PAUSE_OK)
        return MVC_LIVE_ERROR;
#endif
    return draw(live, s->started);
}

enum mvc_live_result mvc_live_poll(MVC_pause_live *live, const MVC_live_sample *s,
                                    const MVC_pause_moves_request *context, uint16_t out[2])
{
    int seen = 0;
    const enum mvc_live_result r = poll_live(live, s, context, out, &seen);
    if (r == MVC_LIVE_ERROR) return r;
    if (r == MVC_LIVE_PLAY) live->state.through = 1; /* an aborted page cleared it */
    if (!seen) { /* a page is on its way: account for the sample all the same */
        MVC_pause_pad pads[2];
        for (unsigned p=0; p<2; ++p) {
            const uint16_t raw = s->connected & (1u << p) ? (uint16_t)(s->raw >> (16u * p)) : 0xffffu;
            pads[p].game = mvc_home_classic_game(raw);
            pads[p].menu = mvc_pause_menu_from_saturn(raw);
        }
        mvc_pause_observe(&live->state, pads);
    }
    return r;
}

enum mvc_live_result mvc_live_ack(MVC_pause_live *live, uint32_t generation,
                                   enum mvc_plot_result result, uint32_t started)
{
    if (!live || !generation || generation != live->request) return MVC_LIVE_ERROR;
    if (result == MVC_PLOT_RETRY && live->wait < 60)
        return MVC_LIVE_DRAW;
    if (live->clean) {
        if (result == MVC_PLOT_OK) {
            if (started - live->gate.serial - 1u >= UINT32_C(0x7fffffff)) return MVC_LIVE_ERROR;
            live->gate.serial = started;
            live->plotted = 1;
        } else if (result != MVC_PLOT_REFUSED && result != MVC_PLOT_RETRY) return MVC_LIVE_ERROR;
        live->request = 0;
        return MVC_LIVE_HOLD;
    }
    if (result == MVC_PLOT_OK) {
        if (!mvc_home_pause_gate_bind(&live->gate, generation, started)) return MVC_LIVE_ERROR;
        live->plotted = 1;
    } else if (result == MVC_PLOT_REFUSED || result == MVC_PLOT_RETRY) {
        if (result == MVC_PLOT_RETRY && live->timeouts < 255) ++live->timeouts;
        return abort_page(live, started);
    } else return MVC_LIVE_ERROR;
    live->request = 0;
    return MVC_LIVE_HOLD;
}

int mvc_live_draw(volatile uint16_t *bank, uint32_t bytes, uint32_t base, uint32_t count,
                  uint32_t flags, uint32_t *memo, volatile uint16_t *palette,
                  const MVC_pause_mono *font, const MVC_pause_text *text,
                  MVC_mode_pause_spans *patch)
{
    if (!palette || !(flags & MVC_MODE_COMMIT_BANK95) ||
        !text || !text->row[0][0]) return 0;
    if (mvc_modes_pause_commit_direct(bank, bytes, base, count, flags, memo, font, text, patch)
        != MVC_PAUSE_OK) return 0;
    /* Same white, yellow and near-black as ro_colours. Accent is cyan. */
    palette[1] = 0x7fffu;
    palette[2] = 0x03ffu;
    palette[3] = 0x0421u;
    palette[4] = 0x7fe0u;
    return 1;
}
