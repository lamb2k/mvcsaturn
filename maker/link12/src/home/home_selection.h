/* HOME-06 team, order and Special Partner selection. Portable C11 logic only.
 * No allocation, OS, game memory or hardware access. See NOTES.md. */
#ifndef MVC_SELECTION_HOME_SELECTION_H
#define MVC_SELECTION_HOME_SELECTION_H

#include <stddef.h>
#include <stdint.h>

/* Logical input, active high, matching the order in saturn/rt/pad.c. */
#define MVC_selection_RIGHT 0x0001u
#define MVC_selection_LEFT 0x0002u
#define MVC_selection_DOWN 0x0004u
#define MVC_selection_UP 0x0008u
#define MVC_selection_BUTTON1 0x0010u
#define MVC_selection_BUTTON2 0x0020u
#define MVC_selection_BUTTON3 0x0040u
#define MVC_selection_BUTTON4 0x0080u
#define MVC_selection_BUTTON5 0x0100u
#define MVC_selection_BUTTON6 0x0200u
#define MVC_selection_ATTACKS 0x03f0u
#define MVC_selection_INPUTS 0x03ffu

/* Fighter masks use bit (id / 2). IDs are the game's even character IDs. */
#define MVC_selection_FIGHTER_BIT(id) ((uint32_t)1u << ((uint32_t)(id) >> 1))
#define MVC_selection_SECRET_FIGHTERS 0x007c0100u /* 10 24 26 28 2a 2c */
#define MVC_selection_NORMAL_FIGHTERS 0x0001fefeu /* 02..0e, 12..20 */
#define MVC_selection_ALL_FIGHTERS \
    (MVC_selection_NORMAL_FIGHTERS | MVC_selection_SECRET_FIGHTERS)

/* Partner index = roulette word / 4. Positions 20 and 21 have no known name. */
#define MVC_selection_PARTNER_COUNT 22u
#define MVC_selection_NAMED_PARTNERS 0x000fffffu

/* Direct grid: 3 columns by 8 rows. Cells 0..14 are the arcade grid, 15..20
 * the secret fighters, and 21..23 are one wide Random row. */
#define MVC_selection_GRID_COLUMNS 3u
#define MVC_selection_FIGHTER_CELLS 21u
#define MVC_selection_GRID_CELLS 24u

#define MVC_selection_RANDOM 0xffu       /* view value: cursor is on Random */
#define MVC_selection_NO_FIGHTER 0u
#define MVC_selection_BUTTON_UNKNOWN 0xffu
#define MVC_selection_STAGE_AUTO 0xffu   /* leave the stage to the game */
#define MVC_selection_STAGE_LIMIT 16u
#define MVC_selection_SIDE_KEEP 0xffu    /* side is not selecting */
#define MVC_selection_NO_PLAYER 0xffu

/* Config flags. */
#define MVC_selection_SECRETS_ALWAYS 0x01u  /* HOME-08 Always Available */
#define MVC_selection_ALLOW_SAME_FIGHTER 0x02u /* same ID twice on one team */
#define MVC_selection_USE_ARCADE 0x04u      /* original select and roulette */
#define MVC_selection_ALLOW_VS_SWAP 0x08u   /* accept original VS order swap */
#define MVC_selection_FLAGS 0x0fu

/* Dropped previous choices. Shift the side bits left by 4 * player. */
#define MVC_selection_DROPPED_POINT 0x0001u
#define MVC_selection_DROPPED_RESERVE 0x0002u
#define MVC_selection_DROPPED_PARTNER 0x0004u
#define MVC_selection_DROPPED_STAGE 0x0100u

/* Residency. Subjects: 0 P1 point, 1 P1 reserve, 2 P2 point, 3 P2 reserve,
 * 4 P1 partner, 5 P2 partner, 6 stage. Kinds: 0 logic, 1 art, 2 sound. */
#define MVC_selection_RESOURCE(subject, kind) \
    ((uint32_t)1u << ((uint32_t)(subject) * 3u + (uint32_t)(kind)))
#define MVC_selection_STAGE_RESOURCES 0x001c0000u
#define MVC_selection_ALL_RESOURCES 0x001fffffu

#define MVC_selection_ENCODED_SIZE 22u

typedef enum MVC_selection_status {
    MVC_selection_OK = 0,
    MVC_selection_BAD_ARGUMENT,
    MVC_selection_BAD_CONFIG,
    MVC_selection_BAD_INPUT,
    MVC_selection_BAD_PHASE,
    MVC_selection_BAD_SETUP,
    MVC_selection_INELIGIBLE,
    MVC_selection_NO_FIGHTERS,
    MVC_selection_NO_PARTNERS,
    MVC_selection_STALE,
    MVC_selection_MISMATCH,
    MVC_selection_BUFFER_SIZE,
    MVC_selection_CORRUPT
} MVC_selection_status;

typedef enum MVC_selection_phase {
    MVC_selection_PHASE_IDLE = 0,
    MVC_selection_PHASE_DIRECT,
    MVC_selection_PHASE_ARCADE,
    MVC_selection_PHASE_LOADING,
    MVC_selection_PHASE_STARTED,
    MVC_selection_PHASE_EXITED
} MVC_selection_phase;

typedef enum MVC_selection_step {
    MVC_selection_STEP_FIRST = 0,
    MVC_selection_STEP_SECOND,
    MVC_selection_STEP_ORDER,
    MVC_selection_STEP_PARTNER,
    MVC_selection_STEP_DONE,
    MVC_selection_STEP_EXIT_ASK
} MVC_selection_step;

typedef enum MVC_selection_order {
    MVC_selection_ORDER_AS_PICKED = 0,
    MVC_selection_ORDER_REVERSED,
    MVC_selection_ORDER_RANDOM
} MVC_selection_order;

typedef enum MVC_selection_intent_kind {
    MVC_selection_INTENT_NONE = 0,
    MVC_selection_INTENT_RUN_ARCADE, /* hand both sides to the original select */
    MVC_selection_INTENT_COMMIT,     /* publish setup and request its resources */
    MVC_selection_INTENT_START,      /* identities and residency agree */
    MVC_selection_INTENT_EXIT        /* leave; previous setup is unchanged */
} MVC_selection_intent_kind;

/* A resolved setup. fighters[side][0] is on point, [1] is in reserve. */
typedef struct MVC_selection_setup {
    uint8_t fighters[2][2];
    uint8_t buttons[2][2]; /* attack 0..5 that confirmed the fighter, or unknown */
    uint8_t partner[2];    /* index 0..21 */
    uint8_t stage;         /* 0..15 or STAGE_AUTO */
    uint8_t reserved;      /* must be zero */
    uint32_t seed;         /* Random seed used for this selection */
} MVC_selection_setup;

typedef struct MVC_selection_config {
    uint32_t fighter_mask; /* fighters the build supports in this mode */
    uint32_t partner_mask; /* direct choices, see mvc_selection_partner_mask */
    uint32_t seed;
    uint16_t stage_mask;   /* bit per stage that may be requested */
    uint16_t confirm_mask; /* attack bits */
    uint16_t cancel_mask;  /* attack bits, disjoint from confirm */
    uint16_t session;      /* caller changes this on every begin */
    uint8_t pad[2];        /* pad index driving each side, or SIDE_KEEP */
    uint8_t flags;
    uint8_t reserved;      /* must be zero */
} MVC_selection_config;

typedef struct MVC_selection_side {
    uint32_t rng;
    uint8_t picks[2];
    uint8_t buttons[2];
    uint8_t cursor[4]; /* one per step FIRST..PARTNER */
    uint8_t partner;
    uint8_t order;
    uint8_t step;
    uint8_t reserved;
} MVC_selection_side;

/* Caller owned. Treat the fields as private; use the functions and the view. */
typedef struct MVC_selection_state {
    MVC_selection_config config;
    MVC_selection_setup setup;
    MVC_selection_side side[2];
    uint32_t stage_rng;
    uint32_t captured_at[2]; /* last accepted game update per side */
    uint16_t held[2];
    uint16_t commits;
    uint8_t phase;
    uint8_t stage;
    uint8_t handed_off;
    uint8_t capture;         /* off, open or lost */
    uint8_t reserved[2];
} MVC_selection_state;

_Static_assert(sizeof(MVC_selection_state) <= 128u, "HOME-06 setup state budget");

typedef struct MVC_selection_intent {
    MVC_selection_setup setup; /* valid for COMMIT and START */
    uint32_t token;            /* RUN_ARCADE request, COMMIT and START */
    uint32_t missing;          /* resources still needed, from a load report */
    uint8_t kind;
    uint8_t player;            /* who asked to EXIT, else NO_PLAYER */
    uint8_t changed;           /* bit per side whose display or order changed */
    uint8_t reserved;
} MVC_selection_intent;

/* One confirmation or cancellation the original select performed. */
typedef struct MVC_selection_confirmation {
    uint32_t token;     /* RUN_ARCADE token retained when this was sampled */
    uint32_t before;    /* game update number read before the other fields */
    uint32_t after;     /* and read again after them; unequal means torn */
    uint16_t fighter;   /* the side's pick word, as confirmed */
    uint16_t attacks;   /* every attack bit that could have confirmed it */
    uint8_t player;     /* logical side 0..1 */
    uint8_t pick;       /* 0 first, 1 second */
    uint8_t cancelled;  /* 1 withdraws this pick; fighter and attacks ignored */
    uint8_t reserved;   /* must be zero */
} MVC_selection_confirmation;

/* What the game and loader actually hold, sampled by the adapter. */
typedef struct MVC_selection_observed {
    uint32_t token;
    uint32_t resident;
    uint8_t fighters[2][2];
    uint8_t partner[2];
    uint8_t stage; /* STAGE_AUTO while the game has not chosen */
    uint8_t reserved;
} MVC_selection_observed;

typedef struct MVC_selection_view {
    uint8_t step;
    uint8_t cell;       /* grid cell on fighter steps */
    uint8_t fighter;    /* ID under the cursor, RANDOM, or NO_FIGHTER */
    uint8_t partner;    /* index under the cursor, or RANDOM */
    uint8_t order;      /* order item under the cursor, or the resolved order */
    uint8_t picks[2];   /* confirmed so far, in pick order, else NO_FIGHTER */
    uint8_t active;     /* 1 when this side currently receives its pad */
} MVC_selection_view;

/* Menu text limits, matching the HOME-05 text rows. */
#define MVC_selection_TEXT_COLUMNS 24u
#define MVC_selection_PARTNER_ROWS 3u

/* Caller supplied menu data. A partner is offered only when both facts are
 * verified and the attack text can be shown. This module ships no
 * descriptions or limits. */
typedef struct MVC_selection_partner_info {
    const char *attack; /* 1..24 characters, ASCII 0x20..0x5f, not all blank */
    uint8_t uses;
    uint8_t attack_verified;
    uint8_t uses_verified;
    uint8_t available; /* helper code, art and sound qualified in this build */
} MVC_selection_partner_info;

/* Name, attack and original uses. Each row is NUL terminated. */
typedef struct MVC_selection_partner_text {
    char row[MVC_selection_PARTNER_ROWS][MVC_selection_TEXT_COLUMNS + 1u];
} MVC_selection_partner_text;

/* Names and masks. Name lookups return NULL for unknown identities. */
const char *mvc_selection_fighter_name(uint8_t id);
const char *mvc_selection_partner_name(uint8_t index);
uint8_t mvc_selection_fighter_known(uint8_t id);
uint8_t mvc_selection_cell_fighter(uint8_t cell);
uint32_t mvc_selection_partner_mask(const MVC_selection_partner_info *table,
                                    size_t count);
uint32_t mvc_selection_direct_fighters(const MVC_selection_config *config);
/* 1 when this side may confirm the fighter on its current fighter step. */
uint8_t mvc_selection_can_pick(const MVC_selection_state *state, uint8_t player,
                               uint8_t id);

/* Structural check only. Eligibility depends on a config. */
uint8_t mvc_selection_setup_valid(const MVC_selection_setup *setup);

/* Start a selection. previous may be NULL unless a side is kept. On failure
 * state and dropped are unchanged. dropped may be NULL. */
MVC_selection_status mvc_selection_begin(MVC_selection_state *state,
                                         const MVC_selection_config *config,
                                         const MVC_selection_setup *previous,
                                         uint16_t *dropped);

/* Stage request, allowed until commit. */
MVC_selection_status mvc_selection_set_stage(MVC_selection_state *state, uint8_t stage);
MVC_selection_status mvc_selection_random_stage(MVC_selection_state *state);

/* One call per menu sample. held is indexed by pad, not by side. */
MVC_selection_status mvc_selection_update(MVC_selection_state *state,
                                          const uint16_t held[2],
                                          MVC_selection_intent *intent);

/* Finish the arcade route with the game's own words. picks: P1 first, P1
 * second, P2 first, P2 second. partners: roulette words, 4 * index. */
MVC_selection_status mvc_selection_import_arcade(MVC_selection_state *state,
                                                 const uint16_t picks[4],
                                                 const uint16_t partners[2],
                                                 MVC_selection_intent *intent);

/* For repeatable resets, capture the RUN_ARCADE token and all four
 * confirmation attacks from that selection, in the same order as picks.
 * Values are attack indices 0..5, never raw pad bits or a guessed default.
 * Supply BUTTON_UNKNOWN for missing observations to reject the whole batch.
 * Use separate input and output storage. The legacy import above leaves
 * all buttons unknown and cannot supply a repeatable reset. */
MVC_selection_status mvc_selection_import_confirmed(MVC_selection_state *state,
    uint32_t token, const uint16_t picks[4], const uint16_t partners[2],
    const uint8_t buttons[4], MVC_selection_intent *intent);

/* Optional capture of those attacks, once per RUN_ARCADE token. Begin with
 * the current game update number before either side can confirm. */
MVC_selection_status mvc_selection_capture_begin(MVC_selection_state *state,
                                                 uint32_t token, uint32_t update);
/* Deliver each confirmation and cancellation once, in order for each side.
 * The sides may interleave. STALE covers an old token, a torn sample or an
 * update older than the side's last event, and changes nothing. BAD_INPUT
 * (no single attack, unsupported fighter, wrong pick, repeated update)
 * closes the capture until the next request. Never guess a missing event. */
MVC_selection_status mvc_selection_capture_observe(MVC_selection_state *state,
    const MVC_selection_confirmation *seen);
/* import_confirmed with the captured attacks. An incomplete or closed capture
 * is BAD_INPUT. A pick that differs from its confirmation is MISMATCH and
 * closes the capture. While a capture exists, import_confirmed enforces the
 * same rules on its caller. import_arcade stays available throughout. */
MVC_selection_status mvc_selection_import_captured(MVC_selection_state *state,
    uint32_t token, const uint16_t picks[4], const uint16_t partners[2],
    MVC_selection_intent *intent);

/* Compare live identities and residency with the commit. Emits START once. */
MVC_selection_status mvc_selection_report_load(MVC_selection_state *state,
                                               const MVC_selection_observed *observed,
                                               MVC_selection_intent *intent);

/* Opt-in report_load for a loader that can change while it is sampled. Read
 * the loader generation into before, fill observed, then read it into after.
 * resident_generation is the one that owns observed->resident. All three must
 * be equal and nonzero, else STALE: state is unchanged and intent is empty.
 * Otherwise the result is that of report_load, including its token check.
 *
 * Caller contract:
 * - Change the generation on every loader restart, slot reuse or eviction and
 *   pick change, before the old data becomes invalid. Skip zero on wrap and do
 *   not reuse a value while an old sample can still arrive.
 * - Build the mask for the setup that observed->token names, with subjects in
 *   the observed fighter order. Never merge masks from separate samples.
 * - Keep the loader from changing between the after read and acting on START.
 *   No generation is stored here, so a late but self-consistent sample with a
 *   current token is not detected.
 * Loader data shows what is resident. It cannot prove what art is displayed. */
MVC_selection_status mvc_selection_report_load_verified(MVC_selection_state *state,
    const MVC_selection_observed *observed, uint32_t before, uint32_t after,
    uint32_t resident_generation, MVC_selection_intent *intent);

/* Borrow the resolved order and stage until the next selection change. */
const MVC_selection_setup *mvc_selection_started(const MVC_selection_state *state,
                                                 uint32_t token);

/* Abandon a commit that cannot load and reopen the selection. With both sides
 * kept there is nothing to reopen and the intent is EXIT. */
MVC_selection_status mvc_selection_reselect(MVC_selection_state *state, uint32_t token,
                                            MVC_selection_intent *intent);

/* Opt-in report_load_verified for a loader that can also report permanent
 * failure. failed holds RESOURCE bits that can never arrive for this commit.
 * With failed zero the result is exactly that of report_load_verified, so a
 * missing resource keeps waiting and failed_generation is ignored.
 * With failed nonzero this never issues START. All four generations must be
 * equal and nonzero, else STALE. Unknown bits, bits also marked resident, and
 * stage bits while observed->stage is AUTO are BAD_INPUT. The token, phase and
 * setup checks of report_load then apply. Every refusal leaves state unchanged
 * and intent empty. OK means the commit was abandoned, and intent is that of
 * reselect: EXIT when both sides are kept, else the selection is open again.
 *
 * Caller contract, in addition to that of report_load_verified:
 * - The loader owns the generation. Record failures under the generation that
 *   produced them, and read both masks between the before and after reads.
 *   Never relabel an old failure with a newer generation.
 * - Set a bit only when the loader has given up for good, such as no pack for
 *   this partner. A slow, queued or retryable read is missing, not failed, and
 *   elapsed time proves nothing. To retry, change the generation and clear the
 *   failures first.
 * - On OK, stop the abandoned loads and change the generation before loading
 *   for the next COMMIT. Late samples must keep their own token.
 * - No partner is replaced or removed from the menu. A kept side does not
 *   reopen. To change its partner, or to stop offering a failed one, begin
 *   again with a new config. */
MVC_selection_status mvc_selection_report_load_or_reselect(MVC_selection_state *state,
    const MVC_selection_observed *observed, uint32_t failed, uint32_t before,
    uint32_t after, uint32_t resident_generation, uint32_t failed_generation,
    MVC_selection_intent *intent);

MVC_selection_status mvc_selection_get_view(const MVC_selection_state *state,
                                            uint8_t player, MVC_selection_view *view);

/* Describe the partner under an active side's direct cursor. view is the one
 * being drawn. Use the table and count that produced config.partner_mask.
 * STALE: the side has moved since view was taken. BAD_PHASE: the side is not
 * choosing a partner now. INELIGIBLE: the partner, or any choice Random could
 * draw, is not qualified by the table. text changes only on OK. */
MVC_selection_status mvc_selection_partner_text(const MVC_selection_state *state,
    uint8_t player, const MVC_selection_view *view,
    const MVC_selection_partner_info *table, size_t count,
    MVC_selection_partner_text *text);

/* Fixed-size byte codec for carrying a setup. Failure leaves outputs alone. */
MVC_selection_status mvc_selection_encode(const MVC_selection_setup *setup,
                                          uint8_t *bytes, size_t capacity,
                                          size_t *written);
MVC_selection_status mvc_selection_decode(const uint8_t *bytes, size_t length,
                                          MVC_selection_setup *setup);

#endif
