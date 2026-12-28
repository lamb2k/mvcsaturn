/* HOME-03 quick rematch, post-match navigation and shared match reset.
   Portable C11 decision logic. It performs no game, OS or hardware access.
   An adapter reads the current intent, does the work and acknowledges it. */
#ifndef MVC_reset_HOME_RESET_H
#define MVC_reset_HOME_RESET_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Logical gameplay mask, active high, CPS2 bit order. Not raw Saturn pad words. */
#define MVC_reset_KEY_RIGHT  0x0001u
#define MVC_reset_KEY_LEFT   0x0002u
#define MVC_reset_KEY_DOWN   0x0004u
#define MVC_reset_KEY_UP     0x0008u
#define MVC_reset_KEY_MASK   0x03ffu
/* Proposed menu keys. They match HOME-05: Saturn A (button 4), B (button 5). */
#define MVC_reset_KEY_ACCEPT 0x0080u
#define MVC_reset_KEY_CANCEL 0x0100u

#define MVC_reset_MAX_SETTINGS  8u
#define MVC_reset_MAX_REQUIRED  64u
#define MVC_reset_SETUP_BUDGET  128u
#define MVC_reset_CODEC_VERSION 1u
#define MVC_reset_CODEC_SIZE    102u

typedef enum mvc_reset_result {
    MVC_reset_OK = 0,
    MVC_reset_WAITING,           /* valid, but the condition is not met yet */
    MVC_reset_BAD_ARGUMENT,
    MVC_reset_BAD_INPUT,         /* bits outside the logical gameplay mask */
    MVC_reset_BAD_VOTE,
    MVC_reset_BAD_SETUP,
    MVC_reset_BAD_MANIFEST,
    MVC_reset_BAD_PHASE,
    MVC_reset_STALE,             /* acknowledgement for an earlier intent or match */
    MVC_reset_SCOPE,             /* changed something this menu may not change */
    MVC_reset_INELIGIBLE,
    MVC_reset_SETUP_CHANGED,     /* manifest belongs to a different setup */
    MVC_reset_BUILD_MISMATCH,
    MVC_reset_RESOURCES_MISSING,
    MVC_reset_STATE_MISMATCH,
    MVC_reset_CAPACITY,
    MVC_reset_CORRUPT,
    MVC_reset_UNSUPPORTED_VERSION
} mvc_reset_result;

typedef enum mvc_reset_action {
    MVC_reset_ACTION_NONE = 0,
    MVC_reset_ACTION_REMATCH,    /* 1..4 are the menu rows, in display order */
    MVC_reset_ACTION_TEAM,
    MVC_reset_ACTION_STAGE,
    MVC_reset_ACTION_EXIT,
    MVC_reset_ACTION_START,      /* first match from the menus; never a vote */
    MVC_reset_ACTION_RESTART     /* pause restart or practice loop; never a vote */
} mvc_reset_action;

typedef enum mvc_reset_phase {
    MVC_reset_PHASE_CLOSED = 0,
    MVC_reset_PHASE_PLAY,
    MVC_reset_PHASE_OFFER,
    MVC_reset_PHASE_SELECT_TEAM,
    MVC_reset_PHASE_SELECT_STAGE,
    MVC_reset_PHASE_TEARDOWN,
    MVC_reset_PHASE_LOAD,
    MVC_reset_PHASE_INITIALIZE,
    MVC_reset_PHASE_RELEASE,
    MVC_reset_PHASE_EXIT
} mvc_reset_phase;

/* Level-triggered request. Begin each token's work once. */
typedef enum mvc_reset_intent_kind {
    MVC_reset_INTENT_NONE = 0,
    MVC_reset_INTENT_RUN_MATCH,      /* gameplay owns input */
    MVC_reset_INTENT_SHOW_OFFER,     /* draw menu, call mvc_reset_poll_offer */
    MVC_reset_INTENT_SELECT_TEAM,
    MVC_reset_INTENT_SELECT_STAGE,
    MVC_reset_INTENT_TEAR_DOWN,      /* the game's normal teardown; idempotent */
    MVC_reset_INTENT_LOAD,           /* load what the plan reports missing */
    MVC_reset_INTENT_INITIALIZE,     /* the game's normal match initialization */
    MVC_reset_INTENT_HOLD_FOR_RELEASE, /* no game update, drain input, then release */
    MVC_reset_INTENT_EXIT_TO_MENU
} mvc_reset_intent_kind;

typedef struct mvc_reset_setting {
    uint16_t key;
    uint16_t value;
} mvc_reset_setting;

/* Team order is the array order: teams[player][0] is point, [1] is reserve.
   Four-entry arrays use P1 point, P1 reserve, P2 point, P2 reserve.
   Codes are the caller's verified identities. This module assigns no meaning. */
typedef struct mvc_reset_setup {
    uint32_t profiles[2];        /* nonzero; identifies bindings and version */
    uint32_t seed;
    int16_t positions[4][2];
    uint16_t health[4];
    uint16_t meter[2];
    int16_t camera[2];
    mvc_reset_setting settings[MVC_reset_MAX_SETTINGS]; /* ascending keys, rest zero */
    uint8_t teams[2][2];
    uint8_t partners[2];
    uint8_t uses[2];
    int8_t facing[4];            /* -1 or 1 */
    uint8_t stage;
    uint8_t speed;               /* nonzero caller code */
    uint8_t timer;               /* 0..99, decimal value and not BCD */
    uint8_t setting_count;
} mvc_reset_setup;

/* Bits from mvc_reset_setup_diff. */
#define MVC_reset_DIFF_TEAMS     0x0001u
#define MVC_reset_DIFF_PARTNERS  0x0002u
#define MVC_reset_DIFF_STAGE     0x0004u
#define MVC_reset_DIFF_PROFILES  0x0008u
#define MVC_reset_DIFF_SPEED     0x0010u
#define MVC_reset_DIFF_SEED      0x0020u
#define MVC_reset_DIFF_POSITIONS 0x0040u
#define MVC_reset_DIFF_FACING    0x0080u
#define MVC_reset_DIFF_HEALTH    0x0100u
#define MVC_reset_DIFF_METER     0x0200u
#define MVC_reset_DIFF_USES      0x0400u
#define MVC_reset_DIFF_CAMERA    0x0800u
#define MVC_reset_DIFF_TIMER     0x1000u
#define MVC_reset_DIFF_SETTINGS  0x2000u
/* Opening values that depend on a pick may change together with that pick. */
#define MVC_reset_SCOPE_TEAM \
    (MVC_reset_DIFF_TEAMS | MVC_reset_DIFF_PARTNERS | MVC_reset_DIFF_USES | \
     MVC_reset_DIFF_HEALTH | MVC_reset_DIFF_POSITIONS)
#define MVC_reset_SCOPE_STAGE \
    (MVC_reset_DIFF_STAGE | MVC_reset_DIFF_POSITIONS | MVC_reset_DIFF_CAMERA)

/* Fresh state, or the state the adapter observed after initialization. */
typedef struct mvc_reset_start_state {
    uint32_t profiles[2];
    uint32_t seed;
    int16_t positions[4][2];
    uint16_t health[4];
    uint16_t meter[2];
    int16_t camera[2];
    uint16_t projectiles;        /* live object counts */
    uint16_t helpers;
    uint16_t effects;
    uint16_t history[2];         /* retained command history entries per player */
    uint8_t teams[2][2];
    uint8_t partners[2];
    uint8_t uses[2];
    int8_t facing[4];
    uint8_t point[2];            /* slot 0..3 on point; fresh is 0 and 2 */
    uint8_t stage;
    uint8_t speed;
    uint8_t timer;
} mvc_reset_start_state;

/* Bits from mvc_reset_compare_start. */
#define MVC_reset_STATE_IDENTITY    0x0001u
#define MVC_reset_STATE_POSITIONS   0x0002u
#define MVC_reset_STATE_FACING      0x0004u
#define MVC_reset_STATE_HEALTH      0x0008u
#define MVC_reset_STATE_METER       0x0010u
#define MVC_reset_STATE_USES        0x0020u
#define MVC_reset_STATE_CAMERA      0x0040u
#define MVC_reset_STATE_TIMER       0x0080u
#define MVC_reset_STATE_SEED        0x0100u
#define MVC_reset_STATE_POINT       0x0200u
#define MVC_reset_STATE_PROJECTILES 0x0400u
#define MVC_reset_STATE_HELPERS     0x0800u
#define MVC_reset_STATE_EFFECTS     0x1000u
#define MVC_reset_STATE_HISTORY     0x2000u
/* Only from mvc_reset_complete_initialize_verified. */
#define MVC_reset_STATE_SETTINGS    0x4000u

/* Setting keys 1..4: the attack (0..5) that confirmed each pick, in team order.
   Part of the caller's setup contract. No palette meaning is assigned here. */
#define MVC_reset_CONFIRM_FIRST 1u
#define MVC_reset_CONFIRM_LAST  4u
#define MVC_reset_CONFIRM_MAX   5u

typedef enum mvc_reset_resource_kind {
    MVC_reset_RESOURCE_LOGIC = 1,
    MVC_reset_RESOURCE_ART,
    MVC_reset_RESOURCE_AUDIO
} mvc_reset_resource_kind;

typedef struct mvc_reset_resource {
    uint32_t id;                 /* nonzero, loader-defined */
    uint32_t version;            /* content identity; any change is a miss */
    uint8_t kind;
} mvc_reset_resource;

/* Loader-produced list for exactly one setup and one build. */
typedef struct mvc_reset_manifest {
    mvc_reset_setup setup;
    uint32_t build_id;           /* nonzero */
    const mvc_reset_resource *required;
    uint16_t required_count;
} mvc_reset_manifest;

/* List only complete, usable resources. A transfer in progress is not resident.
   Equal duplicates are fine. Two versions of one required kind and id are not. */
typedef struct mvc_reset_residency {
    uint32_t build_id;
    const mvc_reset_resource *resources;
    uint16_t count;
} mvc_reset_residency;

typedef struct mvc_reset_plan_result {
    uint16_t retained;
    uint16_t missing;
} mvc_reset_plan_result;

typedef struct mvc_reset_vote {
    uint8_t choice;              /* ACTION_NONE or a menu row */
    uint8_t confirmed;           /* 0 or 1; only Exit may be confirmed */
} mvc_reset_vote;

/* Caller-owned. Fields may be read for display; change them through the API.
   Set scores must live outside this object. */
typedef struct mvc_reset_session {
    mvc_reset_setup setup;
    uint32_t match_serial;       /* nonzero after the first release */
    uint16_t token;
    uint16_t previous[2];
    mvc_reset_vote votes[2];
    uint8_t cursor[2];           /* menu row 0..3 */
    uint8_t phase;
    uint8_t action;              /* what caused the current transition */
} mvc_reset_session;

typedef struct mvc_reset_intent {
    const mvc_reset_setup *setup; /* borrowed from the session */
    uint32_t match_serial;
    uint16_t token;
    uint8_t kind;
    uint8_t action;
    uint8_t gameplay_enabled;    /* 1 only while the match owns input and updates */
} mvc_reset_intent;

/* Nonzero accepts. Must check roster, partner, stage and option rules, and must
   not modify the session or the candidate. */
typedef uint8_t (*mvc_reset_eligible_fn)(void *context, const mvc_reset_setup *candidate);

/* Pure helpers. Outputs are unchanged on failure unless stated. */
mvc_reset_result mvc_reset_setup_validate(const mvc_reset_setup *setup);
/* Both pointers must be valid. Zero means equal. */
uint32_t mvc_reset_setup_diff(const mvc_reset_setup *a, const mvc_reset_setup *b);
mvc_reset_result mvc_reset_resolve(mvc_reset_vote p1, mvc_reset_vote p2, uint8_t *action);
const char *mvc_reset_action_label(uint8_t action); /* NULL if not a menu row */
mvc_reset_result mvc_reset_restore(const mvc_reset_setup *setup, mvc_reset_start_state *state);
/* OK or STATE_MISMATCH; writes the mismatch bits in both cases. */
mvc_reset_result mvc_reset_compare_start(const mvc_reset_setup *setup,
    const mvc_reset_start_state *observed, uint32_t *mismatch);
mvc_reset_result mvc_reset_manifest_validate(const mvc_reset_manifest *manifest);
/* retained may be NULL. Otherwise retained[i] is 1 if required[i] can stay.
   BAD_MANIFEST also covers a residency report with conflicting versions of a
   required kind and id, even if one matches. service_load and both releases
   return it with the session unchanged: correct the report and use the same token. */
mvc_reset_result mvc_reset_plan(const mvc_reset_manifest *manifest,
    const mvc_reset_residency *residency, uint8_t *retained, size_t capacity,
    mvc_reset_plan_result *plan);
/* Big-endian, versioned, checksummed record. No storage service is implied. */
mvc_reset_result mvc_reset_setup_encode(const mvc_reset_setup *setup,
    uint8_t *bytes, size_t capacity, size_t *written);
mvc_reset_result mvc_reset_setup_decode(const uint8_t *bytes, size_t size,
    mvc_reset_setup *setup);

/* Session. A failed call leaves the session unchanged, with two exceptions:
   both complete_initialize calls reissue the intent on STATE_MISMATCH and
   release_match returns to LOAD on RESOURCES_MISSING. */
mvc_reset_result mvc_reset_session_init(mvc_reset_session *session);
mvc_reset_result mvc_reset_get_intent(const mvc_reset_session *session,
    mvc_reset_intent *intent);
/* CLOSED: first match. Nothing to tear down, so this goes straight to LOAD. */
mvc_reset_result mvc_reset_start(mvc_reset_session *session, const mvc_reset_setup *setup,
    mvc_reset_eligible_fn eligible, void *context);
/* PLAY: restart the same setup for pause or practice. */
mvc_reset_result mvc_reset_restart(mvc_reset_session *session, uint32_t match_serial);
/* PLAY: a whole local match ended. Keys already held cannot act in the menu. */
mvc_reset_result mvc_reset_match_complete(mvc_reset_session *session,
    uint32_t match_serial, const uint16_t held[2]);
/* OFFER: one call per menu input sample, both players together.
   OK when a decision was taken, WAITING while the menu stays open. */
mvc_reset_result mvc_reset_poll_offer(mvc_reset_session *session, const uint16_t held[2]);
/* SELECT_*: commit the confirmed pick, or go back to the offer. */
mvc_reset_result mvc_reset_submit_setup(mvc_reset_session *session, uint16_t token,
    const mvc_reset_setup *candidate, mvc_reset_eligible_fn eligible, void *context);
mvc_reset_result mvc_reset_cancel_select(mvc_reset_session *session, uint16_t token,
    const uint16_t held[2]);
mvc_reset_result mvc_reset_complete_teardown(mvc_reset_session *session, uint16_t token);
/* LOAD: call after each loader service step. On RESOURCES_MISSING, plan and
   retained are still written so the adapter can schedule the missing entries. */
mvc_reset_result mvc_reset_service_load(mvc_reset_session *session, uint16_t token,
    const mvc_reset_manifest *manifest, const mvc_reset_residency *residency,
    uint8_t *retained, size_t capacity, mvc_reset_plan_result *plan);
mvc_reset_result mvc_reset_complete_initialize(mvc_reset_session *session, uint16_t token,
    const mvc_reset_start_state *observed, uint32_t *mismatch);
/* INITIALIZE, for callers that read the settings back after restoring. Use in
   place of complete_initialize, which cannot see settings. Pass the token held
   when the values were read, and values read from the game, never copied from
   the setup. Settings must match every declared key and value in ascending key
   order, with none missing, repeated or added. NULL is valid only with count 0.
   BAD_SETUP: the setup declares some but not all of keys 1..4, or a button above
   5. Initializing again cannot fix that. Setups without keys 1..4 are accepted. */
mvc_reset_result mvc_reset_complete_initialize_verified(mvc_reset_session *session,
    uint16_t token, const mvc_reset_start_state *observed,
    const mvc_reset_setting *settings, size_t setting_count, uint32_t *mismatch);
/* RELEASE: WAITING until both pads are neutral and no queued delivery remains. */
mvc_reset_result mvc_reset_release_match(mvc_reset_session *session, uint16_t token,
    const uint16_t held[2], uint32_t deferred_deliveries,
    const mvc_reset_manifest *manifest, const mvc_reset_residency *residency);
/* Automatic practice LOOP only. The caller must establish continuity of
   owner_side's directions from the input interrupted by this restart.
   Never use for manual restart, rematch, slot full or a menu release. */
mvc_reset_result mvc_reset_release_loop(mvc_reset_session *session, uint16_t token,
    uint8_t owner_side, const uint16_t held[2], uint16_t continuing,
    uint32_t deferred_deliveries, const mvc_reset_manifest *manifest,
    const mvc_reset_residency *residency);
/* An exit already confirmed elsewhere (pause menu), or an aborted restart.
   Refused in OFFER, where Exit must go through the votes. */
mvc_reset_result mvc_reset_request_exit(mvc_reset_session *session, uint16_t token);
mvc_reset_result mvc_reset_complete_exit(mvc_reset_session *session, uint16_t token);

#ifdef __cplusplus
}
#endif
#endif
