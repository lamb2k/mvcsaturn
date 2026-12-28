#include "home_reset.h"

#define PAYLOAD_SIZE 92u
#define HEADER_SIZE 6u

_Static_assert(sizeof(mvc_reset_setup) <= MVC_reset_SETUP_BUDGET, "setup budget");
_Static_assert(sizeof(mvc_reset_session) <= MVC_reset_SETUP_BUDGET, "session budget");
_Static_assert(HEADER_SIZE + PAYLOAD_SIZE + 4u == MVC_reset_CODEC_SIZE, "codec size");

mvc_reset_result mvc_reset_setup_validate(const mvc_reset_setup *setup)
{
    unsigned i;
    if (!setup) return MVC_reset_BAD_ARGUMENT;
    if (!setup->profiles[0] || !setup->profiles[1] || !setup->speed || setup->timer > 99u
            || setup->setting_count > MVC_reset_MAX_SETTINGS)
        return MVC_reset_BAD_SETUP;
    for (i = 0; i < 4u; i++)
        if (setup->facing[i] != 1 && setup->facing[i] != -1) return MVC_reset_BAD_SETUP;
    for (i = 0; i < MVC_reset_MAX_SETTINGS; i++) {
        const mvc_reset_setting *item = &setup->settings[i];
        if (i >= setup->setting_count) {
            if (item->key || item->value) return MVC_reset_BAD_SETUP;
        } else if (i && item->key <= setup->settings[i - 1u].key) {
            return MVC_reset_BAD_SETUP;    /* duplicate or not canonical */
        }
    }
    return MVC_reset_OK;
}

uint32_t mvc_reset_setup_diff(const mvc_reset_setup *a, const mvc_reset_setup *b)
{
    uint32_t diff = 0;
    unsigned i;
    for (i = 0; i < 2u; i++) {
        if (a->teams[i][0] != b->teams[i][0] || a->teams[i][1] != b->teams[i][1])
            diff |= MVC_reset_DIFF_TEAMS;
        if (a->partners[i] != b->partners[i]) diff |= MVC_reset_DIFF_PARTNERS;
        if (a->profiles[i] != b->profiles[i]) diff |= MVC_reset_DIFF_PROFILES;
        if (a->meter[i] != b->meter[i]) diff |= MVC_reset_DIFF_METER;
        if (a->uses[i] != b->uses[i]) diff |= MVC_reset_DIFF_USES;
        if (a->camera[i] != b->camera[i]) diff |= MVC_reset_DIFF_CAMERA;
    }
    for (i = 0; i < 4u; i++) {
        if (a->positions[i][0] != b->positions[i][0]
                || a->positions[i][1] != b->positions[i][1])
            diff |= MVC_reset_DIFF_POSITIONS;
        if (a->facing[i] != b->facing[i]) diff |= MVC_reset_DIFF_FACING;
        if (a->health[i] != b->health[i]) diff |= MVC_reset_DIFF_HEALTH;
    }
    if (a->stage != b->stage) diff |= MVC_reset_DIFF_STAGE;
    if (a->speed != b->speed) diff |= MVC_reset_DIFF_SPEED;
    if (a->seed != b->seed) diff |= MVC_reset_DIFF_SEED;
    if (a->timer != b->timer) diff |= MVC_reset_DIFF_TIMER;
    if (a->setting_count != b->setting_count) diff |= MVC_reset_DIFF_SETTINGS;
    for (i = 0; i < MVC_reset_MAX_SETTINGS; i++)
        if (a->settings[i].key != b->settings[i].key
                || a->settings[i].value != b->settings[i].value)
            diff |= MVC_reset_DIFF_SETTINGS;
    return diff;
}

static int vote_valid(mvc_reset_vote vote)
{
    return vote.choice <= MVC_reset_ACTION_EXIT && vote.confirmed <= 1u
        && (!vote.confirmed || vote.choice == MVC_reset_ACTION_EXIT);
}

mvc_reset_result mvc_reset_resolve(mvc_reset_vote p1, mvc_reset_vote p2, uint8_t *action)
{
    if (!action) return MVC_reset_BAD_ARGUMENT;
    if (!vote_valid(p1) || !vote_valid(p2)) return MVC_reset_BAD_VOTE;
    if (p1.confirmed || p2.confirmed)
        *action = MVC_reset_ACTION_EXIT;
    else if (p1.choice == MVC_reset_ACTION_EXIT || p2.choice == MVC_reset_ACTION_EXIT)
        *action = MVC_reset_ACTION_NONE;   /* hold until confirmed or withdrawn */
    else if (p1.choice == MVC_reset_ACTION_TEAM || p2.choice == MVC_reset_ACTION_TEAM)
        *action = MVC_reset_ACTION_TEAM;
    else if (p1.choice == MVC_reset_ACTION_STAGE || p2.choice == MVC_reset_ACTION_STAGE)
        *action = MVC_reset_ACTION_STAGE;
    else if (p1.choice == MVC_reset_ACTION_REMATCH && p2.choice == MVC_reset_ACTION_REMATCH)
        *action = MVC_reset_ACTION_REMATCH;
    else
        *action = MVC_reset_ACTION_NONE;
    return MVC_reset_OK;
}

const char *mvc_reset_action_label(uint8_t action)
{
    switch (action) {
    case MVC_reset_ACTION_REMATCH: return "Rematch";
    case MVC_reset_ACTION_TEAM: return "Change Team";
    case MVC_reset_ACTION_STAGE: return "Change Stage";
    case MVC_reset_ACTION_EXIT: return "Exit to Menu";
    default: return NULL;
    }
}

static void fresh_state(const mvc_reset_setup *setup, mvc_reset_start_state *state)
{
    unsigned i;
    for (i = 0; i < 2u; i++) {
        state->profiles[i] = setup->profiles[i];
        state->meter[i] = setup->meter[i];
        state->camera[i] = setup->camera[i];
        state->history[i] = 0;
        state->teams[i][0] = setup->teams[i][0];
        state->teams[i][1] = setup->teams[i][1];
        state->partners[i] = setup->partners[i];
        state->uses[i] = setup->uses[i];
    }
    for (i = 0; i < 4u; i++) {
        state->positions[i][0] = setup->positions[i][0];
        state->positions[i][1] = setup->positions[i][1];
        state->health[i] = setup->health[i];
        state->facing[i] = setup->facing[i];
    }
    state->seed = setup->seed;
    state->projectiles = 0;
    state->helpers = 0;
    state->effects = 0;
    state->point[0] = 0;
    state->point[1] = 2;
    state->stage = setup->stage;
    state->speed = setup->speed;
    state->timer = setup->timer;
}

mvc_reset_result mvc_reset_restore(const mvc_reset_setup *setup, mvc_reset_start_state *state)
{
    mvc_reset_result result;
    if (!setup || !state) return MVC_reset_BAD_ARGUMENT;
    result = mvc_reset_setup_validate(setup);
    if (result != MVC_reset_OK) return result;
    fresh_state(setup, state);
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_compare_start(const mvc_reset_setup *setup,
    const mvc_reset_start_state *observed, uint32_t *mismatch)
{
    uint32_t bits = 0;
    unsigned i;
    mvc_reset_result result;
    if (!setup || !observed || !mismatch) return MVC_reset_BAD_ARGUMENT;
    result = mvc_reset_setup_validate(setup);
    if (result != MVC_reset_OK) return result;
    for (i = 0; i < 2u; i++) {
        if (observed->teams[i][0] != setup->teams[i][0]
                || observed->teams[i][1] != setup->teams[i][1]
                || observed->partners[i] != setup->partners[i]
                || observed->profiles[i] != setup->profiles[i])
            bits |= MVC_reset_STATE_IDENTITY;
        if (observed->meter[i] != setup->meter[i]) bits |= MVC_reset_STATE_METER;
        if (observed->uses[i] != setup->uses[i]) bits |= MVC_reset_STATE_USES;
        if (observed->camera[i] != setup->camera[i]) bits |= MVC_reset_STATE_CAMERA;
        if (observed->point[i] != i * 2u) bits |= MVC_reset_STATE_POINT;
        if (observed->history[i]) bits |= MVC_reset_STATE_HISTORY;
    }
    for (i = 0; i < 4u; i++) {
        if (observed->positions[i][0] != setup->positions[i][0]
                || observed->positions[i][1] != setup->positions[i][1])
            bits |= MVC_reset_STATE_POSITIONS;
        if (observed->facing[i] != setup->facing[i]) bits |= MVC_reset_STATE_FACING;
        if (observed->health[i] != setup->health[i]) bits |= MVC_reset_STATE_HEALTH;
    }
    if (observed->stage != setup->stage || observed->speed != setup->speed)
        bits |= MVC_reset_STATE_IDENTITY;
    if (observed->timer != setup->timer) bits |= MVC_reset_STATE_TIMER;
    if (observed->seed != setup->seed) bits |= MVC_reset_STATE_SEED;
    if (observed->projectiles) bits |= MVC_reset_STATE_PROJECTILES;
    if (observed->helpers) bits |= MVC_reset_STATE_HELPERS;
    if (observed->effects) bits |= MVC_reset_STATE_EFFECTS;
    *mismatch = bits;
    return bits ? MVC_reset_STATE_MISMATCH : MVC_reset_OK;
}

mvc_reset_result mvc_reset_manifest_validate(const mvc_reset_manifest *manifest)
{
    unsigned i, j, kinds = 0;
    if (!manifest) return MVC_reset_BAD_ARGUMENT;
    if (mvc_reset_setup_validate(&manifest->setup) != MVC_reset_OK) return MVC_reset_BAD_SETUP;
    if (!manifest->build_id || !manifest->required
            || manifest->required_count > MVC_reset_MAX_REQUIRED)
        return MVC_reset_BAD_MANIFEST;
    for (i = 0; i < manifest->required_count; i++) {
        const mvc_reset_resource *item = &manifest->required[i];
        if (!item->id || item->kind < MVC_reset_RESOURCE_LOGIC
                || item->kind > MVC_reset_RESOURCE_AUDIO)
            return MVC_reset_BAD_MANIFEST;
        for (j = 0; j < i; j++)            /* also refuses two versions of one id */
            if (item->kind == manifest->required[j].kind
                    && item->id == manifest->required[j].id)
                return MVC_reset_BAD_MANIFEST;
        kinds |= 1u << item->kind;
    }
    return kinds == 0x0eu ? MVC_reset_OK : MVC_reset_BAD_MANIFEST;
}

mvc_reset_result mvc_reset_plan(const mvc_reset_manifest *manifest,
    const mvc_reset_residency *residency, uint8_t *retained, size_t capacity,
    mvc_reset_plan_result *plan)
{
    uint32_t found[(MVC_reset_MAX_REQUIRED + 31u) / 32u] = {0};
    unsigned i, j, kept = 0;
    mvc_reset_result result;
    if (!manifest || !residency || !plan || (residency->count && !residency->resources))
        return MVC_reset_BAD_ARGUMENT;
    result = mvc_reset_manifest_validate(manifest);
    if (result != MVC_reset_OK) return result;
    if (manifest->build_id != residency->build_id) return MVC_reset_BUILD_MISMATCH;
    if (retained && capacity < manifest->required_count) return MVC_reset_CAPACITY;
    /* Scan the whole report before any output: a match does not settle an id
       while another entry may still claim a different version of it. */
    for (i = 0; i < manifest->required_count; i++) {
        const mvc_reset_resource *item = &manifest->required[i], *first = NULL;
        for (j = 0; j < residency->count; j++) {
            const mvc_reset_resource *live = &residency->resources[j];
            if (live->id != item->id || live->kind != item->kind) continue;
            if (!first) first = live;
            else if (live->version != first->version) return MVC_reset_BAD_MANIFEST;
        }
        if (first && first->version == item->version) {
            found[i / 32u] |= (uint32_t)1u << (i % 32u);
            kept++;
        }
    }
    if (retained)
        for (i = 0; i < manifest->required_count; i++)
            retained[i] = (uint8_t)((found[i / 32u] >> (i % 32u)) & 1u);
    plan->retained = (uint16_t)kept;
    plan->missing = (uint16_t)(manifest->required_count - kept);
    return MVC_reset_OK;
}

/* Byte codec. */
static uint8_t *put16(uint8_t *out, uint16_t value)
{
    out[0] = (uint8_t)(value >> 8);
    out[1] = (uint8_t)(value & 0xffu);
    return out + 2;
}

static uint8_t *put32(uint8_t *out, uint32_t value)
{
    out = put16(out, (uint16_t)(value >> 16));
    return put16(out, (uint16_t)(value & 0xffffu));
}

static uint16_t get16(const uint8_t **in)
{
    uint16_t value = (uint16_t)(((uint32_t)(*in)[0] << 8) | (*in)[1]);
    *in += 2;
    return value;
}

static uint32_t get32(const uint8_t **in)
{
    uint32_t high = get16(in);
    return (high << 16) | get16(in);
}

static int16_t signed16(uint16_t value)
{
    int32_t wide = value;
    if (wide >= 32768) wide -= 65536;
    return (int16_t)wide;
}

static uint32_t crc32(const uint8_t *bytes, size_t size)
{
    uint32_t crc = 0xffffffffu;
    size_t i;
    unsigned bit;
    for (i = 0; i < size; i++) {
        crc ^= bytes[i];
        for (bit = 0; bit < 8u; bit++)
            crc = (crc & 1u) ? (crc >> 1) ^ 0xedb88320u : crc >> 1;
    }
    return crc ^ 0xffffffffu;
}

mvc_reset_result mvc_reset_setup_encode(const mvc_reset_setup *setup,
    uint8_t *bytes, size_t capacity, size_t *written)
{
    uint8_t *out = bytes;
    unsigned i;
    mvc_reset_result result;
    if (!setup || !bytes || !written) return MVC_reset_BAD_ARGUMENT;
    result = mvc_reset_setup_validate(setup);
    if (result != MVC_reset_OK) return result;
    if (capacity < MVC_reset_CODEC_SIZE) return MVC_reset_CAPACITY;
    *out++ = 0x4du; *out++ = 0x52u; *out++ = 0x53u;    /* "MRS" */
    *out++ = MVC_reset_CODEC_VERSION;
    out = put16(out, PAYLOAD_SIZE);
    for (i = 0; i < 4u; i++) *out++ = setup->teams[i / 2u][i % 2u];
    for (i = 0; i < 2u; i++) *out++ = setup->partners[i];
    *out++ = setup->stage;
    *out++ = setup->speed;
    for (i = 0; i < 2u; i++) out = put32(out, setup->profiles[i]);
    out = put32(out, setup->seed);
    for (i = 0; i < 8u; i++) out = put16(out, (uint16_t)setup->positions[i / 2u][i % 2u]);
    for (i = 0; i < 4u; i++) *out++ = (uint8_t)(setup->facing[i] == 1 ? 0x01u : 0xffu);
    for (i = 0; i < 4u; i++) out = put16(out, setup->health[i]);
    for (i = 0; i < 2u; i++) out = put16(out, setup->meter[i]);
    for (i = 0; i < 2u; i++) *out++ = setup->uses[i];
    for (i = 0; i < 2u; i++) out = put16(out, (uint16_t)setup->camera[i]);
    *out++ = setup->timer;
    *out++ = setup->setting_count;
    for (i = 0; i < MVC_reset_MAX_SETTINGS; i++) {
        out = put16(out, setup->settings[i].key);
        out = put16(out, setup->settings[i].value);
    }
    (void)put32(out, crc32(bytes, HEADER_SIZE + PAYLOAD_SIZE));
    *written = MVC_reset_CODEC_SIZE;
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_setup_decode(const uint8_t *bytes, size_t size,
    mvc_reset_setup *setup)
{
    mvc_reset_setup value;
    const uint8_t *in = bytes;
    const uint8_t *check;
    unsigned i;
    if (!bytes || !setup) return MVC_reset_BAD_ARGUMENT;
    if (size < HEADER_SIZE || bytes[0] != 0x4du || bytes[1] != 0x52u || bytes[2] != 0x53u)
        return MVC_reset_CORRUPT;
    if (bytes[3] != MVC_reset_CODEC_VERSION) return MVC_reset_UNSUPPORTED_VERSION;
    in += 4;
    if (size != MVC_reset_CODEC_SIZE || get16(&in) != PAYLOAD_SIZE) return MVC_reset_CORRUPT;
    check = bytes + HEADER_SIZE + PAYLOAD_SIZE;
    if (get32(&check) != crc32(bytes, HEADER_SIZE + PAYLOAD_SIZE)) return MVC_reset_CORRUPT;
    for (i = 0; i < 4u; i++) value.teams[i / 2u][i % 2u] = *in++;
    for (i = 0; i < 2u; i++) value.partners[i] = *in++;
    value.stage = *in++;
    value.speed = *in++;
    for (i = 0; i < 2u; i++) value.profiles[i] = get32(&in);
    value.seed = get32(&in);
    for (i = 0; i < 8u; i++) value.positions[i / 2u][i % 2u] = signed16(get16(&in));
    for (i = 0; i < 4u; i++) {
        uint8_t facing = *in++;
        value.facing[i] = (int8_t)(facing == 0x01u ? 1 : facing == 0xffu ? -1 : 0);
    }
    for (i = 0; i < 4u; i++) value.health[i] = get16(&in);
    for (i = 0; i < 2u; i++) value.meter[i] = get16(&in);
    for (i = 0; i < 2u; i++) value.uses[i] = *in++;
    for (i = 0; i < 2u; i++) value.camera[i] = signed16(get16(&in));
    value.timer = *in++;
    value.setting_count = *in++;
    for (i = 0; i < MVC_reset_MAX_SETTINGS; i++) {
        value.settings[i].key = get16(&in);
        value.settings[i].value = get16(&in);
    }
    if (mvc_reset_setup_validate(&value) != MVC_reset_OK) return MVC_reset_BAD_SETUP;
    *setup = value;
    return MVC_reset_OK;
}

/* Session. */
static void enter(mvc_reset_session *session, mvc_reset_phase phase)
{
    session->phase = (uint8_t)phase;
    session->token = (uint16_t)(session->token + 1u);
    if (!session->token) session->token = 1;
}

static int input_valid(const uint16_t held[2])
{
    return !((held[0] | held[1]) & ~MVC_reset_KEY_MASK);
}

static void open_offer(mvc_reset_session *session, const uint16_t held[2])
{
    unsigned player;
    for (player = 0; player < 2u; player++) {
        session->previous[player] = held[player];
        session->votes[player].choice = MVC_reset_ACTION_NONE;
        session->votes[player].confirmed = 0;
        session->cursor[player] = 0;       /* Rematch */
    }
    session->action = MVC_reset_ACTION_NONE;
    enter(session, MVC_reset_PHASE_OFFER);
}

static mvc_reset_result expect(const mvc_reset_session *session, mvc_reset_phase phase,
    uint16_t token)
{
    if (!session) return MVC_reset_BAD_ARGUMENT;
    if (session->phase != (uint8_t)phase) return MVC_reset_BAD_PHASE;
    return session->token == token ? MVC_reset_OK : MVC_reset_STALE;
}

static mvc_reset_result expect_match(const mvc_reset_session *session, uint32_t serial)
{
    if (!session) return MVC_reset_BAD_ARGUMENT;
    if (session->phase != MVC_reset_PHASE_PLAY) return MVC_reset_BAD_PHASE;
    return session->match_serial == serial ? MVC_reset_OK : MVC_reset_STALE;
}

mvc_reset_result mvc_reset_session_init(mvc_reset_session *session)
{
    static const mvc_reset_session empty = {0};
    if (!session) return MVC_reset_BAD_ARGUMENT;
    *session = empty;
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_get_intent(const mvc_reset_session *session,
    mvc_reset_intent *intent)
{
    uint8_t kind;
    if (!session || !intent) return MVC_reset_BAD_ARGUMENT;
    switch (session->phase) {
    case MVC_reset_PHASE_CLOSED: kind = MVC_reset_INTENT_NONE; break;
    case MVC_reset_PHASE_PLAY: kind = MVC_reset_INTENT_RUN_MATCH; break;
    case MVC_reset_PHASE_OFFER: kind = MVC_reset_INTENT_SHOW_OFFER; break;
    case MVC_reset_PHASE_SELECT_TEAM: kind = MVC_reset_INTENT_SELECT_TEAM; break;
    case MVC_reset_PHASE_SELECT_STAGE: kind = MVC_reset_INTENT_SELECT_STAGE; break;
    case MVC_reset_PHASE_TEARDOWN: kind = MVC_reset_INTENT_TEAR_DOWN; break;
    case MVC_reset_PHASE_LOAD: kind = MVC_reset_INTENT_LOAD; break;
    case MVC_reset_PHASE_INITIALIZE: kind = MVC_reset_INTENT_INITIALIZE; break;
    case MVC_reset_PHASE_RELEASE: kind = MVC_reset_INTENT_HOLD_FOR_RELEASE; break;
    case MVC_reset_PHASE_EXIT: kind = MVC_reset_INTENT_EXIT_TO_MENU; break;
    default: return MVC_reset_BAD_PHASE;
    }
    intent->setup = &session->setup;
    intent->match_serial = session->match_serial;
    intent->token = session->token;
    intent->kind = kind;
    intent->action = session->action;
    intent->gameplay_enabled = (uint8_t)(kind == MVC_reset_INTENT_RUN_MATCH);
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_start(mvc_reset_session *session, const mvc_reset_setup *setup,
    mvc_reset_eligible_fn eligible, void *context)
{
    mvc_reset_result result;
    if (!session || !setup || !eligible) return MVC_reset_BAD_ARGUMENT;
    if (session->phase != MVC_reset_PHASE_CLOSED) return MVC_reset_BAD_PHASE;
    result = mvc_reset_setup_validate(setup);
    if (result != MVC_reset_OK) return result;
    if (!eligible(context, setup)) return MVC_reset_INELIGIBLE;
    session->setup = *setup;
    session->action = MVC_reset_ACTION_START;
    enter(session, MVC_reset_PHASE_LOAD);
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_restart(mvc_reset_session *session, uint32_t match_serial)
{
    mvc_reset_result result = expect_match(session, match_serial);
    if (result != MVC_reset_OK) return result;
    session->action = MVC_reset_ACTION_RESTART;
    enter(session, MVC_reset_PHASE_TEARDOWN);
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_match_complete(mvc_reset_session *session,
    uint32_t match_serial, const uint16_t held[2])
{
    mvc_reset_result result;
    if (!held) return MVC_reset_BAD_ARGUMENT;
    result = expect_match(session, match_serial);
    if (result != MVC_reset_OK) return result;
    if (!input_valid(held)) return MVC_reset_BAD_INPUT;
    open_offer(session, held);
    return MVC_reset_OK;
}

static void poll_player(mvc_reset_session *session, unsigned player, uint16_t held)
{
    uint32_t edge = (uint32_t)held & ~(uint32_t)session->previous[player];
    mvc_reset_vote *vote = &session->votes[player];
    unsigned row = session->cursor[player];
    session->previous[player] = held;
    if (edge & MVC_reset_KEY_CANCEL) {     /* cancel beats accept on the same sample */
        vote->choice = MVC_reset_ACTION_NONE;
    } else if (vote->choice == MVC_reset_ACTION_NONE) {
        if (edge & MVC_reset_KEY_ACCEPT) { /* accept the row that was on screen */
            vote->choice = (uint8_t)(row + 1u);
        } else {
            uint32_t move = edge & (MVC_reset_KEY_UP | MVC_reset_KEY_DOWN);
            if (move == MVC_reset_KEY_UP) row = (row + 3u) % 4u;
            else if (move == MVC_reset_KEY_DOWN) row = (row + 1u) % 4u;
            session->cursor[player] = (uint8_t)row;
        }
    } else if (vote->choice == MVC_reset_ACTION_EXIT && (edge & MVC_reset_KEY_ACCEPT)) {
        vote->confirmed = 1;
    }
}

mvc_reset_result mvc_reset_poll_offer(mvc_reset_session *session, const uint16_t held[2])
{
    uint8_t action = MVC_reset_ACTION_NONE;
    mvc_reset_result result;
    if (!session || !held) return MVC_reset_BAD_ARGUMENT;
    if (session->phase != MVC_reset_PHASE_OFFER) return MVC_reset_BAD_PHASE;
    if (!input_valid(held)) return MVC_reset_BAD_INPUT;
    if (!vote_valid(session->votes[0]) || !vote_valid(session->votes[1]))
        return MVC_reset_BAD_VOTE;
    poll_player(session, 0, held[0]);      /* both before resolving: no port priority */
    poll_player(session, 1, held[1]);
    result = mvc_reset_resolve(session->votes[0], session->votes[1], &action);
    if (result != MVC_reset_OK) return result;
    if (action == MVC_reset_ACTION_NONE) return MVC_reset_WAITING;
    session->action = action;
    enter(session, action == MVC_reset_ACTION_REMATCH ? MVC_reset_PHASE_TEARDOWN
        : action == MVC_reset_ACTION_TEAM ? MVC_reset_PHASE_SELECT_TEAM
        : action == MVC_reset_ACTION_STAGE ? MVC_reset_PHASE_SELECT_STAGE
        : MVC_reset_PHASE_EXIT);
    return MVC_reset_OK;
}

static mvc_reset_result expect_select(const mvc_reset_session *session, uint16_t token)
{
    if (!session) return MVC_reset_BAD_ARGUMENT;
    if (session->phase == MVC_reset_PHASE_SELECT_TEAM)
        return expect(session, MVC_reset_PHASE_SELECT_TEAM, token);
    return expect(session, MVC_reset_PHASE_SELECT_STAGE, token);
}

/* Call on a validated setup: its count is bounded and its keys are unique. */
static int confirmations_valid(const mvc_reset_setup *setup)
{
    unsigned i, found = 0;
    for (i = 0; i < setup->setting_count; i++) {
        const mvc_reset_setting *item = &setup->settings[i];
        if (item->key < MVC_reset_CONFIRM_FIRST || item->key > MVC_reset_CONFIRM_LAST) continue;
        if (item->value > MVC_reset_CONFIRM_MAX) return 0;
        found++;
    }
    return !found || found == MVC_reset_CONFIRM_LAST;
}

/* Nonzero if settings differ at most in the values of complete, legal keys 1..4.
   A changed value under such a key means the set is present, so it is all four. */
static int only_confirmations_differ(const mvc_reset_setup *a, const mvc_reset_setup *b)
{
    unsigned i;
    if (a->setting_count != b->setting_count || !confirmations_valid(a)
            || !confirmations_valid(b))
        return 0;
    for (i = 0; i < a->setting_count; i++) {
        const uint16_t key = a->settings[i].key;
        if (key != b->settings[i].key) return 0;
        if (a->settings[i].value != b->settings[i].value
                && (key < MVC_reset_CONFIRM_FIRST || key > MVC_reset_CONFIRM_LAST))
            return 0;
    }
    return 1;
}

mvc_reset_result mvc_reset_submit_setup(mvc_reset_session *session, uint16_t token,
    const mvc_reset_setup *candidate, mvc_reset_eligible_fn eligible, void *context)
{
    uint32_t allowed, outside;
    mvc_reset_result result;
    if (!candidate || !eligible) return MVC_reset_BAD_ARGUMENT;
    result = expect_select(session, token);
    if (result != MVC_reset_OK) return result;
    result = mvc_reset_setup_validate(candidate);
    if (result != MVC_reset_OK) return result;
    allowed = session->phase == MVC_reset_PHASE_SELECT_TEAM
        ? MVC_reset_SCOPE_TEAM : MVC_reset_SCOPE_STAGE;
    outside = mvc_reset_setup_diff(&session->setup, candidate) & ~allowed;
    /* A new pick brings its own confirmation button. No other setting may change. */
    if (outside && (outside != MVC_reset_DIFF_SETTINGS
            || session->phase != MVC_reset_PHASE_SELECT_TEAM
            || !only_confirmations_differ(&session->setup, candidate)))
        return MVC_reset_SCOPE;
    if (!eligible(context, candidate)) return MVC_reset_INELIGIBLE;
    session->setup = *candidate;
    enter(session, MVC_reset_PHASE_TEARDOWN);
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_cancel_select(mvc_reset_session *session, uint16_t token,
    const uint16_t held[2])
{
    mvc_reset_result result;
    if (!held) return MVC_reset_BAD_ARGUMENT;
    result = expect_select(session, token);
    if (result != MVC_reset_OK) return result;
    if (!input_valid(held)) return MVC_reset_BAD_INPUT;
    open_offer(session, held);
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_complete_teardown(mvc_reset_session *session, uint16_t token)
{
    mvc_reset_result result = expect(session, MVC_reset_PHASE_TEARDOWN, token);
    if (result != MVC_reset_OK) return result;
    enter(session, MVC_reset_PHASE_LOAD);
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_service_load(mvc_reset_session *session, uint16_t token,
    const mvc_reset_manifest *manifest, const mvc_reset_residency *residency,
    uint8_t *retained, size_t capacity, mvc_reset_plan_result *plan)
{
    mvc_reset_result result;
    if (!manifest || !residency || !plan) return MVC_reset_BAD_ARGUMENT;
    result = expect(session, MVC_reset_PHASE_LOAD, token);
    if (result != MVC_reset_OK) return result;
    if (mvc_reset_setup_diff(&session->setup, &manifest->setup))
        return MVC_reset_SETUP_CHANGED;
    result = mvc_reset_plan(manifest, residency, retained, capacity, plan);
    if (result != MVC_reset_OK) return result;
    if (plan->missing) return MVC_reset_RESOURCES_MISSING;
    enter(session, MVC_reset_PHASE_INITIALIZE);
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_complete_initialize(mvc_reset_session *session, uint16_t token,
    const mvc_reset_start_state *observed, uint32_t *mismatch)
{
    mvc_reset_result result;
    if (!observed || !mismatch) return MVC_reset_BAD_ARGUMENT;
    result = expect(session, MVC_reset_PHASE_INITIALIZE, token);
    if (result != MVC_reset_OK) return result;
    result = mvc_reset_compare_start(&session->setup, observed, mismatch);
    if (result == MVC_reset_OK) enter(session, MVC_reset_PHASE_RELEASE);
    else if (result == MVC_reset_STATE_MISMATCH) enter(session, MVC_reset_PHASE_INITIALIZE);
    return result;
}

mvc_reset_result mvc_reset_complete_initialize_verified(mvc_reset_session *session,
    uint16_t token, const mvc_reset_start_state *observed,
    const mvc_reset_setting *settings, size_t setting_count, uint32_t *mismatch)
{
    const mvc_reset_setup *setup;
    uint32_t bits = 0;
    unsigned i;
    mvc_reset_result result;
    if (!observed || !mismatch || (setting_count && !settings)) return MVC_reset_BAD_ARGUMENT;
    result = expect(session, MVC_reset_PHASE_INITIALIZE, token);
    if (result != MVC_reset_OK) return result;
    setup = &session->setup;
    result = mvc_reset_compare_start(setup, observed, &bits);
    if (result != MVC_reset_OK && result != MVC_reset_STATE_MISMATCH) return result;
    if (!confirmations_valid(setup)) return MVC_reset_BAD_SETUP;
    /* Declared keys strictly ascend, so equality also refuses duplicates. */
    if (setting_count != setup->setting_count) {
        bits |= MVC_reset_STATE_SETTINGS;
    } else {
        for (i = 0; i < setup->setting_count; i++)
            if (settings[i].key != setup->settings[i].key
                    || settings[i].value != setup->settings[i].value)
                bits |= MVC_reset_STATE_SETTINGS;
    }
    *mismatch = bits;
    enter(session, bits ? MVC_reset_PHASE_INITIALIZE : MVC_reset_PHASE_RELEASE);
    return bits ? MVC_reset_STATE_MISMATCH : MVC_reset_OK;
}

static mvc_reset_result release_checked(mvc_reset_session *session, uint16_t token,
    const uint16_t held[2], uint32_t deferred_deliveries,
    const mvc_reset_manifest *manifest, const mvc_reset_residency *residency,
    uint8_t owner, uint16_t continuing)
{
    mvc_reset_plan_result plan;
    mvc_reset_result result;
    if (!held || !manifest || !residency) return MVC_reset_BAD_ARGUMENT;
    result = expect(session, MVC_reset_PHASE_RELEASE, token);
    if (result != MVC_reset_OK) return result;
    if (!input_valid(held)) return MVC_reset_BAD_INPUT;
    if (mvc_reset_setup_diff(&session->setup, &manifest->setup))
        return MVC_reset_SETUP_CHANGED;
    if (owner < 2u) {
        const unsigned horizontal = MVC_reset_KEY_LEFT | MVC_reset_KEY_RIGHT;
        const unsigned vertical = MVC_reset_KEY_UP | MVC_reset_KEY_DOWN;
        if (session->action != MVC_reset_ACTION_RESTART) return MVC_reset_BAD_PHASE;
        if ((continuing & ~(horizontal | vertical)) ||
            (continuing & horizontal) == horizontal ||
            (continuing & vertical) == vertical) return MVC_reset_BAD_INPUT;
        if (held[owner ^ 1u] || (held[owner] & ~(unsigned)continuing))
            return MVC_reset_WAITING;
    } else if (held[0] || held[1]) return MVC_reset_WAITING;
    if (deferred_deliveries) return MVC_reset_WAITING;
    result = mvc_reset_plan(manifest, residency, NULL, 0, &plan);
    if (result != MVC_reset_OK) return result;
    if (plan.missing) {
        enter(session, MVC_reset_PHASE_LOAD);
        return MVC_reset_RESOURCES_MISSING;
    }
    session->match_serial++;
    if (!session->match_serial) session->match_serial = 1;
    enter(session, MVC_reset_PHASE_PLAY);
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_release_match(mvc_reset_session *session, uint16_t token,
    const uint16_t held[2], uint32_t deferred_deliveries,
    const mvc_reset_manifest *manifest, const mvc_reset_residency *residency)
{
    return release_checked(session, token, held, deferred_deliveries, manifest, residency, 2, 0);
}

mvc_reset_result mvc_reset_release_loop(mvc_reset_session *session, uint16_t token,
    uint8_t owner_side, const uint16_t held[2], uint16_t continuing,
    uint32_t deferred_deliveries, const mvc_reset_manifest *manifest,
    const mvc_reset_residency *residency)
{
    if (owner_side > 1u) return MVC_reset_BAD_ARGUMENT;
    return release_checked(session, token, held, deferred_deliveries, manifest, residency,
                           owner_side, continuing);
}

mvc_reset_result mvc_reset_request_exit(mvc_reset_session *session, uint16_t token)
{
    if (!session) return MVC_reset_BAD_ARGUMENT;
    if (session->phase == MVC_reset_PHASE_CLOSED || session->phase == MVC_reset_PHASE_OFFER
            || session->phase >= MVC_reset_PHASE_EXIT)
        return MVC_reset_BAD_PHASE;
    if (session->token != token) return MVC_reset_STALE;
    session->action = MVC_reset_ACTION_EXIT;
    enter(session, MVC_reset_PHASE_EXIT);
    return MVC_reset_OK;
}

mvc_reset_result mvc_reset_complete_exit(mvc_reset_session *session, uint16_t token)
{
    mvc_reset_result result = expect(session, MVC_reset_PHASE_EXIT, token);
    if (result != MVC_reset_OK) return result;
    enter(session, MVC_reset_PHASE_CLOSED);
    return MVC_reset_OK;
}
