/* HOME-05 safe pause and contextual move lists. See home_pause.h. */
#include "home_pause.h"

#define BASE_ITEMS ((1u << MVC_PAUSE_ITEM_RESUME) | (1u << MVC_PAUSE_ITEM_MOVES) | \
                    (1u << MVC_PAUSE_ITEM_CONTROLS))
#define ALL_ITEMS ((1u << MVC_PAUSE_ITEM_COUNT) - 1u)
#define MENU_BACK (MVC_PAUSE_MENU_START | MVC_PAUSE_MENU_CANCEL)
#define BODY_ROWS (MVC_PAUSE_TEXT_ROWS - 2u)

_Static_assert(MVC_PAUSE_TEXT_ROWS * MVC_PAUSE_TEXT_ROW_BYTES <= 4608u,
               "HOME-05 text VRAM target");
_Static_assert(MVC_PAUSE_TEXT_ROWS <= 6u, "HOME-05 command target");
_Static_assert(MVC_PAUSE_MOVES_PER_PAGE * 2u == BODY_ROWS, "two rows per move");
_Static_assert(sizeof(MVC_pause_state) <= 32u, "pause state size");

/* ---- Pause state ---- */

static uint8_t count_items(uint8_t items)
{
    uint8_t n = 0;
    while (items) {
        n = (uint8_t)(n + (items & 1u));
        items = (uint8_t)(items >> 1);
    }
    return n;
}

static int state_ok(const MVC_pause_state *s)
{
    if (!s || (s->items & BASE_ITEMS) != BASE_ITEMS || (s->items & ~ALL_ITEMS) != 0u)
        return 0;
    if (s->screen >= MVC_PAUSE_SCREEN_COUNT || s->index >= count_items(s->items))
        return 0;
    if (s->page != 0u && s->page >= s->pages)
        return 0;
    return s->screen == MVC_PAUSE_SCREEN_GAME ? s->owner == MVC_PAUSE_NO_OWNER
                                             : s->owner < 2u;
}

uint8_t mvc_pause_item_count(const MVC_pause_state *state)
{
    if (!state_ok(state))
        return 0;
    return count_items(state->items);
}

MVC_pause_item mvc_pause_item_at(const MVC_pause_state *state, uint8_t index)
{
    unsigned item;
    if (!state_ok(state))
        return MVC_PAUSE_ITEM_NONE;
    for (item = 0; item < MVC_PAUSE_ITEM_COUNT; item++) {
        if (state->items & (1u << item)) {
            if (index == 0u)
                return (MVC_pause_item)item;
            index--;
        }
    }
    return MVC_PAUSE_ITEM_NONE;
}

MVC_pause_status mvc_pause_init(MVC_pause_state *state, uint8_t capabilities,
                                const uint16_t held[2])
{
    static const MVC_pause_state zero = {{0, 0}, {0, 0}, 0, 0, 0, 0, 0, 0, 0, 0, {0, 0}};
    uint16_t first = 0, second = 0;
    if (!state || (capabilities & ~MVC_PAUSE_CAP_MASK) != 0u)
        return MVC_PAUSE_ERR_ARGUMENT;
    if (held) {
        first = held[0];
        second = held[1];
        if (((first | second) & ~MVC_PAUSE_MENU_MASK) != 0u)
            return MVC_PAUSE_ERR_ARGUMENT;
    }
    *state = zero;
    state->previous[0] = first;
    state->previous[1] = second;
    state->items = (uint8_t)(BASE_ITEMS |
        ((unsigned)capabilities << MVC_PAUSE_ITEM_PRACTICE));
    state->owner = MVC_PAUSE_NO_OWNER;
    return MVC_PAUSE_OK;
}

/* Opposite directions pressed together cancel out. */
static uint8_t wrap_step(uint8_t value, uint8_t count, int forward, int back)
{
    if (count == 0u || (forward != 0) == (back != 0))
        return value;
    if (forward)
        return (uint8_t)(value + 1u >= count ? 0u : value + 1u);
    return (uint8_t)(value == 0u ? count - 1u : value - 1u);
}

static void deliver(MVC_pause_decision *d, uint16_t p1, uint16_t p2)
{
    d->game[0] = p1;
    d->game[1] = p2;
    d->deliver = 1;
}

static void close_subscreen(MVC_pause_state *s)
{
    s->screen = MVC_PAUSE_SCREEN_MENU;
    s->page = 0;
    s->pages = 0;
}

static uint8_t accept_item(MVC_pause_state *s)
{
    switch (mvc_pause_item_at(s, s->index)) {
    case MVC_PAUSE_ITEM_RESUME:
        s->screen = MVC_PAUSE_SCREEN_RELEASE;
        return MVC_PAUSE_INTENT_NONE;
    case MVC_PAUSE_ITEM_MOVES:
        s->screen = MVC_PAUSE_SCREEN_MOVES;
        s->page = 0;
        s->pages = 0;
        s->serial = (uint16_t)(s->serial + 1u);
        return MVC_PAUSE_INTENT_LOAD_MOVES;
    case MVC_PAUSE_ITEM_CONTROLS:
        s->screen = MVC_PAUSE_SCREEN_CONTROLS;
        return MVC_PAUSE_INTENT_NONE;
    case MVC_PAUSE_ITEM_PRACTICE:
        s->screen = MVC_PAUSE_SCREEN_PRACTICE;
        return MVC_PAUSE_INTENT_OPEN_PRACTICE;
    default:
        s->screen = MVC_PAUSE_SCREEN_CONFIRM;
        return MVC_PAUSE_INTENT_NONE;
    }
}

static uint8_t navigation(const MVC_pause_state *s)
{
    switch (mvc_pause_item_at(s, s->index)) {
    case MVC_PAUSE_ITEM_RESTART:          return MVC_PAUSE_INTENT_RESTART;
    case MVC_PAUSE_ITEM_CHARACTER_SELECT: return MVC_PAUSE_INTENT_CHARACTER_SELECT;
    case MVC_PAUSE_ITEM_MAIN_MENU:        return MVC_PAUSE_INTENT_MAIN_MENU;
    default:                              return MVC_PAUSE_INTENT_NONE;
    }
}

static void poll_game(MVC_pause_state *s, const MVC_pause_input *in,
                      const uint16_t edge[2], MVC_pause_decision *d)
{
    unsigned i;
    for (i = 0; i < 2u; i++) {
        if (!(edge[i] & MVC_PAUSE_MENU_START))
            continue;
        if (in->openers & (1u << i)) {
            if (s->owner == MVC_PAUSE_NO_OWNER)   /* P1 wins a tie */
                s->owner = (uint8_t)i;
        } else {
            d->unclaimed_start = (uint8_t)(d->unclaimed_start | (1u << i));
        }
    }
    if (s->owner != MVC_PAUSE_NO_OWNER) {
        s->screen = MVC_PAUSE_SCREEN_PENDING;
        d->unclaimed_start = 0;   /* opening a pause consumes every Start press */
        for (i = 0; s->through && i < 2u; i++)
            s->mask[i] = (uint16_t)(s->last_game[i] & in->pad[i].game & MVC_PAUSE_GAME_ATTACKS);
        return;
    }
    for (i = 0; i < 2u; i++) {
        s->mask[i] &= in->pad[i].game;   /* a release ends the block */
        s->last_game[i] = (uint16_t)(in->pad[i].game & ~(unsigned)s->mask[i]);
    }
    deliver(d, s->last_game[0], s->last_game[1]);
}

static void poll_paused(MVC_pause_state *s, const MVC_pause_input *in,
                        uint16_t edge, MVC_pause_decision *d)
{
    switch (s->screen) {
    case MVC_PAUSE_SCREEN_PENDING:
        if (in->safe) {
            s->screen = MVC_PAUSE_SCREEN_MENU;
            s->index = 0;
            d->intent = MVC_PAUSE_INTENT_FREEZE;
        } else {
            /* Finish work in flight with the last approved sample. */
            deliver(d, s->last_game[0], s->last_game[1]);
        }
        break;
    case MVC_PAUSE_SCREEN_MENU:
        if (edge & MENU_BACK)
            s->screen = MVC_PAUSE_SCREEN_RELEASE;
        else if (edge & (MVC_PAUSE_MENU_UP | MVC_PAUSE_MENU_DOWN))
            s->index = wrap_step(s->index, count_items(s->items),
                                 (edge & MVC_PAUSE_MENU_DOWN) != 0u,
                                 (edge & MVC_PAUSE_MENU_UP) != 0u);
        else if (edge & MVC_PAUSE_MENU_ACCEPT)
            d->intent = accept_item(s);
        break;
    case MVC_PAUSE_SCREEN_MOVES:
        if (edge & MENU_BACK)
            close_subscreen(s);
        else
            s->page = wrap_step(s->page, s->pages,
                (edge & (MVC_PAUSE_MENU_RIGHT | MVC_PAUSE_MENU_DOWN)) != 0u,
                (edge & (MVC_PAUSE_MENU_LEFT | MVC_PAUSE_MENU_UP)) != 0u);
        break;
    case MVC_PAUSE_SCREEN_CONTROLS:
        if (edge & MENU_BACK)
            close_subscreen(s);
#ifdef HOME_KEYS
        else
            d->menu_edges = edge;
#endif
        break;
    case MVC_PAUSE_SCREEN_PRACTICE:
        if (edge & MENU_BACK)
            close_subscreen(s);
        else
            d->menu_edges = edge;
        break;
    case MVC_PAUSE_SCREEN_CONFIRM:
        if (edge & MENU_BACK) {
            s->screen = MVC_PAUSE_SCREEN_MENU;
        } else if ((edge & MVC_PAUSE_MENU_ACCEPT) && in->safe) {
            s->screen = MVC_PAUSE_SCREEN_HANDOFF;
            d->intent = navigation(s);
        }
        break;
    case MVC_PAUSE_SCREEN_RELEASE:
        if (s->through) {
            unsigned i;
            if (!in->safe)
                break;
            /* Directions follow the stick. An attack counts only if it was
             * already down in play and never let go, so it makes no new
             * press. Any other held attack stays hidden until let go. */
            for (i = 0; i < 2u; i++) {
                const unsigned held = in->pad[i].game;
                const unsigned hide = held & MVC_PAUSE_GAME_ATTACKS & ~(unsigned)s->mask[i];
                s->mask[i] = (uint16_t)hide;
                s->last_game[i] = (uint16_t)(held & ~hide);
            }
            s->screen = MVC_PAUSE_SCREEN_GAME;
            s->owner = MVC_PAUSE_NO_OWNER;
            d->intent = MVC_PAUSE_INTENT_RESUME;
            deliver(d, s->last_game[0], s->last_game[1]);
            break;
        }
        if (in->safe && !(in->pad[0].menu | in->pad[1].menu |
                          in->pad[0].game | in->pad[1].game)) {
            s->screen = MVC_PAUSE_SCREEN_GAME;
            s->owner = MVC_PAUSE_NO_OWNER;
            s->last_game[0] = 0;
            s->last_game[1] = 0;
            d->intent = MVC_PAUSE_INTENT_RESUME;
            deliver(d, 0, 0);
        }
        break;
    default:   /* HANDOFF: wait for a new init or a rejection */
        break;
    }
}

MVC_pause_status mvc_pause_poll(MVC_pause_state *state,
                                const MVC_pause_input *input,
                                MVC_pause_decision *decision)
{
    static const MVC_pause_decision withheld =
        {{0, 0}, 0, 0, 1, MVC_PAUSE_SCREEN_GAME, MVC_PAUSE_NO_OWNER,
         MVC_PAUSE_INTENT_NONE, 0};
    uint16_t edge[2];
    unsigned i;

    if (!decision)
        return MVC_PAUSE_ERR_ARGUMENT;
    *decision = withheld;
    if (!state_ok(state))
        return MVC_PAUSE_ERR_STATE;
    decision->screen = state->screen;
    decision->owner = state->owner;
    if (!input || input->openers > 3u)
        return MVC_PAUSE_ERR_ARGUMENT;
    for (i = 0; i < 2u; i++)
        if ((input->pad[i].game & ~MVC_PAUSE_GAME_MASK) != 0u ||
            (input->pad[i].menu & ~MVC_PAUSE_MENU_MASK) != 0u)
            return MVC_PAUSE_ERR_ARGUMENT;

    for (i = 0; i < 2u; i++) {
        edge[i] = (uint16_t)(input->pad[i].menu & ~(unsigned)state->previous[i]);
        state->previous[i] = input->pad[i].menu;
    }
    if (state->screen != MVC_PAUSE_SCREEN_GAME)
        for (i = 0; i < 2u; i++)
            state->mask[i] &= input->pad[i].game;
    /* Pausable play ended before a safe boundary: drop the request. */
    if (state->screen == MVC_PAUSE_SCREEN_PENDING &&
        !(input->openers & (1u << state->owner))) {
        state->screen = MVC_PAUSE_SCREEN_GAME;
        state->owner = MVC_PAUSE_NO_OWNER;
        state->mask[0] = state->mask[1] = 0;
    }
    if (state->screen == MVC_PAUSE_SCREEN_GAME)
        poll_game(state, input, edge, decision);
    if (state->screen != MVC_PAUSE_SCREEN_GAME)
        poll_paused(state, input, edge[state->owner], decision);
    decision->screen = state->screen;
    decision->owner = state->owner;
    return MVC_PAUSE_OK;
}

void mvc_pause_observe(MVC_pause_state *state, const MVC_pause_pad pad[2])
{
    unsigned i;
    if (!state_ok(state) || !pad || !state->through ||
        state->screen == MVC_PAUSE_SCREEN_GAME)
        return;
    for (i = 0; i < 2u; i++) {
        state->previous[i] = (uint16_t)(pad[i].menu & MVC_PAUSE_MENU_MASK);
        state->mask[i] &= pad[i].game;
    }
}

MVC_pause_status mvc_pause_handoff_reject(MVC_pause_state *state)
{
    if (!state_ok(state) || state->screen != MVC_PAUSE_SCREEN_HANDOFF)
        return MVC_PAUSE_ERR_STATE;
    state->screen = MVC_PAUSE_SCREEN_MENU;
    return MVC_PAUSE_OK;
}

uint16_t mvc_pause_menu_from_saturn(uint16_t raw)
{
    const unsigned held = ~(unsigned)raw & 0xfff8u;
    unsigned menu = 0;
    if (held & 0x8000u) menu |= MVC_PAUSE_MENU_RIGHT;
    if (held & 0x4000u) menu |= MVC_PAUSE_MENU_LEFT;
    if (held & 0x2000u) menu |= MVC_PAUSE_MENU_DOWN;
    if (held & 0x1000u) menu |= MVC_PAUSE_MENU_UP;
    if (held & 0x0800u) menu |= MVC_PAUSE_MENU_START;
    if (held & 0x0400u) menu |= MVC_PAUSE_MENU_ACCEPT;   /* A */
    if (held & 0x0100u) menu |= MVC_PAUSE_MENU_CANCEL;   /* B */
    if (held & 0x02f8u) menu |= MVC_PAUSE_MENU_OTHER;    /* C R X Y Z L */
    return (uint16_t)menu;
}

/* ---- Bounded text ---- */

typedef struct Line {
    char *out;
    unsigned length;
    MVC_pause_status status;
} Line;

static void line_start(Line *line, char *out)
{
    line->out = out;
    line->length = 0;
    line->status = MVC_PAUSE_OK;
    out[0] = '\0';
}

static void line_fail(Line *line, MVC_pause_status status)
{
    if (line->status == MVC_PAUSE_OK)
        line->status = status;
}

static void put_text(Line *line, const char *text)
{
    while (*text && line->status == MVC_PAUSE_OK) {
        if (*text < 0x20 || *text > 0x5f ||
            line->length >= MVC_PAUSE_TEXT_COLUMNS) {
            line_fail(line, MVC_PAUSE_ERR_TEXT);
            return;
        }
        line->out[line->length++] = *text++;
        line->out[line->length] = '\0';
    }
}

static void put_number(Line *line, unsigned value)
{
    char digits[12];
    unsigned at = (unsigned)(sizeof(digits) - 1u);
    digits[at] = '\0';
    do {
        digits[--at] = (char)('0' + (int)(value % 10u));
        value /= 10u;
    } while (value && at);
    put_text(line, &digits[at]);
}

static const char *const button_names[MVC_PAUSE_BUTTON_COUNT] =
    {"--", "A", "B", "C", "X", "Y", "Z", "L", "R"};

static void put_attack(Line *line, const MVC_pause_bindings *bindings, unsigned attack)
{
    const uint8_t button = bindings->attack[attack];
    if (button == MVC_PAUSE_BUTTON_UNBOUND)
        line_fail(line, MVC_PAUSE_ERR_UNBOUND);
    else if (button >= MVC_PAUSE_BUTTON_COUNT)
        line_fail(line, MVC_PAUSE_ERR_ARGUMENT);
    else
        put_text(line, button_names[button]);
}

/* Directions print as two letters and buttons as one, so the Saturn B, L and
 * R buttons cannot be read as back, left or right. */
static void put_token(Line *line, const MVC_pause_bindings *bindings,
                      uint8_t facing, uint8_t token)
{
    static const char *const directions[3][8] = {
        {"UP", "DN", "FW", "BK", "UF", "UB", "DF", "DB"},
        {"UP", "DN", "RT", "LF", "UR", "UL", "DR", "DL"},
        {"UP", "DN", "LF", "RT", "UL", "UR", "DL", "DR"}
    };
    if (token >= MVC_PAUSE_TOKEN_UP && token <= MVC_PAUSE_TOKEN_DOWN_BACK) {
        put_text(line, directions[facing][token - MVC_PAUSE_TOKEN_UP]);
    } else if (token >= MVC_PAUSE_TOKEN_LP && token <= MVC_PAUSE_TOKEN_HK) {
        put_attack(line, bindings, (unsigned)token - MVC_PAUSE_TOKEN_LP);
    } else if (token == MVC_PAUSE_TOKEN_ANY_PUNCH || token == MVC_PAUSE_TOKEN_ANY_KICK) {
        const unsigned first = token == MVC_PAUSE_TOKEN_ANY_PUNCH ? 0u : 3u;
        put_attack(line, bindings, first);
        put_text(line, "/");
        put_attack(line, bindings, first + 1u);
        put_text(line, "/");
        put_attack(line, bindings, first + 2u);
    } else {
        switch (token) {
        case MVC_PAUSE_TOKEN_PLUS:    put_text(line, "+"); break;
        case MVC_PAUSE_TOKEN_THEN:    put_text(line, ","); break;
        case MVC_PAUSE_TOKEN_OR:      put_text(line, "/"); break;
        case MVC_PAUSE_TOKEN_HOLD:    put_text(line, "HOLD "); break;
        case MVC_PAUSE_TOKEN_RELEASE: put_text(line, "REL "); break;
        default:                      line_fail(line, MVC_PAUSE_ERR_TEXT); break;
        }
    }
}

/* ---- Move lists ---- */

/* configs/mvscur1.yaml (MAME): tag holds buttons 3 + 6, assist is 2 + 5. */
static const uint8_t tag_tokens[] = {
    MVC_PAUSE_TOKEN_HOLD, MVC_PAUSE_TOKEN_HP, MVC_PAUSE_TOKEN_PLUS, MVC_PAUSE_TOKEN_HK};
static const uint8_t assist_tokens[] = {
    MVC_PAUSE_TOKEN_MP, MVC_PAUSE_TOKEN_PLUS, MVC_PAUSE_TOKEN_MK};

const MVC_pause_move mvc_pause_classic_shared[MVC_PAUSE_CLASSIC_SHARED_COUNT] = {
    {"TAG OUT", tag_tokens, (uint8_t)sizeof(tag_tokens), MVC_PAUSE_KIND_TEAM, 0, 0},
    {"PARTNER ASSIST", assist_tokens, (uint8_t)sizeof(assist_tokens),
     MVC_PAUSE_KIND_TEAM, 0, 0}
};

int mvc_pause_fighter_valid(uint8_t fighter)
{
    /* Even IDs. 0x22 is Onslaught or none, which no player can have on point. */
    return fighter >= 0x02u && fighter <= 0x2cu && !(fighter & 1u) && fighter != 0x22u;
}

MVC_pause_status mvc_pause_bindings_default(MVC_pause_bindings *bindings)
{
    /* saturn/rt/pad.c: X Y Z are buttons 1 to 3, A B C are buttons 4 to 6. */
    static const MVC_pause_bindings classic = {{
        MVC_PAUSE_BUTTON_X, MVC_PAUSE_BUTTON_Y, MVC_PAUSE_BUTTON_Z,
        MVC_PAUSE_BUTTON_A, MVC_PAUSE_BUTTON_B, MVC_PAUSE_BUTTON_C},
        MVC_PAUSE_BUTTON_UNBOUND, MVC_PAUSE_BUTTON_UNBOUND};
    if (!bindings)
        return MVC_PAUSE_ERR_ARGUMENT;
    *bindings = classic;
    return MVC_PAUSE_OK;
}

/* HOME-04 gives each button one action, so a shared button is a bad prompt.
 * Any number of fields may be unbound. */
static int bindings_ok(const MVC_pause_bindings *b)
{
    unsigned i, seen = 0;
    for (i = 0; i < 8u; i++) {
        const unsigned button = i < 6u ? b->attack[i] : i == 6u ? b->tag : b->partner;
        if (button >= MVC_PAUSE_BUTTON_COUNT || (seen & (1u << button)) != 0u)
            return 0;
        if (button != MVC_PAUSE_BUTTON_UNBOUND)
            seen |= 1u << button;
    }
    return 1;
}

MVC_pause_status mvc_pause_move_text(const MVC_pause_moves_view *view,
                                     uint16_t index,
                                     char name[MVC_PAUSE_TEXT_COLUMNS + 1u],
                                     char command[MVC_PAUSE_TEXT_COLUMNS + 1u])
{
    static const char *const kinds[MVC_PAUSE_KIND_COUNT] = {"", " HYP", " LCH", " TEAM"};
    const MVC_pause_move *move;
    Line line;
    unsigned i;
    uint8_t shortcut = MVC_PAUSE_BUTTON_UNBOUND;

    if (!name || !command)
        return MVC_PAUSE_ERR_ARGUMENT;
    name[0] = '\0';
    command[0] = '\0';
    if (!view || index >= view->count || !view->moves || !view->shared ||
        view->facing > MVC_PAUSE_FACING_LEFT || !bindings_ok(&view->bindings))
        return MVC_PAUSE_ERR_ARGUMENT;
    if (index < view->move_count) {
        move = &view->moves[index];
    } else {
        move = &view->shared[index - view->move_count];
        if (move == &mvc_pause_classic_shared[0])
            shortcut = view->bindings.tag;
        else if (move == &mvc_pause_classic_shared[1])
            shortcut = view->bindings.partner;
    }
    if (!move->name || !move->name[0] || !move->tokens || !move->token_count ||
        move->kind >= MVC_PAUSE_KIND_COUNT || move->meter_level > 9u ||
        (move->needs & ~MVC_PAUSE_NEEDS_MASK) != 0u ||
        (move->needs & (MVC_PAUSE_NEEDS_AIR | MVC_PAUSE_NEEDS_GROUND)) ==
            (MVC_PAUSE_NEEDS_AIR | MVC_PAUSE_NEEDS_GROUND))
        return MVC_PAUSE_ERR_ARGUMENT;

    line_start(&line, name);
    put_text(&line, move->name);
    put_text(&line, kinds[move->kind]);
    if (move->needs & MVC_PAUSE_NEEDS_AIR)     put_text(&line, " AIR");
    if (move->needs & MVC_PAUSE_NEEDS_GROUND)  put_text(&line, " GND");
    if (move->needs & MVC_PAUSE_NEEDS_CHARGE)  put_text(&line, " CHG");
    if (move->needs & MVC_PAUSE_NEEDS_PARTNER) put_text(&line, " PTN");
    if (move->meter_level) {
        put_text(&line, " LV");
        put_number(&line, move->meter_level);
    }
    if (line.status == MVC_PAUSE_OK) {
        line_start(&line, command);
        for (i = 0; i < move->token_count; i++)
            put_token(&line, &view->bindings, view->facing, move->tokens[i]);
        if (shortcut && (line.status == MVC_PAUSE_OK ||
                         line.status == MVC_PAUSE_ERR_UNBOUND)) {
            /* Spell out OR: in "Y+B/R" the slash would read as Y with B or R. */
            if (line.status == MVC_PAUSE_OK)
                put_text(&line, " OR ");
            else
                line_start(&line, command);   /* no manual input to show */
            if (move->tokens[0] == MVC_PAUSE_TOKEN_HOLD)
                put_text(&line, "HOLD ");
            put_text(&line, button_names[shortcut]);
        }
    }
    if (line.status != MVC_PAUSE_OK) {   /* never leave a partial prompt */
        name[0] = '\0';
        command[0] = '\0';
    }
    return line.status;
}

static int same_point(const MVC_pause_point *a, const MVC_pause_point *b)
{
    return a->fighter == b->fighter && a->variant == b->variant && a->form == b->form;
}

static int same_bindings(const MVC_pause_bindings *a, const MVC_pause_bindings *b)
{
    unsigned i;
    for (i = 0; i < 6u; i++)
        if (a->attack[i] != b->attack[i])
            return 0;
    return a->tag == b->tag && a->partner == b->partner;
}

MVC_pause_status mvc_pause_moves_open(MVC_pause_state *state,
                                      const MVC_pause_moves_request *request,
                                      MVC_pause_moves_view *view)
{
    static const MVC_pause_moves_view empty =
        {NULL, NULL, {{0, 0, 0, 0, 0, 0}, 0, 0}, 0, 0, 0, MVC_PAUSE_NO_OWNER, 0, MVC_PAUSE_NO_OWNER, {0, 0, 0}};
    const MVC_pause_move_set *found = NULL;
    const MVC_pause_point *point;
    MVC_pause_moves_view next;
    char name[MVC_PAUSE_TEXT_COLUMNS + 1u], command[MVC_PAUSE_TEXT_COLUMNS + 1u];
    uint16_t row;
    uint8_t owner;
    size_t i;

    if (!view)
        return MVC_PAUSE_ERR_ARGUMENT;
    *view = empty;
    if (!state_ok(state) || state->screen != MVC_PAUSE_SCREEN_MOVES)
        return MVC_PAUSE_ERR_STATE;
    state->page = 0;
    state->pages = 0;
    if (!request)
        return MVC_PAUSE_ERR_ARGUMENT;

    owner = state->owner;
    point = &request->point[owner];
    if (!mvc_pause_fighter_valid(point->fighter))
        return MVC_PAUSE_ERR_CONTEXT;
    if (request->profile[owner] != MVC_PAUSE_PROFILE_CLASSIC)
        return MVC_PAUSE_ERR_PROFILE;
    if (request->facing[owner] > MVC_PAUSE_FACING_LEFT ||
        (!request->sets && request->set_count))
        return MVC_PAUSE_ERR_ARGUMENT;
    for (i = 0; i < request->set_count; i++) {
        if (same_point(&request->sets[i].context, point) &&
            request->sets[i].profile == request->profile[owner]) {
            if (found)
                return MVC_PAUSE_ERR_DUPLICATE;
            found = &request->sets[i];
        }
    }
    if (!found || !found->moves || !found->count ||
        !request->shared || !request->shared_count)
        return MVC_PAUSE_ERR_MISSING;

    next = empty;
    next.moves = found->moves;
    next.shared = request->shared;
    next.bindings = request->bindings[owner];
    next.serial = state->serial;
    next.count = (uint16_t)((unsigned)found->count + request->shared_count);
    next.move_count = found->count;
    next.owner = owner;
    next.facing = request->facing[owner];
    next.side = owner;
    next.point = *point;
    for (row = 0; row < next.count; row++) {
        const MVC_pause_status status = mvc_pause_move_text(&next, row, name, command);
        if (status != MVC_PAUSE_OK)
            return status;
    }
    *view = next;
    /* At most 255 + 255 rows, so at most 255 pages. */
    state->pages = (uint8_t)((next.count + MVC_PAUSE_MOVES_PER_PAGE - 1u) /
                             MVC_PAUSE_MOVES_PER_PAGE);
    return MVC_PAUSE_OK;
}

/* ---- Screens ---- */

static const char *const item_names[MVC_PAUSE_ITEM_COUNT] = {
    "RESUME", "MOVE LIST", "CONTROLS", "PRACTICE SETTINGS",
    "RESTART", "CHARACTER SELECT", "MAIN MENU"};

static void set_row(MVC_pause_text *text, unsigned row, const char *value)
{
    Line line;
    line_start(&line, text->row[row]);
    put_text(&line, value);
}

static void set_title(MVC_pause_text *text, const char *title, uint8_t owner,
                      unsigned at, unsigned total)
{
    Line line;
    line_start(&line, text->row[0]);
    put_text(&line, title);
    put_text(&line, owner ? " P2" : " P1");
    if (total) {
        put_text(&line, " ");
        put_number(&line, at);
        put_text(&line, "/");
        put_number(&line, total);
    }
}

static void render_menu(const MVC_pause_state *s, MVC_pause_text *text)
{
    const unsigned count = count_items(s->items);
    const unsigned first = s->index < BODY_ROWS ? 0u : s->index - (BODY_ROWS - 1u);
    unsigned i;
    set_title(text, "PAUSED", s->owner, s->index + 1u, count);
    for (i = 0; i < BODY_ROWS && first + i < count; i++) {
        Line line;
        line_start(&line, text->row[i + 1u]);
        put_text(&line, first + i == s->index ? "> " : "  ");
        put_text(&line, item_names[mvc_pause_item_at(s, (uint8_t)(first + i))]);
    }
    set_row(text, 5, "A SELECT  B RESUME");
}

static void render_moves(const MVC_pause_state *s, const MVC_pause_moves_view *view,
                         const MVC_pause_bindings *controls, MVC_pause_text *text)
{
    unsigned i;
    if (!view || !s->pages || !view->count || view->serial != s->serial ||
        view->owner != s->owner || view->side >= 2u ||
        (controls && !same_bindings(controls, &view->bindings))) {
        set_title(text, "MOVES", s->owner, 0, 0);
        set_row(text, 2, "NOT AVAILABLE");
        set_row(text, 5, "B BACK");
        return;
    }
    if (view->side == s->owner) {
        set_title(text, "MOVES", s->owner, s->page + 1u, s->pages);
    } else {   /* Control Opponent: 24 cells at 255/255 */
        Line line;
        line_start(&line, text->row[0]);
        put_text(&line, s->owner ? "MOVES PAD2 TEAM1 " : "MOVES PAD1 TEAM2 ");
        put_number(&line, s->page + 1u);
        put_text(&line, "/");
        put_number(&line, s->pages);
    }
    for (i = 0; i < MVC_PAUSE_MOVES_PER_PAGE; i++) {
        const unsigned row = s->page * MVC_PAUSE_MOVES_PER_PAGE + i;
        if (row < view->count &&
            mvc_pause_move_text(view, (uint16_t)row, text->row[1u + i * 2u],
                                text->row[2u + i * 2u]) != MVC_PAUSE_OK)
            set_row(text, 1u + i * 2u, "NOT AVAILABLE");
    }
    set_row(text, 5, "LEFT/RIGHT PAGE  B BACK");
}

static void render_controls(const MVC_pause_state *s, const MVC_pause_bindings *controls,
                            MVC_pause_text *text)
{
    static const char *const attacks[6] = {"LP ", "MP ", "HP ", "LK ", "MK ", "HK "};
    unsigned i;
    set_title(text, "CONTROLS", s->owner, 0, 0);
    set_row(text, 5, "B BACK");
    if (!controls || !bindings_ok(controls)) {
        set_row(text, 2, "NOT AVAILABLE");
        return;
    }
    for (i = 0; i < 3u; i++) {
        Line line;
        line_start(&line, text->row[i + 1u]);
        put_text(&line, attacks[i]);
        put_text(&line, button_names[controls->attack[i]]);
        while (line.length < 8u)
            put_text(&line, " ");
        put_text(&line, attacks[i + 3u]);
        put_text(&line, button_names[controls->attack[i + 3u]]);
    }
}

MVC_pause_status mvc_pause_render(const MVC_pause_state *state,
                                  const MVC_pause_moves_view *view,
                                  const MVC_pause_bindings *controls,
                                  MVC_pause_text *text)
{
    static const MVC_pause_text blank = {{{0}}};
    if (!text)
        return MVC_PAUSE_ERR_ARGUMENT;
    *text = blank;
    if (!state_ok(state))
        return MVC_PAUSE_ERR_STATE;
    switch (state->screen) {
    case MVC_PAUSE_SCREEN_MENU:
        render_menu(state, text);
        break;
    case MVC_PAUSE_SCREEN_MOVES:
        render_moves(state, view, controls, text);
        break;
    case MVC_PAUSE_SCREEN_CONTROLS:
        render_controls(state, controls, text);
        break;
    case MVC_PAUSE_SCREEN_PRACTICE:
        set_title(text, "PRACTICE", state->owner, 0, 0);
        set_row(text, 5, "B BACK");
        break;
    case MVC_PAUSE_SCREEN_CONFIRM: {
        const MVC_pause_item item = mvc_pause_item_at(state, state->index);
        set_title(text, "CONFIRM", state->owner, 0, 0);
        if (item < MVC_PAUSE_ITEM_COUNT)
            set_row(text, 2, item_names[item]);
        set_row(text, 3, "THIS MATCH WILL END");
        set_row(text, 5, "A YES  B NO");
        break;
    }
    case MVC_PAUSE_SCREEN_RELEASE:
        set_title(text, "RESUMING", state->owner, 0, 0);
        set_row(text, 2, state->through ? "PLEASE WAIT" : "RELEASE ALL BUTTONS");
        break;
    case MVC_PAUSE_SCREEN_HANDOFF:
        set_row(text, 2, "PLEASE WAIT");
        break;
    default:   /* GAME and PENDING draw nothing */
        break;
    }
    return MVC_PAUSE_OK;
}

MVC_pause_status mvc_pause_render_current(const MVC_pause_state *state,
                                          const MVC_pause_moves_view *view,
                                          const MVC_pause_moves_request *current,
                                          MVC_pause_text *text)
{
    const MVC_pause_bindings *controls = NULL;
    if (!current || !state_ok(state) || state->owner >= 2u) {
        view = NULL;
    } else {
        const uint8_t owner = state->owner;
        controls = &current->bindings[owner];
        /* Views exist only for Classic, so the profile is not stored. */
        if (view && (!same_point(&view->point, &current->point[owner]) ||
                     view->facing != current->facing[owner] ||
                     current->profile[owner] != MVC_PAUSE_PROFILE_CLASSIC))
            view = NULL;
    }
    return mvc_pause_render(state, view, controls, text);
}

_Static_assert(MVC_PAUSE_CLASSIC_SHARED_COUNT <= MVC_PAUSE_MOVES_PER_PAGE,
               "team moves fit one page");

MVC_pause_status mvc_pause_render_shared(const MVC_pause_state *state,
                                         uint8_t profile,
                                         const MVC_pause_bindings *controls,
                                         MVC_pause_text *text)
{
    MVC_pause_moves_view view = {0};   /* row source only, names no fighter */
    MVC_pause_status status = mvc_pause_render(NULL, NULL, NULL, text);   /* blank */
    unsigned i;

    if (!text || !state_ok(state) || state->screen != MVC_PAUSE_SCREEN_MOVES)
        return status;
    if (profile != MVC_PAUSE_PROFILE_CLASSIC) {
        status = MVC_PAUSE_ERR_PROFILE;
    } else if (!controls) {
        status = MVC_PAUSE_ERR_ARGUMENT;
    } else if (!state->pages) {   /* a personal list keeps ERR_STATE */
        view.moves = mvc_pause_classic_shared;   /* required, move_count is 0 */
        view.shared = mvc_pause_classic_shared;
        view.bindings = *controls;
        view.count = MVC_PAUSE_CLASSIC_SHARED_COUNT;
        status = MVC_PAUSE_OK;
        for (i = 0; i < MVC_PAUSE_CLASSIC_SHARED_COUNT && status == MVC_PAUSE_OK; i++)
            status = mvc_pause_move_text(&view, (uint16_t)i, text->row[1u + i * 2u],
                                         text->row[2u + i * 2u]);
    }
    if (status != MVC_PAUSE_OK) {   /* also removes a first row that was fine */
        (void)mvc_pause_render(state, NULL, NULL, text);
        return status;
    }
    set_title(text, "TEAM MOVES", state->owner, 0, 0);
    set_row(text, 5, "B BACK");
    return MVC_PAUSE_OK;
}

uint8_t mvc_pause_text_changes(const MVC_pause_text *before, const MVC_pause_text *after)
{
    unsigned mask = 0, row, column;
    if (!before || !after)
        return (uint8_t)((1u << MVC_PAUSE_TEXT_ROWS) - 1u);
    for (row = 0; row < MVC_PAUSE_TEXT_ROWS; row++) {
        for (column = 0; column < MVC_PAUSE_TEXT_COLUMNS; column++) {
            if (before->row[row][column] != after->row[row][column]) {
                mask |= 1u << row;
                break;
            }
            if (!before->row[row][column])
                break;   /* both ended */
        }
    }
    return (uint8_t)mask;
}

uint8_t mvc_pause_text_commands(const MVC_pause_text *text)
{
    unsigned rows = 0, row;
    if (!text)
        return 0;
    for (row = 0; row < MVC_PAUSE_TEXT_ROWS; row++)
        if (text->row[row][0])
            rows++;
    return (uint8_t)rows;
}
