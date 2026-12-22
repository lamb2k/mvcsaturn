#include "home_secrets.h"

#define BIT(n) (UINT32_C(1) << (n))
#define BOTH 3u

_Static_assert(sizeof(MVC_secrets_config) + sizeof(MVC_secrets_build) <= 32u,
               "eligibility budget");
_Static_assert(sizeof(MVC_secrets_session) <= 64u, "session budget");

/* Arcade grid rows from configs/mvscur1.yaml, then the six secrets. */
static const uint8_t roster[MVC_secrets_ROSTER_COUNT] = {
    0x16, 0x12, 0x1a,
    0x1e, 0x14, 0x20,
    0x1c, 0x0e, 0x18,
    0x04, 0x0c, 0x06,
    0x0a, 0x02, 0x08,
    MVC_secrets_ROLL, MVC_secrets_VENOM2, MVC_secrets_ORANGE_HULK,
    MVC_secrets_GOLD_WAR_MACHINE, MVC_secrets_SHADOW_LADY, MVC_secrets_LILITH
};

static const char *const names[MVC_secrets_ROSTER_COUNT] = {
    "Chun-Li", "Ryu", "Zangief",
    "Morrigan", "Captain Commando", "Mega Man",
    "Strider Hiryu", "Spider-Man", "Jin",
    "Captain America", "Venom", "Hulk",
    "Gambit", "War Machine", "Wolverine",
    "Roll", "Venom2", "Orange Hulk",
    "Gold War Machine", "Shadow Lady", "Lilith"
};

/* Arcade cursor starts: Ryu, Captain Commando / Spider-Man, Venom. */
static const uint8_t default_start[MVC_secrets_PLAYERS][MVC_secrets_TEAM_SIZE] = {
    { 1, 4 }, { 7, 10 }
};

uint8_t mvc_secrets_index(uint8_t fighter)
{
    uint8_t i;
    for (i = 0; i < MVC_secrets_ROSTER_COUNT; i++)
        if (roster[i] == fighter)
            return i;
    return MVC_secrets_NO_INDEX;
}

uint8_t mvc_secrets_fighter(uint8_t index)
{
    if (index >= MVC_secrets_ROSTER_COUNT)
        return MVC_secrets_NO_FIGHTER;
    return roster[index];
}

const char *mvc_secrets_name(uint8_t fighter)
{
    uint8_t index = mvc_secrets_index(fighter);
    return index == MVC_secrets_NO_INDEX ? NULL : names[index];
}

int mvc_secrets_is_secret(uint8_t fighter)
{
    uint8_t index = mvc_secrets_index(fighter);
    return index != MVC_secrets_NO_INDEX && index >= MVC_secrets_REGULAR_COUNT;
}

void mvc_secrets_default_config(MVC_secrets_config *config)
{
    static const MVC_secrets_config empty = { { 0, 0, 0 }, 0, 0, 0, 0, 0 };
    if (!config)
        return;
    *config = empty;
    config->confirm_buttons = MVC_secrets_BUTTON1;
    config->random_buttons = MVC_secrets_BUTTON3;
    config->cancel_buttons = MVC_secrets_BUTTON4;
}

int mvc_secrets_check_config(const MVC_secrets_config *config)
{
    uint32_t confirm, cancel, choose;
    uint8_t mode;
    if (!config)
        return MVC_secrets_ERR_ARGUMENT;
    confirm = config->confirm_buttons;
    cancel = config->cancel_buttons;
    choose = config->random_buttons;
    if (!confirm || !cancel
            || ((confirm | cancel | choose) & ~(uint32_t)MVC_secrets_ATTACKS)
            || (confirm & cancel) || (confirm & choose) || (cancel & choose)
            || config->supported_modes >= BIT(MVC_secrets_MODE_COUNT)
            || config->allow_same_identity > 1u)
        return MVC_secrets_ERR_ARGUMENT;
    for (mode = 0; mode < MVC_secrets_MODE_COUNT; mode++)
        if (config->qualified[mode] & ~MVC_secrets_SECRET_MASK)
            return MVC_secrets_ERR_ARGUMENT;
    return MVC_secrets_OK;
}

int mvc_secrets_effective_option(const MVC_secrets_config *config,
                                 uint8_t option, uint8_t mode, uint8_t *effective)
{
    if (!effective || mvc_secrets_check_config(config) != MVC_secrets_OK
            || option > MVC_secrets_ALWAYS || mode >= MVC_secrets_MODE_COUNT)
        return MVC_secrets_ERR_ARGUMENT;
    /* With no qualified secret the direct grid would only hide the codes. */
    if (option == MVC_secrets_ALWAYS && (config->supported_modes & BIT(mode))
            && config->qualified[mode])
        *effective = MVC_secrets_ALWAYS;
    else
        *effective = MVC_secrets_ORIGINAL;
    return MVC_secrets_OK;
}

int mvc_secrets_eligible(const MVC_secrets_config *config, uint8_t option,
                         uint8_t mode, uint32_t *mask)
{
    uint8_t effective;
    int status;
    if (!mask)
        return MVC_secrets_ERR_ARGUMENT;
    status = mvc_secrets_effective_option(config, option, mode, &effective);
    if (status != MVC_secrets_OK)
        return status;
    *mask = MVC_secrets_REGULAR_MASK;
    if (effective == MVC_secrets_ALWAYS)
        *mask |= config->qualified[mode];
    return MVC_secrets_OK;
}

/* path: bit 0 side, bit 1 slot, bit 2 route, then the form number. */
static int path_proven(uint32_t build_id, const MVC_secrets_observation *rows,
                       size_t count, unsigned mode, uint8_t fighter, unsigned path)
{
    unsigned passed = 0;
    size_t i;
    for (i = 0; i < count; i++) {
        const MVC_secrets_observation *row = &rows[i];
        if (row->build_id != build_id || row->mode != mode || row->fighter != fighter)
            continue;
        if (row->failed || row->loaded != fighter)
            return 0;
        if ((row->side | ((unsigned)row->slot << 1) | ((unsigned)row->route << 2)
                | ((unsigned)row->form << 3)) == path)
            passed |= row->passed;
    }
    return passed == MVC_secrets_ALL_EVIDENCE;
}

int mvc_secrets_qualify(const MVC_secrets_build *build,
                        const MVC_secrets_observation *rows, size_t count,
                        uint32_t qualified[MVC_secrets_MODE_COUNT])
{
    unsigned mode, secret, path;
    size_t i;
    if (!qualified)
        return MVC_secrets_ERR_ARGUMENT;
    for (mode = 0; mode < MVC_secrets_MODE_COUNT; mode++)
        qualified[mode] = 0;
    if (!build || !build->build_id || (!rows && count))
        return MVC_secrets_ERR_ARGUMENT;
    for (i = 0; i < count; i++) {
        const MVC_secrets_observation *row = &rows[i];
        if (row->build_id != build->build_id)
            continue;
        if (row->mode >= MVC_secrets_MODE_COUNT || row->side >= MVC_secrets_PLAYERS
                || row->slot >= MVC_secrets_TEAM_SIZE || row->route > MVC_secrets_ALWAYS
                || row->form >= MVC_secrets_FORM_LIMIT
                || row->passed > MVC_secrets_ALL_EVIDENCE
                || row->failed > MVC_secrets_ALL_EVIDENCE
                || !mvc_secrets_is_secret(row->fighter))
            return MVC_secrets_ERR_ARGUMENT;
    }
    for (mode = 0; mode < MVC_secrets_MODE_COUNT; mode++)
        for (secret = 0; secret < MVC_secrets_SECRET_COUNT; secret++) {
            unsigned index = MVC_secrets_REGULAR_COUNT + secret;
            int proven = build->forms[secret] != 0;
            for (path = 0; proven && path < MVC_secrets_FORM_LIMIT * 8u; path++)
                if (build->forms[secret] & BIT(path >> 3))
                    proven = path_proven(build->build_id, rows, count, mode,
                                         roster[index], path);
            if (proven)
                qualified[mode] |= BIT(index);
        }
    return MVC_secrets_OK;
}

uint8_t mvc_secrets_random(uint32_t mask, uint32_t random_value)
{
    uint32_t count = 0, i;
    mask &= MVC_secrets_REGULAR_MASK | MVC_secrets_SECRET_MASK;
    for (i = 0; i < MVC_secrets_ROSTER_COUNT; i++)
        count += (mask >> i) & 1u;
    if (!count)
        return MVC_secrets_NO_FIGHTER;
    random_value %= count;
    for (i = 0; i < MVC_secrets_ROSTER_COUNT; i++)
        if (((mask >> i) & 1u) && random_value-- == 0)
            return roster[i];
    return MVC_secrets_NO_FIGHTER;
}

static void clear_teams(MVC_secrets_teams *teams)
{
    unsigned player, pick;
    for (player = 0; player < MVC_secrets_PLAYERS; player++)
        for (pick = 0; pick < MVC_secrets_TEAM_SIZE; pick++)
            teams->id[player][pick] = MVC_secrets_NO_FIGHTER;
}

static void next_generation(MVC_secrets_session *session)
{
    session->generation = (uint16_t)(session->generation + 1u);
    if (!session->generation)
        session->generation = 1;
}

static uint32_t available(const MVC_secrets_session *session, unsigned player)
{
    uint32_t mask = session->eligible;
    if (session->count[player] == 1 && !session->config.allow_same_identity)
        mask &= ~BIT(mvc_secrets_index(session->teams.id[player][0]));
    return mask;
}

/* The wanted cell, or the next available one in roster order. The mask always
   keeps at least 14 regulars, so the search ends. */
static void place_cursor(MVC_secrets_session *session, unsigned player, uint8_t wanted)
{
    uint32_t mask = available(session, player);
    unsigned i, cell = wanted;
    for (i = 0; i < MVC_secrets_ROSTER_COUNT; i++) {
        if (mask & BIT(cell))
            break;
        cell = (cell + 1u) % MVC_secrets_ROSTER_COUNT;
    }
    session->cursor[player] = (uint8_t)cell;
}

/* One edge moves to the next available cell in that row or column, wrapping.
   Vertical wins a diagonal. Opposite edges cancel. */
static uint8_t move_cursor(uint32_t mask, uint8_t cursor, uint16_t edges)
{
    unsigned row = cursor / MVC_secrets_COLUMNS, column = cursor % MVC_secrets_COLUMNS;
    unsigned vertical = edges & (MVC_secrets_UP | MVC_secrets_DOWN);
    unsigned horizontal = edges & (MVC_secrets_LEFT | MVC_secrets_RIGHT);
    unsigned dy = 0, dx = 0, i, cell;
    if (vertical == MVC_secrets_DOWN)
        dy = 1;
    else if (vertical == MVC_secrets_UP)
        dy = MVC_secrets_ROWS - 1u;
    else if (horizontal == MVC_secrets_RIGHT)
        dx = 1;
    else if (horizontal == MVC_secrets_LEFT)
        dx = MVC_secrets_COLUMNS - 1u;
    if (!dx && !dy)
        return cursor;
    for (i = 0; i < MVC_secrets_ROWS; i++) {
        row = (row + dy) % MVC_secrets_ROWS;
        column = (column + dx) % MVC_secrets_COLUMNS;
        cell = row * MVC_secrets_COLUMNS + column;
        if (mask & BIT(cell))
            return (uint8_t)cell;
    }
    return cursor;
}

/* A setup is well formed when its active picks are playable identities. */
static int setup_valid(const MVC_secrets_setup *setup)
{
    unsigned player, pick;
    if (!setup || setup->option > MVC_secrets_ALWAYS
            || setup->mode >= MVC_secrets_MODE_COUNT
            || !setup->active_mask || setup->active_mask > BOTH)
        return 0;
    for (player = 0; player < MVC_secrets_PLAYERS; player++)
        for (pick = 0; pick < MVC_secrets_TEAM_SIZE; pick++) {
            uint8_t id = setup->teams.id[player][pick];
            if (setup->active_mask & BIT(player)) {
                if (mvc_secrets_index(id) == MVC_secrets_NO_INDEX)
                    return 0;
            } else if (id != MVC_secrets_NO_FIGHTER) {
                return 0;
            }
        }
    return 1;
}

void mvc_secrets_init(MVC_secrets_session *session)
{
    static const MVC_secrets_session empty = { { { 0, 0, 0 }, 0, 0, 0, 0, 0 },
        0, 0, { 0, 0 }, 0, 0, 0, 0, 0, { 0, 0 }, { 0, 0 },
        { { 0, 0 }, { 0, 0 } }, { { { 0, 0 }, { 0, 0 } } } };
    if (!session)
        return;
    *session = empty;
    clear_teams(&session->teams);
}

int mvc_secrets_begin(MVC_secrets_session *session, const MVC_secrets_config *config,
                      uint8_t option, uint8_t mode, uint8_t active_mask,
                      const MVC_secrets_setup *previous)
{
    uint8_t effective;
    uint16_t generation;
    unsigned player, pick;
    int use_previous;
    MVC_secrets_session next;

    if (!session || !active_mask || active_mask > BOTH
            || mvc_secrets_effective_option(config, option, mode, &effective) != MVC_secrets_OK)
        return MVC_secrets_ERR_ARGUMENT;

    generation = session->generation;
    mvc_secrets_init(&next);
    next.generation = generation;
    next_generation(&next);
    next.config = *config;
    next.option = effective;
    next.mode = mode;
    next.active_mask = active_mask;
    (void)mvc_secrets_eligible(config, option, mode, &next.eligible);
    if (effective == MVC_secrets_ORIGINAL) {
        next.phase = MVC_secrets_ARCADE_SELECT;
        *session = next;
        return MVC_secrets_OK;
    }

    next.phase = MVC_secrets_PICKING;
    next.release_mask = BOTH;
    use_previous = setup_valid(previous);
    for (player = 0; player < MVC_secrets_PLAYERS; player++) {
        for (pick = 0; pick < MVC_secrets_TEAM_SIZE; pick++) {
            next.start[player][pick] = default_start[player][pick];
            if (use_previous && (previous->active_mask & BIT(player))) {
                uint8_t index = mvc_secrets_index(previous->teams.id[player][pick]);
                if (next.eligible & BIT(index))
                    next.start[player][pick] = index;
            }
        }
        place_cursor(&next, player, next.start[player][0]);
    }
    *session = next;
    return MVC_secrets_OK;
}

static uint8_t pick_fighter(MVC_secrets_session *session, unsigned player, uint8_t id)
{
    uint8_t index = mvc_secrets_index(id);
    if (index == MVC_secrets_NO_INDEX || !(available(session, player) & BIT(index)))
        return MVC_secrets_EVENT_NONE;
    session->teams.id[player][session->count[player]++] = id;
    if (session->count[player] < MVC_secrets_TEAM_SIZE)
        place_cursor(session, player, session->start[player][1]);
    return MVC_secrets_EVENT_PICK;
}

static void unpick(MVC_secrets_session *session, unsigned player)
{
    uint8_t *slot = &session->teams.id[player][--session->count[player]];
    uint8_t index = mvc_secrets_index(*slot);
    *slot = MVC_secrets_NO_FIGHTER;
    place_cursor(session, player, index);
}

static uint8_t step_player(MVC_secrets_session *session, unsigned player,
                           uint16_t edges, uint32_t random_value)
{
    uint8_t moved;
    if (edges & session->config.cancel_buttons) {
        if (!session->count[player])
            return MVC_secrets_EVENT_BACK;
        unpick(session, player);
        return MVC_secrets_EVENT_UNPICK;
    }
    if (session->count[player] == MVC_secrets_TEAM_SIZE)
        return MVC_secrets_EVENT_NONE;
    if (edges & session->config.confirm_buttons)
        return pick_fighter(session, player, roster[session->cursor[player]]);
    if (edges & session->config.random_buttons)
        return pick_fighter(session, player,
                            mvc_secrets_random(available(session, player), random_value));
    moved = move_cursor(available(session, player), session->cursor[player], edges);
    if (moved == session->cursor[player])
        return MVC_secrets_EVENT_NONE;
    session->cursor[player] = moved;
    return MVC_secrets_EVENT_MOVE;
}

int mvc_secrets_step(MVC_secrets_session *session,
                     const uint16_t held[MVC_secrets_PLAYERS],
                     const uint32_t random_value[MVC_secrets_PLAYERS],
                     MVC_secrets_output *output)
{
    unsigned player;
    int ready = 1;
    if (!session || !held || !random_value || !output
            || ((held[0] | held[1]) & ~MVC_secrets_INPUTS))
        return MVC_secrets_ERR_ARGUMENT;
    if (session->phase > MVC_secrets_COMMITTED)
        return MVC_secrets_ERR_STATE;

    output->load_request = 0;
    for (player = 0; player < MVC_secrets_PLAYERS; player++) {
        uint16_t edges = (uint16_t)(held[player] & ~(unsigned)session->previous[player]);
        session->previous[player] = held[player];
        output->event[player] = MVC_secrets_EVENT_NONE;
        if (session->release_mask & BIT(player)) {
            if (held[player])
                continue;
            session->release_mask = (uint8_t)(session->release_mask & ~BIT(player));
        }
        if (session->phase == MVC_secrets_PICKING && (session->active_mask & BIT(player)))
            output->event[player] = step_player(session, player, edges, random_value[player]);
    }

    /* Decide after both inputs, so a cancel beats the other side's last pick. */
    if (session->phase == MVC_secrets_PICKING) {
        for (player = 0; player < MVC_secrets_PLAYERS; player++)
            if ((session->active_mask & BIT(player))
                    && session->count[player] != MVC_secrets_TEAM_SIZE)
                ready = 0;
        if (ready) {
            session->phase = MVC_secrets_LOADING;
            next_generation(session);
            output->load_request = 1;
        }
    }

    for (player = 0; player < MVC_secrets_PLAYERS; player++) {
        output->hover[player] = MVC_secrets_NO_FIGHTER;
        if (session->phase == MVC_secrets_PICKING && (session->active_mask & BIT(player))
                && session->count[player] < MVC_secrets_TEAM_SIZE)
            output->hover[player] = roster[session->cursor[player]];
    }
    output->pass_mask = 0;
    if (session->phase != MVC_secrets_PICKING && session->phase != MVC_secrets_LOADING)
        output->pass_mask = (uint8_t)(BOTH & ~(unsigned)session->release_mask);
    output->generation = session->generation;
    output->teams = session->teams;
    return MVC_secrets_OK;
}

int mvc_secrets_loader_result(MVC_secrets_session *session, uint16_t generation,
                              const MVC_secrets_loaded *loaded)
{
    unsigned player, pick;
    int good = loaded != NULL;
    if (!session)
        return MVC_secrets_ERR_ARGUMENT;
    if (session->phase != MVC_secrets_LOADING || generation != session->generation)
        return MVC_secrets_ERR_STATE;
    for (player = 0; good && player < MVC_secrets_PLAYERS; player++) {
        if (!(session->active_mask & BIT(player)))
            continue;
        for (pick = 0; pick < MVC_secrets_TEAM_SIZE; pick++)
            if (loaded->teams.id[player][pick] != session->teams.id[player][pick]
                    || loaded->resources[player][pick] != MVC_secrets_ALL_RESOURCES)
                good = 0;
    }
    session->release_mask = BOTH;
    if (good) {
        session->phase = MVC_secrets_COMMITTED;
        return MVC_secrets_OK;
    }
    session->phase = MVC_secrets_PICKING;
    for (player = 0; player < MVC_secrets_PLAYERS; player++)
        if (session->active_mask & BIT(player))
            unpick(session, player);
    return MVC_secrets_ERR_RESOURCES;
}

int mvc_secrets_capture_original(MVC_secrets_session *session,
                                 const MVC_secrets_teams *teams)
{
    MVC_secrets_setup setup;
    unsigned player, pick;
    if (!session || !teams)
        return MVC_secrets_ERR_ARGUMENT;
    if (session->phase != MVC_secrets_ARCADE_SELECT)
        return MVC_secrets_ERR_STATE;
    clear_teams(&setup.teams);
    setup.option = session->option;
    setup.mode = session->mode;
    setup.active_mask = session->active_mask;
    for (player = 0; player < MVC_secrets_PLAYERS; player++)
        if (session->active_mask & BIT(player))
            for (pick = 0; pick < MVC_secrets_TEAM_SIZE; pick++)
                setup.teams.id[player][pick] = teams->id[player][pick];
    if (!setup_valid(&setup))
        return MVC_secrets_ERR_INELIGIBLE;
    session->teams = setup.teams;
    session->phase = MVC_secrets_COMMITTED;
    return MVC_secrets_OK;
}

int mvc_secrets_get_setup(const MVC_secrets_session *session, MVC_secrets_setup *setup)
{
    if (!session || !setup)
        return MVC_secrets_ERR_ARGUMENT;
    if (session->phase != MVC_secrets_COMMITTED)
        return MVC_secrets_ERR_STATE;
    setup->teams = session->teams;
    setup->option = session->option;
    setup->mode = session->mode;
    setup->active_mask = session->active_mask;
    return MVC_secrets_OK;
}

void mvc_secrets_end(MVC_secrets_session *session)
{
    if (!session)
        return;
    /* Keep a closing button away from the next screen until it is released. */
    if (session->phase == MVC_secrets_PICKING || session->phase == MVC_secrets_LOADING)
        session->release_mask = BOTH;
    session->phase = MVC_secrets_IDLE;
    session->option = MVC_secrets_ORIGINAL;
    session->eligible = 0;
    session->count[0] = session->count[1] = 0;
    clear_teams(&session->teams);
    next_generation(session);
}

int mvc_secrets_check_rematch(const MVC_secrets_config *config,
                              const MVC_secrets_setup *setup)
{
    uint32_t mask;
    uint8_t effective;
    unsigned player, pick;
    if (mvc_secrets_check_config(config) != MVC_secrets_OK || !setup_valid(setup))
        return MVC_secrets_ERR_ARGUMENT;
    /* A team the game itself accepted stays valid, secrets included. */
    if (setup->option == MVC_secrets_ORIGINAL)
        return MVC_secrets_OK;
    (void)mvc_secrets_effective_option(config, setup->option, setup->mode, &effective);
    if (effective != MVC_secrets_ALWAYS)
        return MVC_secrets_ERR_INELIGIBLE;
    mask = MVC_secrets_REGULAR_MASK | config->qualified[setup->mode];
    for (player = 0; player < MVC_secrets_PLAYERS; player++) {
        const uint8_t *team = setup->teams.id[player];
        if (!(setup->active_mask & BIT(player)))
            continue;
        if (team[0] == team[1] && !config->allow_same_identity)
            return MVC_secrets_ERR_INELIGIBLE;
        for (pick = 0; pick < MVC_secrets_TEAM_SIZE; pick++)
            if (!(mask & BIT(mvc_secrets_index(team[pick]))))
                return MVC_secrets_ERR_INELIGIBLE;
    }
    return MVC_secrets_OK;
}

/* CRC-16/CCITT-FALSE. */
static uint16_t checksum(const uint8_t *bytes, size_t length)
{
    uint32_t crc = 0xffffu;
    size_t i;
    unsigned bit;
    for (i = 0; i < length; i++) {
        crc ^= (uint32_t)bytes[i] << 8;
        for (bit = 0; bit < 8; bit++)
            crc = ((crc << 1) ^ ((crc & 0x8000u) ? 0x1021u : 0u)) & 0xffffu;
    }
    return (uint16_t)crc;
}

int mvc_secrets_option_from_byte(uint8_t byte, uint8_t *option)
{
    if (!option)
        return MVC_secrets_ERR_ARGUMENT;
    if (byte > MVC_secrets_ALWAYS) {
        *option = MVC_secrets_ORIGINAL;
        return MVC_secrets_ERR_CORRUPT;
    }
    *option = byte;
    return MVC_secrets_OK;
}

/* 'M' 'S' 'C', version, option, zero, CRC high, CRC low. */
int mvc_secrets_encode(uint8_t option, uint8_t *bytes, size_t capacity)
{
    uint16_t crc;
    if (!bytes || capacity < MVC_secrets_RECORD_BYTES || option > MVC_secrets_ALWAYS)
        return MVC_secrets_ERR_ARGUMENT;
    bytes[0] = 0x4d;
    bytes[1] = 0x53;
    bytes[2] = 0x43;
    bytes[3] = 1;
    bytes[4] = option;
    bytes[5] = 0;
    crc = checksum(bytes, 6);
    bytes[6] = (uint8_t)(crc >> 8);
    bytes[7] = (uint8_t)(crc & 0xffu);
    return MVC_secrets_OK;
}

int mvc_secrets_decode(const uint8_t *bytes, size_t length, uint8_t *option)
{
    uint16_t crc;
    if (!option)
        return MVC_secrets_ERR_ARGUMENT;
    *option = MVC_secrets_ORIGINAL;
    if (!bytes)
        return MVC_secrets_ERR_ARGUMENT;
    if (length != MVC_secrets_RECORD_BYTES)
        return MVC_secrets_ERR_CORRUPT;
    crc = checksum(bytes, 6);
    if (bytes[0] != 0x4d || bytes[1] != 0x53 || bytes[2] != 0x43 || bytes[3] != 1
            || bytes[5] || bytes[6] != (uint8_t)(crc >> 8)
            || bytes[7] != (uint8_t)(crc & 0xffu))
        return MVC_secrets_ERR_CORRUPT;
    return mvc_secrets_option_from_byte(bytes[4], option);
}

int mvc_secrets_load(const MVC_secrets_storage *storage, uint8_t *option)
{
    uint8_t bytes[MVC_secrets_RECORD_BYTES] = { 0 };
    size_t length = 0;
    int status;
    if (!option)
        return MVC_secrets_ERR_ARGUMENT;
    *option = MVC_secrets_ORIGINAL;
    if (!storage || !storage->read)
        return MVC_secrets_ERR_ARGUMENT;
    status = storage->read(storage->context, bytes, sizeof bytes, &length);
    if (status == MVC_secrets_ERR_MISSING)
        return status;
    if (status != MVC_secrets_OK)
        return MVC_secrets_ERR_STORAGE;
    return mvc_secrets_decode(bytes, length, option);
}

int mvc_secrets_save(const MVC_secrets_storage *storage, uint8_t option)
{
    uint8_t bytes[MVC_secrets_RECORD_BYTES];
    uint8_t saved;
    if (!storage || !storage->read || !storage->write
            || mvc_secrets_encode(option, bytes, sizeof bytes) != MVC_secrets_OK)
        return MVC_secrets_ERR_ARGUMENT;
    if (storage->write(storage->context, bytes, sizeof bytes) != MVC_secrets_OK)
        return MVC_secrets_ERR_STORAGE;
    if (mvc_secrets_load(storage, &saved) != MVC_secrets_OK || saved != option)
        return MVC_secrets_ERR_VERIFY;
    return MVC_secrets_OK;
}
