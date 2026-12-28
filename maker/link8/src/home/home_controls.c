/* HOME-04 saved controls and shortcuts. See home_controls.h and NOTES.md. */
#include "home_controls.h"

_Static_assert(sizeof(mvc_controls_state) <= 128u, "HOME-04 routing state budget");
_Static_assert(MVC_controls_RECORD_SIZE <= 256u, "HOME-04 payload budget");
_Static_assert(MVC_controls_RECORD_SIZE <= MVC_controls_RECORD_MAX, "record buffer");
_Static_assert(MVC_controls_RECORD_SIZE ==
                   8u + MVC_controls_PORTS * (1u + MVC_controls_BTN_COUNT) + 4u,
               "record layout");

#define HEADER_SIZE 8u
#define CRC_SIZE 4u
#define NO_SLOT 2u

static const uint16_t button_bits[MVC_controls_BTN_COUNT] = {
    MVC_controls_PAD_A, MVC_controls_PAD_B, MVC_controls_PAD_C, MVC_controls_PAD_X,
    MVC_controls_PAD_Y, MVC_controls_PAD_Z, MVC_controls_PAD_L, MVC_controls_PAD_R};

static const uint16_t action_masks[MVC_controls_ACT_COUNT] = {
    0u,
    MVC_controls_LP,
    MVC_controls_MP,
    MVC_controls_HP,
    MVC_controls_LK,
    MVC_controls_MK,
    MVC_controls_HK,
    MVC_controls_HP | MVC_controls_HK,
    MVC_controls_MP | MVC_controls_MK,
    MVC_controls_LP | MVC_controls_MP,
    MVC_controls_LP | MVC_controls_MP | MVC_controls_HP};

/* pad.c: X Y Z punches, A B C kicks. L is the coin button in credit play. */
static const mvc_controls_port default_port = {
    MVC_controls_PROFILE_CLASSIC,
    {MVC_controls_ACT_LK, MVC_controls_ACT_MK, MVC_controls_ACT_HK,
     MVC_controls_ACT_LP, MVC_controls_ACT_MP, MVC_controls_ACT_HP,
     MVC_controls_ACT_NONE, MVC_controls_ACT_NONE}};

static const uint8_t magic[4] = {0x4du, 0x56u, 0x43u, 0x43u}; /* MVCC */

static int is_attack(uint8_t action)
{
    return action >= MVC_controls_ACT_LP && action <= MVC_controls_ACT_HK;
}

/* Attacks never go on L, because credit play would make them unreachable. */
static int coin_conflict(uint8_t button, uint8_t action, uint8_t credit_play)
{
    if (button != MVC_controls_BTN_L || action == MVC_controls_ACT_NONE) return 0;
    return credit_play != 0u || is_attack(action);
}

static int same_port(const mvc_controls_port *a, const mvc_controls_port *b)
{
    unsigned i;
    if (a->profile != b->profile) return 0;
    for (i = 0u; i < MVC_controls_BTN_COUNT; i++)
        if (a->action[i] != b->action[i]) return 0;
    return 1;
}

static int same_settings(const mvc_controls_settings *a, const mvc_controls_settings *b)
{
    return same_port(&a->port[0], &b->port[0]) && same_port(&a->port[1], &b->port[1]);
}

/* ---- Settings ---- */

void mvc_controls_defaults(mvc_controls_settings *settings)
{
    if (settings == NULL) return;
    settings->port[0] = default_port;
    settings->port[1] = default_port;
}

mvc_controls_reason mvc_controls_restore_port(mvc_controls_settings *settings,
                                              uint8_t port)
{
    if (settings == NULL || port >= MVC_controls_PORTS) return MVC_controls_BAD_ARGUMENT;
    settings->port[port] = default_port;
    return MVC_controls_OK;
}

static mvc_controls_reason check_button(const mvc_controls_settings *settings,
                                        uint8_t port, uint8_t button)
{
    if (settings == NULL || port >= MVC_controls_PORTS) return MVC_controls_BAD_ARGUMENT;
    if (button == MVC_controls_BTN_START) return MVC_controls_START_FIXED;
    if (button > MVC_controls_BTN_START) return MVC_controls_BAD_ARGUMENT;
    return MVC_controls_OK;
}

mvc_controls_reason mvc_controls_assign(mvc_controls_settings *settings,
                                        uint8_t port, uint8_t button,
                                        uint8_t action, uint8_t credit_play,
                                        uint8_t *holder)
{
    uint8_t i;
    mvc_controls_reason reason = check_button(settings, port, button);
    if (holder != NULL) *holder = MVC_controls_NO_BUTTON;
    if (reason != MVC_controls_OK) return reason;
    if (action >= MVC_controls_ACT_COUNT) return MVC_controls_BAD_ACTION;
    if (coin_conflict(button, action, credit_play)) return MVC_controls_COIN_RESERVED;
    if (action != MVC_controls_ACT_NONE) {
        for (i = 0u; i < MVC_controls_BTN_COUNT; i++) {
            if (i != button && settings->port[port].action[i] == action) {
                if (holder != NULL) *holder = i;
                return MVC_controls_DUPLICATE;
            }
        }
    }
    settings->port[port].action[button] = action;
    return MVC_controls_OK;
}

mvc_controls_reason mvc_controls_swap(mvc_controls_settings *settings,
                                      uint8_t port, uint8_t first,
                                      uint8_t second, uint8_t credit_play)
{
    uint8_t a, b;
    mvc_controls_reason reason = check_button(settings, port, first);
    if (reason == MVC_controls_OK) reason = check_button(settings, port, second);
    if (reason != MVC_controls_OK) return reason;
    if (first == second) return MVC_controls_OK;
    a = settings->port[port].action[first];
    b = settings->port[port].action[second];
    if (coin_conflict(first, b, credit_play) || coin_conflict(second, a, credit_play))
        return MVC_controls_COIN_RESERVED;
    settings->port[port].action[first] = b;
    settings->port[port].action[second] = a;
    return MVC_controls_OK;
}

mvc_controls_reason mvc_controls_set_profile(mvc_controls_settings *settings,
                                             uint8_t port, uint8_t profile)
{
    if (settings == NULL || port >= MVC_controls_PORTS) return MVC_controls_BAD_ARGUMENT;
    if (profile == MVC_controls_PROFILE_MODERN) return MVC_controls_MODERN_UNAVAILABLE;
    if (profile != MVC_controls_PROFILE_CLASSIC) return MVC_controls_BAD_ARGUMENT;
    settings->port[port].profile = profile;
    return MVC_controls_OK;
}

mvc_controls_reason mvc_controls_validate(const mvc_controls_settings *settings)
{
    unsigned p, i, attacks;
    if (settings == NULL) return MVC_controls_BAD_ARGUMENT;
    for (p = 0u; p < MVC_controls_PORTS; p++) {
        const mvc_controls_port *port = &settings->port[p];
        unsigned seen = 0u;
        if (port->profile == MVC_controls_PROFILE_MODERN)
            return MVC_controls_MODERN_UNAVAILABLE;
        if (port->profile != MVC_controls_PROFILE_CLASSIC) return MVC_controls_BAD_ARGUMENT;
        attacks = 0u;
        for (i = 0u; i < MVC_controls_BTN_COUNT; i++) {
            uint8_t action = port->action[i];
            if (action >= MVC_controls_ACT_COUNT) return MVC_controls_BAD_ACTION;
            if (coin_conflict((uint8_t)i, action, 0u)) return MVC_controls_COIN_RESERVED;
            if (action == MVC_controls_ACT_NONE) continue;
            if ((seen & (1u << action)) != 0u) return MVC_controls_DUPLICATE;
            seen |= 1u << action;
            if (is_attack(action)) attacks++;
        }
        if (attacks != 6u) return MVC_controls_MISSING_ATTACK;
    }
    return MVC_controls_OK;
}

/* ---- Resolution shared by gameplay, prompts and the button test ---- */

static uint8_t effective(const mvc_controls_port *port, unsigned button,
                         uint8_t credit_play)
{
    if (button == MVC_controls_BTN_L && credit_play != 0u)
        return (uint8_t)MVC_controls_ACT_COIN;
    return port->action[button];
}

uint16_t mvc_controls_action_mask(uint8_t action)
{
    if (action >= MVC_controls_ACT_COUNT) return 0u;
    return action_masks[action];
}

/* pad is active high. Every held binding contributes. Shortcuts add to single
   buttons and never remove them, so no release edge is invented. */
static uint16_t resolve(const mvc_controls_port *port, uint16_t pad,
                        uint8_t credit_play, uint8_t *coin)
{
    unsigned i, logical = 0u;
    *coin = 0u;
    if ((pad & MVC_controls_PAD_RIGHT) != 0u) logical |= MVC_controls_RIGHT;
    if ((pad & MVC_controls_PAD_LEFT) != 0u) logical |= MVC_controls_LEFT;
    if ((pad & MVC_controls_PAD_DOWN) != 0u) logical |= MVC_controls_DOWN;
    if ((pad & MVC_controls_PAD_UP) != 0u) logical |= MVC_controls_UP;
    for (i = 0u; i < MVC_controls_BTN_COUNT; i++) {
        uint8_t action;
        if ((pad & button_bits[i]) == 0u) continue;
        action = effective(port, i, credit_play);
        if (action == MVC_controls_ACT_COIN) *coin = 1u;
        else logical |= mvc_controls_action_mask(action);
    }
    return (uint16_t)logical;
}

uint8_t mvc_controls_effective_action(const mvc_controls_settings *settings,
                                      uint8_t port, uint8_t button,
                                      uint8_t credit_play)
{
    if (check_button(settings, port, button) != MVC_controls_OK)
        return (uint8_t)MVC_controls_ACT_NONE;
    return effective(&settings->port[port], button, credit_play);
}

uint8_t mvc_controls_button_for_action(const mvc_controls_settings *settings,
                                       uint8_t port, uint8_t action,
                                       uint8_t credit_play)
{
    uint8_t i;
    if (settings == NULL || port >= MVC_controls_PORTS ||
        action == MVC_controls_ACT_NONE)
        return MVC_controls_NO_BUTTON;
    for (i = 0u; i < MVC_controls_BTN_COUNT; i++)
        if (effective(&settings->port[port], i, credit_play) == action) return i;
    return MVC_controls_NO_BUTTON;
}

static uint16_t pad_held(uint16_t raw)
{
    return (uint16_t)(~(unsigned)raw & MVC_controls_PAD_ALL);
}

mvc_controls_reason mvc_controls_button_test(const mvc_controls_settings *settings,
                                             uint8_t port, uint16_t raw,
                                             uint8_t credit_play,
                                             mvc_controls_test_view *view)
{
    unsigned i, buttons = 0u;
    uint16_t held = pad_held(raw);
    if (settings == NULL || view == NULL || port >= MVC_controls_PORTS)
        return MVC_controls_BAD_ARGUMENT;
    for (i = 0u; i < MVC_controls_BTN_COUNT; i++)
        if ((held & button_bits[i]) != 0u) buttons |= 1u << i;
    view->buttons = (uint16_t)buttons;
    view->start = (uint8_t)((held & MVC_controls_PAD_START) != 0u ? 1u : 0u);
    view->logical = resolve(&settings->port[port], held, credit_play, &view->coin);
    return MVC_controls_OK;
}

const char *mvc_controls_button_text(uint8_t button)
{
    static const char *const names[MVC_controls_BTN_COUNT + 1] = {
        "A", "B", "C", "X", "Y", "Z", "L", "R", "Start"};
    return button <= MVC_controls_BTN_START ? names[button] : "Unassigned";
}

const char *mvc_controls_action_text(uint8_t action)
{
    static const char *const names[MVC_controls_ACT_COUNT] = {
        "None", "LP", "MP", "HP", "LK", "MK", "HK",
        "Tag (HP+HK)", "Partner (MP+MK)", "LP+MP", "LP+MP+HP"};
    if (action == MVC_controls_ACT_COIN) return "Coin";
    return action < MVC_controls_ACT_COUNT ? names[action] : "Unknown";
}

const char *mvc_controls_reason_text(mvc_controls_reason reason)
{
    switch (reason) {
    case MVC_controls_OK: return "OK";
    case MVC_controls_BAD_ARGUMENT: return "Invalid selection";
    case MVC_controls_BAD_ACTION: return "That action cannot be assigned";
    case MVC_controls_START_FIXED: return "Start cannot be reassigned";
    case MVC_controls_COIN_RESERVED: return "L is reserved for coins";
    case MVC_controls_DUPLICATE: return "Already on another button";
    case MVC_controls_MISSING_ATTACK: return "All six attacks need a button";
    case MVC_controls_MODERN_UNAVAILABLE: return "Modern is not available yet";
    case MVC_controls_SIDE_TAKEN: return "Both pads cannot control one side";
    default: return "Unknown";
    }
}

/* ---- Routing ---- */

mvc_controls_reason mvc_controls_init(mvc_controls_state *state,
                                      const mvc_controls_settings *settings)
{
    static const mvc_controls_state empty = {0};
    mvc_controls_reason reason;
    if (state == NULL) return MVC_controls_BAD_ARGUMENT;
    reason = mvc_controls_validate(settings);
    *state = empty;
    if (reason == MVC_controls_OK) state->active = *settings;
    else mvc_controls_defaults(&state->active);
    state->route[0] = 0u;
    state->route[1] = 1u;
    return reason;
}

static void block(mvc_controls_state *state, unsigned port, unsigned bits)
{
    state->blocked[port] =
        (uint16_t)(state->blocked[port] | (state->pad_prev[port] & bits));
}

mvc_controls_reason mvc_controls_activate(mvc_controls_state *state,
                                          const mvc_controls_settings *settings)
{
    unsigned p;
    mvc_controls_reason reason;
    if (state == NULL) return MVC_controls_BAD_ARGUMENT;
    reason = mvc_controls_validate(settings);
    if (reason != MVC_controls_OK) return reason;
    for (p = 0u; p < MVC_controls_PORTS; p++) {
        if (same_port(&state->active.port[p], &settings->port[p])) continue;
        state->active.port[p] = settings->port[p];
        block(state, p, MVC_controls_PAD_ALL);
    }
    return MVC_controls_OK;
}

mvc_controls_reason mvc_controls_set_route(mvc_controls_state *state,
                                           uint8_t port0_side, uint8_t port1_side)
{
    unsigned p;
    uint8_t next[MVC_controls_PORTS];
    if (state == NULL) return MVC_controls_BAD_ARGUMENT;
    next[0] = port0_side;
    next[1] = port1_side;
    for (p = 0u; p < MVC_controls_PORTS; p++)
        if (next[p] > 1u && next[p] != MVC_controls_NO_SIDE)
            return MVC_controls_BAD_ARGUMENT;
    if (next[0] == next[1] && next[0] != MVC_controls_NO_SIDE)
        return MVC_controls_SIDE_TAKEN;
    for (p = 0u; p < MVC_controls_PORTS; p++) {
        if (state->route[p] == next[p]) continue;
        state->route[p] = next[p];
        block(state, p, MVC_controls_PAD_ALL);
    }
    return MVC_controls_OK;
}

void mvc_controls_step(mvc_controls_state *state, const mvc_controls_input *input,
                       mvc_controls_output *output)
{
    static const mvc_controls_output empty = {0};
    unsigned p, s, start = 0u, coin = 0u, routed = 0u, pause = 0u;
    uint8_t credit, mode;
    if (output != NULL) *output = empty;
    if (state == NULL || input == NULL || output == NULL) return;

    credit = (uint8_t)(input->credit_play != 0u ? 1u : 0u);
    mode = input->start_mode;
    if (mode > MVC_controls_START_PAUSE) mode = MVC_controls_START_IGNORE;
    /* A held button must not turn into another command when its meaning changes. */
    for (p = 0u; p < MVC_controls_PORTS; p++) {
        if (state->start_mode != mode) block(state, p, MVC_controls_PAD_START);
        if (state->credit_play != credit) block(state, p, MVC_controls_PAD_L);
    }
    state->start_mode = mode;
    state->credit_play = credit;

    for (p = 0u; p < MVC_controls_PORTS; p++) {
        uint16_t held = 0u, live, fresh, logical;
        uint8_t port_coin, side = state->route[p];
        if ((input->connected & (1u << p)) != 0u) held = pad_held(input->raw[p]);
        fresh = (uint16_t)(held & ~(unsigned)state->pad_prev[p]);
        state->pad_prev[p] = held;
        if (input->menu_active != 0u) {
            output->menu_held[p] = held;
            output->menu_pressed[p] = fresh;
            state->blocked[p] = held; /* released before it can reach the game */
            continue;
        }
        state->blocked[p] = (uint16_t)(state->blocked[p] & held);
        live = (uint16_t)(held & ~(unsigned)state->blocked[p]);
        if (mode == MVC_controls_START_PAUSE &&
            (live & fresh & MVC_controls_PAD_START) != 0u)
            pause |= 1u << p;
        if (side >= MVC_controls_PORTS) continue;
        logical = resolve(&state->active.port[p], live, credit, &port_coin);
        output->held[side] = logical;
        routed |= 1u << side;
        if (port_coin != 0u) coin |= 1u << side;
        if (mode == MVC_controls_START_JOIN && (live & MVC_controls_PAD_START) != 0u)
            start |= 1u << side;
    }
    /* Keep the last delivered sample so the first one after a menu has true edges. */
    if (input->menu_active != 0u) return;

    for (s = 0u; s < MVC_controls_PORTS; s++) {
        unsigned now = output->held[s], before = state->side_prev[s];
        output->pressed[s] = (uint16_t)(now & ~before);
        output->released[s] = (uint16_t)(before & ~now);
        state->side_prev[s] = (uint16_t)now;
    }
    output->deliver = 1u;
    output->routed_sides = (uint8_t)routed;
    output->pause_request = (uint8_t)pause;
    output->start_held = (uint8_t)start;
    output->start_pressed = (uint8_t)(start & ~(unsigned)state->start_prev);
    output->coin_held = (uint8_t)coin;
    output->coin_pressed = (uint8_t)(coin & ~(unsigned)state->coin_prev);
    state->start_prev = (uint8_t)start;
    state->coin_prev = (uint8_t)coin;
}

/* Bit positions: configs/mvscur1.yaml inputs. P2 button 6 is on IN2. */
int mvc_controls_to_cps2(const mvc_controls_output *output,
                         mvc_controls_cps2_words *words)
{
    unsigned p1, p2, in0, in1, in2;
    if (output == NULL || words == NULL || output->deliver == 0u) return 0;
    p1 = output->held[0];
    p2 = output->held[1];
    in0 = (p1 & 0x7fu) | ((p2 & 0x7fu) << 8);
    in1 = ((p1 >> 7) & 7u) | (((p2 >> 7) & 3u) << 4);
    in2 = ((output->start_held & 3u) << 8) | ((output->coin_held & 3u) << 12);
    if ((p2 & MVC_controls_HK) != 0u) in2 |= 0x4000u;
    words->in0 = (uint16_t)(~in0 & 0xffffu);
    words->in1 = (uint16_t)(~in1 & 0xffffu);
    words->in2 = (uint16_t)(~in2 & 0xffffu);
    return 1;
}

/* ---- Saved record, big endian, byte addressed ----
   0 magic[4]  4 version  5 total length  6 generation[2]
   8 port 0: profile, action[8]   17 port 1: same   26 CRC-32 of bytes 0..25
   Later versions keep bytes 0..7 and a trailing CRC so this build can tell a
   newer record from a damaged one. */

uint32_t mvc_controls_crc32(const uint8_t *data, size_t size)
{
    uint32_t crc = 0xffffffffu;
    size_t i;
    unsigned bit;
    if (data == NULL) return 0u;
    for (i = 0u; i < size; i++) {
        crc ^= data[i];
        for (bit = 0u; bit < 8u; bit++)
            crc = (crc & 1u) != 0u ? (crc >> 1) ^ 0xedb88320u : crc >> 1;
    }
    return crc ^ 0xffffffffu;
}

size_t mvc_controls_encode(const mvc_controls_settings *settings,
                           uint16_t generation, uint8_t *data, size_t capacity)
{
    size_t at = HEADER_SIZE;
    unsigned p, i;
    uint32_t crc;
    if (data == NULL || capacity < MVC_controls_RECORD_SIZE ||
        mvc_controls_validate(settings) != MVC_controls_OK)
        return 0u;
    for (i = 0u; i < 4u; i++) data[i] = magic[i];
    data[4] = (uint8_t)MVC_controls_RECORD_VERSION;
    data[5] = (uint8_t)MVC_controls_RECORD_SIZE;
    data[6] = (uint8_t)(generation >> 8);
    data[7] = (uint8_t)(generation & 0xffu);
    for (p = 0u; p < MVC_controls_PORTS; p++) {
        data[at++] = settings->port[p].profile;
        for (i = 0u; i < MVC_controls_BTN_COUNT; i++)
            data[at++] = settings->port[p].action[i];
    }
    crc = mvc_controls_crc32(data, at);
    for (i = 0u; i < CRC_SIZE; i++)
        data[at++] = (uint8_t)((crc >> (24u - 8u * i)) & 0xffu);
    return at;
}

mvc_controls_store_status mvc_controls_decode(const uint8_t *data, size_t size,
                                              mvc_controls_settings *settings,
                                              uint16_t *generation)
{
    mvc_controls_settings loaded;
    uint32_t crc = 0u;
    size_t at = HEADER_SIZE;
    unsigned p, i;
    if (data == NULL || settings == NULL || generation == NULL)
        return MVC_controls_STORE_INVALID;
    if (size < HEADER_SIZE + CRC_SIZE || data[5] != size)
        return MVC_controls_STORE_CORRUPT;
    for (i = 0u; i < 4u; i++)
        if (data[i] != magic[i]) return MVC_controls_STORE_CORRUPT;
    for (i = 0u; i < CRC_SIZE; i++) crc = (crc << 8) | data[size - CRC_SIZE + i];
    if (crc != mvc_controls_crc32(data, size - CRC_SIZE))
        return MVC_controls_STORE_CORRUPT;
    if (data[4] > MVC_controls_RECORD_VERSION) return MVC_controls_STORE_NEWER;
    if (data[4] != MVC_controls_RECORD_VERSION || size != MVC_controls_RECORD_SIZE)
        return MVC_controls_STORE_CORRUPT;
    for (p = 0u; p < MVC_controls_PORTS; p++) {
        loaded.port[p].profile = data[at++];
        for (i = 0u; i < MVC_controls_BTN_COUNT; i++)
            loaded.port[p].action[i] = data[at++];
    }
    if (mvc_controls_validate(&loaded) != MVC_controls_OK)
        return MVC_controls_STORE_CORRUPT;
    *settings = loaded;
    *generation = (uint16_t)(((unsigned)data[6] << 8) | data[7]);
    return MVC_controls_STORE_OK;
}

typedef struct {
    mvc_controls_store_status status[2];
    uint16_t generation; /* of best */
    uint8_t best;        /* slot, or NO_SLOT */
    mvc_controls_settings settings; /* of best */
} survey;

static int newer_generation(uint16_t a, uint16_t b)
{
    unsigned ahead = ((unsigned)a - (unsigned)b) & 0xffffu;
    return ahead != 0u && ahead < 0x8000u;
}

static void survey_slots(const mvc_controls_storage *storage, survey *found)
{
    uint8_t data[MVC_controls_RECORD_MAX];
    mvc_controls_settings settings;
    uint16_t generation = 0u;
    uint8_t slot;
    found->best = NO_SLOT;
    found->generation = 0u;
    mvc_controls_defaults(&found->settings);
    for (slot = 0u; slot < 2u; slot++) {
        size_t size = 0u;
        mvc_controls_io_result io =
            storage->read(storage->user, slot, data, sizeof(data), &size);
        if (io == MVC_controls_IO_MISSING) {
            found->status[slot] = MVC_controls_STORE_MISSING;
            continue;
        }
        if (io != MVC_controls_IO_OK) {
            found->status[slot] = MVC_controls_STORE_READ_FAILED;
            continue;
        }
        if (size > sizeof(data)) { /* cannot be checked here, so protect it */
            found->status[slot] = MVC_controls_STORE_NEWER;
            continue;
        }
        found->status[slot] = mvc_controls_decode(data, size, &settings, &generation);
        if (found->status[slot] != MVC_controls_STORE_OK) continue;
        /* Equal or half a cycle apart: neither is newer. Harmless if identical. */
        if (found->best != NO_SLOT &&
            (((unsigned)generation - (unsigned)found->generation) & 0x7fffu) == 0u &&
            !same_settings(&settings, &found->settings)) {
            found->status[slot] = MVC_controls_STORE_AMBIGUOUS;
            continue;
        }
        if (found->best == NO_SLOT || newer_generation(generation, found->generation)) {
            found->best = slot;
            found->generation = generation;
            found->settings = settings;
        }
    }
}

static int either(const survey *found, mvc_controls_store_status status)
{
    return found->status[0] == status || found->status[1] == status;
}

mvc_controls_store_status mvc_controls_load(const mvc_controls_storage *storage,
                                            mvc_controls_settings *settings)
{
    survey found;
    if (settings == NULL) return MVC_controls_STORE_INVALID;
    mvc_controls_defaults(settings);
    if (storage == NULL || storage->read == NULL) return MVC_controls_STORE_INVALID;
    survey_slots(storage, &found);
    if (either(&found, MVC_controls_STORE_AMBIGUOUS)) return MVC_controls_STORE_AMBIGUOUS;
    *settings = found.settings;
    if (either(&found, MVC_controls_STORE_NEWER)) return MVC_controls_STORE_NEWER;
    if (found.best != NO_SLOT) {
        if (either(&found, MVC_controls_STORE_CORRUPT) ||
            either(&found, MVC_controls_STORE_READ_FAILED))
            return MVC_controls_STORE_RECOVERED;
        return MVC_controls_STORE_OK;
    }
    if (either(&found, MVC_controls_STORE_READ_FAILED))
        return MVC_controls_STORE_READ_FAILED;
    if (either(&found, MVC_controls_STORE_CORRUPT)) return MVC_controls_STORE_CORRUPT;
    return MVC_controls_STORE_MISSING;
}

mvc_controls_store_status mvc_controls_save(const mvc_controls_storage *storage,
                                            const mvc_controls_settings *settings,
                                            uint8_t replace_newer)
{
    survey found;
    uint8_t record[MVC_controls_RECORD_SIZE], check[MVC_controls_RECORD_SIZE];
    uint8_t target;
    size_t size, got = 0u, i;
    int has_newer, ambiguous;
    mvc_controls_io_result io;
    if (storage == NULL || storage->read == NULL || storage->write == NULL ||
        mvc_controls_validate(settings) != MVC_controls_OK)
        return MVC_controls_STORE_INVALID;
    survey_slots(storage, &found);
    /* An unreadable slot may hold the newest copy, so there is no safe target. */
    if (either(&found, MVC_controls_STORE_READ_FAILED))
        return MVC_controls_STORE_READ_FAILED;
    has_newer = either(&found, MVC_controls_STORE_NEWER);
    if (has_newer && replace_newer == 0u) return MVC_controls_STORE_NEWER;
    ambiguous = either(&found, MVC_controls_STORE_AMBIGUOUS);
    if (ambiguous && replace_newer == 0u) return MVC_controls_STORE_AMBIGUOUS;
    if (!has_newer && !ambiguous && found.best != NO_SLOT &&
        same_settings(&found.settings, settings))
        return MVC_controls_STORE_UNCHANGED;

    /* An agreed ambiguous save replaces slot 1 and is numbered after slot 0, so
       the pair is ordered again and slot 0 survives an interrupted write. */
    if (found.best != NO_SLOT) target = (uint8_t)(1u - found.best);
    else target = (uint8_t)(found.status[0] == MVC_controls_STORE_NEWER ? 0u
                            : found.status[1] == MVC_controls_STORE_NEWER ? 1u : 0u);
    size = mvc_controls_encode(settings, (uint16_t)(found.generation + 1u), record,
                               sizeof(record));
    if (size == 0u) return MVC_controls_STORE_INVALID;
    io = storage->write(storage->user, target, record, size);
    if (io == MVC_controls_IO_FULL) return MVC_controls_STORE_FULL;
    if (io != MVC_controls_IO_OK) return MVC_controls_STORE_WRITE_FAILED;
    io = storage->read(storage->user, target, check, sizeof(check), &got);
    if (io != MVC_controls_IO_OK || got != size) return MVC_controls_STORE_VERIFY_FAILED;
    for (i = 0u; i < size; i++)
        if (check[i] != record[i]) return MVC_controls_STORE_VERIFY_FAILED;
    return MVC_controls_STORE_SAVED;
}

const char *mvc_controls_store_text(mvc_controls_store_status status)
{
    switch (status) {
    case MVC_controls_STORE_OK: return "Controls loaded";
    case MVC_controls_STORE_MISSING: return "No saved controls. Using defaults";
    case MVC_controls_STORE_RECOVERED: return "Loaded the last good controls";
    case MVC_controls_STORE_CORRUPT: return "Saved controls damaged. Using defaults";
    case MVC_controls_STORE_NEWER: return "Save is from a newer version";
    case MVC_controls_STORE_READ_FAILED: return "Could not read saved controls";
    case MVC_controls_STORE_SAVED: return "Controls saved";
    case MVC_controls_STORE_UNCHANGED: return "Controls already saved";
    case MVC_controls_STORE_FULL: return "Not saved. Backup memory is full";
    case MVC_controls_STORE_WRITE_FAILED: return "Not saved. Write failed";
    case MVC_controls_STORE_VERIFY_FAILED: return "Not saved. Check failed";
    case MVC_controls_STORE_INVALID: return "Controls are not valid";
    case MVC_controls_STORE_AMBIGUOUS: return "Two saved copies conflict. Both kept";
    default: return "Unknown";
    }
}
