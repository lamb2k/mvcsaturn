#include "home_scoring.h"

static mvc_scoring_result scoring_result(unsigned status, unsigned intents)
{
    mvc_scoring_result result;
    result.status = (uint8_t)status;
    result.intents = (uint8_t)intents;
    return result;
}

static int is_side(uint8_t side)
{
    return side == 0u || side == 1u;
}

/* Match completion events only. */
static int event_winner_valid(uint8_t event, uint8_t winner)
{
    switch (event) {
    case MVC_SCORING_EVENT_TEAM_KO:
    case MVC_SCORING_EVENT_TIMEOUT:
        return is_side(winner);
    case MVC_SCORING_EVENT_DRAW:
    case MVC_SCORING_EVENT_ABANDON:
        return winner == MVC_SCORING_NO_SIDE;
    default:
        return 0;
    }
}

static int score_is_zero(const mvc_scoring_state *state)
{
    return state->wins[0] == 0u && state->wins[1] == 0u;
}

static unsigned clear_pending(mvc_scoring_state *state)
{
    if (state->pending == MVC_SCORING_CONFIRM_NONE) {
        return 0u;
    }
    state->pending = MVC_SCORING_CONFIRM_NONE;
    state->pending_mode = 0u;
    return MVC_SCORING_INTENT_HIDE_CONFIRM;
}

static void latch(mvc_scoring_state *state, uint8_t event, uint8_t winner)
{
    state->match_phase = MVC_SCORING_MATCH_LATCHED;
    state->latched_event = event;
    state->latched_winner = winner;
}

/* The match latch and serial survive, so a late repeat of the last result
 * cannot score in the new set. */
static mvc_scoring_result start_set(mvc_scoring_state *state, uint8_t mode)
{
    unsigned intents = clear_pending(state);
    state->wins[0] = 0u;
    state->wins[1] = 0u;
    state->mode = mode;
    state->set_phase = MVC_SCORING_SET_OPEN;
    intents |= MVC_SCORING_INTENT_REDRAW_SCORE;
    /* Before the first match there is no post-match menu to return to. */
    if (state->match_phase == MVC_SCORING_MATCH_LATCHED) {
        intents |= MVC_SCORING_INTENT_OFFER_NAVIGATION;
    }
    return scoring_result(MVC_SCORING_CLEARED, intents);
}

/* Shared gate for set commands: OK when the score may be edited. */
static unsigned edit_gate(const mvc_scoring_state *state)
{
    if (!mvc_scoring_state_valid(state)) {
        return MVC_SCORING_BAD_STATE;
    }
    if (state->match_phase == MVC_SCORING_MATCH_LIVE) {
        return MVC_SCORING_MATCH_ACTIVE;
    }
    if (state->set_phase == MVC_SCORING_SET_SHOWING) {
        return MVC_SCORING_CONTINUE_REQUIRED;
    }
    return MVC_SCORING_OK;
}

int mvc_scoring_mode_valid(uint8_t mode)
{
    return mode < MVC_SCORING_MODE_COUNT;
}

uint8_t mvc_scoring_target(uint8_t mode)
{
    switch (mode) {
    case MVC_SCORING_MODE_FIRST_TO_2:
        return 2u;
    case MVC_SCORING_MODE_FIRST_TO_3:
        return 3u;
    case MVC_SCORING_MODE_FIRST_TO_5:
        return 5u;
    default:
        return 0u;
    }
}

int mvc_scoring_state_valid(const mvc_scoring_state *state)
{
    uint8_t target;
    uint8_t winner;

    if (state == NULL || state->tag != MVC_SCORING_STATE_TAG ||
        !mvc_scoring_mode_valid(state->mode) || state->reserved[0] != 0u ||
        state->reserved[1] != 0u || state->reserved[2] != 0u) {
        return 0;
    }
    target = mvc_scoring_target(state->mode);
    winner = state->latched_winner;

    switch (state->match_phase) {
    case MVC_SCORING_MATCH_NONE:
    case MVC_SCORING_MATCH_LIVE:
        if ((state->match_phase == MVC_SCORING_MATCH_NONE) !=
                (state->match_serial == 0u) ||
            state->latched_event != MVC_SCORING_EVENT_NONE ||
            winner != MVC_SCORING_NO_SIDE) {
            return 0;
        }
        break;
    case MVC_SCORING_MATCH_LATCHED:
        if (state->match_serial == 0u ||
            !event_winner_valid(state->latched_event, winner)) {
            return 0;
        }
        break;
    default:
        return 0;
    }

    switch (state->set_phase) {
    case MVC_SCORING_SET_OPEN:
        if (target != 0u &&
            (state->wins[0] >= target || state->wins[1] >= target)) {
            return 0;
        }
        break;
    case MVC_SCORING_SET_SHOWING:
    case MVC_SCORING_SET_FINISHED:
        /* The last latched match must be the one that won the set. */
        if (target == 0u || state->match_phase != MVC_SCORING_MATCH_LATCHED ||
            !is_side(winner) || state->wins[winner] != target ||
            state->wins[1u - winner] >= target) {
            return 0;
        }
        break;
    default:
        return 0;
    }

    switch (state->pending) {
    case MVC_SCORING_CONFIRM_NONE:
        return state->pending_mode == 0u;
    case MVC_SCORING_CONFIRM_RESET:
        if (state->pending_mode != 0u) {
            return 0;
        }
        break;
    case MVC_SCORING_CONFIRM_NEW_SET:
        if (!mvc_scoring_mode_valid(state->pending_mode) ||
            state->set_phase != MVC_SCORING_SET_OPEN) {
            return 0;
        }
        break;
    default:
        return 0;
    }
    return state->match_phase != MVC_SCORING_MATCH_LIVE &&
           state->set_phase != MVC_SCORING_SET_SHOWING && !score_is_zero(state);
}

mvc_scoring_result mvc_scoring_init(mvc_scoring_state *state, uint8_t mode)
{
    if (state == NULL || !mvc_scoring_mode_valid(mode)) {
        return scoring_result(MVC_SCORING_BAD_ARGUMENT, 0u);
    }
    state->match_serial = 0u;
    state->wins[0] = 0u;
    state->wins[1] = 0u;
    state->tag = MVC_SCORING_STATE_TAG;
    state->mode = mode;
    state->set_phase = MVC_SCORING_SET_OPEN;
    state->match_phase = MVC_SCORING_MATCH_NONE;
    state->latched_event = MVC_SCORING_EVENT_NONE;
    state->latched_winner = MVC_SCORING_NO_SIDE;
    state->pending = MVC_SCORING_CONFIRM_NONE;
    state->pending_mode = 0u;
    state->reserved[0] = 0u;
    state->reserved[1] = 0u;
    state->reserved[2] = 0u;
    return scoring_result(MVC_SCORING_OK, MVC_SCORING_INTENT_REDRAW_SCORE);
}

mvc_scoring_result mvc_scoring_match_begin(mvc_scoring_state *state,
                                           uint8_t context, uint32_t *token)
{
    unsigned gate;
    unsigned intents;

    if (state == NULL || token == NULL ||
        context >= MVC_SCORING_CONTEXT_COUNT) {
        return scoring_result(MVC_SCORING_BAD_ARGUMENT, 0u);
    }
    gate = edit_gate(state);
    if (gate != MVC_SCORING_OK) {
        return scoring_result(gate, 0u);
    }
    if (context != MVC_SCORING_CONTEXT_VERSUS) {
        *token = 0u;
        return scoring_result(MVC_SCORING_NOT_SCORED, clear_pending(state));
    }
    if (state->set_phase == MVC_SCORING_SET_FINISHED) {
        return scoring_result(MVC_SCORING_NEW_SET_REQUIRED,
                              MVC_SCORING_INTENT_OFFER_NEW_SET);
    }
    intents = clear_pending(state);
    /* 0 stays reserved for matches that are not scored. */
    state->match_serial =
        state->match_serial == UINT32_MAX ? 1u : state->match_serial + 1u;
    state->match_phase = MVC_SCORING_MATCH_LIVE;
    state->latched_event = MVC_SCORING_EVENT_NONE;
    state->latched_winner = MVC_SCORING_NO_SIDE;
    *token = state->match_serial;
    return scoring_result(MVC_SCORING_OK, intents);
}

mvc_scoring_verdict mvc_scoring_translate(const mvc_scoring_observation *seen)
{
    mvc_scoring_verdict verdict;

    verdict.status = MVC_SCORING_BAD_ARGUMENT;
    verdict.event = MVC_SCORING_EVENT_NONE;
    verdict.winner = MVC_SCORING_NO_SIDE;
    if (seen == NULL || seen->scope >= MVC_SCORING_SCOPE_COUNT ||
        seen->cause >= MVC_SCORING_CAUSE_COUNT ||
        seen->outcome >= MVC_SCORING_OUTCOME_COUNT) {
        return verdict;
    }
    if (seen->scope != MVC_SCORING_SCOPE_MATCH ||
        seen->cause == MVC_SCORING_CAUSE_UNKNOWN) {
        verdict.status = MVC_SCORING_NOT_FINAL;
        return verdict;
    }
    if (seen->cause == MVC_SCORING_CAUSE_ABANDON) {
        if (seen->outcome != MVC_SCORING_OUTCOME_UNKNOWN) {
            return verdict;
        }
        verdict.event = MVC_SCORING_EVENT_ABANDON;
    } else if (seen->outcome == MVC_SCORING_OUTCOME_UNKNOWN) {
        verdict.status = MVC_SCORING_NOT_FINAL;
        return verdict;
    } else if (seen->outcome == MVC_SCORING_OUTCOME_DRAW) {
        verdict.event = MVC_SCORING_EVENT_DRAW;
    } else {
        verdict.event = (uint8_t)(seen->cause == MVC_SCORING_CAUSE_KO
                                      ? MVC_SCORING_EVENT_TEAM_KO
                                      : MVC_SCORING_EVENT_TIMEOUT);
        verdict.winner =
            (uint8_t)(seen->outcome == MVC_SCORING_OUTCOME_P1 ? 0u : 1u);
    }
    verdict.status = MVC_SCORING_OK;
    return verdict;
}

mvc_scoring_result mvc_scoring_match_report(mvc_scoring_state *state,
                                            uint32_t token, uint8_t event,
                                            uint8_t winner)
{
    uint8_t target;

    if (state == NULL) {
        return scoring_result(MVC_SCORING_BAD_ARGUMENT, 0u);
    }
    if (event == MVC_SCORING_EVENT_FIGHTER_KO) {
        if (!is_side(winner) && winner != MVC_SCORING_NO_SIDE) {
            return scoring_result(MVC_SCORING_BAD_ARGUMENT, 0u);
        }
    } else if (!event_winner_valid(event, winner)) {
        return scoring_result(MVC_SCORING_BAD_ARGUMENT, 0u);
    }
    if (!mvc_scoring_state_valid(state)) {
        return scoring_result(MVC_SCORING_BAD_STATE, 0u);
    }
    if (token == 0u) {
        return scoring_result(MVC_SCORING_NOT_SCORED, 0u);
    }
    if (token != state->match_serial) {
        return scoring_result(MVC_SCORING_STALE_MATCH, 0u);
    }
    if (event == MVC_SCORING_EVENT_FIGHTER_KO) {
        return scoring_result(MVC_SCORING_NOT_FINAL, 0u);
    }
    if (state->match_phase == MVC_SCORING_MATCH_LATCHED) {
        /* Leaving after a finished match is normal, not a disagreement. */
        if (event == MVC_SCORING_EVENT_ABANDON ||
            (event == state->latched_event &&
             winner == state->latched_winner)) {
            return scoring_result(MVC_SCORING_ALREADY_LATCHED, 0u);
        }
        return scoring_result(MVC_SCORING_CONFLICT, 0u);
    }

    latch(state, event, winner);
    if (event == MVC_SCORING_EVENT_ABANDON) {
        return scoring_result(MVC_SCORING_NO_AWARD, 0u);
    }
    if (event == MVC_SCORING_EVENT_DRAW) {
        return scoring_result(MVC_SCORING_NO_AWARD,
                              MVC_SCORING_INTENT_REDRAW_SCORE |
                                  MVC_SCORING_INTENT_OFFER_NAVIGATION);
    }
    if (state->wins[winner] == MVC_SCORING_WINS_MAX) {
        return scoring_result(MVC_SCORING_SATURATED,
                              MVC_SCORING_INTENT_REDRAW_SCORE |
                                  MVC_SCORING_INTENT_OFFER_NAVIGATION);
    }
    state->wins[winner] = (uint16_t)(state->wins[winner] + 1u);
    target = mvc_scoring_target(state->mode);
    if (target != 0u && state->wins[winner] == target) {
        state->set_phase = MVC_SCORING_SET_SHOWING;
        return scoring_result(MVC_SCORING_SET_WON,
                              MVC_SCORING_INTENT_REDRAW_SCORE |
                                  MVC_SCORING_INTENT_SHOW_SET_RESULT);
    }
    return scoring_result(MVC_SCORING_AWARDED,
                          MVC_SCORING_INTENT_REDRAW_SCORE |
                              MVC_SCORING_INTENT_OFFER_NAVIGATION);
}

mvc_scoring_result mvc_scoring_navigate(mvc_scoring_state *state,
                                        uint8_t navigation)
{
    unsigned intents;

    if (state == NULL || navigation >= MVC_SCORING_NAV_COUNT) {
        return scoring_result(MVC_SCORING_BAD_ARGUMENT, 0u);
    }
    if (!mvc_scoring_state_valid(state)) {
        return scoring_result(MVC_SCORING_BAD_STATE, 0u);
    }
    if (state->set_phase == MVC_SCORING_SET_SHOWING) {
        return scoring_result(MVC_SCORING_CONTINUE_REQUIRED, 0u);
    }
    if (state->set_phase == MVC_SCORING_SET_FINISHED &&
        navigation == MVC_SCORING_NAV_REMATCH) {
        return scoring_result(MVC_SCORING_NEW_SET_REQUIRED,
                              MVC_SCORING_INTENT_OFFER_NEW_SET);
    }
    intents = clear_pending(state);
    if (state->match_phase == MVC_SCORING_MATCH_LIVE) {
        latch(state, MVC_SCORING_EVENT_ABANDON, MVC_SCORING_NO_SIDE);
        return scoring_result(MVC_SCORING_NO_AWARD, intents);
    }
    return scoring_result(MVC_SCORING_OK, intents);
}

mvc_scoring_result mvc_scoring_continue(mvc_scoring_state *state)
{
    if (state == NULL) {
        return scoring_result(MVC_SCORING_BAD_ARGUMENT, 0u);
    }
    if (!mvc_scoring_state_valid(state)) {
        return scoring_result(MVC_SCORING_BAD_STATE, 0u);
    }
    if (state->set_phase != MVC_SCORING_SET_SHOWING) {
        return scoring_result(MVC_SCORING_UNCHANGED, 0u);
    }
    state->set_phase = MVC_SCORING_SET_FINISHED;
    return scoring_result(MVC_SCORING_OK,
                          MVC_SCORING_INTENT_HIDE_SET_RESULT |
                              MVC_SCORING_INTENT_OFFER_NEW_SET |
                              MVC_SCORING_INTENT_OFFER_NAVIGATION);
}

mvc_scoring_result mvc_scoring_request_new_set(mvc_scoring_state *state,
                                               uint8_t mode)
{
    unsigned gate;

    if (state == NULL || !mvc_scoring_mode_valid(mode)) {
        return scoring_result(MVC_SCORING_BAD_ARGUMENT, 0u);
    }
    gate = edit_gate(state);
    if (gate != MVC_SCORING_OK) {
        return scoring_result(gate, 0u);
    }
    if (state->set_phase == MVC_SCORING_SET_FINISHED || score_is_zero(state)) {
        return start_set(state, mode);
    }
    state->pending = MVC_SCORING_CONFIRM_NEW_SET;
    state->pending_mode = mode;
    return scoring_result(MVC_SCORING_CONFIRM_REQUIRED,
                          MVC_SCORING_INTENT_ASK_CONFIRM);
}

mvc_scoring_result mvc_scoring_request_reset(mvc_scoring_state *state)
{
    unsigned gate;

    if (state == NULL) {
        return scoring_result(MVC_SCORING_BAD_ARGUMENT, 0u);
    }
    gate = edit_gate(state);
    if (gate != MVC_SCORING_OK) {
        return scoring_result(gate, 0u);
    }
    if (score_is_zero(state)) {
        return scoring_result(MVC_SCORING_UNCHANGED, 0u);
    }
    state->pending = MVC_SCORING_CONFIRM_RESET;
    state->pending_mode = 0u;
    return scoring_result(MVC_SCORING_CONFIRM_REQUIRED,
                          MVC_SCORING_INTENT_ASK_CONFIRM);
}

mvc_scoring_result mvc_scoring_confirm(mvc_scoring_state *state, uint8_t kind)
{
    uint8_t mode;

    if (state == NULL || (kind != MVC_SCORING_CONFIRM_RESET &&
                          kind != MVC_SCORING_CONFIRM_NEW_SET)) {
        return scoring_result(MVC_SCORING_BAD_ARGUMENT, 0u);
    }
    if (!mvc_scoring_state_valid(state)) {
        return scoring_result(MVC_SCORING_BAD_STATE, 0u);
    }
    if (state->pending != kind) {
        return scoring_result(MVC_SCORING_UNCHANGED, 0u);
    }
    mode = state->mode;
    if (kind == MVC_SCORING_CONFIRM_NEW_SET) {
        mode = state->pending_mode;
    }
    return start_set(state, mode);
}

mvc_scoring_result mvc_scoring_cancel(mvc_scoring_state *state)
{
    unsigned intents;

    if (state == NULL) {
        return scoring_result(MVC_SCORING_BAD_ARGUMENT, 0u);
    }
    if (!mvc_scoring_state_valid(state)) {
        return scoring_result(MVC_SCORING_BAD_STATE, 0u);
    }
    intents = clear_pending(state);
    return scoring_result(intents != 0u ? MVC_SCORING_OK
                                        : MVC_SCORING_UNCHANGED,
                          intents);
}

uint8_t mvc_scoring_get_view(const mvc_scoring_state *state,
                             mvc_scoring_view *view)
{
    unsigned actions = 0u;

    if (state == NULL || view == NULL) {
        return MVC_SCORING_BAD_ARGUMENT;
    }
    if (!mvc_scoring_state_valid(state)) {
        return MVC_SCORING_BAD_STATE;
    }
    if (state->pending != MVC_SCORING_CONFIRM_NONE) {
        actions = MVC_SCORING_ACTION_CONFIRM | MVC_SCORING_ACTION_CANCEL;
    } else if (state->set_phase == MVC_SCORING_SET_SHOWING) {
        actions = MVC_SCORING_ACTION_CONTINUE;
    } else if (state->match_phase == MVC_SCORING_MATCH_LIVE) {
        actions = MVC_SCORING_ACTION_NAVIGATE;
    } else {
        actions = MVC_SCORING_ACTION_NAVIGATE | MVC_SCORING_ACTION_NEW_SET;
        if (state->set_phase == MVC_SCORING_SET_OPEN) {
            actions |= MVC_SCORING_ACTION_BEGIN;
        }
        if (!score_is_zero(state)) {
            actions |= MVC_SCORING_ACTION_RESET;
        }
    }
    view->wins[0] = state->wins[0];
    view->wins[1] = state->wins[1];
    view->mode = state->mode;
    view->target = mvc_scoring_target(state->mode);
    view->set_phase = state->set_phase;
    view->set_winner = MVC_SCORING_NO_SIDE;
    if (state->set_phase != MVC_SCORING_SET_OPEN) {
        view->set_winner = state->latched_winner;
    }
    view->last_event = state->latched_event;
    view->last_winner = state->latched_winner;
    view->pending = state->pending;
    view->pending_mode = state->pending_mode;
    view->actions = (uint8_t)actions;
    return MVC_SCORING_OK;
}

/* The line is built in a full-size scratch buffer, so no bound is needed
 * while appending. Longest line: "P1 65535 - 65535 P2 LOCAL" (25). */
static size_t put_text(char *out, size_t at, const char *text)
{
    while (*text != '\0') {
        out[at++] = *text++;
    }
    return at;
}

static size_t put_number(char *out, size_t at, uint16_t number)
{
    char digits[5];
    size_t count = 0u;
    unsigned value = number;

    do {
        digits[count++] = (char)('0' + (int)(value % 10u));
        value /= 10u;
    } while (value != 0u);
    while (count != 0u) {
        out[at++] = digits[--count];
    }
    return at;
}

size_t mvc_scoring_format(const mvc_scoring_state *state, char *text,
                          size_t capacity)
{
    char line[MVC_SCORING_TEXT_CAPACITY];
    size_t length = 0u;
    size_t i;
    uint8_t target;

    if (text == NULL || capacity == 0u) {
        return 0u;
    }
    text[0] = '\0';
    if (!mvc_scoring_state_valid(state)) {
        return 0u;
    }
    target = mvc_scoring_target(state->mode);
    if (state->set_phase == MVC_SCORING_SET_OPEN) {
        length = put_text(line, length, "P1 ");
    } else {
        length = put_text(line, length,
                          state->latched_winner == 0u ? "P1 WINS "
                                                      : "P2 WINS ");
    }
    /* P1 score is always on the left, whoever won. */
    length = put_number(line, length, state->wins[0]);
    length = put_text(line, length, " - ");
    length = put_number(line, length, state->wins[1]);
    if (state->set_phase == MVC_SCORING_SET_OPEN) {
        length = put_text(line, length, " P2");
    }
    if (target == 0u) {
        length = put_text(line, length, " LOCAL");
    } else {
        length = put_text(line, length, " FIRST TO ");
        length = put_number(line, length, target);
    }
    if (length >= capacity) {
        return 0u;
    }
    for (i = 0u; i < length; ++i) {
        text[i] = line[i];
    }
    text[length] = '\0';
    return length;
}
