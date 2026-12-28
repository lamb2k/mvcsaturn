#include "home_bridge.h"

int mvc_home_smpc_decode(uint8_t sf, uint8_t sr, const uint8_t *oreg,
                         size_t length, uint32_t *raw, uint8_t *connected)
{
    uint16_t word[2] = {UINT16_MAX, UINT16_MAX};
    uint8_t mask = 0;
    size_t at = 0;
    if (!oreg || !raw || !connected || (sf & 1u) || (sr & 0x20u) ||
        (length != 2u && length != 5u && length != 8u)) return 0;
    /* SAT_PAD2 (30ce46b): an absent first port puts port 2 at OREG(1).
     * A connected pad reading FFFF is still present. */
    for (unsigned p = 0; p < 2; ++p) {
        if (at >= length) return 0;
        uint8_t status = oreg[at++];
        if (status == 0xf0u) continue;
        if (status != 0xf1u || length - at < 3u || oreg[at] != 0x02u) return 0;
        word[p] = (uint16_t)(((uint16_t)oreg[at + 1u] << 8) | oreg[at + 2u]);
        mask |= (uint8_t)(1u << p);
        at += 3u;
    }
    if (at != length) return 0;
    *raw = ((uint32_t)word[1] << 16) | word[0];
    *connected = mask;
    return 1;
}

uint32_t mvc_home_poll_begin(MVC_home_poll *poll, uint8_t owner, uint8_t sf)
{
    if (!poll || !owner || poll->owner || (sf & 1u)) return 0;
    if (!++poll->token) poll->token = 1;
    poll->owner = owner;
    return poll->token;
}

static int poll_owned(const MVC_home_poll *poll, uint8_t owner, uint32_t token)
{
    return poll->owner && poll->owner == owner && poll->token == token;
}

int mvc_home_poll_cancel(MVC_home_poll *poll, uint8_t owner, uint32_t token)
{
    if (!poll || !poll_owned(poll, owner, token)) return 0;
    poll->owner = 0;
    return 1;
}

MVC_home_poll_result mvc_home_poll_finish(MVC_home_poll *poll, uint8_t owner,
    uint32_t token, uint8_t sf, uint8_t sr, const uint8_t *oreg, size_t length,
    uint32_t *raw, uint8_t *connected)
{
    uint32_t words = 0;
    uint8_t mask = 0;
    if (!poll || !oreg || !raw || !connected) return MVC_HOME_POLL_ARGUMENT;
    if (!poll_owned(poll, owner, token)) return MVC_HOME_POLL_STALE;
    if (sf & 1u) return MVC_HOME_POLL_BUSY;
    poll->owner = 0; /* one attempt per reply, good or bad */
    /* First and only peripheral block. 0x80 can be left by a break. */
    if ((sr & 0xe0u) != 0xc0u ||
        !mvc_home_smpc_decode(sf, sr, oreg, length, &words, &mask))
        return MVC_HOME_POLL_REJECTED;
    poll->ready &= mask;
    for (unsigned p = 0; p < 2; ++p) {
        uint8_t bit = (uint8_t)(1u << p);
        uint32_t keys = (uint32_t)MVC_controls_PAD_ALL << (16u * p);
        if ((mask & bit) && (words & keys) == keys) poll->ready |= bit;
        if (!(poll->ready & bit)) words |= UINT32_C(0xffff) << (16u * p);
    }
    *raw = words;
    *connected = poll->ready;
    return MVC_HOME_POLL_OK;
}

int mvc_home_roster(uint32_t roster_bits, uint32_t *selection_bits)
{
    uint32_t result = 0;
    if (!selection_bits || (roster_bits & ~(MVC_secrets_REGULAR_MASK |
                                           MVC_secrets_SECRET_MASK))) return 0;
    for (uint8_t i = 0; i < MVC_secrets_ROSTER_COUNT; ++i) {
        uint8_t id = mvc_secrets_fighter(i);
        if (!mvc_selection_fighter_known(id) || id >= 64 ||
            !mvc_pause_fighter_valid(id)) return 0;
        if (roster_bits & (UINT32_C(1) << i))
            result |= MVC_selection_FIGHTER_BIT(id);
    }
    *selection_bits = result;
    return 1;
}

MVC_selection_status mvc_home_select_begin(
    MVC_selection_state *state, const MVC_selection_config *build,
    const MVC_secrets_config *policy, uint8_t option, uint8_t mode,
    const MVC_selection_setup *previous, uint16_t *dropped)
{
    MVC_selection_config c;
    uint32_t roster, eligible;
    if (!state || !build || !policy) return MVC_selection_BAD_ARGUMENT;
    if ((build->fighter_mask & ~MVC_selection_ALL_FIGHTERS) ||
        mvc_secrets_eligible(policy, option, mode, &roster) != MVC_secrets_OK ||
        !mvc_home_roster(roster, &eligible)) return MVC_selection_BAD_CONFIG;
    c = *build;
    /* Never inherit an Always flag from another mode or previous menu. */
    c.flags = (uint8_t)(c.flags & ~MVC_selection_SECRETS_ALWAYS);
    if (eligible & c.fighter_mask & MVC_selection_SECRET_FIGHTERS) {
        c.flags = (uint8_t)(c.flags & ~MVC_selection_USE_ARCADE);
        c.flags |= MVC_selection_SECRETS_ALWAYS;
    }
    /* Native code selection must retain all supported original variants. */
    if (!(c.flags & MVC_selection_USE_ARCADE)) c.fighter_mask &= eligible;
    return mvc_selection_begin(state, &c, previous, dropped);
}

mvc_reset_result mvc_home_selected_setup(const MVC_selection_state *state,
    uint32_t token, mvc_reset_setup *setup)
{
    const MVC_selection_setup *chosen;
    unsigned i;
    if (!state || !setup) return MVC_reset_BAD_ARGUMENT;
    if (state->phase != MVC_selection_PHASE_STARTED) return MVC_reset_BAD_PHASE;
    chosen = mvc_selection_started(state, token);
    if (!chosen) return MVC_reset_STALE;
    if (mvc_reset_setup_validate(setup) != MVC_reset_OK ||
        (setup->setting_count && setup->settings[0].key <= 4u)) return MVC_reset_BAD_SETUP;
    if (setup->setting_count > MVC_reset_MAX_SETTINGS - 4u) return MVC_reset_CAPACITY;
    for (i = 0; i < 2u; ++i) {
        const uint8_t *buttons = chosen->buttons[i];
        if (buttons[0] == MVC_selection_BUTTON_UNKNOWN ||
            buttons[1] == MVC_selection_BUTTON_UNKNOWN) return MVC_reset_BAD_SETUP;
        /* A load report identifies fighters, not the order of two copies
         * of one fighter. Do not guess which confirmation belongs first. */
        if ((state->config.flags & MVC_selection_ALLOW_VS_SWAP) &&
            chosen->fighters[i][0] == chosen->fighters[i][1] &&
            buttons[0] != buttons[1]) return MVC_reset_BAD_SETUP;
    }

    for (i = setup->setting_count; i; --i)
        setup->settings[i + 3u] = setup->settings[i - 1u];
    setup->setting_count += 4u;
    setup->stage = chosen->stage;
    setup->seed = chosen->seed;
    for (i = 0; i < 2u; ++i) {
        setup->partners[i] = chosen->partner[i];
        for (unsigned j = 0; j < 2u; ++j) {
            unsigned n = 2u * i + j;
            setup->teams[i][j] = chosen->fighters[i][j];
            setup->settings[n].key = (uint16_t)(n + 1u);
            setup->settings[n].value = chosen->buttons[i][j];
        }
    }
    return MVC_reset_OK;
}

mvc_reset_result mvc_home_change_team(mvc_reset_session *reset, uint16_t reset_token,
    const MVC_selection_state *selection, uint16_t selection_session,
    uint32_t selection_token, const mvc_reset_setup *fresh,
    mvc_reset_eligible_fn eligible, void *context)
{
    mvc_reset_setup candidate;
    mvc_reset_result result;
    if (!reset || !selection || !fresh || !eligible) return MVC_reset_BAD_ARGUMENT;
    /* submit_setup also serves Change Stage, which has a different scope. */
    if (reset->phase != MVC_reset_PHASE_SELECT_TEAM) return MVC_reset_BAD_PHASE;
    /* An old copy agrees with its own token. Only the live offer's ID tells. */
    if (!selection_session || selection->config.session != selection_session)
        return MVC_reset_STALE;
    candidate = *fresh;
    result = mvc_home_selected_setup(selection, selection_token, &candidate);
    if (result != MVC_reset_OK) return result;
    return mvc_reset_submit_setup(reset, reset_token, &candidate, eligible, context);
}

int mvc_home_prompts(const mvc_controls_settings *settings, uint8_t port,
                     uint8_t credit_play, MVC_pause_bindings *out)
{
    static const uint8_t buttons[] = {
        MVC_PAUSE_BUTTON_A, MVC_PAUSE_BUTTON_B, MVC_PAUSE_BUTTON_C,
        MVC_PAUSE_BUTTON_X, MVC_PAUSE_BUTTON_Y, MVC_PAUSE_BUTTON_Z,
        MVC_PAUSE_BUTTON_L, MVC_PAUSE_BUTTON_R
    };
    static const uint8_t actions[] = {
        MVC_controls_ACT_LP, MVC_controls_ACT_MP, MVC_controls_ACT_HP,
        MVC_controls_ACT_LK, MVC_controls_ACT_MK, MVC_controls_ACT_HK
    };
    if (!out || !settings || port > 1 || credit_play > 1 ||
        mvc_controls_validate(settings) != MVC_controls_OK) return 0;
    for (unsigned i = 0; i < 6; ++i) {
        unsigned key = mvc_controls_button_for_action(settings, port, actions[i], credit_play);
        out->attack[i] = key < sizeof buttons ? buttons[key] : MVC_PAUSE_BUTTON_UNBOUND;
    }
    /* Use effective physical assignments, including the credit-play L override. */
    unsigned tag = mvc_controls_button_for_action(settings, port, MVC_controls_ACT_TAG, credit_play);
    unsigned partner = mvc_controls_button_for_action(settings, port, MVC_controls_ACT_PARTNER, credit_play);
    out->tag = tag < sizeof buttons ? buttons[tag] : MVC_PAUSE_BUTTON_UNBOUND;
    out->partner = partner < sizeof buttons ? buttons[partner] : MVC_PAUSE_BUTTON_UNBOUND;
    return 1;
}

/* Offset from a side's first slot. Only a sign-extended top byte is dropped. */
static uint32_t point_offset(uint32_t address, uint32_t first)
{
    if ((address >> 24) == 0xffu) address &= UINT32_C(0xffffff);
    return address - first;
}

MVC_pause_status mvc_home_point(uint8_t side, const MVC_home_point_snapshot *snapshot,
    MVC_pause_point *point, uint8_t *facing)
{
    uint32_t first, offset;
    unsigned slot;
    if (side > 1u || !snapshot || !point || !facing) return MVC_PAUSE_ERR_ARGUMENT;
    first = side ? UINT32_C(0xff3400) : UINT32_C(0xff3000);
    offset = point_offset(snapshot->point, first);
    /* The side's slots are 0x800 apart. Waiting must be the other one. */
    if ((offset && offset != 0x800u) ||
        point_offset(snapshot->waiting, first) != (offset ^ 0x800u)) return MVC_PAUSE_ERR_CONTEXT;
    slot = side + (offset ? 2u : 0u);
    if (!(snapshot->known & (1u << slot)) ||
        !mvc_pause_fighter_valid(snapshot->actor_id[slot])) return MVC_PAUSE_ERR_CONTEXT;
    if (snapshot->facing[slot] > MVC_PAUSE_FACING_LEFT) return MVC_PAUSE_ERR_ARGUMENT;
    point->fighter = snapshot->actor_id[slot];
    point->variant = snapshot->variant[slot];
    point->form = snapshot->form[slot];
    *facing = snapshot->facing[slot];
    return MVC_PAUSE_OK;
}

static uint32_t point_long(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

MVC_pause_status mvc_home_point_ram(uint8_t side, const uint8_t *ram, size_t size,
    const MVC_home_point_snapshot *captured, MVC_pause_point *point, uint8_t *facing)
{
    /* configs/mvscur1.yaml (MAME): game_mode, point_pointers, then
     * char_struct_base + char_id_offset and char_struct_stride. */
    enum { MODE = 0x4104, MODE_FIGHT = 8, POINTERS = 0x40c8, ACTOR = 0x3053, STRIDE = 0x400 };
    MVC_home_point_snapshot s;
    if (side > 1u || !ram || size < 0x10000u || !captured) return MVC_PAUSE_ERR_ARGUMENT;
    if (ram[MODE] || ram[MODE + 1] != MODE_FIGHT) return MVC_PAUSE_ERR_STATE;
    s = *captured;
    s.point = point_long(ram + POINTERS + 8u * side);
    s.waiting = point_long(ram + POINTERS + 4 + 8u * side);
    /* Keys captured for another fighter are not known for this one. */
    for (unsigned slot = 0; slot < 4u; ++slot)
        if (ram[ACTOR + STRIDE * slot] != s.actor_id[slot])
            s.known &= (uint8_t)~(1u << slot);
    return mvc_home_point(side, &s, point, facing);
}

/* The owner's side, or NO_SIDE unless both routes are legal and distinct.
 * The other port may be unassigned. */
static uint8_t moves_side(const mvc_controls_state *controls, uint8_t owner)
{
    const uint8_t side = controls->route[owner], other = controls->route[owner ^ 1u];
    if (side < MVC_controls_PORTS &&
        (other == (side ^ 1u) || other == MVC_controls_NO_SIDE)) return side;
    return MVC_controls_NO_SIDE;
}

MVC_pause_status mvc_home_moves_open(MVC_pause_state *pause,
    const mvc_controls_state *controls, const MVC_pause_moves_request *snapshot,
    MVC_pause_moves_view *view)
{
    MVC_pause_moves_request request = {0};
    uint8_t owner, side;
    if (!pause || !controls || !snapshot || !view ||
        pause->screen != MVC_PAUSE_SCREEN_MOVES || pause->owner >= MVC_controls_PORTS)
        return mvc_pause_moves_open(pause, NULL, view);
    owner = pause->owner;
    side = moves_side(controls, owner);
    if (side == MVC_controls_NO_SIDE) {
        /* Use HOME-05's error path to clear both pages and the old view. */
        (void)mvc_pause_moves_open(pause, NULL, view);
        return MVC_PAUSE_ERR_CONTEXT;
    }
    request.profile[owner] = controls->active.port[owner].profile;
    if (!mvc_home_prompts(&controls->active, owner, controls->credit_play,
                          &request.bindings[owner])) {
        (void)mvc_pause_moves_open(pause, NULL, view);
        return MVC_PAUSE_ERR_PROFILE;
    }
    request.point[owner] = snapshot->point[side];
    request.facing[owner] = snapshot->facing[side];
    request.sets = snapshot->sets;
    request.set_count = snapshot->set_count;
    request.shared = snapshot->shared;
    request.shared_count = snapshot->shared_count;
    MVC_pause_status status = mvc_pause_moves_open(pause, &request, view);
    if (status == MVC_PAUSE_OK) view->side = side;
    return status;
}

MVC_pause_status mvc_home_moves_render(const MVC_pause_state *pause,
    const mvc_controls_state *controls, const MVC_pause_moves_view *view,
    const MVC_pause_moves_request *live, MVC_pause_text *text)
{
    MVC_pause_moves_request current = {0};
    if (pause && controls && live && view && pause->owner < MVC_controls_PORTS) {
        const uint8_t owner = pause->owner;
        const uint8_t side = moves_side(controls, owner);
        /* An empty view also holds NO_SIDE. */
        if (side != MVC_controls_NO_SIDE && side == view->side &&
            mvc_home_prompts(&controls->active, owner, controls->credit_play,
                             &current.bindings[owner])) {
            current.profile[owner] = controls->active.port[owner].profile;
            current.point[owner] = live->point[side];
            current.facing[owner] = live->facing[side];
            return mvc_pause_render_current(pause, view, &current, text);
        }
    }
    return mvc_pause_render_current(pause, NULL, NULL, text);
}

MVC_pause_status mvc_home_pause_step(MVC_pause_state *pause,
    mvc_controls_state *controls, const mvc_controls_input *sample,
    uint8_t safe, uint8_t openers, MVC_pause_decision *decision,
    mvc_controls_output *game)
{
    static const mvc_controls_output empty = {0};
    static const MVC_pause_decision withheld = {
        {0, 0}, 0, 0, 1, MVC_PAUSE_SCREEN_GAME, MVC_PAUSE_NO_OWNER, MVC_PAUSE_INTENT_NONE, 0
    };
    mvc_controls_state next;
    mvc_controls_input input;
    MVC_pause_input poll;
    MVC_pause_status status;
    if (game) *game = empty;
    if (decision) *decision = withheld;
    if (!pause || !controls || !sample || !decision || !game ||
        sample->connected > 3u) return MVC_PAUSE_ERR_ARGUMENT;

    /* Preview on a copy. Advancing the live history here would release
     * an attack the game still holds and remember an unseen new attack. */
    next = *controls;
    input = *sample;
    input.start_mode = MVC_controls_START_PAUSE;
    input.menu_active = 0;
    mvc_controls_step(&next, &input, game);
    poll.safe = safe;
    poll.openers = openers;
    for (unsigned p = 0; p < MVC_controls_PORTS; ++p) {
        poll.pad[p].menu = 0;
        if (input.connected & (1u << p))
            poll.pad[p].menu = mvc_pause_menu_from_saturn(input.raw[p]);
        poll.pad[p].game = game->held[p];
    }
    status = mvc_pause_poll(pause, &poll, decision);
    if (status != MVC_PAUSE_OK || !decision->deliver) {
        *game = empty;
    } else if (decision->screen == MVC_PAUSE_SCREEN_PENDING) {
        /* Repeat the last approved logical words without any new edges. */
        uint8_t routed = game->routed_sides;
        *game = empty;
        game->deliver = 1;
        game->routed_sides = routed;
        game->held[0] = decision->game[0];
        game->held[1] = decision->game[1];
    } else {
        /* Includes RESUME's one safe neutral sample. HOME-04 computes
         * releases against the last real gameplay sample, before pause. */
        *controls = next;
        game->pause_request = 0;
    }
    return status;
}

uint8_t mvc_home_join(const mvc_controls_state *controls, uint8_t eligible,
    MVC_pause_decision *decision, mvc_controls_output *game)
{
    unsigned claims, joined = 0;
    if (!controls || !decision || !game) return 0;
    claims = decision->unclaimed_start;
    decision->unclaimed_start = 0;
    if (!claims || claims > 3u || !eligible || eligible > 3u ||
        !game->deliver || !decision->deliver || game->start_held || game->start_pressed ||
        decision->screen != MVC_PAUSE_SCREEN_GAME || decision->owner != MVC_PAUSE_NO_OWNER ||
        decision->intent != MVC_PAUSE_INTENT_NONE ||
        controls->start_mode != MVC_controls_START_PAUSE) return 0;
    /* Read only the committed poll. HOME-04 records absent pads as zero.
     * A fresh HOME-05 instance can see an edge while the router still has
     * Start blocked after a route change or a switch from START_JOIN. */
    for (unsigned p = 0; p < MVC_controls_PORTS; ++p) {
        unsigned side = controls->route[p];
        if (!(claims & (1u << p)) || side >= MVC_controls_PORTS ||
            side == controls->route[p ^ 1u] ||
            !(controls->pad_prev[p] & MVC_controls_PAD_START) ||
            (controls->blocked[p] & MVC_controls_PAD_START)) continue;
        joined |= eligible & game->routed_sides & (1u << side);
    }
    game->start_held = game->start_pressed = (uint8_t)joined;
    return (uint8_t)joined;
}

int mvc_home_navigation(uint8_t action, uint8_t *nav)
{
    if (!nav) return 0;
    switch (action) {
    case MVC_reset_ACTION_REMATCH: *nav = MVC_SCORING_NAV_REMATCH; break;
    case MVC_reset_ACTION_TEAM: *nav = MVC_SCORING_NAV_TEAM; break;
    case MVC_reset_ACTION_STAGE: *nav = MVC_SCORING_NAV_STAGE; break;
    case MVC_reset_ACTION_EXIT: *nav = MVC_SCORING_NAV_EXIT; break;
    default: return 0;
    }
    return 1;
}

/* Zeroed is closed. DRAIN and LEAVE both end on a neutral sample. */
enum { GATE_CLOSED, GATE_REQUESTED, GATE_PLOTTED, GATE_DRAIN, GATE_OPEN, GATE_LEAVE };

static int gate_valid(const MVC_home_pause_gate *gate)
{
    return gate && gate->phase <= GATE_LEAVE && gate->remaining <= 5u &&
           gate->connected <= 3u && (gate->generation || gate->phase == GATE_CLOSED);
}

uint32_t mvc_home_pause_gate_request(MVC_home_pause_gate *gate, uint32_t started)
{
    if (!gate_valid(gate)) return 0;
    if (!++gate->generation) gate->generation = 1;
    gate->serial = started;
    gate->phase = GATE_REQUESTED;
    gate->remaining = 0; /* shown counts whatever is still queued */
    return gate->generation;
}

int mvc_home_pause_gate_bind(MVC_home_pause_gate *gate, uint32_t generation,
    uint32_t serial)
{
    /* 1 .. 2^31-1 plots after the request. An unchanged serial is no plot. */
    if (!gate_valid(gate) || gate->phase != GATE_REQUESTED ||
        gate->generation != generation ||
        serial - gate->serial - 1u >= UINT32_C(0x7fffffff)) return 0;
    gate->serial = serial;
    gate->phase = GATE_PLOTTED;
    return 1;
}

int mvc_home_pause_gate_shown(MVC_home_pause_gate *gate, uint32_t generation,
    uint32_t shown, uint32_t unpublished)
{
    if (!gate_valid(gate) || gate->phase != GATE_PLOTTED ||
        gate->generation != generation || unpublished > 5u ||
        shown - gate->serial >= UINT32_C(0x80000000)) return 0;
    gate->remaining = (uint8_t)unpublished;
    gate->phase = GATE_DRAIN;
    return 1;
}

int mvc_home_pause_gate_leave(MVC_home_pause_gate *gate, uint32_t unpublished)
{
    if (!gate_valid(gate) || gate->phase == GATE_CLOSED || gate->phase == GATE_LEAVE ||
        unpublished > 5u || unpublished < gate->remaining) return 0;
    gate->remaining = (uint8_t)unpublished;
    gate->phase = GATE_LEAVE;
    return 1;
}

int mvc_home_pause_gate_sample(MVC_home_pause_gate *gate,
    const mvc_controls_input *sample, uint8_t safe)
{
    unsigned held = 0;
    if (!gate_valid(gate) || !sample || sample->connected > 3u || safe > 1u) return 0;
    if (gate->phase == GATE_CLOSED) return 1;
    if (gate->phase < GATE_DRAIN) return 0;
    if (gate->remaining) {
        --gate->remaining;
        return 0;
    }
    for (unsigned p = 0; p < MVC_controls_PORTS; ++p)
        if (sample->connected & (1u << p))
            held |= ~(unsigned)sample->raw[p] & MVC_controls_PAD_ALL;
    if (gate->phase == GATE_OPEN) {
        if (held && (sample->connected & ~(unsigned)gate->connected)) {
            gate->phase = GATE_DRAIN; /* a pad came back with a button down */
            return 0;
        }
    } else {
        if (held || !sample->connected || (gate->phase == GATE_LEAVE && !safe)) return 0;
        gate->phase = (uint8_t)(gate->phase == GATE_LEAVE ? GATE_CLOSED : GATE_OPEN);
    }
    gate->connected = sample->connected;
    return 1;
}

MVC_home_pause_result mvc_home_pause_gated_step(MVC_home_pause_gate *gate,
    MVC_pause_state *pause, uint32_t raw, uint8_t connected, const uint16_t game[2],
    uint8_t safe, uint8_t openers, MVC_pause_decision *decision)
{
    static const MVC_pause_decision withheld = {
        {0, 0}, 0, 0, 1, MVC_PAUSE_SCREEN_GAME, MVC_PAUSE_NO_OWNER, MVC_PAUSE_INTENT_NONE, 0
    };
    mvc_controls_input sample = {0};
    MVC_pause_input poll;
    int page, live;
    if (!decision) return MVC_HOME_PAUSE_ERROR;
    *decision = withheld;
    /* Everything HOME-05 could refuse, before the gate spends the sample. A
     * valid pause always has items. */
    if (!gate_valid(gate) || !mvc_pause_item_count(pause) || !game ||
        connected > 3u || safe > 1u || openers > 3u ||
        ((game[0] | game[1]) & ~MVC_PAUSE_GAME_MASK)) return MVC_HOME_PAUSE_ERROR;
    decision->screen = pause->screen;
    decision->owner = pause->owner;
    /* Pages need a requested gate. Play and RELEASE need it closed or leaving. */
    page = pause->screen >= MVC_PAUSE_SCREEN_MENU && pause->screen != MVC_PAUSE_SCREEN_RELEASE;
    live = gate->phase != GATE_CLOSED && gate->phase != GATE_LEAVE;
    if (page != live) return MVC_HOME_PAUSE_ERROR;

    sample.connected = connected;
    poll.safe = safe;
    poll.openers = openers;
    for (unsigned p = 0; p < MVC_controls_PORTS; ++p) {
        sample.raw[p] = (uint16_t)(raw >> (16u * p));
        poll.pad[p].game = game[p];
        poll.pad[p].menu = 0;
        if (connected & (1u << p))
            poll.pad[p].menu = mvc_pause_menu_from_saturn(sample.raw[p]);
    }
    /* With through set, a held button must not keep the page or the game
     * waiting. observe turns it into an old press instead. */
    if (pause->through && gate->phase != GATE_OPEN)
        sample.raw[0] = sample.raw[1] = 0xffffu;
    if (!mvc_home_pause_gate_sample(gate, &sample, safe)) {
        mvc_pause_observe(pause, poll.pad);
        return MVC_HOME_PAUSE_GATED;
    }
    if (mvc_pause_poll(pause, &poll, decision) != MVC_PAUSE_OK) return MVC_HOME_PAUSE_ERROR;
    return decision->deliver ? MVC_HOME_PAUSE_DELIVERED : MVC_HOME_PAUSE_CONSUMED;
}

/* Raw bits 15..12 are right, left, down, up, then 10 A, 9 C, 8 B, 6 X, 5 Y, 4 Z.
 * Y, B and C sit at the same place in both words. */
uint16_t mvc_home_classic_game(uint16_t raw)
{
    const unsigned held = ~(unsigned)raw & 0xffffu;
    return (uint16_t)(((held >> 15) & MVC_PAUSE_GAME_RIGHT) | ((held >> 13) & MVC_PAUSE_GAME_LEFT) |
                      ((held >> 11) & MVC_PAUSE_GAME_DOWN) | ((held >> 9) & MVC_PAUSE_GAME_UP) |
                      ((held >> 2) & MVC_PAUSE_GAME_LP) | ((held << 2) & MVC_PAUSE_GAME_HP) |
                      ((held >> 3) & MVC_PAUSE_GAME_LK) |
                      (held & (MVC_PAUSE_GAME_MP | MVC_PAUSE_GAME_MK | MVC_PAUSE_GAME_HK)));
}

uint16_t mvc_home_classic_raw(uint16_t game)
{
    const unsigned g = game;
    return (uint16_t)~(((g & MVC_PAUSE_GAME_RIGHT) << 15) | ((g & MVC_PAUSE_GAME_LEFT) << 13) |
                       ((g & MVC_PAUSE_GAME_DOWN) << 11) | ((g & MVC_PAUSE_GAME_UP) << 9) |
                       ((g & MVC_PAUSE_GAME_LP) << 2) | ((g & MVC_PAUSE_GAME_HP) >> 2) |
                       ((g & MVC_PAUSE_GAME_LK) << 3) |
                       (g & (MVC_PAUSE_GAME_MP | MVC_PAUSE_GAME_MK | MVC_PAUSE_GAME_HK)));
}

MVC_home_pause_result mvc_home_classic_step(MVC_home_classic *classic,
    MVC_home_pause_gate *gate, MVC_pause_state *pause, uint32_t raw, uint8_t connected,
    uint8_t safe, uint8_t openers, MVC_pause_decision *decision, uint16_t out[2])
{
    uint16_t game[2];
    MVC_home_pause_result result;
    for (unsigned p = 0; p < 2; ++p) {
        if (!(connected & (1u << p))) raw |= UINT32_C(0xffff) << (16u * p);
        game[p] = mvc_home_classic_game((uint16_t)(raw >> (16u * p)));
    }
    /* Without somewhere to publish, gated_step refuses before any change. */
    result = mvc_home_pause_gated_step(gate, pause, raw, connected,
                                       classic && out ? game : NULL, safe, openers, decision);
    if (result != MVC_HOME_PAUSE_DELIVERED) return result;
    for (unsigned p = 0; p < 2; ++p) {
        /* Start, R, L and the unused low bits. */
        unsigned other = ~(unsigned)(raw >> (16u * p)) & 0x088fu;
        if (decision->screen == MVC_PAUSE_SCREEN_PENDING ||
            decision->intent == MVC_PAUSE_INTENT_RESUME) {
            classic->blocked[p] = (uint16_t)other;
        } else {
            classic->blocked[p] &= (uint16_t)other; /* a release ends the block */
        }
        other &= ~(unsigned)classic->blocked[p];
        if (decision->intent == MVC_PAUSE_INTENT_RESUME) other = 0;
        out[p] = (uint16_t)(mvc_home_classic_raw(decision->game[p]) & ~other);
    }
    return result;
}

mvc_reset_result mvc_home_restart(MVC_pause_state *pause, MVC_pause_decision *decision,
    mvc_reset_session *reset, mvc_scoring_state *score,
    const mvc_reset_setup *captured, uint32_t serial, uint32_t score_token)
{
    mvc_reset_session next;
    mvc_scoring_state tally;
    mvc_reset_result result;
    if (!pause || !decision || !reset || !score || !captured) return MVC_reset_BAD_ARGUMENT;
    if (pause->screen != MVC_PAUSE_SCREEN_HANDOFF ||
        decision->screen != MVC_PAUSE_SCREEN_HANDOFF || decision->owner != pause->owner ||
        decision->intent != MVC_PAUSE_INTENT_RESTART || decision->deliver ||
        mvc_pause_item_at(pause, pause->index) != MVC_PAUSE_ITEM_RESTART)
        return MVC_reset_BAD_PHASE;
    decision->intent = MVC_PAUSE_INTENT_NONE;
    /* A copied callback after acceptance cannot revive the old pause menu. */
    if (reset->phase != MVC_reset_PHASE_PLAY && reset->action == MVC_reset_ACTION_RESTART)
        return MVC_reset_BAD_PHASE;
    next = *reset;
    tally = *score;
    result = mvc_reset_restart(&next, serial);
    if (result == MVC_reset_OK) {
        if (!serial || !score_token || tally.match_serial != score_token)
            result = MVC_reset_STALE;
        else if (mvc_reset_setup_validate(captured) != MVC_reset_OK)
            result = MVC_reset_BAD_SETUP;
        else if (mvc_reset_setup_diff(captured, &next.setup))
            result = MVC_reset_SETUP_CHANGED;
        /* Only a live match can return NO_AWARD. Never restart a verdict
         * already awarded in the interval between pause and confirmation. */
        else if (mvc_scoring_navigate(&tally, MVC_SCORING_NAV_REMATCH).status
                 != MVC_SCORING_NO_AWARD)
            result = MVC_reset_BAD_PHASE;
    }
    if (result != MVC_reset_OK) {
        (void)mvc_pause_handoff_reject(pause);
        decision->screen = pause->screen;
        return result;
    }
    *reset = next;
    *score = tally;
    return MVC_reset_OK;
}

static mvc_reset_result release_versus(mvc_reset_session *reset,
    mvc_scoring_state *score, uint16_t release_token, uint32_t score_token,
    const uint16_t held[2], uint32_t deferred, const mvc_reset_manifest *manifest,
    const mvc_reset_residency *residency, uint32_t *next_token, uint8_t action)
{
    mvc_reset_session next;
    mvc_scoring_state tally;
    uint32_t token;
    mvc_reset_result result;
    if (!reset || !score || !next_token) return MVC_reset_BAD_ARGUMENT;
    if (!score_token || score_token != score->match_serial) return MVC_reset_STALE;
    if (reset->action != action ||
        score->match_phase != MVC_SCORING_MATCH_LATCHED ||
        (score->latched_event == MVC_SCORING_EVENT_ABANDON) != (action == MVC_reset_ACTION_RESTART) ||
        score->pending || score->set_phase != MVC_SCORING_SET_OPEN ||
        !mvc_scoring_state_valid(score)) return MVC_reset_BAD_PHASE;
    next = *reset;
    result = mvc_reset_release_match(&next, release_token, held, deferred, manifest, residency);
    if (result == MVC_reset_RESOURCES_MISSING) *reset = next;
    if (result != MVC_reset_OK) return result;
    tally = *score;
    if (mvc_scoring_match_begin(&tally, MVC_SCORING_CONTEXT_VERSUS, &token).status
        != MVC_SCORING_OK) return MVC_reset_BAD_PHASE;
    *reset = next;
    *score = tally;
    *next_token = token;
    return MVC_reset_OK;
}

mvc_reset_result mvc_home_restart_release(mvc_reset_session *reset,
    mvc_scoring_state *score, uint16_t release_token, uint32_t score_token,
    const uint16_t held[2], uint32_t deferred, const mvc_reset_manifest *manifest,
    const mvc_reset_residency *residency, uint32_t *next_token)
{
    return release_versus(reset, score, release_token, score_token, held, deferred,
                          manifest, residency, next_token, MVC_reset_ACTION_RESTART);
}

mvc_reset_result mvc_home_rematch_release(mvc_reset_session *reset,
    mvc_scoring_state *score, uint16_t release_token, uint32_t score_token,
    const uint16_t held[2], uint32_t deferred, const mvc_reset_manifest *manifest,
    const mvc_reset_residency *residency, uint32_t *next_token)
{
    return release_versus(reset, score, release_token, score_token, held, deferred,
                          manifest, residency, next_token, MVC_reset_ACTION_REMATCH);
}

static uint8_t offer_screen(const mvc_scoring_state *score)
{
    return (uint8_t)(score->pending ? 3u : score->set_phase);
}

mvc_reset_result mvc_home_verdict(mvc_reset_session *reset, mvc_scoring_state *score,
    uint32_t serial, uint32_t score_token, uint8_t event, uint8_t winner,
    const uint16_t held[2], MVC_home_offer_input *input, mvc_scoring_result *result)
{
    mvc_reset_session next;
    mvc_scoring_state tally;
    mvc_scoring_result report;
    mvc_reset_result status;
    MVC_home_offer_input guard = {0};
    if (!result) return MVC_reset_BAD_ARGUMENT;
    result->status = MVC_SCORING_BAD_ARGUMENT;
    result->intents = 0;
    if (!reset || !score || !held || !input || event == MVC_SCORING_EVENT_ABANDON)
        return MVC_reset_BAD_ARGUMENT;
    if (!serial || serial != reset->match_serial || !score_token ||
        score_token != score->match_serial) {
        result->status = MVC_SCORING_STALE_MATCH;
        return MVC_reset_STALE;
    }
    tally = *score;
    report = mvc_scoring_match_report(&tally, score_token, event, winner);
    if (report.status == MVC_SCORING_NOT_FINAL) {
        *result = report;
        return MVC_reset_WAITING;
    }
    if (report.status != MVC_SCORING_AWARDED && report.status != MVC_SCORING_SET_WON &&
        report.status != MVC_SCORING_NO_AWARD && report.status != MVC_SCORING_SATURATED) {
        *result = report;
        return MVC_reset_BAD_PHASE;
    }
    next = *reset;
    status = mvc_reset_match_complete(&next, serial, held);
    if (status != MVC_reset_OK) return status;
    *reset = next;
    *score = tally;
    guard.wait_release = (uint8_t)((held[0] | held[1]) != 0u);
    guard.remaining = UINT8_MAX; /* queue ownership has not transferred */
    guard.screen = offer_screen(score);
    *input = guard;
    *result = report;
    return MVC_reset_OK;
}

mvc_reset_result mvc_home_offer(mvc_reset_session *reset, mvc_scoring_state *score,
    uint32_t serial, uint32_t score_token, uint8_t action,
    const uint16_t held[2], uint32_t deferred, MVC_home_offer_input *input,
    mvc_scoring_result *result)
{
    mvc_reset_session next;
    mvc_scoring_state tally;
    mvc_reset_result status;
    uint8_t navigation;
    if (!result) return MVC_reset_BAD_ARGUMENT;
    result->intents = 0;
    result->status = MVC_SCORING_BAD_ARGUMENT;
    if (!reset || !score || !held || !input || action > MVC_HOME_CANCEL_RESET)
        return MVC_reset_BAD_ARGUMENT;
    if (!serial || serial != reset->match_serial || !score_token ||
        score_token != score->match_serial) return MVC_reset_STALE;
    if (reset->phase != MVC_reset_PHASE_OFFER || !mvc_scoring_state_valid(score) ||
        score->match_phase != MVC_SCORING_MATCH_LATCHED ||
        score->latched_event == MVC_SCORING_EVENT_ABANDON) return MVC_reset_BAD_PHASE;
    if ((held[0] | held[1]) & ~MVC_reset_KEY_MASK) return MVC_reset_BAD_INPUT;
    result->status = MVC_SCORING_UNCHANGED;
    if (deferred) {
        input->wait_release = 1;
        return MVC_reset_WAITING;
    }
    if (input->wait_release && (held[0] || held[1])) return MVC_reset_WAITING;
    if (action != MVC_HOME_VOTE) {
        if (held[0] || held[1]) return MVC_reset_WAITING;
        tally = *score;
        if (score->set_phase == MVC_SCORING_SET_SHOWING && action == MVC_HOME_CONTINUE)
            *result = mvc_scoring_continue(&tally);
        else if (score->set_phase != MVC_SCORING_SET_FINISHED)
            return MVC_reset_BAD_PHASE;
        else if (!score->pending && action == MVC_HOME_NEW_SET)
            *result = mvc_scoring_request_new_set(&tally, score->mode);
        else if (!score->pending && action == MVC_HOME_RESET_SCORE)
            *result = mvc_scoring_request_reset(&tally);
        else if (score->pending == MVC_SCORING_CONFIRM_RESET && action == MVC_HOME_CONFIRM_RESET)
            *result = mvc_scoring_confirm(&tally, MVC_SCORING_CONFIRM_RESET);
        else if (score->pending == MVC_SCORING_CONFIRM_RESET && action == MVC_HOME_CANCEL_RESET)
            *result = mvc_scoring_cancel(&tally);
        else return MVC_reset_BAD_PHASE;
        if (result->status == MVC_SCORING_CLEARED) {
            /* Synchronize HOME-03's held history with the neutral barrier.
             * No modal command can also be a vote. */
            next = *reset;
            if (mvc_reset_poll_offer(&next, held) != MVC_reset_WAITING) {
                result->intents = 0;
                return MVC_reset_BAD_PHASE;
            }
            *reset = next;
        }
        *score = tally;
        input->wait_release = 0;
        return MVC_reset_OK;
    }
    if (score->pending || score->set_phase != MVC_SCORING_SET_OPEN)
        return MVC_reset_WAITING;
    next = *reset;
    status = mvc_reset_poll_offer(&next, held);
    if (status == MVC_reset_WAITING) {
        *reset = next; /* remember a first vote and releases */
        input->wait_release = 0;
        return status;
    }
    if (status != MVC_reset_OK) return status;
    if (!mvc_home_navigation(next.action, &navigation)) return MVC_reset_BAD_VOTE;
    tally = *score;
    *result = mvc_scoring_navigate(&tally, navigation);
    if (result->status != MVC_SCORING_OK) return MVC_reset_BAD_PHASE;
    *reset = next;
    *score = tally;
    return MVC_reset_OK;
}

mvc_reset_result mvc_home_offer_begin(MVC_home_offer_input *input,
    uint32_t queued, uint8_t prepolled)
{
    if (!input || prepolled > 1u || queued > 4u - prepolled)
        return MVC_reset_BAD_ARGUMENT;
    if (input->remaining != UINT8_MAX) return MVC_reset_BAD_PHASE;
    input->remaining = (uint8_t)(queued + prepolled);
    return MVC_reset_OK;
}

static uint8_t offer_command(const mvc_scoring_state *score,
    uint8_t requester, uint8_t port, uint16_t key)
{
    if (score->pending == MVC_SCORING_CONFIRM_RESET) {
        if (key == MVC_PAUSE_MENU_CANCEL) return MVC_HOME_CANCEL_RESET;
        if (key == MVC_PAUSE_MENU_ACCEPT && requester == port) return MVC_HOME_CONFIRM_RESET;
    } else if (score->set_phase == MVC_SCORING_SET_SHOWING) {
        if (key == MVC_PAUSE_MENU_ACCEPT) return MVC_HOME_CONTINUE;
    } else if (score->set_phase == MVC_SCORING_SET_FINISHED) {
        if (key == MVC_PAUSE_MENU_ACCEPT) return MVC_HOME_NEW_SET;
        if (key == MVC_PAUSE_MENU_CANCEL) return MVC_HOME_RESET_SCORE;
    }
    return MVC_HOME_VOTE;
}

mvc_reset_result mvc_home_offer_sample(mvc_reset_session *reset, mvc_scoring_state *score,
    uint32_t serial, uint32_t score_token, const mvc_controls_input *sample,
    uint32_t queued, uint8_t prepolled, MVC_home_offer_input *input,
    mvc_scoring_result *result)
{
    MVC_home_offer_input next;
    mvc_reset_result status;
    uint16_t keys[2] = {0, 0}, held[2] = {0, 0};
    uint8_t action = MVC_HOME_VOTE, fresh, connected;
    if (!result) return MVC_reset_BAD_ARGUMENT;
    result->status = MVC_SCORING_BAD_ARGUMENT;
    result->intents = 0;
    if (!reset || !score || !input || !sample || sample->connected > 3u ||
        prepolled > 1u || queued > 4u - prepolled) return MVC_reset_BAD_ARGUMENT;
    if (input->remaining > 4u || input->screen != offer_screen(score))
        return MVC_reset_BAD_PHASE;
    next = *input;
    connected = sample->connected;
    next.reset_owner &= connected;
    fresh = next.armed & connected;
    next.armed = 0;
    if (next.remaining) {
        /* Consume only the old prefix, even if the queue keeps refilling. */
        --next.remaining;
        status = mvc_home_offer(reset, score, serial, score_token, MVC_HOME_VOTE,
                                held, 1, &next, result);
        if (status == MVC_reset_WAITING) *input = next;
        return status;
    }
    for (unsigned i = 0; i < 2; ++i) {
        uint8_t bit = (uint8_t)(1u << i);
        if (!(connected & bit)) continue;
        keys[i] = mvc_pause_menu_from_saturn(sample->raw[i]);
        if (!keys[i]) next.armed |= bit;
    }
    if (score->set_phase == MVC_SCORING_SET_OPEN) {
        /* HOME-03 owns edges and simultaneous vote resolution. Reconnect
         * must first deliver a real neutral on that port alone. */
        next.armed |= fresh;
        for (unsigned i = 0; i < 2; ++i) {
            if (!(connected & (1u << i))) {
                if (reset->votes[i].choice) held[i] = MVC_reset_KEY_CANCEL;
            } else if (fresh & (1u << i)) {
                held[i] = keys[i] & (MVC_PAUSE_MENU_UP | MVC_PAUSE_MENU_DOWN);
                if (keys[i] & MVC_PAUSE_MENU_ACCEPT) held[i] |= MVC_reset_KEY_ACCEPT;
                if (keys[i] & MVC_PAUSE_MENU_CANCEL) held[i] |= MVC_reset_KEY_CANCEL;
            }
        }
    } else if (!(keys[0] | keys[1])) {
        if (next.owner & connected) action = next.command;
        next.command = next.owner = 0;
    } else {
        /* Held, conflicting and disconnected presses cannot migrate to a
         * different command or port without an intervening release. */
        unsigned i = keys[0] ? 0u : 1u;
        uint8_t bit = (uint8_t)(1u << i);
        uint8_t command = offer_command(score, next.reset_owner, bit, keys[i]);
        if (keys[i ^ 1u] || !command ||
            (next.owner ? next.owner != bit || next.command != command : !(fresh & bit))) {
            next.command = next.owner = 0;
        } else {
            next.command = command;
            next.owner = bit;
        }
    }
    status = mvc_home_offer(reset, score, serial, score_token, action, held, 0, &next, result);
    if (status == MVC_reset_OK && action != MVC_HOME_VOTE) {
        next.reset_owner = action == MVC_HOME_RESET_SCORE ? input->owner : 0;
        next.screen = offer_screen(score);
        next.remaining = (uint8_t)(queued + prepolled);
        if (next.remaining) next.armed = 0;
    }
    if (status == MVC_reset_OK || status == MVC_reset_WAITING) *input = next;
    return status;
}

int mvc_home_practice(const mvc_reset_setup *s, uint32_t content_id,
                      uint32_t settings_id, const uint16_t versions[2],
                      mvc_training_setup *out)
{
    mvc_training_setup t = {0};
    if (!out || !versions || !versions[0] || !versions[1] ||
        mvc_reset_setup_validate(s) != MVC_reset_OK) return 0;
    t.content_id = content_id;
    t.settings_id = settings_id;
    t.seed = s->seed;
    t.speed = s->speed;
    t.stage = s->stage;
    t.timer = s->timer;
    for (unsigned side = 0; side < 2; ++side) {
        t.camera[side] = s->camera[side];
        t.bindings_id[side] = s->profiles[side];
        t.profile_version[side] = versions[side];
        t.profile_kind[side] = MVC_TRAINING_PROFILE_CLASSIC;
        t.partner[side] = s->partners[side];
        t.partner_uses[side] = s->uses[side];
        t.meter[side] = s->meter[side];
        for (unsigned slot = 0; slot < 2; ++slot) {
            unsigned i = 2 * side + slot;
            if (!mvc_selection_fighter_known(s->teams[side][slot])) return 0;
            t.fighter[side][slot] = s->teams[side][slot];
            t.health[side][slot] = s->health[i];
            t.facing[side][slot] = s->facing[i];
            t.position[side][slot][0] = s->positions[i][0];
            t.position[side][slot][1] = s->positions[i][1];
        }
    }
    *out = t;
    return 1;
}

static int practice_owner(const mvc_controls_state *controls, uint8_t owner, uint8_t player)
{
    return owner < 2u && player < 2u && controls->route[owner] == player &&
           controls->route[owner ^ 1u] == MVC_controls_NO_SIDE;
}

mvc_training_status mvc_home_practice_bind(MVC_practice_step *step,
    const mvc_training *t, const mvc_controls_state *controls, uint8_t owner)
{
    MVC_practice_step next = {0};
    if (!step || !t || !controls || !practice_owner(controls, owner, t->player))
        return MVC_TRAINING_ERR_ARGUMENT;
    if (t->mode != MVC_TRAINING_MODE_RESTORING ||
        t->reason != MVC_TRAINING_REASON_CONFIGURE) return MVC_TRAINING_ERR_STATE;
    next.owner = owner;
    next.player = t->player;
    next.training = t->token;
    *step = next;
    return MVC_TRAINING_OK;
}

/* Tokens identify work within each session. Two independently created
 * sessions can have the same tokens but different starting positions. */
static int practice_matches(const mvc_reset_setup *s, const mvc_training_setup *t)
{
    if (s->seed != t->seed || s->speed != t->speed || s->stage != t->stage ||
        s->timer != t->timer) return 0;
    for (unsigned side = 0; side < 2; ++side) {
        if (t->point[side] || t->profile_kind[side] != MVC_TRAINING_PROFILE_CLASSIC ||
            s->profiles[side] != t->bindings_id[side] || s->camera[side] != t->camera[side] ||
            s->partners[side] != t->partner[side] || s->uses[side] != t->partner_uses[side] ||
            s->meter[side] != t->meter[side]) return 0;
        for (unsigned slot = 0; slot < 2; ++slot) {
            unsigned i = side * 2u + slot;
            if (t->form[side][slot] || s->teams[side][slot] != t->fighter[side][slot] ||
                s->health[i] != t->health[side][slot] || s->facing[i] != t->facing[side][slot] ||
                s->positions[i][0] != t->position[side][slot][0] ||
                s->positions[i][1] != t->position[side][slot][1]) return 0;
        }
    }
    return 1;
}

static mvc_reset_result practice_current(const MVC_practice_step *step,
    const mvc_training *t, const mvc_reset_session *reset, uint32_t training,
    uint16_t release)
{
    if (!step || !t || !reset || step->owner > 1u || step->player > 1u)
        return MVC_reset_BAD_ARGUMENT;
    if (!step->training || !training || !release || t->token != training || reset->token != release ||
        t->mode != MVC_TRAINING_MODE_RESTORING || step->player != t->player)
        return MVC_reset_STALE;
    if (reset->phase != MVC_reset_PHASE_RELEASE ||
        reset->action != (t->reason == MVC_TRAINING_REASON_CONFIGURE ?
                          MVC_reset_ACTION_START : MVC_reset_ACTION_RESTART))
        return MVC_reset_BAD_PHASE;
    if (!practice_matches(&reset->setup, &t->setup)) return MVC_reset_SETUP_CHANGED;
    return MVC_reset_OK;
}

/* Who holds the interrupted sample while step->pending is set. */
enum { PRACTICE_STEP_RETRY = 1, PRACTICE_DELIVERY_RETRY = 2 };

/* Is the automatic restore in t the one that interrupted this step?
 * A pending guarded step cannot deliver or rebind, so within its epoch only
 * failed restores can have advanced the token. Stop during a full-slot
 * restore moves the epoch but keeps the reason. That restore is still wanted.
 * Its sample is not: the guard refuses it and delivery_begin retires it.
 * The unguarded step has no epoch to compare and needs the exact token. */
static int practice_resumes(const MVC_practice_step *step, const mvc_training *t)
{
    if (step->pending != PRACTICE_DELIVERY_RETRY)
        return step->pending && step->training == t->token;
    return t->token - step->training < UINT32_C(0x80000000) &&
           (step->live.held == t->epoch || t->reason == MVC_TRAINING_REASON_SLOT_FULL);
}

mvc_reset_result mvc_home_practice_begin(MVC_practice_step *step, const mvc_training *t,
    const mvc_reset_session *reset, uint32_t training, uint16_t release,
    uint32_t queued, uint8_t prepolled)
{
    mvc_reset_result status = practice_current(step, t, reset, training, release);
    if (status != MVC_reset_OK) return status;
    if (prepolled > 1u || queued > 4u - prepolled) return MVC_reset_BAD_ARGUMENT;
    if (step->release == release && step->training == training) return MVC_reset_BAD_PHASE;
    if (t->reason == MVC_TRAINING_REASON_LOOP || t->reason == MVC_TRAINING_REASON_SLOT_FULL) {
        if (!practice_resumes(step, t)) return MVC_reset_STALE;
    } else {
        step->pending = step->continuing = 0; /* Stop supersedes loop work */
    }
    step->training = training;
    step->release = release;
    step->remaining = (uint8_t)(queued + prepolled);
    return MVC_reset_OK;
}

/* Decode physical direction independently of any bindings or block masks.
 * An opposing pair establishes no continuity, even if one bit later clears. */
static uint8_t practice_directions(uint16_t raw)
{
    unsigned dir = mvc_pause_menu_from_saturn(raw) & 15u;
    if ((dir & 3u) == 3u || (dir & 12u) == 12u) return 0;
    return (uint8_t)dir;
}

mvc_reset_result mvc_home_practice_release(MVC_practice_step *step, mvc_training *t,
    mvc_reset_session *reset, uint32_t training, uint16_t release,
    mvc_controls_state *controls, const mvc_controls_input *service,
    uint32_t queued, uint8_t prepolled,
    const mvc_reset_manifest *manifest, const mvc_reset_residency *resident)
{
    uint16_t held[2] = {0, 0}, raw, keys;
    mvc_reset_result status = practice_current(step, t, reset, training, release);
    if (status != MVC_reset_OK) return status;
    if (!controls || !service || !manifest || !resident || service->connected > 3u ||
        prepolled > 1u || queued > 4u - prepolled) return MVC_reset_BAD_ARGUMENT;
    if (step->training != training || step->release != release) return MVC_reset_STALE;
    if (!practice_owner(controls, step->owner, step->player)) return MVC_reset_BAD_INPUT;
    if (manifest->build_id != t->setup.content_id) return MVC_reset_BUILD_MISMATCH;
    raw = service->raw[step->owner];
    keys = mvc_pause_menu_from_saturn(raw);
    if (!(service->connected & (1u << step->owner))) {
        step->disconnected = 1;
        step->continuing = 0;
    }
    /* All observations, even queued ones, can revoke a held direction.
     * No observation can create a new allowance during this restore. */
    step->continuing &= practice_directions(raw);
    if (step->remaining) {
        --step->remaining;
        return MVC_reset_WAITING;
    }
    if (queued || prepolled || !(service->connected & (1u << step->owner)) ||
        service->menu_active || (keys & ~15u)) return MVC_reset_WAITING;
    held[step->player] = keys;
    if (t->reason == MVC_TRAINING_REASON_LOOP && step->pending && !step->disconnected)
        status = mvc_reset_release_loop(reset, release, step->player, held,
                                         step->continuing, 0, manifest, resident);
    else status = mvc_reset_release_match(reset, release, held, 0, manifest, resident);
    if (status != MVC_reset_OK) return status;
    /* Serialized: validated above, no caller callbacks between commits. */
    if (mvc_training_restore_complete(t, training, 1) != MVC_TRAINING_OK)
        return MVC_reset_STALE;
    if (!step->pending) {
        /* The selected owner has physically released every key. Retire
         * the previous gameplay edges without consuming a game update. */
        mvc_controls_output discarded;
        mvc_controls_step(controls, service, &discarded);
    }
    step->release = 0;
    step->disconnected = 0;
    if (!step->pending || t->mode != MVC_TRAINING_MODE_LOOP) step->continuing = 0;
    return MVC_reset_OK;
}

static void practice_empty(mvc_training_output *out)
{
    static const mvc_training_output empty = {0, 0, MVC_TRAINING_NO_INDEX, {{0, 0}, {0, 0}}};
    if (out) *out = empty;
}

static int practice_restoring(const mvc_training *t)
{
    return t->mode == MVC_TRAINING_MODE_RESTORING || t->mode == MVC_TRAINING_MODE_BLOCKED;
}

/* Returns 1 with a final status unless this poll still has to be mapped.
 * Only HOME-02 judges identities. A nonzero result never moved the pads.
 * With open clear a menu or another owner holds the game, so an interrupted
 * sample stays pending and nothing changes. */
static int practice_identity(MVC_practice_step *step, mvc_training *t,
    mvc_training_delivery *d, uint32_t consumption, uint8_t consumed, int open,
    mvc_training_output *out, mvc_training_status *status)
{
    static const mvc_training_sample none = {0, 0};
    int due;
    if (!d || !consumed) return 0;
    due = d->epoch == t->epoch && d->next == consumption;
    if (due && !d->pending) return 0;
    if (due) {
        /* A failed restore is retried under a new token for the same sample.
         * The failed attempt's release and queue count do not carry over. */
        if (practice_restoring(t)) {
            if (open && step->training != t->token) {
                step->training = t->token;
                step->release = 0;
            }
        } else if (step->release || step->training != t->token) {
            *status = MVC_TRAINING_ERR_STALE;
            return 1;
        } else if (!open) {
            *status = MVC_TRAINING_ERR_STATE;
            return 1;
        }
    }
    *status = mvc_training_deliver(t, d, consumption, none, 1, out);
    if (due && !d->pending) step->pending = 0;
    return 1;
}

static mvc_training_status practice_mapped(MVC_practice_step *step, mvc_training *t,
    mvc_training_delivery *d, uint32_t consumption,
    const mvc_controls_input *in, const mvc_controls_output *pad, mvc_training_output *out)
{
    mvc_training_sample live;
    mvc_training_status status;
    live.held = pad->held[step->player];
    live.edge = pad->pressed[step->player];
    status = d ? mvc_training_deliver(t, d, consumption, live, 1, out)
               : mvc_training_consume(t, live, 1, out);
    if (status == MVC_TRAINING_WAIT) {
        step->training = t->token;
        step->live = live;
        if (d) { /* the guard has the sample, keep its epoch for practice_begin */
            step->live.held = t->epoch;
            step->live.edge = 0;
        }
        step->pending = (uint8_t)(d ? PRACTICE_DELIVERY_RETRY : PRACTICE_STEP_RETRY);
        step->continuing = (uint8_t)(step->continuing & practice_directions(in->raw[step->owner]) &
                                    live.held & ~(unsigned)live.edge);
    } else if (status == MVC_TRAINING_OK && out->deliver) {
        step->continuing = (uint8_t)(practice_directions(in->raw[step->owner]) & live.held);
    }
    return status;
}

mvc_training_status mvc_home_practice_delivery_begin(MVC_practice_step *step,
    const mvc_training *t, mvc_training_delivery *delivery,
    mvc_controls_state *controls, uint32_t next_consumption)
{
    mvc_training_status status;
    if (!step || !t || !delivery || !controls ||
        !practice_owner(controls, step->owner, step->player)) return MVC_TRAINING_ERR_ARGUMENT;
    if (step->release || practice_restoring(t)) return MVC_TRAINING_WAIT;
    if (step->training != t->token || step->player != t->player) return MVC_TRAINING_ERR_STALE;
    status = mvc_training_delivery_begin(delivery, t, next_consumption);
    if (status == MVC_TRAINING_OK && step->pending) {
        /* Stop overtook a full-slot restore without changing its token, so
         * release kept the old edges for a retry that no longer exists.
         * Retire them with the neutral that release required. */
        mvc_controls_input neutral = {0};
        mvc_controls_output discarded;
        neutral.start_mode = controls->start_mode;
        neutral.credit_play = controls->credit_play;
        mvc_controls_step(controls, &neutral, &discarded);
        step->pending = 0;
    }
    return status;
}

static mvc_training_status practice_input(MVC_practice_step *step, mvc_training *t,
    mvc_training_delivery *d, mvc_controls_state *controls, const mvc_controls_input *in,
    uint32_t consumption, uint8_t consumed, mvc_training_output *out)
{
    mvc_controls_output pad;
    mvc_training_status status;
    practice_empty(out);
    if (!step || !t || !controls || !in || !out || consumed > 1u || in->connected > 3u ||
        !practice_owner(controls, step->owner, step->player)) return MVC_TRAINING_ERR_ARGUMENT;
    if (step->player != t->player || t->mode == MVC_TRAINING_MODE_OFF)
        return MVC_TRAINING_ERR_STATE;
    if (practice_identity(step, t, d, consumption, consumed, 1, out, &status)) return status;
    if (step->pending || step->release || practice_restoring(t)) return MVC_TRAINING_WAIT;
    if (step->training != t->token) return MVC_TRAINING_ERR_STALE;
    if (!(in->connected & (1u << step->owner))) {
        step->disconnected = 1;
        step->continuing = 0;
        return MVC_TRAINING_OK;
    }
    if (!consumed || in->menu_active) return MVC_TRAINING_OK;
    if (step->disconnected) {
        if (mvc_pause_menu_from_saturn(in->raw[step->owner])) return MVC_TRAINING_OK;
        step->disconnected = 0;
    }
    mvc_controls_step(controls, in, &pad);
    return practice_mapped(step, t, d, consumption, in, &pad, out);
}

mvc_training_status mvc_home_practice_input(MVC_practice_step *step, mvc_training *t,
    mvc_controls_state *controls, const mvc_controls_input *in,
    uint8_t consumed, mvc_training_output *out)
{
    return practice_input(step, t, NULL, controls, in, 0, consumed, out);
}

mvc_training_status mvc_home_practice_deliver(MVC_practice_step *step, mvc_training *t,
    mvc_training_delivery *delivery, mvc_controls_state *controls,
    const mvc_controls_input *in, uint32_t consumption, uint8_t consumed,
    mvc_training_output *out)
{
    /* A missing guard is an argument error, never the unguarded path. */
    return practice_input(delivery ? step : NULL, t, delivery, controls, in,
                          consumption, consumed, out);
}

static mvc_training_status practice_pause(MVC_practice_step *step,
    mvc_training *t, mvc_training_delivery *d, uint32_t token,
    MVC_pause_state *pause, mvc_controls_state *controls,
    const mvc_controls_input *in, uint32_t consumption, uint8_t safe,
    uint8_t consumed, uint32_t deferred,
    MVC_pause_decision *decision, mvc_training_output *out)
{
    static const MVC_pause_decision withheld = {
        {0, 0}, 0, 0, 1, MVC_PAUSE_SCREEN_GAME, MVC_PAUSE_NO_OWNER, MVC_PAUSE_INTENT_NONE, 0
    };
    mvc_controls_output pad;
    mvc_training_status status;
    uint8_t bit;
    int open;
    practice_empty(out);
    if (!decision) return MVC_TRAINING_ERR_ARGUMENT;
    *decision = withheld;
    if (!step || !t || !pause || !controls || !in || !out || safe > 1u ||
        consumed > 1u || in->connected > 3u ||
        !practice_owner(controls, step->owner, step->player)) return MVC_TRAINING_ERR_ARGUMENT;
    decision->screen = pause->screen;
    decision->owner = pause->owner;
    if (!token || token != t->token || step->player != t->player)
        return MVC_TRAINING_ERR_STALE;
    open = pause->screen == MVC_PAUSE_SCREEN_GAME ||
           ((pause->screen == MVC_PAUSE_SCREEN_RELEASE || pause->screen == MVC_PAUSE_SCREEN_PENDING) &&
            pause->owner == step->owner);
    /* Before the screen check. A late repeat is harmless on any screen. */
    if (practice_identity(step, t, d, consumption, consumed, open, out, &status)) return status;
    if (!open) return MVC_TRAINING_ERR_STATE;
    if (step->pending || step->release || practice_restoring(t)) return MVC_TRAINING_WAIT;
    if (step->training != token || t->mode == MVC_TRAINING_MODE_OFF)
        return MVC_TRAINING_ERR_STALE;
    bit = (uint8_t)(1u << step->owner);
    if (!(in->connected & bit)) {
        step->disconnected = 1;
        step->continuing = 0;
        return MVC_TRAINING_OK;
    }
    if (!consumed || in->menu_active ||
        (pause->screen == MVC_PAUSE_SCREEN_RELEASE && deferred)) return MVC_TRAINING_OK;
    if (step->disconnected) {
        if (mvc_pause_menu_from_saturn(in->raw[step->owner])) return MVC_TRAINING_OK;
        step->disconnected = 0;
    }
    if (mvc_home_pause_step(pause, controls, in, safe, bit, decision, &pad)
        != MVC_PAUSE_OK) return MVC_TRAINING_ERR_STATE;
    if (!pad.deliver) return MVC_TRAINING_OK;
    return practice_mapped(step, t, d, consumption, in, &pad, out);
}

mvc_training_status mvc_home_practice_pause_input(MVC_practice_step *step,
    mvc_training *t, uint32_t token, MVC_pause_state *pause, mvc_controls_state *controls,
    const mvc_controls_input *in, uint8_t safe, uint8_t consumed, uint32_t deferred,
    MVC_pause_decision *decision, mvc_training_output *out)
{
    return practice_pause(step, t, NULL, token, pause, controls, in, 0, safe, consumed,
                          deferred, decision, out);
}

mvc_training_status mvc_home_practice_pause_deliver(MVC_practice_step *step,
    mvc_training *t, mvc_training_delivery *delivery, uint32_t token,
    MVC_pause_state *pause, mvc_controls_state *controls,
    const mvc_controls_input *in, uint32_t consumption, uint8_t safe,
    uint8_t consumed, uint32_t deferred,
    MVC_pause_decision *decision, mvc_training_output *out)
{
    return practice_pause(delivery ? step : NULL, t, delivery, token, pause, controls, in,
                          consumption, safe, consumed, deferred, decision, out);
}

int mvc_home_fighter_import(MVC_home_fighter words, mvc_training_sample *sample)
{
    if (!sample || ((words.held | words.pressed) & ~MVC_HOME_FIGHTER_MASK)) return 0;
    sample->held = (uint16_t)((words.held & 0x7fu) | ((words.held >> 1) & 0x380u));
    sample->edge = (uint16_t)((words.pressed & 0x7fu) | ((words.pressed >> 1) & 0x380u));
    return 1;
}

int mvc_home_fighter_export(mvc_training_status status, const mvc_training_output *out,
                            MVC_home_fighter fighter[2])
{
    if (status != MVC_TRAINING_OK || !out || !fighter || out->deliver != 1u ||
        (out->events && out->events != MVC_TRAINING_EVENT_SLOT_FULL &&
         out->events != MVC_TRAINING_EVENT_PLAYBACK_ENDED) ||
        (out->sample_index >= MVC_TRAINING_SAMPLE_LIMIT &&
         (out->sample_index != MVC_TRAINING_NO_INDEX || out->events)) ||
        ((out->player[0].held | out->player[0].edge | out->player[1].held |
          out->player[1].edge) & ~MVC_TRAINING_INPUT_MASK)) return 0;
    /* Nothing below can fail. */
    for (unsigned side = 0; side < 2; ++side) {
        const unsigned held = out->player[side].held, edge = out->player[side].edge;
        fighter[side].held = (uint16_t)((held & 0x7fu) | ((held & 0x380u) << 1));
        fighter[side].pressed = (uint16_t)((edge & 0x7fu) | ((edge & 0x380u) << 1));
    }
    return 1;
}

int mvc_home_fighter_publish(MVC_home_publication *last, const mvc_training_delivery *d,
    uint32_t consumption, uint16_t epoch, uint8_t ready, mvc_training_status status,
    const mvc_training_output *out, MVC_home_fighter fighter[2])
{
    /* Modular, so the serial may wrap. The export writes only if it succeeds. */
    if (!last || !d || ready != 3u || !epoch || d->epoch != epoch || d->pending ||
        !d->delivered || d->next - consumption != 1u ||
        (last->epoch == epoch && consumption - last->consumption != 1u) ||
        !mvc_home_fighter_export(status, out, fighter)) return 0;
    last->consumption = consumption;
    last->epoch = epoch;
    return 1;
}

MVC_pause_status mvc_home_practice_restore_poll(const MVC_practice_step *step,
    const mvc_training *t, uint32_t token, MVC_pause_state *pause,
    const mvc_controls_state *controls, const mvc_controls_input *in, uint8_t safe,
    MVC_pause_decision *decision)
{
    MVC_pause_input poll;
    MVC_pause_status status;
    uint8_t owner, bit, reopen = 0;
    /* Without input this only withholds and reports the current screen. */
    (void)mvc_pause_poll(pause, NULL, decision);
    if (!step || !t || !pause || !controls || !in || !decision || safe > 1u ||
        in->connected > 3u) return MVC_PAUSE_ERR_ARGUMENT;
    owner = step->owner;
    if (!token || token != t->token || step->player != t->player ||
        !practice_owner(controls, owner, step->player) ||
        (pause->screen != MVC_PAUSE_SCREEN_GAME && pause->owner != owner))
        return MVC_PAUSE_ERR_CONTEXT;
    if (!practice_restoring(t) || (pause->screen != MVC_PAUSE_SCREEN_GAME &&
        pause->screen != MVC_PAUSE_SCREEN_PENDING && pause->screen != MVC_PAUSE_SCREEN_RELEASE))
        return MVC_PAUSE_ERR_STATE;
    bit = (uint8_t)(1u << owner);
    if (!(in->connected & bit) || in->menu_active) {
        /* Whatever is down when the pad returns must be let go first. */
        pause->previous[owner] = MVC_PAUSE_MENU_MASK;
        return MVC_PAUSE_OK;
    }
    for (unsigned p = 0; p < MVC_controls_PORTS; ++p) {
        poll.pad[p].menu = 0;
        if (in->connected & (1u << p))
            poll.pad[p].menu = mvc_pause_menu_from_saturn(in->raw[p]);
        poll.pad[p].game = pause->last_game[p]; /* keep the last approved words */
    }
    poll.safe = safe;
    poll.openers = bit;
    if (pause->screen == MVC_PAUSE_SCREEN_RELEASE) {
        poll.safe = 0; /* Resume has to wait for a live match */
        reopen = (uint8_t)(poll.pad[owner].menu & ~(unsigned)pause->previous[owner] &
                           MVC_PAUSE_MENU_START);
    }
    status = mvc_pause_poll(pause, &poll, decision);
    if (status != MVC_PAUSE_OK) return status;
    decision->game[0] = decision->game[1] = 0;
    decision->deliver = decision->unclaimed_start = 0;
    if (reopen) pause->screen = decision->screen = MVC_PAUSE_SCREEN_MENU;
    /* An unsafe pause repeats last_game after the restore. Only an automatic
     * restore that still owns its sample continues from those words. */
    if (!step->pending || (t->reason != MVC_TRAINING_REASON_LOOP &&
                           t->reason != MVC_TRAINING_REASON_SLOT_FULL) ||
        (step->pending == PRACTICE_DELIVERY_RETRY && step->live.held != t->epoch))
        pause->last_game[0] = pause->last_game[1] = 0;
    return MVC_PAUSE_OK;
}

mvc_training_status mvc_home_practice_retry(MVC_practice_step *step, mvc_training *t,
    uint32_t token, mvc_training_output *out)
{
    mvc_training_status status;
    practice_empty(out);
    if (!step || !t || !out) return MVC_TRAINING_ERR_ARGUMENT;
    /* A sample held by the delivery guard is retried through deliver only. */
    if (step->pending != PRACTICE_STEP_RETRY || step->training != token || t->token != token ||
        step->player != t->player) return MVC_TRAINING_ERR_STALE;
    if (step->release || t->mode == MVC_TRAINING_MODE_RESTORING ||
        t->mode == MVC_TRAINING_MODE_BLOCKED) return MVC_TRAINING_WAIT;
    status = mvc_training_consume(t, step->live, 1, out);
    if (status == MVC_TRAINING_OK && out->deliver) step->pending = 0;
    return status;
}

enum { PRACTICE_CONTROL, PRACTICE_RECORD, PRACTICE_STOP, PRACTICE_PLAY, PRACTICE_ROWS };

static int practice_enabled(const mvc_training *t, unsigned row)
{
    switch (row) {
    case PRACTICE_CONTROL: return t->mode == MVC_TRAINING_MODE_LIVE;
    case PRACTICE_RECORD: return t->mode == MVC_TRAINING_MODE_OPPONENT;
    case PRACTICE_STOP: return t->mode == MVC_TRAINING_MODE_OPPONENT ||
                               t->mode == MVC_TRAINING_MODE_RECORD ||
                               t->mode == MVC_TRAINING_MODE_ONCE ||
                               t->mode == MVC_TRAINING_MODE_LOOP;
    case PRACTICE_PLAY: return t->mode == MVC_TRAINING_MODE_LIVE && mvc_training_count(t);
    default: return 0;
    }
}

/* Would practice_begin admit this failed restore again under a new token?
 * A manual request may have failed before begin, so step->training can still
 * be older than the token. An automatic one needs its guarded sample. */
static int practice_retryable(const MVC_practice_step *step, const mvc_training *t)
{
    if (!step->training || t->token - step->training >= UINT32_C(0x80000000)) return 0;
    if (t->reason != MVC_TRAINING_REASON_LOOP && t->reason != MVC_TRAINING_REASON_SLOT_FULL)
        return 1;
    return step->pending == PRACTICE_DELIVERY_RETRY && practice_resumes(step, t);
}

MVC_pause_status mvc_home_practice_menu_poll(MVC_practice_menu *menu, mvc_training *t,
    const MVC_practice_step *step, MVC_pause_state *pause, mvc_controls_state *controls,
    const mvc_controls_input *in, uint8_t safe, MVC_pause_decision *decision)
{
    static const MVC_pause_decision withheld = {
        {0, 0}, 0, 0, 1, MVC_PAUSE_SCREEN_GAME, MVC_PAUSE_NO_OWNER, MVC_PAUSE_INTENT_NONE, 0
    };
    mvc_controls_output ignored;
    MVC_pause_status status;
    uint16_t edge, held;
    uint8_t owner, bit;
    if (!decision) return MVC_PAUSE_ERR_ARGUMENT;
    *decision = withheld;
    if (!menu || !t || !step || !pause || !controls || !in || in->connected > 3u || safe > 1u)
        return MVC_PAUSE_ERR_ARGUMENT;
    if (pause->screen != MVC_PAUSE_SCREEN_MENU && pause->screen != MVC_PAUSE_SCREEN_PRACTICE)
        return MVC_PAUSE_ERR_STATE;
    owner = step->owner;
    if (pause->owner != owner || step->player != t->player ||
        !practice_owner(controls, owner, step->player)) return MVC_PAUSE_ERR_CONTEXT;
    bit = (uint8_t)(1u << owner);
    status = mvc_home_pause_step(pause, controls, in, safe, bit, decision, &ignored);
    if (status != MVC_PAUSE_OK) return status;
    edge = decision->menu_edges;
    decision->menu_edges = 0; /* consumed locally, never forward to another command owner */
    if (decision->screen != MVC_PAUSE_SCREEN_PRACTICE) {
        menu->token = 0;
        menu->armed = 0;
        return MVC_PAUSE_OK;
    }
    if (decision->intent == MVC_PAUSE_INTENT_OPEN_PRACTICE) {
        menu->owner = owner;
        menu->token = t->token;
        menu->row = menu->loop = menu->armed = 0;
        return MVC_PAUSE_OK;
    }
    if (!menu->token || menu->owner != owner || menu->token != t->token ||
        menu->row >= PRACTICE_ROWS || menu->loop > 1u) return MVC_PAUSE_ERR_CONTEXT;
    /* A failed restore legitimately leaves the step pending, admitted or on
     * an older token. Only the normal actions need it settled. */
    if (!safe || !(in->connected & bit) || t->mode == MVC_TRAINING_MODE_RESTORING ||
        t->mode == MVC_TRAINING_MODE_OFF || (t->mode != MVC_TRAINING_MODE_BLOCKED &&
        (step->pending || step->release || step->training != t->token))) {
        menu->armed = 0;
        return MVC_PAUSE_OK;
    }
    held = mvc_pause_menu_from_saturn(in->raw[owner]);
    if (!held) {
        menu->armed = 1;
        return MVC_PAUSE_OK;
    }
    if (!menu->armed || held != edge) {
        menu->armed = 0;
        return MVC_PAUSE_OK;
    }
    menu->armed = 0;
    if (t->mode == MVC_TRAINING_MODE_BLOCKED) {
        if (edge != MVC_PAUSE_MENU_ACCEPT) return MVC_PAUSE_OK;
        if (!practice_retryable(step, t) ||
            mvc_training_retry_restore(t) != MVC_TRAINING_OK) return MVC_PAUSE_ERR_STATE;
        menu->token = t->token;
    } else if (edge == MVC_PAUSE_MENU_UP || edge == MVC_PAUSE_MENU_DOWN) {
        menu->row = (uint8_t)((menu->row + (edge == MVC_PAUSE_MENU_UP ? 3u : 1u)) % PRACTICE_ROWS);
    } else if (practice_enabled(t, menu->row)) {
        if (menu->row == PRACTICE_PLAY &&
            (edge == MVC_PAUSE_MENU_LEFT || edge == MVC_PAUSE_MENU_RIGHT)) menu->loop ^= 1u;
        else if (edge == MVC_PAUSE_MENU_ACCEPT) {
            mvc_training_status result;
            switch (menu->row) {
            case PRACTICE_CONTROL: result = mvc_training_control_opponent(t); break;
            case PRACTICE_RECORD: result = mvc_training_record(t); break;
            case PRACTICE_STOP: result = mvc_training_stop(t); break;
            default: result = mvc_training_play(t, menu->loop); break;
            }
            if (result != MVC_TRAINING_OK) return MVC_PAUSE_ERR_STATE;
            menu->token = t->token;
        }
    }
    return MVC_PAUSE_OK;
}

/* Up to three digits, which covers every slot index. */
static char *practice_number(char *p, unsigned n)
{
    if (n >= 100u) *p++ = (char)('0' + n / 100u);
    if (n >= 10u) *p++ = (char)('0' + n / 10u % 10u);
    *p++ = (char)('0' + n % 10u);
    return p;
}

/* Append the take's progress to the blank-filled "PRACTICE Pn" heading. While
 * a restore is outstanding neither the count nor the cursor is settled. */
static void practice_progress(const mvc_training *t, char *line)
{
    static const char words[][5] = {"", "SLOT", "SLOT", "REC", "PLAY", "LOOP"};
    const char *word;
    unsigned n = mvc_training_count(t), total = MVC_TRAINING_SAMPLE_LIMIT;
    _Static_assert(MVC_TRAINING_MODE_LIVE == 1 && MVC_TRAINING_MODE_OPPONENT == 2 &&
                   MVC_TRAINING_MODE_RECORD == 3 && MVC_TRAINING_MODE_ONCE == 4 &&
                   MVC_TRAINING_MODE_LOOP == 5, "practice heading words");
    _Static_assert(MVC_TRAINING_SAMPLE_LIMIT <= 999u &&
                   sizeof "PRACTICE P1 SLOT 511/511" <= MVC_PAUSE_TEXT_COLUMNS + 1u,
                   "practice heading width");
    if (t->mode == MVC_TRAINING_MODE_OFF || t->mode > MVC_TRAINING_MODE_LOOP) return;
    word = words[t->mode];
    if (t->mode >= MVC_TRAINING_MODE_ONCE) {
        total = n;
        n = t->cursor;
        if (n > total) return; /* damaged state only */
    } else if (n == total && t->mode != MVC_TRAINING_MODE_RECORD) word = "FULL";
    while (*line) ++line;
    *line++ = ' ';
    while (*word) *line++ = *word++;
    *line++ = ' ';
    line = practice_number(line, n);
    *line++ = '/';
    *practice_number(line, total) = '\0';
}

MVC_pause_status mvc_home_practice_menu_render(const MVC_practice_menu *menu,
    const mvc_training *t, const MVC_pause_state *pause, MVC_pause_text *text)
{
    static const char *const labels[] = {
        "CONTROL OPPONENT", "RECORD", "STOP", "PLAY ONCE < >", "PLAY LOOP < >"
    };
    MVC_pause_status status = mvc_pause_render(pause, NULL, NULL, text);
    if (status != MVC_PAUSE_OK) return status;
    if (!menu || !t) return MVC_PAUSE_ERR_ARGUMENT;
    if (pause->screen != MVC_PAUSE_SCREEN_PRACTICE || !menu->token ||
        menu->owner != pause->owner || menu->token != t->token ||
        menu->row >= PRACTICE_ROWS || menu->loop > 1u) return MVC_PAUSE_ERR_CONTEXT;
    practice_progress(t, text->row[0]);
    for (unsigned i = 0; i < PRACTICE_ROWS; ++i) {
        char *line = text->row[i + 1u];
        const char *label = labels[i == PRACTICE_PLAY ? i + menu->loop : i];
        unsigned j = 2;
        if (t->mode == MVC_TRAINING_MODE_BLOCKED) {
            if (i != menu->row) continue; /* same line as RESTORING, the rest blank */
            label = "RETRY RESTORE";
        } else if (i == menu->row && t->mode == MVC_TRAINING_MODE_RESTORING) label = "RESTORING";
        line[0] = i == menu->row ? '>' : ' ';
        line[1] = ' ';
        if (!practice_enabled(t, i) && !practice_restoring(t)) {
            line[j++] = '-';
            line[j++] = ' ';
        }
        while (*label && j < MVC_PAUSE_TEXT_COLUMNS) line[j++] = *label++;
    }
    return MVC_PAUSE_OK;
}
