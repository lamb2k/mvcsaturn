#include "home_options.h"

int mvc_options_capture(MVC_home_sample *slot, uint32_t raw, uint8_t connected)
{
    if (!slot || connected > 3u) return 0;
    slot->raw[0] = (uint8_t)raw;
    slot->raw[1] = (uint8_t)(raw >> 8);
    slot->raw[2] = (uint8_t)(raw >> 16);
    slot->raw[3] = (uint8_t)(raw >> 24);
    slot->connected = connected;
    return 1;
}

int mvc_options_unpack(const MVC_home_sample *slot, mvc_controls_input *input)
{
    if (!slot || !input || slot->connected > 3u) return 0;
    input->raw[0] = (uint16_t)(slot->raw[0] | ((unsigned)slot->raw[1] << 8));
    input->raw[1] = (uint16_t)(slot->raw[2] | ((unsigned)slot->raw[3] << 8));
    input->connected = slot->connected;
    return 1;
}

static void dismiss(MVC_home_options *menu)
{
    static const MVC_selection_state idle = {0};
    menu->selection = idle;
    menu->armed = 0;
    menu->held_start = 0;
    menu->pending_pause = 0;
    menu->frozen_held[0] = menu->frozen_held[1] = 0;
    menu->wait_release = 3;
    menu->pending_menu = UINT8_MAX; /* ownership has not passed to play */
    menu->blocked_axes[0] = menu->blocked_axes[1] = 0;
}

int mvc_options_boot(MVC_home_options *menu, const MVC_secrets_storage *storage)
{
    int result = MVC_secrets_ERR_STORAGE;
    if (!menu) return MVC_secrets_ERR_ARGUMENT;
    dismiss(menu);
    menu->session = 0;
    menu->editing = 0;
    menu->applied = MVC_secrets_ORIGINAL;
    if (storage && storage->read)
        result = mvc_secrets_load(storage, &menu->applied);
    menu->draft = menu->applied;
    menu->storage_result = (uint8_t)result;
    return result;
}

int mvc_options_open(MVC_home_options *menu)
{
    if (!menu) return MVC_secrets_ERR_ARGUMENT;
    if (menu->editing) return MVC_secrets_ERR_STATE;
    dismiss(menu);
    menu->draft = menu->applied;
    menu->editing = 1;
    return MVC_secrets_OK;
}

int mvc_options_choose(MVC_home_options *menu, uint8_t option)
{
    if (!menu || option > MVC_secrets_ALWAYS) return MVC_secrets_ERR_ARGUMENT;
    if (!menu->editing) return MVC_secrets_ERR_STATE;
    menu->draft = option;
    return MVC_secrets_OK;
}

int mvc_options_cancel(MVC_home_options *menu)
{
    if (!menu) return MVC_secrets_ERR_ARGUMENT;
    if (!menu->editing) return MVC_secrets_ERR_STATE;
    menu->draft = menu->applied;
    menu->editing = 0;
    return MVC_secrets_OK;
}

int mvc_options_commit(MVC_home_options *menu, const MVC_secrets_storage *storage)
{
    int result = MVC_secrets_ERR_STORAGE;
    if (!menu || menu->draft > MVC_secrets_ALWAYS) return MVC_secrets_ERR_ARGUMENT;
    if (!menu->editing) return MVC_secrets_ERR_STATE;
    menu->applied = menu->draft;
    menu->editing = 0;
    if (storage && storage->read && storage->write)
        result = mvc_secrets_save(storage, menu->applied);
    menu->storage_result = (uint8_t)result;
    return result;
}

const char *mvc_options_choice(const MVC_home_options *menu)
{
    return menu && menu->draft == MVC_secrets_ALWAYS ? "Always Available" : "Original";
}

const char *mvc_options_status(const MVC_home_options *menu)
{
    if (!menu) return "Unavailable";
    if (menu->editing && menu->draft != menu->applied) return "Unsaved changes";
    switch (menu->storage_result) {
    case MVC_secrets_OK:          return "Saved";
    case MVC_secrets_ERR_MISSING: return "No save";
    case MVC_secrets_ERR_CORRUPT: return "Invalid save";
    case MVC_secrets_ERR_VERIFY:  return "Save unverified";
    default:                      return "Not saved";
    }
}

MVC_selection_status mvc_options_select(MVC_home_options *menu,
    const MVC_selection_config *build, const MVC_secrets_config *policy,
    uint8_t mode)
{
    MVC_selection_config next;
    if (!menu) return MVC_selection_BAD_ARGUMENT;
    dismiss(menu);
    if (menu->editing) return MVC_selection_BAD_PHASE;
    if (!build || !policy) return MVC_selection_BAD_ARGUMENT;
    /* Do not recycle loader tokens within one boot. */
    if (menu->session == UINT16_MAX) return MVC_selection_STALE;
    next = *build;
    /* A single practice owner must be able to pick both teams without
     * unlocking any fighters. Preserve explicit native selection requests. */
    if (mode != MVC_secrets_PRACTICE || next.pad[0] != next.pad[1] ||
        next.pad[0] >= MVC_controls_PORTS)
        next.flags |= MVC_selection_USE_ARCADE;
    next.session = ++menu->session;
    return mvc_home_select_begin(&menu->selection, &next, policy,
                                 menu->applied, mode, NULL, NULL);
}

/* Fixed active-high menu bits from HOME-04. Use the physical order of
 * saturn/rt/pad.c map_pad, independent of the gameplay profile and route. */
static uint16_t menu_buttons(uint16_t pad)
{
    unsigned buttons = 0;
    if (pad & MVC_controls_PAD_RIGHT) buttons |= MVC_selection_RIGHT;
    if (pad & MVC_controls_PAD_LEFT)  buttons |= MVC_selection_LEFT;
    if (pad & MVC_controls_PAD_DOWN)  buttons |= MVC_selection_DOWN;
    if (pad & MVC_controls_PAD_UP)    buttons |= MVC_selection_UP;
    if (pad & MVC_controls_PAD_X)     buttons |= MVC_selection_BUTTON1;
    if (pad & MVC_controls_PAD_Y)     buttons |= MVC_selection_BUTTON2;
    if (pad & MVC_controls_PAD_Z)     buttons |= MVC_selection_BUTTON3;
    if (pad & MVC_controls_PAD_A)     buttons |= MVC_selection_BUTTON4;
    if (pad & MVC_controls_PAD_B)     buttons |= MVC_selection_BUTTON5;
    if (pad & MVC_controls_PAD_C)     buttons |= MVC_selection_BUTTON6;
    return (uint16_t)buttons;
}

/* Absence is not a release. Observe even menu-owned samples so a real
 * release before START permits the very first gameplay attack. */
static void observe_presence(MVC_home_options *menu, const mvc_controls_input *input)
{
    for (unsigned p = 0; p < MVC_controls_PORTS; ++p) {
        unsigned bit = 1u << p;
        if (!(input->connected & bit)) menu->wait_release |= (uint8_t)bit;
        else if ((input->raw[p] & MVC_controls_PAD_ALL) == MVC_controls_PAD_ALL)
            menu->wait_release &= (uint8_t)~bit;
    }
}

/* HOME-05 reads physical Start independently of HOME-04's gameplay guard. */
static void remember_start(MVC_home_options *menu, const mvc_controls_input *input)
{
    menu->held_start = 0;
    for (unsigned p = 0; p < MVC_controls_PORTS; ++p)
        if ((input->connected & (1u << p)) && !(input->raw[p] & MVC_controls_PAD_START))
            menu->held_start |= (uint8_t)(1u << p);
}

MVC_selection_status mvc_options_poll(MVC_home_options *menu,
    mvc_controls_state *controls, const mvc_controls_input *sample,
    MVC_selection_intent *intent)
{
    const unsigned horizontal = MVC_selection_LEFT | MVC_selection_RIGHT;
    const unsigned vertical = MVC_selection_UP | MVC_selection_DOWN;
    mvc_controls_input input;
    mvc_controls_output output;
    uint16_t held[MVC_controls_PORTS] = {0};
    if (!menu || !controls || !sample || !intent) return MVC_selection_BAD_ARGUMENT;
    if (menu->pending_menu != UINT8_MAX) return MVC_selection_BAD_PHASE;
    if (sample->connected > 3u) return MVC_selection_BAD_INPUT;
    input = *sample;
    input.menu_active = 1;
    mvc_controls_step(controls, &input, &output);
    observe_presence(menu, &input);
    remember_start(menu, &input);
    menu->armed &= input.connected;
    for (unsigned p = 0; p < MVC_controls_PORTS; ++p) {
        unsigned bit = 1u << p;
        unsigned buttons = menu_buttons(output.menu_held[p]);
        unsigned blocked = menu->blocked_axes[p];
        /* Require a connected neutral sample at entry and after hotplug.
         * An absent pad must never arm itself by reporting neutral. */
        if (!(menu->armed & bit)) {
            menu->blocked_axes[p] = 0;
            if ((input.connected & bit) && !buttons) menu->armed |= (uint8_t)bit;
            continue;
        }
        /* Releasing just one of two opposing directions is not a new press. */
        if ((buttons & horizontal) == horizontal) blocked |= horizontal;
        if ((buttons & vertical) == vertical) blocked |= vertical;
        if (!(buttons & horizontal)) blocked &= ~horizontal;
        if (!(buttons & vertical)) blocked &= ~vertical;
        menu->blocked_axes[p] = (uint8_t)blocked;
        held[p] = (uint16_t)(buttons & ~blocked);
    }
    return mvc_selection_update(&menu->selection, held, intent);
}

MVC_selection_status mvc_options_start_play(MVC_home_options *menu,
    uint32_t unpublished)
{
    if (!menu) return MVC_selection_BAD_ARGUMENT;
    if (menu->selection.phase != MVC_selection_PHASE_STARTED ||
        menu->pending_menu != UINT8_MAX) return MVC_selection_BAD_PHASE;
    if (unpublished > 4u) return MVC_selection_BAD_INPUT;
    menu->pending_menu = (uint8_t)unpublished;
    return MVC_selection_OK;
}

MVC_selection_status mvc_options_play_sample(MVC_home_options *menu,
    mvc_controls_state *controls, const mvc_controls_input *sample,
    mvc_controls_output *out)
{
    static const mvc_controls_output empty = {0};
    mvc_controls_input input;
    if (!out) return MVC_selection_BAD_ARGUMENT;
    *out = empty;
    if (!menu || !controls || !sample) return MVC_selection_BAD_ARGUMENT;
    if (menu->selection.phase != MVC_selection_PHASE_STARTED ||
        menu->pending_menu == UINT8_MAX) return MVC_selection_BAD_PHASE;
    if (sample->connected > 3u) return MVC_selection_BAD_INPUT;
    input = *sample;
    observe_presence(menu, &input);
    if (menu->pending_menu) {
        /* Old samples still update HOME-04's held-button release guards.
         * Neither the completed selector nor the game receives their edges. */
        input.menu_active = 1;
        remember_start(menu, &input);
        mvc_controls_step(controls, &input, out);
        *out = empty;
        --menu->pending_menu;
    } else {
        input.menu_active = 0;
        for (unsigned p = 0; p < MVC_controls_PORTS; ++p) {
            if (menu->wait_release & (1u << p)) input.raw[p] = MVC_controls_PAD_NEUTRAL;
        }
        mvc_controls_step(controls, &input, out);
    }
    return MVC_selection_OK;
}

MVC_pause_status mvc_options_pause_sample(MVC_home_options *menu,
    MVC_pause_state *pause, mvc_controls_state *controls,
    const mvc_controls_input *sample, uint8_t safe, uint8_t openers,
    MVC_pause_decision *decision, mvc_controls_output *out)
{
    return mvc_options_pause_queued(menu, pause, controls, sample, safe, openers,
                                    0, 0, decision, out);
}

MVC_pause_status mvc_options_pause_queued(MVC_home_options *menu,
    MVC_pause_state *pause, mvc_controls_state *controls,
    const mvc_controls_input *sample, uint8_t safe, uint8_t openers,
    uint32_t queued, uint8_t prepolled,
    MVC_pause_decision *decision, mvc_controls_output *out)
{
    static const mvc_controls_output empty = {0};
    static const MVC_pause_decision withheld = {
        {0, 0}, 0, 0, 1, MVC_PAUSE_SCREEN_GAME, MVC_PAUSE_NO_OWNER, MVC_PAUSE_INTENT_NONE, 0
    };
    mvc_controls_input input;
    uint8_t old_wait, old_start, screen;
    uint16_t held[MVC_controls_PORTS];
    MVC_pause_status status;
    if (decision) *decision = withheld;
    if (out) *out = empty;
    if (!menu || !pause || !controls || !sample || !decision || !out ||
        sample->connected > 3u || openers > 3u || prepolled > 1u ||
        queued > 4u - prepolled) return MVC_PAUSE_ERR_ARGUMENT;
    if (menu->selection.phase != MVC_selection_PHASE_STARTED ||
        menu->pending_menu == UINT8_MAX) return MVC_PAUSE_ERR_STATE;
    if (menu->pending_menu) {
        /* No HOME-05 input until the last old selection poll has drained. */
        if (!mvc_pause_item_count(pause) || pause->screen != MVC_PAUSE_SCREEN_GAME)
            return MVC_PAUSE_ERR_STATE;
        return mvc_options_play_sample(menu, controls, sample, out) == MVC_selection_OK
            ? MVC_PAUSE_OK : MVC_PAUSE_ERR_STATE;
    }
    screen = pause->screen;
    if (menu->pending_pause && screen != MVC_PAUSE_SCREEN_MENU &&
        screen != MVC_PAUSE_SCREEN_RELEASE) return MVC_PAUSE_ERR_STATE;
    old_wait = menu->wait_release;
    old_start = menu->held_start;
    input = *sample;
    observe_presence(menu, sample);
    for (unsigned p = 0; p < MVC_controls_PORTS; ++p) {
        unsigned bit = 1u << p;
        if (!(sample->connected & bit) || (sample->raw[p] & MVC_controls_PAD_START))
            menu->held_start &= (uint8_t)~bit;
        if (menu->wait_release & bit) input.raw[p] = MVC_controls_PAD_NEUTRAL;
        else if (menu->held_start & bit) input.raw[p] |= MVC_controls_PAD_START;
        /* Feeding a neutral preview to the frozen menu clears old physical
         * edges without touching HOME-04 history. Keep each still-held bit
         * masked through release, allowing unrelated new buttons through. */
        held[p] = (uint16_t)(~(unsigned)input.raw[p] & MVC_controls_PAD_ALL);
        if (!(menu->pending_pause && screen == MVC_PAUSE_SCREEN_MENU))
            held[p] &= menu->frozen_held[p];
        input.raw[p] |= held[p];
        /* A filtered held button must not fake neutral at the release barrier. */
        if (screen == MVC_PAUSE_SCREEN_RELEASE && (sample->connected & bit) &&
            (sample->raw[p] & MVC_controls_PAD_ALL) != MVC_controls_PAD_ALL)
            safe = 0;
    }
    if (screen == MVC_PAUSE_SCREEN_RELEASE && menu->pending_pause > 1u) safe = 0;
    status = mvc_home_pause_step(pause, controls, &input, safe, openers, decision, out);
    if (status != MVC_PAUSE_OK) {
        menu->wait_release = old_wait;
        menu->held_start = old_start;
        return status;
    }
    menu->frozen_held[0] = held[0];
    menu->frozen_held[1] = held[1];
    if (menu->pending_pause) --menu->pending_pause;
    if (decision->intent == MVC_PAUSE_INTENT_FREEZE ||
        (screen != MVC_PAUSE_SCREEN_RELEASE && decision->screen == MVC_PAUSE_SCREEN_RELEASE))
        menu->pending_pause = (uint8_t)(queued + prepolled);
    return status;
}

static mvc_reset_result rematch_current(const mvc_reset_session *reset,
    const mvc_scoring_state *score, uint16_t release_token, uint32_t score_token)
{
    if (!reset || !score) return MVC_reset_BAD_ARGUMENT;
    if (!release_token || reset->token != release_token ||
        !score_token || score->match_serial != score_token) return MVC_reset_STALE;
    if (reset->phase != MVC_reset_PHASE_RELEASE ||
        reset->action != MVC_reset_ACTION_REMATCH || !mvc_scoring_state_valid(score) ||
        score->match_phase != MVC_SCORING_MATCH_LATCHED ||
        score->latched_event == MVC_SCORING_EVENT_ABANDON ||
        score->pending || score->set_phase != MVC_SCORING_SET_OPEN)
        return MVC_reset_BAD_PHASE;
    return MVC_reset_OK;
}

mvc_reset_result mvc_options_rematch_begin(MVC_rematch_guard *guard,
    const mvc_reset_session *reset, const mvc_scoring_state *score,
    uint16_t release_token, uint32_t score_token, uint32_t queued, uint8_t prepolled)
{
    mvc_reset_result status;
    if (!guard || prepolled > 1u || queued > 4u - prepolled) return MVC_reset_BAD_ARGUMENT;
    status = rematch_current(reset, score, release_token, score_token);
    if (status != MVC_reset_OK) return status;
    if (guard->release_token || guard->score_token) return MVC_reset_BAD_PHASE;
    guard->score_token = score_token;
    guard->release_token = release_token;
    guard->remaining = (uint8_t)(queued + prepolled);
    return MVC_reset_OK;
}

mvc_reset_result mvc_options_rematch_sample(MVC_rematch_guard *guard,
    mvc_reset_session *reset, mvc_scoring_state *score, MVC_home_options *menu,
    mvc_controls_state *controls, const mvc_controls_input *sample,
    uint32_t queued, uint8_t prepolled, const mvc_reset_manifest *manifest,
    const mvc_reset_residency *residency, uint32_t *next_token)
{
    static const uint16_t neutral[2] = {0, 0};
    mvc_controls_state next;
    mvc_reset_result status;
    if (!guard || !menu || !controls || !sample || !manifest || !residency ||
        !next_token || sample->connected > 3u || prepolled > 1u ||
        queued > 4u - prepolled || guard->remaining > 4u) return MVC_reset_BAD_ARGUMENT;
    status = rematch_current(reset, score, guard->release_token, guard->score_token);
    if (status != MVC_reset_OK) return status;
    if (menu->selection.phase != MVC_selection_PHASE_STARTED ||
        menu->pending_menu || menu->pending_pause) return MVC_reset_BAD_PHASE;
    if (guard->remaining) {
        --guard->remaining;
        return MVC_reset_WAITING;
    }
    /* Logical masks can omit reserved and unassigned inputs. */
    if (queued || prepolled || sample->connected != 3u ||
        (sample->raw[0] & sample->raw[1] & MVC_controls_PAD_ALL) != MVC_controls_PAD_ALL)
        return MVC_reset_WAITING;
    /* Validate the next routing before releasing the match. Keep the old
     * history intact if loading or either serialized transition refuses. */
    if (mvc_controls_init(&next, &controls->active) != MVC_controls_OK ||
        mvc_controls_set_route(&next, controls->route[0], controls->route[1])
            != MVC_controls_OK) return MVC_reset_BAD_INPUT;
    status = mvc_home_rematch_release(reset, score, guard->release_token,
        guard->score_token, neutral, 0, manifest, residency, next_token);
    if (status == MVC_reset_OK) {
        *controls = next;
        menu->wait_release = menu->held_start = 0;
        menu->frozen_held[0] = menu->frozen_held[1] = 0;
    }
    if (status == MVC_reset_OK || status == MVC_reset_RESOURCES_MISSING) {
        guard->release_token = 0;
        guard->score_token = 0;
    }
    return status;
}
