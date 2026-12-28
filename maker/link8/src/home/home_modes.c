/* Front end in cold code. No game memory, display registers, or pad polling.
 * AvP home.c/home_cold.c supply the navigation conventions. HOME-05 already
 * owns the separate in-match controls and confirmation rules. */
#include "home_modes.h"

#define ACCEPT (MVC_controls_PAD_A | MVC_controls_PAD_C)
#define ENTER (ACCEPT | MVC_controls_PAD_START)
#define VERTICAL (MVC_controls_PAD_UP | MVC_controls_PAD_DOWN)
#define HORIZONTAL (MVC_controls_PAD_LEFT | MVC_controls_PAD_RIGHT)
#define COMMANDS (VERTICAL | ENTER | MVC_controls_PAD_B)
#define TITLE_READY 151u

enum { NORMAL, NEED_TWO, REJECTED, SAVED, UNSAVED, SESSION, SCORE_BUSY };
static const uint8_t modes[] = {
    MVC_secrets_ARCADE, MVC_secrets_VERSUS, MVC_secrets_PRACTICE
};

enum { VISIBLE, WAIT_FRAME, REBIND_FRAME, DRAIN_FRAME };
enum { OFF, IDLE_EXIT, DEMO, RETURNING };

int mvc_modes_needs_frame(const MVC_home_modes *s)
{
    return s && s->frame_gate == REBIND_FRAME;
}

int mvc_modes_wait_frame(MVC_home_modes *s, uint32_t serial)
{
    if (!s || s->screen < MVC_MODES_TITLE || s->screen > MVC_MODES_RELEASE ||
        serial <= s->frame_serial) return 0;
    s->frame_serial = serial;
    s->frame_gate = WAIT_FRAME;
    return 1;
}

int mvc_modes_frame_shown(MVC_home_modes *s, uint32_t generation,
    uint32_t serial, uint32_t unpublished)
{
    if (!s || s->generation != generation ||
        s->frame_gate != WAIT_FRAME || s->frame_serial != serial ||
        unpublished > 5u || unpublished < s->remaining) return 0;
    s->remaining = (uint8_t)unpublished;
    s->frame_gate = unpublished ? DRAIN_FRAME : VISIBLE;
    return 1;
}

static uint8_t cycle(unsigned index, unsigned count, int left)
{
    if (left) return (uint8_t)(index ? index - 1u : count - 1u);
    return (uint8_t)(index + 1u == count ? 0u : index + 1u);
}

int mvc_modes_init(MVC_home_modes *s, uint8_t first, uint32_t unpublished)
{
    static const MVC_home_modes empty = {0};
    if (!s || first > 1u || unpublished > 5u) return 0;
    *s = empty;
    s->generation = 1;
    s->screen = MVC_MODES_TITLE;
    s->owner = MVC_PAUSE_NO_OWNER;
    s->first = first;
    s->remaining = (uint8_t)unpublished;
    return 1;
}

static int reenter(MVC_home_modes *s, uint8_t demo, uint8_t first, uint32_t unpublished)
{
    uint8_t set, arcade;
    uint32_t generation = s->generation;
    if (!generation || generation == UINT32_MAX ||
        (s->attract != IDLE_EXIT && unpublished < s->remaining) ||
        !mvc_scoring_mode_valid(s->set_mode) || s->practice_arcade > 1u) return 0;
    set = s->set_mode;
    arcade = s->practice_arcade;
    if (!mvc_modes_init(s, first, unpublished)) return 0;
    s->generation = generation + 1u;
    if (demo) {
        s->screen = MVC_MODES_CLOSED;
        s->attract = DEMO;
    }
    s->set_mode = set;
    s->practice_arcade = arcade;
    return 1;
}

int mvc_modes_return(MVC_home_modes *s, uint32_t unpublished)
{
    return s && s->screen == MVC_MODES_CLOSED && s->attract != RETURNING &&
           reenter(s, 0, 0, unpublished);
}

int mvc_modes_attract_begin(MVC_home_modes *s, uint32_t unpublished)
{
    return s && ((s->screen == MVC_MODES_CLOSED && s->attract == IDLE_EXIT) ||
                 (s->screen == MVC_MODES_TITLE && !s->first)) &&
           reenter(s, 1, 0, unpublished);
}

int mvc_modes_title_reply(MVC_home_modes *s, uint32_t generation,
    uint8_t entered, uint32_t unpublished)
{
    return s && s->attract == RETURNING && s->generation == generation &&
           entered <= 1u && reenter(s, !entered, entered, unpublished);
}

static void page(MVC_home_modes *s, uint8_t screen, uint8_t cursor)
{
    s->screen = screen;
    s->cursor = cursor;
    s->fields = 0;
    s->message = NORMAL;
}

static void buttons(MVC_home_modes *s, mvc_controls_state *controls,
                    unsigned edges, uint8_t *event)
{
    mvc_controls_settings draft;
    unsigned row = s->cursor;
    int left = (edges & MVC_controls_PAD_LEFT) != 0u;
    if ((edges & MVC_controls_PAD_START) || (row == 8u && (edges & ACCEPT))) {
        page(s, MVC_MODES_OPTIONS, 1);
        return;
    }
    if (row == 0u) {
        if (edges & (HORIZONTAL | ACCEPT)) s->port ^= 1u;
        return;
    }
    draft = controls->active;
    if (row == 7u) {
        if (!(edges & ACCEPT) ||
            mvc_controls_restore_port(&draft, s->port) != MVC_controls_OK) return;
    } else {
        uint8_t target, old;
        if (row > 6u || !(edges & HORIZONTAL)) return;
        old = mvc_controls_button_for_action(&draft, s->port, (uint8_t)row, 0);
        if (old >= MVC_controls_BTN_COUNT) return;
        target = cycle(old, MVC_controls_BTN_COUNT, left);
        /* HOME-04 reserves L from attacks, even in a free session. */
        if (target == MVC_controls_BTN_L)
            target = cycle(target, MVC_controls_BTN_COUNT, left);
        if (mvc_controls_swap(&draft, s->port, old, target, 0) != MVC_controls_OK)
            return;
    }
    if (mvc_controls_activate(controls, &draft) == MVC_controls_OK) {
        s->message = SESSION;
        *event = MVC_MODES_BINDINGS_CHANGED;
    }
}

static void game(MVC_home_modes *s, MVC_home_options *options,
                 const MVC_secrets_storage *storage, unsigned edges)
{
    if ((edges & (MVC_controls_PAD_START | MVC_controls_PAD_B)) ||
        (s->cursor == 3u && (edges & ACCEPT))) {
        page(s, MVC_MODES_OPTIONS, 0);
        s->set_mode = s->draft_set;
        s->practice_arcade = s->draft_arcade;
        if (options->draft != options->applied)
            s->message = mvc_options_commit(options, storage) == MVC_secrets_OK
                ? SAVED : UNSAVED;
        else
            (void)mvc_options_cancel(options);
    } else if (edges & (HORIZONTAL | ACCEPT)) {
        if (!s->cursor)
            (void)mvc_options_choose(options, (uint8_t)(options->draft ^ 1u));
        if (s->cursor == 1u)
            s->draft_set = cycle(s->draft_set, MVC_SCORING_MODE_COUNT,
                                 (edges & MVC_controls_PAD_LEFT) != 0u);
        if (s->cursor == 2u && options->draft == MVC_secrets_ORIGINAL)
            s->draft_arcade ^= 1u;
    }
}

static void command(MVC_home_modes *s, MVC_home_options *options,
    mvc_controls_state *controls, unsigned edges, unsigned connected,
    const MVC_secrets_storage *storage, uint8_t *event)
{
    unsigned count = s->screen == MVC_MODES_BUTTONS ? 9u :
                     s->screen == MVC_MODES_OPTIONS ? 3u : 4u;
    if (edges & MVC_controls_PAD_B) {
        if (s->screen == MVC_MODES_GAME) {
            game(s, options, storage, edges);
        } else if (s->screen == MVC_MODES_BUTTONS) page(s, MVC_MODES_OPTIONS, 1);
        else if (s->screen == MVC_MODES_OPTIONS) page(s, MVC_MODES_LIST, s->parent);
        return; /* top-level B leaves the highlight alone */
    }
    if (edges & VERTICAL) {
        if ((edges & VERTICAL) != VERTICAL)
            s->cursor = cycle(s->cursor, count, (edges & MVC_controls_PAD_UP) != 0u);
        /* A save result describes the settings, so only an edit or exit ends it. */
        if (s->screen != MVC_MODES_BUTTONS || s->message == SESSION) s->message = NORMAL;
        return; /* never move and activate in one sample */
    }
    if ((edges & HORIZONTAL) == HORIZONTAL) return;
    if (s->screen == MVC_MODES_GAME) game(s, options, storage, edges);
    else if (s->screen == MVC_MODES_BUTTONS) buttons(s, controls, edges, event);
    else if (edges & ENTER) {
        if (s->screen == MVC_MODES_OPTIONS) {
            if (s->cursor == 0u) {
                if (mvc_options_open(options) != MVC_secrets_OK) return;
                s->draft_set = s->set_mode;
                s->draft_arcade = s->practice_arcade;
                page(s, MVC_MODES_GAME, 0);
            } else if (s->cursor == 1u) {
                s->port = s->owner;
                page(s, MVC_MODES_BUTTONS, 0);
            } else page(s, MVC_MODES_LIST, s->parent);
        } else if (s->cursor == 3u) {
            s->parent = s->cursor;
            page(s, MVC_MODES_OPTIONS, 0);
        } else if (s->cursor == 1u && connected != 3u) {
            s->message = NEED_TWO;
        } else {
            s->mode = modes[s->cursor];
            page(s, MVC_MODES_RELEASE, s->cursor);
        }
    }
}

static void poll_page(MVC_home_modes *s, MVC_home_options *options,
    mvc_controls_state *controls, const mvc_controls_output *pad,
    unsigned connected, uint8_t field, unsigned unpublished,
    const MVC_secrets_storage *storage, uint8_t *event)
{
    unsigned edges = 0, p;
    if (s->screen == MVC_MODES_CLOSED) {
        /* Separate route for off-title attract. Never enter a game or
         * hold a picture until the caller confirms a fresh title. */
        if (s->attract == DEMO && s->generation != UINT32_MAX)
            for (p = 0; p < 2u; ++p)
                if ((s->armed & (1u << p)) && (pad->menu_pressed[p] & MVC_controls_PAD_START)) {
                    s->attract = RETURNING;
                    *event = MVC_MODES_REQUEST_TITLE;
                    break;
                }
        return;
    }
    if (s->owner != MVC_PAUSE_NO_OWNER && !(connected & (1u << s->owner))) {
        int need_two = s->screen == MVC_MODES_RELEASE && s->mode == MVC_secrets_VERSUS;
        if (s->screen == MVC_MODES_GAME) (void)mvc_options_cancel(options);
        page(s, MVC_MODES_LIST, s->screen == MVC_MODES_RELEASE ||
             s->screen == MVC_MODES_LIST ? s->cursor : s->parent);
        if (need_two) s->message = NEED_TWO;
        s->owner = MVC_PAUSE_NO_OWNER;
        s->armed = 0;
        s->remaining = (uint8_t)unpublished;
        return;
    }
    if (s->screen == MVC_MODES_RELEASE) {
        if (s->mode == MVC_secrets_VERSUS && connected != 3u) {
            page(s, MVC_MODES_LIST, s->cursor);
            s->message = NEED_TWO;
        } else if (!unpublished && !pad->menu_held[0] && !pad->menu_held[1]) {
            page(s, MVC_MODES_SELECT, s->cursor);
            *event = MVC_MODES_BEGIN_SELECT;
        }
        return;
    }
    /* Like AvP, let the title fade before any pad can claim the menu.
     * mvc_controls_step has already consumed any early Start edge. */
    if (s->screen == MVC_MODES_TITLE && s->fields < TITLE_READY) {
        s->fields += field;
        if (s->fields < TITLE_READY) return;
    }
    for (p = 0; p < 2u; ++p) {
        if (!(s->armed & (1u << p))) continue;
        if (s->owner == MVC_PAUSE_NO_OWNER &&
            (pad->menu_pressed[p] & (s->screen == MVC_MODES_TITLE ?
                                    MVC_controls_PAD_START : COMMANDS)))
            s->owner = (uint8_t)p;
        if (s->owner == p) edges = pad->menu_pressed[p];
    }
    if (s->screen == MVC_MODES_TITLE) {
        if (s->first || (edges & MVC_controls_PAD_START)) {
            page(s, MVC_MODES_LIST, 0);
            *event = MVC_MODES_HOLD_TITLE;
        }
        return;
    }
    if (s->screen == MVC_MODES_LIST) {
        if (edges) s->fields = 0;
        else if ((s->fields += field) >= 1800u) {
            page(s, MVC_MODES_CLOSED, 0);
            s->attract = IDLE_EXIT;
            *event = MVC_MODES_ATTRACT;
            return;
        }
    }
    if (edges) command(s, options, controls, edges, connected, storage, event);
}

int mvc_modes_poll(MVC_home_modes *s, MVC_home_options *options,
    mvc_controls_state *controls, const mvc_controls_input *sample,
    uint8_t field, uint32_t unpublished, const MVC_secrets_storage *storage,
    uint8_t *event)
{
    mvc_controls_input in;
    mvc_controls_output pad;
    uint8_t old;
    int lost;
    if (!event) return 0;
    *event = MVC_MODES_NONE;
    if (!s || !options || !controls || !sample || field > 1u || unpublished > 5u ||
        sample->connected > 3u || (s->screen == MVC_MODES_CLOSED && s->attract < DEMO) ||
        s->screen > MVC_MODES_RELEASE ||
        (s->owner > 1u && (s->owner != MVC_PAUSE_NO_OWNER ||
                           s->screen > MVC_MODES_LIST)) ||
        s->port > 1u || s->parent > 3u ||
        s->cursor > (s->screen == MVC_MODES_BUTTONS ? 8u :
                     (s->screen == MVC_MODES_LIST || s->screen == MVC_MODES_GAME) ? 3u : 2u) ||
        !mvc_scoring_mode_valid(s->set_mode) ||
        options->editing != (s->screen == MVC_MODES_GAME)) return 0;
    in = *sample;
    in.menu_active = 1;
    in.start_mode = MVC_controls_START_IGNORE;
    in.credit_play = 0;
    mvc_controls_step(controls, &in, &pad);
    s->armed &= in.connected;
    lost = (s->owner != MVC_PAUSE_NO_OWNER && !(in.connected & (1u << s->owner))) ||
           (s->screen == MVC_MODES_RELEASE && s->mode == MVC_secrets_VERSUS &&
            in.connected != 3u);
    /* Advance physical history even during a held field, a retry or a
     * stale FIFO delivery. No claims, actions, idle clock or release. */
    if (!lost && (s->remaining || s->frame_gate)) {
        if (s->remaining) --s->remaining;
        if (!s->remaining && s->frame_gate == DRAIN_FRAME) s->frame_gate = VISIBLE;
        return 1;
    }
    old = s->screen;
    poll_page(s, options, controls, &pad, in.connected, field, unpublished, storage, event);
    if (s->screen != old) s->remaining = (uint8_t)unpublished;
    if (lost) {
        if (s->frame_gate) s->frame_gate = REBIND_FRAME;
        return 1; /* unplug is not the peer's neutral sample */
    }
    for (unsigned p = 0; p < 2u; ++p)
        if ((in.connected & (1u << p)) && !pad.menu_held[p])
            s->armed |= (uint8_t)(1u << p);
    return 1;
}

int mvc_modes_save_controls(MVC_home_modes *s, const mvc_controls_state *controls,
    const mvc_controls_storage *storage, mvc_controls_store_status *status)
{
    if (!s || !controls || !status || s->screen != MVC_MODES_BUTTONS) return 0;
    *status = mvc_controls_save(storage, &controls->active, 0);
    s->message = *status == MVC_controls_STORE_SAVED ||
                 *status == MVC_controls_STORE_UNCHANGED ? SAVED : UNSAVED;
    /* A picture submitted before this result cannot acknowledge it. */
    if (s->frame_gate) s->frame_gate = REBIND_FRAME;
    return 1;
}

MVC_selection_status mvc_modes_select(MVC_home_modes *s, MVC_home_options *options,
    const MVC_selection_config *build, const MVC_secrets_config *policy,
    mvc_scoring_state *score)
{
    MVC_selection_status result;
    MVC_selection_config next;
    mvc_scoring_state draft = {0};
    if (!s || !options || !build || !policy) return MVC_selection_BAD_ARGUMENT;
    if (s->screen != MVC_MODES_SELECT || options->editing || s->owner > 1u)
        return MVC_selection_BAD_PHASE;
    next = *build;
    if (s->mode == MVC_secrets_VERSUS) {
        if (!score || !mvc_scoring_state_valid(score) ||
            score->match_phase == MVC_SCORING_MATCH_LIVE ||
            score->set_phase != MVC_SCORING_SET_OPEN || score->pending) {
            page(s, MVC_MODES_LIST, s->cursor);
            s->message = SCORE_BUSY;
            return MVC_selection_BAD_PHASE;
        }
        draft = *score;
        if (draft.mode != s->set_mode &&
            mvc_scoring_request_new_set(&draft, s->set_mode).status != MVC_SCORING_CLEARED) {
            page(s, MVC_MODES_LIST, s->cursor);
            s->message = SCORE_BUSY;
            return MVC_selection_BAD_PHASE;
        }
        next.pad[0] = 0;
        next.pad[1] = 1;
    } else if (s->mode == MVC_secrets_PRACTICE) {
        next.pad[0] = next.pad[1] = s->owner;
        next.flags = (uint8_t)(next.flags & ~MVC_selection_USE_ARCADE);
        if (s->practice_arcade && options->applied == MVC_secrets_ORIGINAL)
            next.flags |= MVC_selection_USE_ARCADE;
    }
    result = mvc_options_select(options, &next, policy, s->mode);
    if (result != MVC_selection_OK) {
        page(s, MVC_MODES_LIST, s->cursor);
        s->message = REJECTED;
        return result;
    }
    if (s->mode == MVC_secrets_VERSUS) *score = draft;
    page(s, MVC_MODES_CLOSED, 0);
    return MVC_selection_OK;
}

/* Printable cells only. Render the small window, leaving placement to
 * the presenter. No decoration or blank row costs a sprite when closed. */
static void line(char *dst, int mark, const char *label, const char *value)
{
    unsigned i = 0;
    if (mark >= 0) {
        dst[i++] = mark ? '>' : ' ';
        dst[i++] = ' ';
    }
    if (value) {
        unsigned width = 0;
        while (width < 10u && label[width]) ++width;
        while (i < 12u - width) dst[i++] = ' ';
        while (i < 12u) dst[i++] = *label++;
        while (i < 14u) dst[i++] = ' ';
        while (*value && i < MVC_PAUSE_TEXT_COLUMNS) dst[i++] = *value++;
    } else while (*label && i < MVC_PAUSE_TEXT_COLUMNS) dst[i++] = *label++;
}

MVC_pause_status mvc_modes_render(const MVC_home_modes *s,
    const MVC_home_options *options, const mvc_controls_state *controls,
    MVC_pause_text *text)
{
    static const MVC_pause_text empty = {{{0}}};
    static const char *const titles[] = {
        "ARCADE MODE", "VERSUS MODE", "PRACTICE MODE", "OPTION MODE"
    };
    static const char *const setup[] = {"GAME OPTION", "BUTTON CONFIG.", "EXIT"};
    static const char *const sets[] = {"LOCAL", "FIRST TO 2", "FIRST TO 3", "FIRST TO 5"};
    static const char *const notices[] = {
        "A/C/START OK  B BACK", "CONNECT BOTH PADS", "SELECTION UNAVAILABLE",
        "SECRETS SAVED", "SECRETS NOT SAVED", "SESSION ONLY", "CHECK CURRENT SET"
    };
    static const char *const config[] = {
        "PLAYER", "LP", "MP", "HP", "LK", "MK", "HK", "DEFAULTS", "EXIT"
    };
    unsigned i;
    if (!text) return MVC_PAUSE_ERR_ARGUMENT;
    *text = empty;
    if (!s || !options || !controls) return MVC_PAUSE_ERR_ARGUMENT;
    if (s->message > SCORE_BUSY || s->port > 1u || s->cursor > 8u ||
        !mvc_scoring_mode_valid(s->draft_set)) return MVC_PAUSE_ERR_STATE;
    switch (s->screen) {
    case MVC_MODES_CLOSED:
    case MVC_MODES_SELECT:
        return MVC_PAUSE_OK;
    case MVC_MODES_TITLE:
        if (!s->first && s->fields >= TITLE_READY)
            line(text->row[2], -1, "PRESS START", NULL);
        return MVC_PAUSE_OK;
    case MVC_MODES_LIST:
        for (i = 0; i < 4u; ++i)
            line(text->row[i + 1u], s->cursor == i, titles[i], NULL);
        if (!s->message) return MVC_PAUSE_OK;
        break;
    case MVC_MODES_OPTIONS:
        line(text->row[0], -1, "OPTION MODE", NULL);
        for (i = 0; i < 3u; ++i)
            line(text->row[i + 1u], s->cursor == i, setup[i], NULL);
        break;
    case MVC_MODES_GAME:
        line(text->row[0], -1, "GAME OPTION", NULL);
        line(text->row[1], s->cursor == 0u, "SECRETS", options->draft ? "ALWAYS" : "ORIGINAL");
        line(text->row[2], s->cursor == 1u, "VERSUS SET", sets[s->draft_set]);
        line(text->row[3], s->cursor == 2u, "PRACTICE",
             !options->draft && s->draft_arcade ? "ARCADE" : "DIRECT");
        line(text->row[4], s->cursor == 3u, "EXIT", NULL);
        line(text->row[5], -1, s->cursor == 2u && options->draft ?
             "ALWAYS REQUIRES DIRECT" : "B/START KEEP AND EXIT", NULL);
        return MVC_PAUSE_OK;
    case MVC_MODES_BUTTONS: {
        unsigned first = s->cursor > 3u ? s->cursor - 3u : 0u;
        line(text->row[0], -1, s->port ? "BUTTON CONFIG. P2" : "BUTTON CONFIG. P1", NULL);
        for (i = 0; i < 4u; ++i) {
            unsigned n = first + i;
            const char *value = NULL;
            if (!n) value = s->port ? "2" : "1";
            else if (n <= 6u)
                value = mvc_controls_button_text(mvc_controls_button_for_action(
                    &controls->active, s->port, (uint8_t)n, 0));
            line(text->row[i + 1u], s->cursor == n, config[n], value);
        }
        line(text->row[5], -1, s->message == SESSION ? "SESSION ONLY  START EXIT" :
             s->message == SAVED ? "SAVED  START EXIT" :
             s->message == UNSAVED ? "NOT SAVED  SESSION ONLY" :
             "< > CHANGE  START EXIT", NULL);
        return MVC_PAUSE_OK;
    }
    case MVC_MODES_RELEASE:
        line(text->row[2], -1, "RELEASE ALL BUTTONS", NULL);
        return MVC_PAUSE_OK;
    default:
        return MVC_PAUSE_ERR_STATE;
    }
    line(text->row[5], -1, notices[s->message], NULL);
    return MVC_PAUSE_OK;
}

MVC_pause_status mvc_modes_pause_init(MVC_pause_state *pause, uint8_t mode,
    uint8_t available)
{
    unsigned caps = MVC_PAUSE_CAP_MAIN_MENU;
    if (mode >= MVC_secrets_MODE_COUNT || (available & ~MVC_PAUSE_CAP_MASK))
        return MVC_PAUSE_ERR_ARGUMENT;
    if (mode == MVC_secrets_VERSUS)
        caps |= MVC_PAUSE_CAP_RESTART | MVC_PAUSE_CAP_CHARACTER_SELECT;
    if (mode == MVC_secrets_PRACTICE)
        caps |= MVC_PAUSE_CAP_PRACTICE | MVC_PAUSE_CAP_CHARACTER_SELECT;
    return mvc_pause_init(pause, (uint8_t)(caps & available), NULL);
}

/* Only Practice has its settings as the fourth pause item. A NULL or
 * invalid pause has no items. */
static int practice_loading(const MVC_pause_state *pause, const mvc_training *t)
{
    return t && t->token && (t->mode == MVC_TRAINING_MODE_RESTORING ||
                             t->mode == MVC_TRAINING_MODE_BLOCKED) &&
           mvc_pause_item_at(pause, 3) == MVC_PAUSE_ITEM_PRACTICE;
}

static void replace_row(char *dst, const char *src)
{
    for (unsigned i = 0; i <= MVC_PAUSE_TEXT_COLUMNS; ++i)
        dst[i] = (char)(i < MVC_PAUSE_TEXT_COLUMNS && *src ? *src++ : 0);
}

MVC_pause_status mvc_modes_pause_render(const MVC_pause_state *pause,
    const mvc_controls_state *controls, const MVC_pause_moves_view *moves,
    const MVC_pause_moves_request *live, const MVC_practice_menu *practice,
    const mvc_training *training, MVC_pause_text *text)
{
    MVC_pause_bindings bindings;
    MVC_pause_status status;
    const int loading = practice_loading(pause, training);
    int failed;
    /* The old match can be gone, so its list is not current either. */
    if (pause && pause->screen == MVC_PAUSE_SCREEN_MOVES)
        return mvc_home_moves_render(pause, controls, loading ? NULL : moves, live, text);
    if (pause && pause->screen == MVC_PAUSE_SCREEN_PRACTICE)
        return mvc_home_practice_menu_render(practice, training, pause, text);
    if (pause && pause->screen == MVC_PAUSE_SCREEN_CONTROLS && controls &&
        mvc_home_prompts(&controls->active, pause->owner, controls->credit_play, &bindings))
        return mvc_pause_render(pause, moves, &bindings, text);
    status = mvc_pause_render(pause, moves, NULL, text);
    /* Offer Start only to the owner restore_poll would accept it from. */
    if (status != MVC_PAUSE_OK || !loading || !controls || pause->owner > 1u ||
        training->player > 1u || controls->route[pause->owner] != training->player ||
        controls->route[pause->owner ^ 1u] != MVC_controls_NO_SIDE) return status;
    failed = training->mode == MVC_TRAINING_MODE_BLOCKED;
    if (pause->screen == MVC_PAUSE_SCREEN_MENU) {
        /* Item 3 is Practice Settings, see practice_loading. Its row is on
         * screen for every cursor position. */
        replace_row(text->row[5], !failed ? "A SELECT  RESUME WAITS" :
                    pause->index == 3u ? "A SELECT  RETRY INSIDE" : "RETRY LOAD IN SETTINGS");
    } else if (pause->screen == MVC_PAUSE_SCREEN_RELEASE) {
        /* A restore also needs the buttons up, so that row stays. */
        replace_row(text->row[0], failed ? "LOAD FAILED" : "LOADING PRACTICE");
        if (failed) {
            replace_row(text->row[2], "CANNOT RESUME");
            replace_row(text->row[4], "RETRY LOAD IN");
            replace_row(text->row[5], "PRACTICE SETTINGS");
        }
        replace_row(text->row[3], pause->owner ? "P2 START OPENS MENU" : "P1 START OPENS MENU");
    }
    return status;
}

/* loadind.c can draw its 88x8 label at 248,200 over any picture. */
#define LABEL_COLUMN 31u
#define LABEL_ROW 25u

MVC_pause_status mvc_modes_layout(uint8_t screen, const MVC_pause_text *text,
    MVC_mode_frame *frame)
{
    /* AvP's four entries at 21,23,25,27 would put the last one at the
     * CRT edge. Keep the lower list. Notices share row 25 with the loading
     * label, so one that would reach it moves up to row 24. */
    static const uint8_t title[] = {0, 20, 21, 22, 23, 25};
    static const uint8_t option[] = {3, 7, 9, 11, 13, 25};
    static const uint8_t pause[] = {8, 11, 13, 15, 17, 20};
    const uint8_t *rows = screen == MVC_MODES_PAUSE_VIEW ? pause :
        screen >= MVC_MODES_OPTIONS && screen <= MVC_MODES_BUTTONS ? option : title;
    MVC_mode_frame next = {0};
    unsigned i, bytes = 0;
    if (!text || !frame || screen > MVC_MODES_PAUSE_VIEW) return MVC_PAUSE_ERR_ARGUMENT;
    if (screen == MVC_MODES_TITLE) {
        next.hide_native_prompt = 1;
    } else if (rows == option) {
        next.style = MVC_MODE_OPTION_HALO;
        next.hide_native_prompt = 1;
        next.hide_title_sprites = 1;
        next.header_rows = 2;
    } else if (screen == MVC_MODES_LIST || screen == MVC_MODES_RELEASE ||
               screen == MVC_MODES_SELECT) {
        next.style = MVC_MODE_TITLE_LIST;
        next.hide_native_prompt = 1;
    }
    for (i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        const char *p = text->row[i];
        MVC_mode_line *line_out = &next.lines[i];
        unsigned n = 0;
        if (!*p) continue;
        if (!rows[i] || screen == MVC_MODES_CLOSED || screen == MVC_MODES_SELECT)
            return MVC_PAUSE_ERR_STATE;
        while (n <= MVC_PAUSE_TEXT_COLUMNS && p[n]) {
            if (p[n] < ' ' || p[n] > '_') return MVC_PAUSE_ERR_TEXT;
            ++n;
        }
        if (n > MVC_PAUSE_TEXT_COLUMNS) return MVC_PAUSE_ERR_TEXT;
        line_out->row = rows[i];
        line_out->highlighted = (uint8_t)(p[0] == '>');
        bytes += n * (!i && next.header_rows == 2u ? 64u : 32u);
        if (i >= 1u && i <= 4u && (screen == MVC_MODES_LIST || rows == option)) {
            if (n < 3u || (p[0] != ' ' && p[0] != '>') || p[1] != ' ')
                return MVC_PAUSE_ERR_TEXT;
            /* Center the words, excluding the cursor. Game and button
             * labels end at column 20, including standalone EXIT. */
            if (screen == MVC_MODES_LIST || screen == MVC_MODES_OPTIONS)
                line_out->column = (uint8_t)((44u - n) / 2u - 1u);
            else
                line_out->column = n > 14u ? 9u : (uint8_t)(21u - n);
        } else {
            line_out->column = (uint8_t)((44u - n) / 2u);
            if (rows[i] == LABEL_ROW && line_out->column + n > LABEL_COLUMN)
                line_out->row = LABEL_ROW - 1u;
        }
    }
    if (bytes > MVC_PAUSE_TEXT_ROWS * MVC_PAUSE_TEXT_ROW_BYTES) return MVC_PAUSE_ERR_TEXT;
    if (bytes && rows == pause) next.style = MVC_MODE_PAUSE_PANEL;
    next.texture_bytes = (uint16_t)bytes;
    *frame = next;
    return MVC_PAUSE_OK;
}

int mvc_modes_accent(const MVC_mode_frame *frame, unsigned row, char ch)
{
    if (!frame || row >= MVC_PAUSE_TEXT_ROWS || ch == ' ') return 0;
    if (!row && frame->header_rows == 2u) return ch >= 'A' && ch <= 'Z';
    return frame->lines[row].highlighted;
}

/* AvP home_cell semantics, packed into an MvC row instead of NBG3.
 * Keep the occupancy mask from before the halo, including the thickened
 * pixels. Each half of a large letter is an independent 8x8 cell. */
static void draw_cell(uint8_t *dst, unsigned stride, const uint8_t *glyph,
                      int large, unsigned style)
{
    uint8_t ink[8][8], mask[10] = {0};
    unsigned x, y;
    for (y = 0; y < 8; ++y) {
        const uint8_t *src = glyph ? glyph + (large ? y / 2u : y) * 4u : NULL;
        unsigned previous = 0;
        for (x = 0; x < 8; ++x) {
            unsigned pen = src ? (src[x / 2u] >> (x & 1u ? 0 : 4)) & 15u : 0;
            unsigned color = large && !pen ? previous : pen;
            previous = pen;
            ink[y][x] = (uint8_t)color;
            if (color) mask[y + 1u] |= (uint8_t)(1u << x);
        }
    }
    for (y = 0; y < 8; ++y) {
        unsigned near_bits = mask[y] | mask[y + 1u] | mask[y + 2u];
        unsigned fill = style == MVC_MODE_PAUSE_PANEL ? 255u :
            style == MVC_MODE_OPTION_HALO ?
            (near_bits | (near_bits << 1) | (near_bits >> 1)) : 0;
        for (x = 0; x < 8; ++x)
            if (!ink[y][x] && (fill & (1u << x))) ink[y][x] = 15;
        for (x = 0; x < 8; x += 2)
            dst[x / 2u] = (uint8_t)((ink[y][x] << 4) | ink[y][x + 1u]);
        if (y < 7u) dst += stride;
    }
}

/* AvP highlights the words themselves. Keep the cursor in the text for
 * non-graphical readers. The in-game pause menu owns its own markers. */
static char visible_cell(const MVC_mode_frame *frame, unsigned row,
                         const char *line, unsigned x)
{
    if (!x && row >= 1u && row <= 4u && frame->lines[row].highlighted &&
        (frame->style == MVC_MODE_TITLE_LIST || frame->style == MVC_MODE_OPTION_HALO))
        return ' ';
    return line[x];
}

MVC_pause_status mvc_modes_raster(uint8_t screen, const MVC_pause_text *text,
    const MVC_mode_font *font, uint8_t *pixels, size_t capacity, MVC_mode_frame *frame)
{
    MVC_mode_frame next;
    uint8_t widths[MVC_PAUSE_TEXT_ROWS];
    unsigned i, x;
    MVC_pause_status status;
    if (!frame) return MVC_PAUSE_ERR_ARGUMENT;
    status = mvc_modes_layout(screen, text, &next);
    if (status != MVC_PAUSE_OK) return status;
    if (next.texture_bytes > capacity || (next.texture_bytes && (!font || !pixels)))
        return MVC_PAUSE_ERR_ARGUMENT;
    /* An incomplete font must not leave a half-painted menu. */
    for (i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        for (x = 0; text->row[i][x]; ++x) {
            char ch = visible_cell(&next, i, text->row[i], x);
            unsigned k;
            if (ch == ' ') continue;
            for (k = 0; k < 32u && !font->glyph[ch - '!'][k]; ++k) {}
            if (k == 32u) return MVC_PAUSE_ERR_MISSING;
        }
        widths[i] = (uint8_t)x;
    }
    for (i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        unsigned stride = widths[i] * 4u;
        int heading = i == 0 && next.header_rows == 2u;
        if (!stride) continue;
        for (x = 0; x < widths[i]; ++x) {
            char ch = visible_cell(&next, i, text->row[i], x);
            const uint8_t *glyph = ch == ' ' ? NULL : font->glyph[ch - '!'];
            uint8_t *cell = pixels + x * 4u;
            int large = heading && mvc_modes_accent(&next, i, ch);
            if (heading) {
                draw_cell(cell, stride, large ? glyph : NULL, large, next.style);
                cell += stride * 8u;
                if (large) glyph += 16;
            }
            draw_cell(cell, stride, glyph, large, next.style);
        }
        pixels += stride * (heading ? 16u : 8u);
    }
    *frame = next;
    return MVC_PAUSE_OK;
}

/* Like sat_v1_cmd + the MvC clear polygon. Leave a whole END command
 * between this list and its textures. Never borrow tile cache slots. */
#define FIRST_SPRITE 0x60u
#define COMMAND_BYTES 32u
#define TABLE_LIMIT ((MVC_MODE_TAIL - FIRST_SPRITE) / COMMAND_BYTES - 1u)
_Static_assert(TABLE_LIMIT > MVC_MODE_MEMO, "tail overlaps memoized commands");
_Static_assert(MVC_MODE_LOADER - MVC_MODE_TAIL == 4096u &&
    MVC_MODE_TABLE_BYTES - MVC_MODE_LOADER == 512u, "selector and loader budget");

static void write_word(uint8_t *p, unsigned value)
{
    p[0] = (uint8_t)(value >> 8);
    p[1] = (uint8_t)value;
}

static unsigned menu_pen(unsigned p, unsigned accent)
{
    if (p == 15u) return 3u;
    if (p == 2u) return 4u;
    return p ? 1u + accent : 0u;
}

/* Refusals that need no look at the list. frame is scratch on failure. */
static MVC_pause_status table_admit(uint8_t screen, const MVC_pause_text *text,
    const MVC_mode_target *target, MVC_mode_frame *frame)
{
    MVC_pause_status status;
    if ((target->base && target->base != MVC_MODE_TABLE_BYTES) ||
        screen > MVC_MODES_PAUSE_VIEW) return MVC_PAUSE_ERR_ARGUMENT;
    if (target->back_ready != 1u || target->readout) return MVC_PAUSE_ERR_STATE;
    status = mvc_modes_layout(screen, text, frame);
    if (status != MVC_PAUSE_OK) return status;
    if ((unsigned)target->commands + mvc_pause_text_commands(text) > TABLE_LIMIT ||
        (frame->texture_bytes && target->bank95_free != 1u))
        return MVC_PAUSE_ERR_STATE;
    return MVC_PAUSE_OK;
}

static MVC_pause_status font_check(const MVC_mode_font *font)
{
    unsigned i;
    if (!font) return MVC_PAUSE_ERR_ARGUMENT;
    for (i = 0; i < sizeof font->glyph; ++i) {
        unsigned pair = font->glyph[i / 32u][i % 32u];
        if ((pair >> 4) > 2u || (pair & 15u) > 2u) return MVC_PAUSE_ERR_TEXT;
    }
    return MVC_PAUSE_OK;
}

/* Recolor the rastered rows and write their commands and the new END. base
 * is the bank they will be drawn from, wherever the two buffers are now.
 * Returns the END. Cannot fail. */
static uint8_t *emit_rows(const MVC_pause_text *text, const MVC_mode_frame *frame,
    unsigned base, uint8_t *texture, uint8_t *cmd)
{
    unsigned i, j, source = base + MVC_MODE_TAIL;
    for (i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        unsigned width = 0, height = !i && frame->header_rows == 2u ? 16u : 8u, bytes;
        const char *line = text->row[i];
        while (line[width]) ++width;
        if (!width) continue;
        for (j = 0; j < COMMAND_BYTES; ++j) cmd[j] = 0;
        write_word(cmd + 4, 0x0880u);
        write_word(cmd + 6, 0xe5f0u);
        write_word(cmd + 8, source >> 3);
        write_word(cmd + 10, (width << 8) | height);
        write_word(cmd + 12, frame->lines[i].column * 8u);
        write_word(cmd + 14, frame->lines[i].row * 8u);
        /* Keep digits white beside yellow letters in a single header. */
        for (j = 0; j < width; ++j) {
            unsigned y, x, accent = (unsigned)mvc_modes_accent(frame, i, line[j]);
            for (y = 0; y < height; ++y) {
                uint8_t *p = texture + (y * width + j) * 4u;
                for (x = 0; x < 4; ++x)
                    p[x] = (uint8_t)((menu_pen(p[x] >> 4, accent) << 4) |
                                      menu_pen(p[x] & 15u, accent));
            }
        }
        bytes = width * height * 4u;
        texture += bytes;
        source += bytes;
        cmd += COMMAND_BYTES;
    }
    write_word(cmd, 0x8000u);
    return cmd;
}

MVC_pause_status mvc_modes_table(uint8_t screen, const MVC_pause_text *text,
    const MVC_mode_font *font, const MVC_mode_target *target, MVC_mode_frame *frame)
{
    uint16_t end;
    return mvc_modes_table_end(screen, text, font, target, frame, &end);
}

MVC_pause_status mvc_modes_table_end(uint8_t screen, const MVC_pause_text *text,
    const MVC_mode_font *font, const MVC_mode_target *target, MVC_mode_frame *frame,
    uint16_t *end)
{
    MVC_mode_frame next;
    unsigned k;
    uint8_t *cmd;
    MVC_pause_status status;
    if (!target || !target->table || !target->memo || !frame || !end)
        return MVC_PAUSE_ERR_ARGUMENT;
    status = table_admit(screen, text, target, &next);
    if (status != MVC_PAUSE_OK) return status;
    k = target->commands;
    /* MvC's clear polygon normally falls through to the title sprites.
     * Accept only that header or our own jump for this exact list. */
    uint8_t *clear = target->table + FIRST_SPRITE - COMMAND_BYTES;
    unsigned link = (target->base + FIRST_SPRITE + k * COMMAND_BYTES) >> 3;
    unsigned ctrl = (clear[0] << 8) | clear[1], dst = (clear[2] << 8) | clear[3];
    if (!(ctrl == 4u && dst == 0u) && !(ctrl == 0x1004u && dst == link))
        return MVC_PAUSE_ERR_STATE;
    cmd = target->table + FIRST_SPRITE + k * COMMAND_BYTES;
    /* A paused fight keeps its sprites. Its END must still be where the count
     * says, so an old menu, a label jump or a wrong count is refused. */
    if (screen == MVC_MODES_PAUSE_VIEW &&
        (ctrl != 4u || cmd[0] != 0x80u || cmd[1])) return MVC_PAUSE_ERR_STATE;
    if (next.texture_bytes) {
        status = font_check(font);
        if (status != MVC_PAUSE_OK) return status;
    }
    /* Raster checks capacity and every glyph before its first write. */
    status = mvc_modes_raster(screen, text, font, target->table + MVC_MODE_TAIL,
                              MVC_MODE_LOADER - MVC_MODE_TAIL, &next);
    if (status != MVC_PAUSE_OK) return status;
    cmd = emit_rows(text, &next, target->base, target->table + MVC_MODE_TAIL, cmd);
    /* The text rows and the END. */
    for (unsigned last = k + mvc_pause_text_commands(text); k <= last && k < MVC_MODE_MEMO; ++k)
        target->memo[k] = 0xffffffffu;
    /* Draw the clear on every page. ASSIGN bypasses the logo without
     * overwriting any title commands. NEXT restores it on Back. */
    write_word(clear + 2, next.hide_title_sprites ? link : 0u);
    write_word(clear, next.hide_title_sprites ? 0x1004u : 4u);
    *end = (uint16_t)(cmd - target->table);
    *frame = next;
    return MVC_PAUSE_OK;
}

MVC_pause_status mvc_modes_pause_patch(const MVC_mode_pause_list *list,
    const MVC_pause_text *text, const MVC_mode_font *font, MVC_mode_pause_patch *patch)
{
    MVC_mode_target target = {0}; /* no table or memo, only the admission fields */
    MVC_mode_frame next;
    MVC_pause_status status;
    unsigned k, entries;
    if (!list || !patch) return MVC_PAUSE_ERR_ARGUMENT;
    k = list->commands;
    target.base = list->base;
    target.commands = list->commands;
    target.back_ready = list->back_ready;
    target.bank95_free = list->bank95_free;
    target.readout = list->readout;
    status = table_admit(MVC_MODES_PAUSE_VIEW, text, &target, &next);
    if (status != MVC_PAUSE_OK) return status;
    if (list->control != 4u || list->link || list->native_end != 0x8000u)
        return MVC_PAUSE_ERR_STATE;
    if (next.texture_bytes) {
        status = font_check(font);
        if (status != MVC_PAUSE_OK) return status;
    }
    /* The last refusal. Nothing in patch has been written before this. */
    status = mvc_modes_raster(MVC_MODES_PAUSE_VIEW, text, font, patch->texture,
                              sizeof patch->texture, &next);
    if (status != MVC_PAUSE_OK) return status;
    (void)emit_rows(text, &next, list->base, patch->texture, patch->commands);
    entries = mvc_pause_text_commands(text) + 1u;
    patch->command_offset = (uint16_t)(FIRST_SPRITE + k * COMMAND_BYTES);
    patch->command_bytes = (uint16_t)((entries - 1u) * COMMAND_BYTES + 2u);
    patch->end = (uint16_t)(patch->command_offset + patch->command_bytes - 2u);
    /* Even an empty span must start no further than one past the memo. */
    if (k > MVC_MODE_MEMO) k = MVC_MODE_MEMO;
    if (entries > MVC_MODE_MEMO - k) entries = MVC_MODE_MEMO - k;
    patch->memo_first = (uint16_t)k;
    patch->memo_count = (uint16_t)entries;
    patch->frame = next;
    return MVC_PAUSE_OK;
}

static void store_words(volatile uint16_t *to, const uint8_t *from, unsigned bytes)
{
    for (; bytes; bytes -= 2u, from += 2)
        *to++ = (uint16_t)((from[0] << 8) | from[1]);
}

MVC_pause_status mvc_modes_pause_commit(volatile uint16_t *bank, uint32_t capacity,
    uint32_t base, uint32_t count, uint32_t flags, uint32_t *memo,
    const MVC_mode_font *font, const MVC_pause_text *text, MVC_mode_pause_patch *patch)
{
    MVC_mode_pause_list list;
    MVC_pause_status status;
    volatile uint32_t *entry;
    volatile uint16_t *end;
    unsigned i;
    if (!bank || ((uintptr_t)bank & 1u) || capacity < MVC_MODE_TABLE_BYTES ||
        (base && base != MVC_MODE_TABLE_BYTES) || !memo || !patch ||
        (flags & ~(uint32_t)MVC_MODE_COMMIT_FLAGS)) return MVC_PAUSE_ERR_ARGUMENT;
    /* Before the first read: the bank must be ours and the END inside it. */
    if ((flags & (MVC_MODE_COMMIT_IDLE | MVC_MODE_COMMIT_READOUT)) != MVC_MODE_COMMIT_IDLE ||
        count > TABLE_LIMIT) return MVC_PAUSE_ERR_STATE;
    end = bank + (FIRST_SPRITE + count * COMMAND_BYTES) / 2u;
    list.base = (uint16_t)base;
    list.commands = (uint16_t)count;
    list.control = bank[(FIRST_SPRITE - COMMAND_BYTES) / 2u];
    list.link = bank[(FIRST_SPRITE - COMMAND_BYTES) / 2u + 1u];
    list.native_end = *end;
    list.back_ready = 1;
    list.bank95_free = (uint8_t)((flags & MVC_MODE_COMMIT_BANK95) != 0u);
    list.readout = 0;
    status = mvc_modes_pause_patch(&list, text, font, patch);
    if (status != MVC_PAUSE_OK) return status;
    /* Volatile here too, so no memo store can sink below the bank stores. */
    entry = memo + patch->memo_first;
    for (i = patch->memo_count; i; --i) *entry++ = 0xffffffffu;
    store_words(bank + MVC_MODE_TAIL / 2u, patch->texture, patch->frame.texture_bytes);
    store_words(end + 1, patch->commands + 2, patch->command_bytes - 2u);
    store_words(end, patch->commands, 2);
    return MVC_PAUSE_OK;
}

/* The pause view has no heading, so every row is 8 dots high and one accent
 * holds for all its cells. The panel fills every clear dot (pen 15). */
MVC_pause_status mvc_modes_pause_commit_direct(volatile uint16_t *bank, uint32_t capacity,
    uint32_t base, uint32_t count, uint32_t flags, uint32_t *memo,
    const MVC_pause_mono *font, const MVC_pause_text *text, MVC_mode_pause_spans *spans)
{
    MVC_mode_target target = {0}; /* no table or memo, only the admission fields */
    MVC_mode_frame frame;
    MVC_pause_status status;
    volatile uint32_t *entry;
    volatile uint16_t *end, *cmd, *to;
    unsigned i, x, first, entries, source;
    if (!bank || ((uintptr_t)bank & 1u) || capacity < MVC_MODE_TABLE_BYTES ||
        (base && base != MVC_MODE_TABLE_BYTES) || !memo || !spans ||
        (flags & ~(uint32_t)MVC_MODE_COMMIT_FLAGS)) return MVC_PAUSE_ERR_ARGUMENT;
    if ((flags & (MVC_MODE_COMMIT_IDLE | MVC_MODE_COMMIT_READOUT)) != MVC_MODE_COMMIT_IDLE ||
        count > TABLE_LIMIT) return MVC_PAUSE_ERR_STATE;
    target.base = (uint16_t)base;
    target.commands = (uint16_t)count;
    target.back_ready = 1;
    target.bank95_free = (uint8_t)((flags & MVC_MODE_COMMIT_BANK95) != 0u);
    status = table_admit(MVC_MODES_PAUSE_VIEW, text, &target, &frame);
    if (status != MVC_PAUSE_OK) return status;
    cmd = bank + (FIRST_SPRITE - COMMAND_BYTES) / 2u;
    end = bank + (FIRST_SPRITE + count * COMMAND_BYTES) / 2u;
    if (cmd[0] != 4u || cmd[1] || *end != 0x8000u) return MVC_PAUSE_ERR_STATE;
    if (frame.texture_bytes) {
        if (!font) return MVC_PAUSE_ERR_ARGUMENT;
        if (frame.texture_bytes > MVC_MODE_LOADER - MVC_MODE_TAIL) return MVC_PAUSE_ERR_ARGUMENT;
    }
    for (i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        const char *p = text->row[i];
        for (; *p; ++p) {
            if (*p == ' ') continue;
            for (x = 0; x < 8u && !font->glyph[*p - '!'][x]; ++x) {}
            if (x == 8u) return MVC_PAUSE_ERR_MISSING;
        }
    }

    /* Nothing below can fail. The native END stands until the last store. */
    entries = mvc_pause_text_commands(text) + 1u;
    spans->texture_bytes = frame.texture_bytes;
    spans->command_offset = (uint16_t)(FIRST_SPRITE + count * COMMAND_BYTES);
    spans->command_bytes = (uint16_t)((entries - 1u) * COMMAND_BYTES + 2u);
    spans->end = (uint16_t)(spans->command_offset + spans->command_bytes - 2u);
    first = count < MVC_MODE_MEMO ? (unsigned)count : MVC_MODE_MEMO;
    if (entries > MVC_MODE_MEMO - first) entries = MVC_MODE_MEMO - first;
    spans->memo_first = (uint16_t)first;
    spans->memo_count = (uint16_t)entries;
    for (entry = memo + first; entries; --entries) *entry++ = 0xffffffffu;

    cmd = end;
    to = bank + MVC_MODE_TAIL / 2u;
    source = (unsigned)(base + MVC_MODE_TAIL) >> 3;
    for (i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        const char *row = text->row[i];
        uint8_t pens[2];
        unsigned width = 0, y;
        while (row[width]) ++width;
        if (!width) continue;
        for (x = 0; x < 2u; ++x)
            pens[x] = (uint8_t)menu_pen(x ? x : 15u, frame.lines[i].highlighted);
        for (y = 0; y < 8u; ++y) {
            for (x = 0; x < width * 2u; ++x) {
                const char ch = row[x / 2u];
                unsigned dots = ch == ' ' ? 0u : font->glyph[ch - '!'][y];
                if (!(x & 1u)) dots >>= 4;
                *to++ = mvc_pause_mono_word(dots, pens);
            }
        }
        if (cmd != end) cmd[0] = 0;
        cmd[1] = 0;
        cmd[2] = 0x0880u;
        cmd[3] = 0xe5f0u;
        cmd[4] = (uint16_t)source;
        cmd[5] = (uint16_t)((width << 8) | 8u);
        cmd[6] = (uint16_t)(frame.lines[i].column * 8u);
        cmd[7] = (uint16_t)(frame.lines[i].row * 8u);
        for (x = 8; x < COMMAND_BYTES / 2u; ++x) cmd[x] = 0;
        source += width * 4u; /* 32 bytes a cell, in units of 8 */
        cmd += COMMAND_BYTES / 2u;
    }
    *cmd = 0x8000u;
    if (cmd != end) *end = 0;
    return MVC_PAUSE_OK;
}
