/* HOME-06 selection logic. See home_selection.h and NOTES.md. */
#include "home_selection.h"

#define GRID_ROWS 8 /* the last row is Random */
#define PARTNER_RANDOM_CURSOR MVC_selection_PARTNER_COUNT
#define SIDE_NONE 0
#define SIDE_CHANGED 1
#define SIDE_EXIT 2
#define CAPTURE_OFF 0
#define CAPTURE_OPEN 1
#define CAPTURE_LOST 2

/* IDs, grid and names: configs/mvscur1.yaml (MAME evidence). */
static const uint8_t cell_ids[MVC_selection_FIGHTER_CELLS] = {
    0x16, 0x12, 0x1a,
    0x1e, 0x14, 0x20,
    0x1c, 0x0e, 0x18,
    0x04, 0x0c, 0x06,
    0x0a, 0x02, 0x08,
    0x10, 0x24, 0x26,
    0x28, 0x2a, 0x2c
};

static const uint8_t start_cells[2][2] = { { 1, 4 }, { 7, 10 } };

static const char *const fighter_names[23] = {
    NULL, "WAR MACHINE", "CAPTAIN AMERICA", "HULK", "WOLVERINE", "GAMBIT",
    "VENOM", "SPIDER-MAN", "ROLL", "RYU", "CAPTAIN COMMANDO", "CHUN-LI", "JIN",
    "ZANGIEF", "STRIDER HIRYU", "MORRIGAN", "ROCKMAN", NULL, "VENOM2",
    "ORANGE HULK", "GOLD WAR MACHINE", "SHADOW LADY", "LILITH"
};

static const char *const partner_names[MVC_selection_PARTNER_COUNT] = {
    "LOU", "JUGGERNAUT", "MAGNETO", "PSYLOCKE", "CYCLOPS", "COLOSSUS",
    "UNKNOWN SOLDIER", "TON POOH", "ARTHUR", "SAKI", "MIECHELE HEART", "THOR",
    "STORM", "ROGUE", "ICEMAN", "PURE & FUR", "U.S. AGENT", "ANITA", "DEVILOT",
    "JUBILEE", NULL, NULL
};

/* ---- Random ---------------------------------------------------------- */

static uint32_t seed_stream(uint32_t seed, uint32_t stream)
{
    uint32_t x = seed + (stream + 1u) * 0x9e3779b9u;
    x = (x ^ (x >> 16)) * 0x85ebca6bu;
    x = (x ^ (x >> 13)) * 0xc2b2ae35u;
    x ^= x >> 16;
    return x ? x : 0x6d2b79f5u; /* xorshift needs a nonzero state */
}

/* Unbiased value in 0..count-1. xorshift32 visits each nonzero word once per
 * period, so at most count-1 consecutive words can be rejected. */
static uint32_t draw(uint32_t *rng, uint32_t count)
{
    uint32_t limit = 0xffffffffu - 0xffffffffu % count;
    uint32_t x = *rng;
    do {
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
    } while (x - 1u >= limit);
    *rng = x;
    return (x - 1u) % count;
}

static uint32_t count_bits(uint32_t mask)
{
    uint32_t count = 0;
    while (mask) {
        mask &= mask - 1u;
        count++;
    }
    return count;
}

/* mask must be nonzero. */
static uint8_t draw_bit(uint32_t *rng, uint32_t mask)
{
    uint32_t count = count_bits(mask);
    uint32_t skip;
    uint8_t bit = 0;
    /* Keep invalid state out of both the modulus and the zero-mask loop. */
    if (!count || !*rng)
        return MVC_selection_RANDOM;
    skip = draw(rng, count);
    while (skip--)
        mask &= mask - 1u;
    while (!(mask & 1u)) {
        mask >>= 1;
        bit++;
    }
    return bit;
}

/* ---- Identities ------------------------------------------------------ */

uint8_t mvc_selection_fighter_known(uint8_t id)
{
    if ((id & 1u) || id > 0x2cu)
        return 0;
    return (uint8_t)((MVC_selection_ALL_FIGHTERS & MVC_selection_FIGHTER_BIT(id)) != 0u);
}

const char *mvc_selection_fighter_name(uint8_t id)
{
    return mvc_selection_fighter_known(id) ? fighter_names[id >> 1] : NULL;
}

const char *mvc_selection_partner_name(uint8_t index)
{
    return index < MVC_selection_PARTNER_COUNT ? partner_names[index] : NULL;
}

uint8_t mvc_selection_cell_fighter(uint8_t cell)
{
    if (cell < MVC_selection_FIGHTER_CELLS)
        return cell_ids[cell];
    return (uint8_t)(cell < MVC_selection_GRID_CELLS ? MVC_selection_RANDOM
                                                     : MVC_selection_NO_FIGHTER);
}

/* Reads at most TEXT_COLUMNS + 1 characters. */
static int text_readable(const char *text)
{
    unsigned i;
    int ink = 0;
    for (i = 0; text[i]; i++) {
        if (i == MVC_selection_TEXT_COLUMNS || text[i] < ' ' || text[i] > '_')
            return 0;
        ink |= text[i] != ' ';
    }
    return ink;
}

/* The one rule for both offering a partner and describing it. */
static int partner_ready(const MVC_selection_partner_info *table, size_t count, unsigned index)
{
    const MVC_selection_partner_info *p;
    if (!table || index >= count || index >= MVC_selection_PARTNER_COUNT
        || !partner_names[index])
        return 0;
    p = &table[index];
    return p->available && p->attack_verified && p->uses && p->uses_verified
        && p->attack && text_readable(p->attack);
}

uint32_t mvc_selection_partner_mask(const MVC_selection_partner_info *table, size_t count)
{
    uint32_t mask = 0;
    unsigned i;
    for (i = 0; i < MVC_selection_PARTNER_COUNT; i++)
        if (partner_ready(table, count, i))
            mask |= (uint32_t)1u << i;
    return mask;
}

uint32_t mvc_selection_direct_fighters(const MVC_selection_config *config)
{
    uint32_t offered = MVC_selection_NORMAL_FIGHTERS;
    if (!config)
        return 0;
    if (config->flags & MVC_selection_SECRETS_ALWAYS)
        offered |= MVC_selection_SECRET_FIGHTERS;
    return config->fighter_mask & offered;
}

static uint8_t stage_allowed(const MVC_selection_config *config, uint8_t stage)
{
    if (stage == MVC_selection_STAGE_AUTO)
        return 1;
    return (uint8_t)(stage < MVC_selection_STAGE_LIMIT
                     && (((uint32_t)config->stage_mask >> stage) & 1u));
}

uint8_t mvc_selection_setup_valid(const MVC_selection_setup *setup)
{
    unsigned p, i;
    if (!setup || setup->reserved)
        return 0;
    if (setup->stage >= MVC_selection_STAGE_LIMIT && setup->stage != MVC_selection_STAGE_AUTO)
        return 0;
    for (p = 0; p < 2u; p++) {
        if (setup->partner[p] >= MVC_selection_PARTNER_COUNT)
            return 0;
        for (i = 0; i < 2u; i++) {
            if (!mvc_selection_fighter_known(setup->fighters[p][i]))
                return 0;
            if (setup->buttons[p][i] > 5u
                && setup->buttons[p][i] != MVC_selection_BUTTON_UNKNOWN)
                return 0;
        }
    }
    return 1;
}

/* ---- Cursors --------------------------------------------------------- */

static uint32_t step_fighters(const MVC_selection_state *state, unsigned player)
{
    uint32_t mask = mvc_selection_direct_fighters(&state->config);
    const MVC_selection_side *side = &state->side[player];
    if (side->step == MVC_selection_STEP_SECOND
        && !(state->config.flags & MVC_selection_ALLOW_SAME_FIGHTER))
        mask &= ~MVC_selection_FIGHTER_BIT(side->picks[0]);
    return mask;
}

static int cell_open(uint32_t mask, int cell)
{
    return cell >= (int)MVC_selection_FIGHTER_CELLS
        || (mask & MVC_selection_FIGHTER_BIT(cell_ids[cell])) != 0u;
}

/* Move off a locked cell to the next open fighter. */
static uint8_t settle_cell(uint32_t mask, uint8_t cell)
{
    unsigned i;
    if (cell_open(mask, cell))
        return cell;
    for (i = 1; i < MVC_selection_FIGHTER_CELLS; i++) {
        unsigned next = (cell + i) % MVC_selection_FIGHTER_CELLS;
        if (cell_open(mask, (int)next))
            return (uint8_t)next;
    }
    return (uint8_t)MVC_selection_FIGHTER_CELLS;
}

static uint8_t settle_partner(uint32_t mask, uint8_t index)
{
    unsigned i;
    for (i = 0; i < MVC_selection_PARTNER_COUNT; i++) {
        unsigned next = (index + i) % MVC_selection_PARTNER_COUNT;
        if ((mask >> next) & 1u)
            return (uint8_t)next;
    }
    return (uint8_t)PARTNER_RANDOM_CURSOR;
}

static uint8_t find_cell(uint8_t id)
{
    uint8_t i;
    for (i = 0; i < MVC_selection_FIGHTER_CELLS; i++)
        if (cell_ids[i] == id)
            return i;
    return 0;
}

/* Locked cells are skipped. The Random row is open in every column, so every
 * open cell can be reached. */
static uint8_t move_cell(uint32_t mask, uint8_t cell, int dx, int dy)
{
    int row = cell / 3, col = cell % 3, i;
    if (dy) {
        for (i = 1; i <= GRID_ROWS; i++) {
            int next = (row + dy * i + GRID_ROWS) % GRID_ROWS;
            if (cell_open(mask, next * 3 + col)) {
                row = next;
                break;
            }
        }
    }
    if (dx) {
        for (i = 1; i <= 3; i++) {
            int next = (col + dx * i + 3) % 3;
            if (cell_open(mask, row * 3 + next)) {
                col = next;
                break;
            }
        }
    }
    return (uint8_t)(row * 3 + col);
}

static uint8_t move_partner(uint32_t mask, uint8_t cursor, int delta)
{
    int size = (int)PARTNER_RANDOM_CURSOR + 1, next = cursor;
    do {
        next = (next + delta + size) % size;
    } while (next != (int)PARTNER_RANDOM_CURSOR && !((mask >> next) & 1u));
    return (uint8_t)next;
}

/* ---- Session --------------------------------------------------------- */

static void clear_intent(MVC_selection_intent *intent)
{
    static const MVC_selection_intent empty = { 0 };
    *intent = empty;
    intent->player = (uint8_t)MVC_selection_NO_PLAYER;
}

static uint32_t current_token(const MVC_selection_state *state)
{
    return ((uint32_t)state->config.session << 16) | state->commits;
}

static MVC_selection_status check_config(const MVC_selection_config *c)
{
    unsigned p;
    if (c->reserved || (c->flags & ~MVC_selection_FLAGS)
        || (c->fighter_mask & ~MVC_selection_ALL_FIGHTERS)
        || (c->partner_mask & ~MVC_selection_NAMED_PARTNERS)
        || !c->confirm_mask || !c->cancel_mask
        || ((c->confirm_mask | c->cancel_mask) & ~MVC_selection_ATTACKS)
        || (c->confirm_mask & c->cancel_mask))
        return MVC_selection_BAD_CONFIG;
    for (p = 0; p < 2u; p++) {
        if (c->pad[p] == MVC_selection_SIDE_KEEP) {
            /* The original select owns both sides, so it cannot keep one. */
            if (c->flags & MVC_selection_USE_ARCADE)
                return MVC_selection_BAD_CONFIG;
        } else if (c->pad[p] > 1u) {
            return MVC_selection_BAD_CONFIG;
        }
    }
    return MVC_selection_OK;
}

MVC_selection_status mvc_selection_begin(MVC_selection_state *state,
                                         const MVC_selection_config *config,
                                         const MVC_selection_setup *previous,
                                         uint16_t *dropped)
{
    static const MVC_selection_state empty = { 0 };
    MVC_selection_state next = empty;
    MVC_selection_status status;
    uint32_t direct, lost = 0;
    unsigned p, i;

    if (!state || !config)
        return MVC_selection_BAD_ARGUMENT;
    status = check_config(config);
    if (status != MVC_selection_OK)
        return status;
    if (previous && !mvc_selection_setup_valid(previous))
        return MVC_selection_BAD_SETUP;

    next.config = *config;
    direct = mvc_selection_direct_fighters(config);
    if (!(config->flags & MVC_selection_USE_ARCADE)) {
        for (p = 0; p < 2u; p++) {
            if (config->pad[p] == MVC_selection_SIDE_KEEP) {
                if (!previous)
                    return MVC_selection_BAD_SETUP;
                /* A kept side may hold a code-picked secret fighter. The build
                 * must still support it. */
                for (i = 0; i < 2u; i++)
                    if (!(config->fighter_mask
                          & MVC_selection_FIGHTER_BIT(previous->fighters[p][i])))
                        return MVC_selection_INELIGIBLE;
            } else {
                uint32_t need = (config->flags & MVC_selection_ALLOW_SAME_FIGHTER) ? 1u : 2u;
                if (count_bits(direct) < need)
                    return MVC_selection_NO_FIGHTERS;
                if (!config->partner_mask)
                    return MVC_selection_NO_PARTNERS;
            }
        }
    }

    for (p = 0; p < 2u; p++) {
        MVC_selection_side *side = &next.side[p];
        side->rng = seed_stream(config->seed, p);
        next.held[p] = MVC_selection_INPUTS; /* release before the first press */
        for (i = 0; i < 2u; i++) {
            side->buttons[i] = (uint8_t)MVC_selection_BUTTON_UNKNOWN;
            side->cursor[i] = start_cells[p][i];
        }
        if (config->pad[p] == MVC_selection_SIDE_KEEP && previous) {
            for (i = 0; i < 2u; i++) {
                side->picks[i] = previous->fighters[p][i];
                side->buttons[i] = previous->buttons[p][i];
            }
            side->partner = previous->partner[p];
            side->step = MVC_selection_STEP_DONE;
            continue;
        }
        if (previous && !(config->flags & MVC_selection_USE_ARCADE)) {
            for (i = 0; i < 2u; i++) {
                uint8_t id = previous->fighters[p][i];
                int open = (direct & MVC_selection_FIGHTER_BIT(id)) != 0u;
                if (i && id == previous->fighters[p][0]
                    && !(config->flags & MVC_selection_ALLOW_SAME_FIGHTER))
                    open = 0;
                if (open)
                    side->cursor[i] = find_cell(id);
                else
                    lost |= (i ? MVC_selection_DROPPED_RESERVE
                               : MVC_selection_DROPPED_POINT) << (4u * p);
            }
            side->cursor[MVC_selection_STEP_PARTNER] = previous->partner[p];
            if (!((config->partner_mask >> previous->partner[p]) & 1u))
                lost |= MVC_selection_DROPPED_PARTNER << (4u * p);
        }
        side->cursor[0] = settle_cell(direct, side->cursor[0]);
        side->cursor[1] = settle_cell(direct, side->cursor[1]);
        side->cursor[MVC_selection_STEP_PARTNER] =
            settle_partner(config->partner_mask, side->cursor[MVC_selection_STEP_PARTNER]);
    }

    next.stage_rng = seed_stream(config->seed, 2u);
    next.stage = (uint8_t)MVC_selection_STAGE_AUTO;
    if (previous) {
        if (stage_allowed(config, previous->stage))
            next.stage = previous->stage;
        else
            lost |= MVC_selection_DROPPED_STAGE;
    }
    next.phase = (uint8_t)((config->flags & MVC_selection_USE_ARCADE)
                               ? MVC_selection_PHASE_ARCADE : MVC_selection_PHASE_DIRECT);
    *state = next;
    if (dropped)
        *dropped = (uint16_t)lost;
    return MVC_selection_OK;
}

MVC_selection_status mvc_selection_set_stage(MVC_selection_state *state, uint8_t stage)
{
    if (!state)
        return MVC_selection_BAD_ARGUMENT;
    if (state->phase != MVC_selection_PHASE_DIRECT && state->phase != MVC_selection_PHASE_ARCADE)
        return MVC_selection_BAD_PHASE;
    if (!stage_allowed(&state->config, stage))
        return MVC_selection_INELIGIBLE;
    state->stage = stage;
    return MVC_selection_OK;
}

MVC_selection_status mvc_selection_random_stage(MVC_selection_state *state)
{
    if (!state)
        return MVC_selection_BAD_ARGUMENT;
    if (state->phase != MVC_selection_PHASE_DIRECT && state->phase != MVC_selection_PHASE_ARCADE)
        return MVC_selection_BAD_PHASE;
    if (!state->config.stage_mask)
        return MVC_selection_INELIGIBLE;
    state->stage = draw_bit(&state->stage_rng, state->config.stage_mask);
    return MVC_selection_OK;
}

/* Build the setup from both sides and enter the loading phase. */
static void commit(MVC_selection_state *state, MVC_selection_intent *intent)
{
    unsigned p, i;
    for (p = 0; p < 2u; p++) {
        const MVC_selection_side *side = &state->side[p];
        for (i = 0; i < 2u; i++) {
            unsigned from = i ^ side->order;
            state->setup.fighters[p][i] = side->picks[from];
            state->setup.buttons[p][i] = side->buttons[from];
        }
        state->setup.partner[p] = side->partner;
    }
    state->setup.stage = state->stage;
    state->setup.seed = state->config.seed;
    state->commits = (uint16_t)(state->commits + 1u);
    state->phase = MVC_selection_PHASE_LOADING;
    intent->kind = MVC_selection_INTENT_COMMIT;
    intent->setup = state->setup;
    intent->token = current_token(state);
    intent->missing = MVC_selection_ALL_RESOURCES;
}

static void confirm_side(MVC_selection_state *state, unsigned player, uint32_t pressed)
{
    MVC_selection_side *side = &state->side[player];
    uint8_t cursor, button = 0;
    uint32_t mask;

    switch (side->step) {
    case MVC_selection_STEP_FIRST:
    case MVC_selection_STEP_SECOND:
        mask = step_fighters(state, player);
        cursor = side->cursor[side->step];
        while (!(pressed & ((uint32_t)MVC_selection_BUTTON1 << button)))
            button++;
        if (cursor < MVC_selection_FIGHTER_CELLS)
            side->picks[side->step] = cell_ids[cursor];
        else
            side->picks[side->step] = (uint8_t)(draw_bit(&side->rng, mask) << 1);
        side->buttons[side->step] = button;
        side->step++;
        if (side->step == MVC_selection_STEP_SECOND)
            side->cursor[1] = settle_cell(step_fighters(state, player), side->cursor[1]);
        break;
    case MVC_selection_STEP_ORDER:
        cursor = side->cursor[MVC_selection_STEP_ORDER];
        side->order = cursor;
        if (cursor == MVC_selection_ORDER_RANDOM)
            side->order = (uint8_t)draw(&side->rng, 2u);
        side->step = MVC_selection_STEP_PARTNER;
        break;
    case MVC_selection_STEP_PARTNER:
        cursor = side->cursor[MVC_selection_STEP_PARTNER];
        side->partner = cursor;
        if (cursor == PARTNER_RANDOM_CURSOR)
            side->partner = draw_bit(&side->rng, state->config.partner_mask);
        side->step = MVC_selection_STEP_DONE;
        break;
    default:
        break;
    }
}

static void cancel_side(MVC_selection_state *state, unsigned player, int shared)
{
    MVC_selection_side *side = &state->side[player];
    if (side->step == MVC_selection_STEP_EXIT_ASK)
        side->step = MVC_selection_STEP_FIRST;
    else if (side->step != MVC_selection_STEP_FIRST)
        side->step--;
    else if (shared && player == 1u)
        state->side[0].step = MVC_selection_STEP_PARTNER; /* back to side one */
    else
        side->step = MVC_selection_STEP_EXIT_ASK;
}

static int side_input(MVC_selection_state *state, unsigned player, uint32_t edges, int shared)
{
    MVC_selection_side *side = &state->side[player];
    uint32_t pressed = edges & state->config.confirm_mask;
    uint8_t before, *cursor;
    int dx, dy;

    if (edges & state->config.cancel_mask) { /* cancel wins over confirm */
        cancel_side(state, player, shared);
        return SIDE_CHANGED;
    }
    if (pressed) {
        if (side->step == MVC_selection_STEP_EXIT_ASK)
            return SIDE_EXIT;
        if (side->step == MVC_selection_STEP_DONE)
            return SIDE_NONE;
        confirm_side(state, player, pressed);
        return SIDE_CHANGED;
    }
    dx = ((edges & MVC_selection_RIGHT) != 0u) - ((edges & MVC_selection_LEFT) != 0u);
    dy = ((edges & MVC_selection_DOWN) != 0u) - ((edges & MVC_selection_UP) != 0u);
    if ((!dx && !dy) || side->step > MVC_selection_STEP_PARTNER)
        return SIDE_NONE;
    cursor = &side->cursor[side->step];
    before = *cursor;
    if (side->step <= MVC_selection_STEP_SECOND)
        *cursor = move_cell(step_fighters(state, player), before, dx, dy);
    else if (side->step == MVC_selection_STEP_ORDER)
        *cursor = (uint8_t)((before + (dy ? dy : dx) + 3) % 3);
    else
        *cursor = move_partner(state->config.partner_mask, before, dy ? dy : dx);
    return *cursor != before ? SIDE_CHANGED : SIDE_NONE;
}

static int pads_shared(const MVC_selection_state *state)
{
    return state->config.pad[0] == state->config.pad[1]
        && state->config.pad[0] != MVC_selection_SIDE_KEEP;
}

/* With one pad, side one picks first and side two follows. */
static int side_active(const MVC_selection_state *state, unsigned player)
{
    if (state->config.pad[player] == MVC_selection_SIDE_KEEP)
        return 0;
    if (!pads_shared(state))
        return 1;
    return player == (state->side[0].step == MVC_selection_STEP_DONE ? 1u : 0u);
}

MVC_selection_status mvc_selection_update(MVC_selection_state *state,
                                          const uint16_t held[2],
                                          MVC_selection_intent *intent)
{
    uint32_t edges[2], changed = 0;
    int active[2], shared;
    unsigned p;

    if (!state || !held || !intent)
        return MVC_selection_BAD_ARGUMENT;
    clear_intent(intent);
    if (state->phase == MVC_selection_PHASE_IDLE || state->phase > MVC_selection_PHASE_EXITED)
        return MVC_selection_BAD_PHASE;
    if ((held[0] | held[1]) & ~MVC_selection_INPUTS)
        return MVC_selection_BAD_INPUT;
    for (p = 0; p < 2u; p++) {
        edges[p] = held[p] & ~(uint32_t)state->held[p];
        state->held[p] = held[p];
    }
    if (state->phase == MVC_selection_PHASE_ARCADE) {
        if (!state->handed_off) {
            if (state->commits == UINT16_MAX) return MVC_selection_STALE;
            state->handed_off = 1;
            intent->kind = MVC_selection_INTENT_RUN_ARCADE;
            intent->token = current_token(state) + 1u;
        }
        return MVC_selection_OK;
    }
    if (state->phase != MVC_selection_PHASE_DIRECT)
        return MVC_selection_OK;

    /* Decide routing before input so one press cannot reach both sides. */
    shared = pads_shared(state);
    active[0] = side_active(state, 0);
    active[1] = side_active(state, 1);
    for (p = 0; p < 2u; p++) {
        int result;
        if (!active[p])
            continue;
        result = side_input(state, p, edges[state->config.pad[p]], shared);
        if (result == SIDE_EXIT && intent->kind == MVC_selection_INTENT_NONE) {
            intent->kind = MVC_selection_INTENT_EXIT;
            intent->player = (uint8_t)p;
        }
        if (result != SIDE_NONE)
            changed |= shared ? 3u : 1u << p;
    }
    intent->changed = (uint8_t)changed;
    if (intent->kind == MVC_selection_INTENT_EXIT)
        state->phase = MVC_selection_PHASE_EXITED;
    else if (state->side[0].step == MVC_selection_STEP_DONE
             && state->side[1].step == MVC_selection_STEP_DONE)
        commit(state, intent);
    return MVC_selection_OK;
}

static MVC_selection_status import_arcade(MVC_selection_state *state,
    uint32_t token, const uint16_t picks[4], const uint16_t partners[2],
    const uint8_t *buttons, MVC_selection_intent *intent)
{
    unsigned p, i;
    if (!state || !picks || !partners || !intent)
        return MVC_selection_BAD_ARGUMENT;
    clear_intent(intent);
    if (state->phase != MVC_selection_PHASE_ARCADE || !state->handed_off)
        return MVC_selection_BAD_PHASE;
    if (buttons && token != current_token(state) + 1u)
        return MVC_selection_STALE;
    if (buttons && state->capture != CAPTURE_OFF) {
        /* Check every button first. An early import must not close the capture. */
        for (i = 0; i < 4u; i++)
            if (state->capture != CAPTURE_OPEN || buttons[i] > 5u
                || buttons[i] != state->side[i >> 1].buttons[i & 1u])
                return MVC_selection_BAD_INPUT;
        for (i = 0; i < 4u; i++)
            if (picks[i] != state->side[i >> 1].picks[i & 1u]) {
                state->capture = CAPTURE_LOST;
                return MVC_selection_MISMATCH;
            }
    }
    for (i = 0; i < 4u; i++) {
        if (buttons && buttons[i] > 5u) return MVC_selection_BAD_INPUT;
        if (picks[i] > 0xffu || !mvc_selection_fighter_known((uint8_t)picks[i])
            || !(state->config.fighter_mask & MVC_selection_FIGHTER_BIT(picks[i])))
            return MVC_selection_INELIGIBLE;
    }
    for (p = 0; p < 2u; p++)
        if ((partners[p] & 3u) || (partners[p] >> 2) >= MVC_selection_PARTNER_COUNT)
            return MVC_selection_INELIGIBLE;
    for (p = 0; p < 2u; p++) {
        MVC_selection_side *side = &state->side[p];
        for (i = 0; i < 2u; i++) {
            side->picks[i] = (uint8_t)picks[p * 2u + i];
            side->buttons[i] = buttons ? buttons[p * 2u + i] : (uint8_t)MVC_selection_BUTTON_UNKNOWN;
        }
        side->partner = (uint8_t)(partners[p] >> 2);
        side->order = MVC_selection_ORDER_AS_PICKED;
        side->step = MVC_selection_STEP_DONE;
    }
    state->capture = CAPTURE_OFF;
    commit(state, intent);
    return MVC_selection_OK;
}

MVC_selection_status mvc_selection_import_arcade(MVC_selection_state *state,
    const uint16_t picks[4], const uint16_t partners[2], MVC_selection_intent *intent)
{
    return import_arcade(state, 0, picks, partners, NULL, intent);
}

MVC_selection_status mvc_selection_import_confirmed(MVC_selection_state *state,
    uint32_t token, const uint16_t picks[4], const uint16_t partners[2],
    const uint8_t buttons[4], MVC_selection_intent *intent)
{
    if (!buttons) return MVC_selection_BAD_ARGUMENT;
    return import_arcade(state, token, picks, partners, buttons, intent);
}

/* The original select owns the choice, so the capture can use the sides'
 * picks, buttons and step. A step of 2 means both picks are confirmed. */
static MVC_selection_status check_request(const MVC_selection_state *state, uint32_t token)
{
    if (state->phase != MVC_selection_PHASE_ARCADE || !state->handed_off)
        return MVC_selection_BAD_PHASE;
    return token == current_token(state) + 1u ? MVC_selection_OK : MVC_selection_STALE;
}

MVC_selection_status mvc_selection_capture_begin(MVC_selection_state *state,
                                                 uint32_t token, uint32_t update)
{
    MVC_selection_status status;
    unsigned p;
    if (!state)
        return MVC_selection_BAD_ARGUMENT;
    status = check_request(state, token);
    if (status != MVC_selection_OK)
        return status;
    if (state->capture != CAPTURE_OFF)
        return MVC_selection_BAD_PHASE;
    for (p = 0; p < 2u; p++) {
        MVC_selection_side *side = &state->side[p];
        side->step = MVC_selection_STEP_FIRST;
        side->buttons[0] = side->buttons[1] = (uint8_t)MVC_selection_BUTTON_UNKNOWN;
        state->captured_at[p] = update;
    }
    state->capture = CAPTURE_OPEN;
    return MVC_selection_OK;
}

static int capture_event(MVC_selection_side *side, uint32_t fighters,
                         const MVC_selection_confirmation *seen)
{
    uint32_t attacks = seen->attacks, pick = seen->pick, step = side->step;
    uint8_t button = 0;
    if (seen->reserved || seen->cancelled > 1u)
        return 0;
    if (seen->cancelled) { /* only the latest pick can be withdrawn */
        if (pick + 1u != step)
            return 0;
        side->buttons[pick] = (uint8_t)MVC_selection_BUTTON_UNKNOWN;
        side->step = (uint8_t)pick;
        return 1;
    }
    if (pick != step || pick > 1u
        || !attacks || (attacks & ~MVC_selection_ATTACKS) || (attacks & (attacks - 1u))
        || seen->fighter > 0xffu || !mvc_selection_fighter_known((uint8_t)seen->fighter)
        || !(fighters & MVC_selection_FIGHTER_BIT(seen->fighter)))
        return 0;
    while (!(attacks & ((uint32_t)MVC_selection_BUTTON1 << button)))
        button++;
    side->picks[pick] = (uint8_t)seen->fighter;
    side->buttons[pick] = button;
    side->step = (uint8_t)(pick + 1u);
    return 1;
}

MVC_selection_status mvc_selection_capture_observe(MVC_selection_state *state,
    const MVC_selection_confirmation *seen)
{
    MVC_selection_status status;
    uint32_t age = 0;
    if (!state || !seen)
        return MVC_selection_BAD_ARGUMENT;
    status = check_request(state, seen->token);
    if (status != MVC_selection_OK)
        return status;
    if (state->capture != CAPTURE_OPEN)
        return MVC_selection_BAD_PHASE;
    if (seen->before != seen->after)
        return MVC_selection_STALE;
    if (seen->player < 2u) {
        age = seen->after - state->captured_at[seen->player]; /* wraps safely */
        if (age > 0x7fffffffu)
            return MVC_selection_STALE;
    }
    /* Age zero is a bad player or a second event from one update. */
    if (!age || !capture_event(&state->side[seen->player], state->config.fighter_mask, seen)) {
        state->capture = CAPTURE_LOST;
        return MVC_selection_BAD_INPUT;
    }
    state->captured_at[seen->player] = seen->after;
    return MVC_selection_OK;
}

MVC_selection_status mvc_selection_import_captured(MVC_selection_state *state,
    uint32_t token, const uint16_t picks[4], const uint16_t partners[2],
    MVC_selection_intent *intent)
{
    uint8_t buttons[4];
    unsigned i;
    if (!state || !intent)
        return MVC_selection_BAD_ARGUMENT;
    if (state->capture == CAPTURE_OFF) { /* never begun, or already imported */
        clear_intent(intent);
        return MVC_selection_BAD_PHASE;
    }
    for (i = 0; i < 4u; i++)
        buttons[i] = state->side[i >> 1].buttons[i & 1u];
    return mvc_selection_import_confirmed(state, token, picks, partners, buttons, intent);
}

static void swap_bytes(uint8_t pair[2])
{
    uint8_t first = pair[0];
    pair[0] = pair[1];
    pair[1] = first;
}

MVC_selection_status mvc_selection_report_load(MVC_selection_state *state,
                                               const MVC_selection_observed *observed,
                                               MVC_selection_intent *intent)
{
    uint32_t swapped = 0, missing;
    unsigned p;

    if (!state || !observed || !intent)
        return MVC_selection_BAD_ARGUMENT;
    clear_intent(intent);
    if (state->phase != MVC_selection_PHASE_LOADING)
        return MVC_selection_BAD_PHASE;
    if (observed->token != current_token(state))
        return MVC_selection_STALE;
    if (observed->reserved || (observed->resident & ~MVC_selection_ALL_RESOURCES)
        || (observed->stage >= MVC_selection_STAGE_LIMIT
            && observed->stage != MVC_selection_STAGE_AUTO))
        return MVC_selection_BAD_INPUT;

    for (p = 0; p < 2u; p++) {
        const uint8_t *want = state->setup.fighters[p], *have = observed->fighters[p];
        if (observed->partner[p] != state->setup.partner[p])
            return MVC_selection_MISMATCH;
        if (want[0] == have[0] && want[1] == have[1])
            continue;
        if (!(state->config.flags & MVC_selection_ALLOW_VS_SWAP)
            || want[0] != have[1] || want[1] != have[0])
            return MVC_selection_MISMATCH;
        swapped |= 1u << p;
    }
    if (state->setup.stage != MVC_selection_STAGE_AUTO
        && observed->stage != state->setup.stage)
        return MVC_selection_MISMATCH;

    for (p = 0; p < 2u; p++) {
        if (swapped & (1u << p)) {
            swap_bytes(state->setup.fighters[p]);
            swap_bytes(state->setup.buttons[p]);
        }
    }
    intent->changed = (uint8_t)swapped;
    missing = MVC_selection_ALL_RESOURCES & ~observed->resident;
    if (observed->stage == MVC_selection_STAGE_AUTO)
        missing |= MVC_selection_STAGE_RESOURCES;
    intent->missing = missing;
    if (missing)
        return MVC_selection_OK;

    state->setup.stage = observed->stage; /* keep the real stage for a rematch */
    state->phase = MVC_selection_PHASE_STARTED;
    intent->kind = MVC_selection_INTENT_START;
    intent->setup = state->setup;
    intent->token = observed->token;
    return MVC_selection_OK;
}

/* Check first: even a partial report_load can apply an order swap. */
MVC_selection_status mvc_selection_report_load_verified(MVC_selection_state *state,
    const MVC_selection_observed *observed, uint32_t before, uint32_t after,
    uint32_t resident_generation, MVC_selection_intent *intent)
{
    if (!state || !observed || !intent)
        return MVC_selection_BAD_ARGUMENT;
    if (!before || before != after || resident_generation != before) {
        clear_intent(intent);
        return MVC_selection_STALE;
    }
    return mvc_selection_report_load(state, observed, intent);
}

const MVC_selection_setup *mvc_selection_started(const MVC_selection_state *state,
                                                 uint32_t token)
{
    if (!state || !token || state->phase != MVC_selection_PHASE_STARTED ||
        token != current_token(state) || state->setup.stage >= MVC_selection_STAGE_LIMIT ||
        !mvc_selection_setup_valid(&state->setup))
        return NULL;
    return &state->setup;
}

MVC_selection_status mvc_selection_reselect(MVC_selection_state *state, uint32_t token,
                                            MVC_selection_intent *intent)
{
    unsigned p, open = 0;
    if (!state || !intent)
        return MVC_selection_BAD_ARGUMENT;
    clear_intent(intent);
    if (state->phase != MVC_selection_PHASE_LOADING)
        return MVC_selection_BAD_PHASE;
    if (token != current_token(state))
        return MVC_selection_STALE;
    state->held[0] = state->held[1] = MVC_selection_INPUTS;
    if (state->config.flags & MVC_selection_USE_ARCADE) {
        state->phase = MVC_selection_PHASE_ARCADE;
        state->handed_off = 0;
        return MVC_selection_OK;
    }
    for (p = 0; p < 2u; p++) {
        if (state->config.pad[p] == MVC_selection_SIDE_KEEP)
            continue;
        open++;
        /* With one pad only side two reopens; cancel walks back to side one. */
        if (p == 1u || !pads_shared(state))
            state->side[p].step = MVC_selection_STEP_PARTNER;
    }
    if (!open) {
        state->phase = MVC_selection_PHASE_EXITED;
        intent->kind = MVC_selection_INTENT_EXIT;
        return MVC_selection_OK;
    }
    state->phase = MVC_selection_PHASE_DIRECT;
    intent->changed = 3u;
    return MVC_selection_OK;
}

/* A valid failure is never resident, so report_load cannot start here. It can
 * only refuse unchanged or accept, and after that reselect cannot refuse. */
MVC_selection_status mvc_selection_report_load_or_reselect(MVC_selection_state *state,
    const MVC_selection_observed *observed, uint32_t failed, uint32_t before,
    uint32_t after, uint32_t resident_generation, uint32_t failed_generation,
    MVC_selection_intent *intent)
{
    MVC_selection_status status;
    if (!state || !observed || !intent)
        return MVC_selection_BAD_ARGUMENT;
    if (failed) {
        clear_intent(intent);
        if (!before || before != after || resident_generation != before
            || failed_generation != before)
            return MVC_selection_STALE;
        if ((failed & ~MVC_selection_ALL_RESOURCES) || (failed & observed->resident)
            || (observed->stage == MVC_selection_STAGE_AUTO
                && (failed & MVC_selection_STAGE_RESOURCES)))
            return MVC_selection_BAD_INPUT;
    }
    status = mvc_selection_report_load_verified(state, observed, before, after,
                                                resident_generation, intent);
    if (!failed || status != MVC_selection_OK)
        return status;
    return mvc_selection_reselect(state, observed->token, intent);
}

/* ---- Display queries ------------------------------------------------- */

uint8_t mvc_selection_can_pick(const MVC_selection_state *state, uint8_t player, uint8_t id)
{
    if (!state || player > 1u || state->phase != MVC_selection_PHASE_DIRECT
        || state->side[player].step > MVC_selection_STEP_SECOND
        || !mvc_selection_fighter_known(id))
        return 0;
    return (uint8_t)((step_fighters(state, player) & MVC_selection_FIGHTER_BIT(id)) != 0u);
}

MVC_selection_status mvc_selection_get_view(const MVC_selection_state *state,
                                            uint8_t player, MVC_selection_view *view)
{
    const MVC_selection_side *side;
    MVC_selection_view next = { 0 };
    if (!state || player > 1u || !view)
        return MVC_selection_BAD_ARGUMENT;
    if (state->phase != MVC_selection_PHASE_DIRECT)
        return MVC_selection_BAD_PHASE;
    side = &state->side[player];
    next.step = side->step;
    if (side->step <= MVC_selection_STEP_SECOND) {
        next.cell = side->cursor[side->step];
        next.fighter = mvc_selection_cell_fighter(next.cell);
    }
    next.partner = side->cursor[MVC_selection_STEP_PARTNER];
    if (next.partner == PARTNER_RANDOM_CURSOR)
        next.partner = (uint8_t)MVC_selection_RANDOM;
    if (side->step == MVC_selection_STEP_DONE)
        next.partner = side->partner;
    next.order = side->cursor[MVC_selection_STEP_ORDER];
    if (side->step == MVC_selection_STEP_PARTNER || side->step == MVC_selection_STEP_DONE)
        next.order = side->order;
    if (side->step != MVC_selection_STEP_EXIT_ASK) {
        if (side->step > MVC_selection_STEP_FIRST)
            next.picks[0] = side->picks[0];
        if (side->step > MVC_selection_STEP_SECOND)
            next.picks[1] = side->picks[1];
    }
    next.active = (uint8_t)side_active(state, player);
    *view = next;
    return MVC_selection_OK;
}

/* Every source is a short literal, a partner name or checked attack text. */
static char *put_text(char *out, const char *text)
{
    while (*text)
        *out++ = *text++;
    return out;
}

MVC_selection_status mvc_selection_partner_text(const MVC_selection_state *state,
    uint8_t player, const MVC_selection_view *view,
    const MVC_selection_partner_info *table, size_t count,
    MVC_selection_partner_text *text)
{
    MVC_selection_partner_text next = { 0 };
    MVC_selection_view now;
    MVC_selection_status status;
    uint32_t mask;
    unsigned uses;
    char *out;

    if (!view || !table || !text)
        return MVC_selection_BAD_ARGUMENT;
    status = mvc_selection_get_view(state, player, &now);
    if (status != MVC_selection_OK)
        return status;
    if (view->step != now.step || view->active != now.active || view->partner != now.partner)
        return MVC_selection_STALE;
    if (now.step != MVC_selection_STEP_PARTNER || !now.active)
        return MVC_selection_BAD_PHASE;

    mask = state->config.partner_mask;
    if (now.partner == MVC_selection_RANDOM) {
        if (!mask || (mask & ~mvc_selection_partner_mask(table, count)))
            return MVC_selection_INELIGIBLE;
        (void)put_text(next.row[0], "RANDOM");
        (void)put_text(next.row[1], "ANY LISTED PARTNER");
        (void)put_text(next.row[2], "USES DEPEND ON PARTNER");
    } else {
        if (!partner_ready(table, count, now.partner) || !((mask >> now.partner) & 1u))
            return MVC_selection_INELIGIBLE;
        (void)put_text(next.row[0], partner_names[now.partner]);
        (void)put_text(next.row[1], table[now.partner].attack);
        out = put_text(next.row[2], "ORIGINAL USES ");
        uses = table[now.partner].uses;
        if (uses >= 100u)
            *out++ = (char)('0' + uses / 100u);
        if (uses >= 10u)
            *out++ = (char)('0' + uses / 10u % 10u);
        *out = (char)('0' + uses % 10u);
    }
    *text = next;
    return MVC_selection_OK;
}

/* ---- Byte codec ------------------------------------------------------ */

/* CRC-16/CCITT-FALSE. */
static uint16_t checksum(const uint8_t *bytes, size_t length)
{
    uint32_t crc = 0xffffu;
    size_t i;
    unsigned bit;
    for (i = 0; i < length; i++) {
        crc ^= (uint32_t)bytes[i] << 8;
        for (bit = 0; bit < 8u; bit++)
            crc = (crc & 0x8000u) ? ((crc << 1) ^ 0x1021u) & 0xffffu : (crc << 1) & 0xffffu;
    }
    return (uint16_t)crc;
}

/* 0 'M' 'S', 2 version, 3 size, 4 fighters, 8 buttons, 12 partners, 14 stage,
 * 15 zero, 16 seed (little endian), 20 checksum (little endian). */
MVC_selection_status mvc_selection_encode(const MVC_selection_setup *setup,
                                          uint8_t *bytes, size_t capacity,
                                          size_t *written)
{
    unsigned i;
    uint16_t crc;
    if (!setup || !bytes || !written)
        return MVC_selection_BAD_ARGUMENT;
    if (capacity < MVC_selection_ENCODED_SIZE)
        return MVC_selection_BUFFER_SIZE;
    if (!mvc_selection_setup_valid(setup))
        return MVC_selection_BAD_SETUP;
    bytes[0] = 'M';
    bytes[1] = 'S';
    bytes[2] = 1u;
    bytes[3] = (uint8_t)MVC_selection_ENCODED_SIZE;
    for (i = 0; i < 4u; i++) {
        bytes[4u + i] = setup->fighters[i >> 1][i & 1u];
        bytes[8u + i] = setup->buttons[i >> 1][i & 1u];
        bytes[16u + i] = (uint8_t)((setup->seed >> (8u * i)) & 0xffu);
    }
    bytes[12] = setup->partner[0];
    bytes[13] = setup->partner[1];
    bytes[14] = setup->stage;
    bytes[15] = 0;
    crc = checksum(bytes, 20u);
    bytes[20] = (uint8_t)(crc & 0xffu);
    bytes[21] = (uint8_t)(crc >> 8);
    *written = MVC_selection_ENCODED_SIZE;
    return MVC_selection_OK;
}

MVC_selection_status mvc_selection_decode(const uint8_t *bytes, size_t length,
                                          MVC_selection_setup *setup)
{
    MVC_selection_setup next = { 0 };
    unsigned i;
    if (!bytes || !setup)
        return MVC_selection_BAD_ARGUMENT;
    if (length != MVC_selection_ENCODED_SIZE)
        return MVC_selection_BUFFER_SIZE;
    if (bytes[0] != 'M' || bytes[1] != 'S' || bytes[2] != 1u
        || bytes[3] != MVC_selection_ENCODED_SIZE
        || checksum(bytes, 20u) != (uint16_t)(bytes[20] | ((uint32_t)bytes[21] << 8)))
        return MVC_selection_CORRUPT;
    for (i = 0; i < 4u; i++) {
        next.fighters[i >> 1][i & 1u] = bytes[4u + i];
        next.buttons[i >> 1][i & 1u] = bytes[8u + i];
        next.seed |= (uint32_t)bytes[16u + i] << (8u * i);
    }
    next.partner[0] = bytes[12];
    next.partner[1] = bytes[13];
    next.stage = bytes[14];
    next.reserved = bytes[15];
    if (!mvc_selection_setup_valid(&next))
        return MVC_selection_BAD_SETUP;
    *setup = next;
    return MVC_selection_OK;
}
