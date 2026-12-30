/* HOME-07 Local and First-to-2, 3, 5 set scoring.
 * Portable C11. Event driven: nothing here runs during a fight.
 * The caller owns all state and performs every returned intent. */
#ifndef MVC_HOME_SCORING_H
#define MVC_HOME_SCORING_H

#include <stddef.h>
#include <stdint.h>

#define MVC_SCORING_NO_SIDE ((uint8_t)0xffu)
#define MVC_SCORING_STATE_TAG ((uint16_t)0x5337u)
#define MVC_SCORING_WINS_MAX ((uint16_t)0xffffu)
/* Enough for every line mvc_scoring_format can produce, with terminator. */
#define MVC_SCORING_TEXT_CAPACITY 32u

/* Stable values: a HOME-04 settings record may store the mode byte. */
enum {
    MVC_SCORING_MODE_LOCAL = 0, /* running tally, no target */
    MVC_SCORING_MODE_FIRST_TO_2 = 1,
    MVC_SCORING_MODE_FIRST_TO_3 = 2,
    MVC_SCORING_MODE_FIRST_TO_5 = 3,
    MVC_SCORING_MODE_COUNT = 4
};

enum {
    MVC_SCORING_CONTEXT_VERSUS = 0,
    MVC_SCORING_CONTEXT_ARCADE = 1,
    MVC_SCORING_CONTEXT_PRACTICE = 2,
    MVC_SCORING_CONTEXT_COUNT = 3
};

/* What the adapter observed. FIGHTER_KO is one fighter of a team and never
 * completes a match. A double KO or level timeout is DRAW. The adapter takes
 * the winner from the game's own verdict, never from a pointer swap. */
enum {
    MVC_SCORING_EVENT_NONE = 0,
    MVC_SCORING_EVENT_FIGHTER_KO = 1,
    MVC_SCORING_EVENT_TEAM_KO = 2,
    MVC_SCORING_EVENT_TIMEOUT = 3,
    MVC_SCORING_EVENT_DRAW = 4,
    MVC_SCORING_EVENT_ABANDON = 5,
    MVC_SCORING_EVENT_COUNT = 6
};

/* Observation fields for mvc_scoring_translate. 0 always means the game has
 * not said. Map the traced game value explicitly, never cast it. */
enum {
    MVC_SCORING_SCOPE_UNKNOWN = 0,
    MVC_SCORING_SCOPE_FIGHTER = 1, /* point or reserve down, team still in */
    MVC_SCORING_SCOPE_ROUND = 2,   /* transition inside a match */
    MVC_SCORING_SCOPE_MATCH = 3,   /* the game ended the whole match */
    MVC_SCORING_SCOPE_COUNT = 4
};

enum {
    MVC_SCORING_CAUSE_UNKNOWN = 0,
    MVC_SCORING_CAUSE_KO = 1,
    MVC_SCORING_CAUSE_TIMEOUT = 2,
    MVC_SCORING_CAUSE_ABANDON = 3,
    MVC_SCORING_CAUSE_COUNT = 4
};

/* The winning team's side, not the fallen side or a physical port. */
enum {
    MVC_SCORING_OUTCOME_UNKNOWN = 0,
    MVC_SCORING_OUTCOME_P1 = 1,
    MVC_SCORING_OUTCOME_P2 = 2,
    MVC_SCORING_OUTCOME_DRAW = 3, /* declared by the game, not inferred */
    MVC_SCORING_OUTCOME_COUNT = 4
};

/* Same choices as HOME-03. Pause menu Restart maps to REMATCH, and Character
 * Select maps to TEAM. */
enum {
    MVC_SCORING_NAV_REMATCH = 0,
    MVC_SCORING_NAV_TEAM = 1,
    MVC_SCORING_NAV_STAGE = 2,
    MVC_SCORING_NAV_EXIT = 3,
    MVC_SCORING_NAV_COUNT = 4
};

enum {
    MVC_SCORING_MATCH_NONE = 0,
    MVC_SCORING_MATCH_LIVE = 1,
    MVC_SCORING_MATCH_LATCHED = 2
};

enum {
    MVC_SCORING_SET_OPEN = 0,
    MVC_SCORING_SET_SHOWING = 1, /* final score is up, waiting for continue */
    MVC_SCORING_SET_FINISHED = 2 /* continued, waiting for New Set or reset */
};

enum {
    MVC_SCORING_CONFIRM_NONE = 0,
    MVC_SCORING_CONFIRM_RESET = 1,
    MVC_SCORING_CONFIRM_NEW_SET = 2
};

enum {
    MVC_SCORING_OK = 0,
    MVC_SCORING_AWARDED,           /* one win added, set still open */
    MVC_SCORING_SET_WON,           /* one win added, target reached */
    MVC_SCORING_NO_AWARD,          /* draw or abandon latched */
    MVC_SCORING_SATURATED,         /* decisive, Local counter already full */
    MVC_SCORING_CLEARED,           /* score is now 0-0 */
    MVC_SCORING_UNCHANGED,         /* nothing to do */
    MVC_SCORING_CONFIRM_REQUIRED,  /* destructive request is now pending */
    MVC_SCORING_NOT_SCORED,        /* arcade or practice */
    MVC_SCORING_NOT_FINAL,         /* single fighter KO */
    /* Values from here on are refusals and never change state. */
    MVC_SCORING_ALREADY_LATCHED,   /* repeated result callback */
    MVC_SCORING_CONFLICT,          /* later callback disagrees, first stands */
    MVC_SCORING_STALE_MATCH,       /* token is not the current match */
    MVC_SCORING_MATCH_ACTIVE,
    MVC_SCORING_CONTINUE_REQUIRED,
    MVC_SCORING_NEW_SET_REQUIRED,
    MVC_SCORING_BAD_ARGUMENT,
    MVC_SCORING_BAD_STATE
};

/* Runtime work requested from the adapter. */
enum {
    MVC_SCORING_INTENT_REDRAW_SCORE = 0x01,
    MVC_SCORING_INTENT_SHOW_SET_RESULT = 0x02,
    MVC_SCORING_INTENT_HIDE_SET_RESULT = 0x04,
    MVC_SCORING_INTENT_ASK_CONFIRM = 0x08,
    MVC_SCORING_INTENT_HIDE_CONFIRM = 0x10,
    MVC_SCORING_INTENT_OFFER_NAVIGATION = 0x20, /* open the HOME-03 menu */
    MVC_SCORING_INTENT_OFFER_NEW_SET = 0x40
};

/* Actions the menu may enable now. A pending confirmation is modal. */
enum {
    MVC_SCORING_ACTION_BEGIN = 0x01,
    MVC_SCORING_ACTION_CONTINUE = 0x02,
    MVC_SCORING_ACTION_NEW_SET = 0x04,
    MVC_SCORING_ACTION_RESET = 0x08,
    MVC_SCORING_ACTION_CONFIRM = 0x10,
    MVC_SCORING_ACTION_CANCEL = 0x20,
    MVC_SCORING_ACTION_NAVIGATE = 0x40
};

/* Keep outside everything a match reset or rematch clears. Treat the fields
 * as private. They are visible so the adapter can place the state. */
typedef struct mvc_scoring_state {
    uint32_t match_serial; /* 0 until the first scored match */
    uint16_t wins[2];
    uint16_t tag;
    uint8_t mode;
    uint8_t set_phase;
    uint8_t match_phase;
    uint8_t latched_event;
    uint8_t latched_winner;
    uint8_t pending;
    uint8_t pending_mode;
    uint8_t reserved[3];
} mvc_scoring_state;

_Static_assert(sizeof(mvc_scoring_state) <= 32u, "HOME-07 state budget");

typedef struct mvc_scoring_result {
    uint8_t status;
    uint8_t intents;
} mvc_scoring_result;

/* One consistent snapshot of what the game declared. */
typedef struct mvc_scoring_observation {
    uint8_t scope;
    uint8_t cause;
    uint8_t outcome;
} mvc_scoring_observation;

typedef struct mvc_scoring_verdict {
    uint8_t status;
    uint8_t event;
    uint8_t winner;
} mvc_scoring_verdict;

typedef struct mvc_scoring_view {
    uint16_t wins[2];
    uint8_t mode;
    uint8_t target;      /* 0 in Local */
    uint8_t set_phase;
    uint8_t set_winner;  /* 0, 1 or NO_SIDE */
    uint8_t last_event;  /* latched event of the current match, or NONE */
    uint8_t last_winner; /* 0, 1 or NO_SIDE */
    uint8_t pending;
    uint8_t pending_mode;
    uint8_t actions;
} mvc_scoring_view;

/* Wins needed. 0 for Local and for an invalid mode; check validity apart. */
uint8_t mvc_scoring_target(uint8_t mode);
int mvc_scoring_mode_valid(uint8_t mode);
int mvc_scoring_state_valid(const mvc_scoring_state *state);

/* Once per power-on session. Use New Set or Reset afterwards: init restarts
 * match tokens, so a late callback could otherwise match a new token. */
mvc_scoring_result mvc_scoring_init(mvc_scoring_state *state, uint8_t mode);

/* Call once at a committed match start. On OK, *token names this match. For
 * arcade or practice, *token is 0 and nothing is scored. Refusals leave
 * *token alone. Starting a match cancels a pending confirmation. */
mvc_scoring_result mvc_scoring_match_begin(mvc_scoring_state *state,
                                           uint8_t context, uint32_t *token);

/* Stateless. OK: report event and winner with the token captured when the
 * observed match began, never one read at callback time. Reporting latches
 * duplicates and refuses stale tokens.
 * NOT_FINAL: report nothing. Either the match goes on, or its cause or
 * outcome is still unknown, so observe again.
 * BAD_ARGUMENT: NULL, out of range, or an abandoned match with an outcome.
 * Anything but OK yields NONE and NO_SIDE, which a report also refuses. */
mvc_scoring_verdict mvc_scoring_translate(const mvc_scoring_observation *seen);

/* Safe to call repeatedly. TEAM_KO and TIMEOUT need winner 0 or 1. DRAW and
 * ABANDON need NO_SIDE. FIGHTER_KO accepts either form. */
mvc_scoring_result mvc_scoring_match_report(mvc_scoring_state *state,
                                            uint32_t token, uint8_t event,
                                            uint8_t winner);

/* Call after HOME-03 or HOME-05 resolves a choice, before teardown. Leaving a
 * live match abandons it. Score is preserved for every choice, including
 * Exit. Returns NO_AWARD when a live match was abandoned. */
mvc_scoring_result mvc_scoring_navigate(mvc_scoring_state *state,
                                        uint8_t navigation);

/* Dismiss the final score. */
mvc_scoring_result mvc_scoring_continue(mvc_scoring_state *state);

/* Immediate at 0-0 or after a finished set. Otherwise it would discard a
 * running score, so it needs confirmation. Also the way to change mode. */
mvc_scoring_result mvc_scoring_request_new_set(mvc_scoring_state *state,
                                               uint8_t mode);

/* Always needs confirmation unless the score is already 0-0. */
mvc_scoring_result mvc_scoring_request_reset(mvc_scoring_state *state);

/* kind must name the pending request. Drive it from a fresh button edge. */
mvc_scoring_result mvc_scoring_confirm(mvc_scoring_state *state, uint8_t kind);
mvc_scoring_result mvc_scoring_cancel(mvc_scoring_state *state);

/* OK, BAD_ARGUMENT or BAD_STATE. The view is untouched on failure. */
uint8_t mvc_scoring_get_view(const mvc_scoring_state *state,
                             mvc_scoring_view *view);

/* One ASCII line. Returns length without terminator. Returns 0 and an empty
 * string if it does not fit or the state is invalid. */
size_t mvc_scoring_format(const mvc_scoring_state *state, char *text,
                          size_t capacity);

#endif
