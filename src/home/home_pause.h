/* HOME-05 safe pause and contextual move lists. Portable C11 logic.
 * No allocation, OS, game memory or hardware access. See NOTES.md for what
 * the runtime adapter must supply and what has not been verified. */
#ifndef MVC_HOME_PAUSE_H
#define MVC_HOME_PAUSE_H

#include <stddef.h>
#include <stdint.h>

#define MVC_PAUSE_NO_OWNER 0xffu

/* Gameplay words: logical, active high, after control bindings.
 * Same order as the CPS2 port: right, left, down, up, then LP MP HP LK MK HK. */
#define MVC_PAUSE_GAME_RIGHT 0x0001u
#define MVC_PAUSE_GAME_LEFT  0x0002u
#define MVC_PAUSE_GAME_DOWN  0x0004u
#define MVC_PAUSE_GAME_UP    0x0008u
#define MVC_PAUSE_GAME_LP    0x0010u
#define MVC_PAUSE_GAME_MP    0x0020u
#define MVC_PAUSE_GAME_HP    0x0040u
#define MVC_PAUSE_GAME_LK    0x0080u
#define MVC_PAUSE_GAME_MK    0x0100u
#define MVC_PAUSE_GAME_HK    0x0200u
#define MVC_PAUSE_GAME_MASK  0x03ffu
#define MVC_PAUSE_GAME_ATTACKS 0x03f0u

/* Menu words: active high, from the physical pad and independent of bindings,
 * so a bad control map cannot lock a player out. OTHER means any remaining
 * physical button is held. It matters only to the release barrier. */
#define MVC_PAUSE_MENU_RIGHT  0x0001u
#define MVC_PAUSE_MENU_LEFT   0x0002u
#define MVC_PAUSE_MENU_DOWN   0x0004u
#define MVC_PAUSE_MENU_UP     0x0008u
#define MVC_PAUSE_MENU_START  0x0010u
#define MVC_PAUSE_MENU_ACCEPT 0x0020u
#define MVC_PAUSE_MENU_CANCEL 0x0040u
#define MVC_PAUSE_MENU_OTHER  0x0080u
#define MVC_PAUSE_MENU_MASK   0x00ffu

/* Mode capabilities. Resume, Move List and Controls are always offered. */
#define MVC_PAUSE_CAP_PRACTICE         0x01u
#define MVC_PAUSE_CAP_RESTART          0x02u
#define MVC_PAUSE_CAP_CHARACTER_SELECT 0x04u
#define MVC_PAUSE_CAP_MAIN_MENU        0x08u
#define MVC_PAUSE_CAP_MASK             0x0fu

typedef enum MVC_pause_status {
    MVC_PAUSE_OK = 0,
    MVC_PAUSE_ERR_ARGUMENT,    /* null pointer or out-of-range value */
    MVC_PAUSE_ERR_STATE,       /* uninitialised state or wrong screen */
    MVC_PAUSE_ERR_CONTEXT,     /* not a selectable fighter ID */
    MVC_PAUSE_ERR_PROFILE,     /* profile without a list (Modern is deferred) */
    MVC_PAUSE_ERR_MISSING,     /* no moves for this exact context */
    MVC_PAUSE_ERR_DUPLICATE,   /* more than one set for this context */
    MVC_PAUSE_ERR_UNBOUND,     /* a listed command uses an unbound attack */
    MVC_PAUSE_ERR_TEXT         /* bad token, bad glyph or text too long */
} MVC_pause_status;

typedef enum MVC_pause_screen {
    MVC_PAUSE_SCREEN_GAME = 0,
    MVC_PAUSE_SCREEN_PENDING,  /* Start taken, waiting for a safe boundary */
    MVC_PAUSE_SCREEN_MENU,
    MVC_PAUSE_SCREEN_MOVES,
    MVC_PAUSE_SCREEN_CONTROLS,
    MVC_PAUSE_SCREEN_PRACTICE,
    MVC_PAUSE_SCREEN_CONFIRM,
    MVC_PAUSE_SCREEN_RELEASE,  /* waiting for both pads to be let go */
    MVC_PAUSE_SCREEN_HANDOFF,  /* navigation sent, terminal unless rejected */
    MVC_PAUSE_SCREEN_COUNT
} MVC_pause_screen;

typedef enum MVC_pause_item {
    MVC_PAUSE_ITEM_RESUME = 0,
    MVC_PAUSE_ITEM_MOVES,
    MVC_PAUSE_ITEM_CONTROLS,
    MVC_PAUSE_ITEM_PRACTICE,
    MVC_PAUSE_ITEM_RESTART,
    MVC_PAUSE_ITEM_CHARACTER_SELECT,
    MVC_PAUSE_ITEM_MAIN_MENU,
    MVC_PAUSE_ITEM_COUNT,
    MVC_PAUSE_ITEM_NONE = 0xff
} MVC_pause_item;

/* Each intent is returned by exactly one poll. The caller performs it. */
typedef enum MVC_pause_intent {
    MVC_PAUSE_INTENT_NONE = 0,
    MVC_PAUSE_INTENT_FREEZE,        /* stop game updates from this poll on */
    MVC_PAUSE_INTENT_RESUME,        /* this poll's neutral sample restarts play */
    MVC_PAUSE_INTENT_LOAD_MOVES,    /* call mvc_pause_moves_open */
    MVC_PAUSE_INTENT_OPEN_PRACTICE, /* practice settings owner may read menu_edges */
    MVC_PAUSE_INTENT_RESTART,
    MVC_PAUSE_INTENT_CHARACTER_SELECT,
    MVC_PAUSE_INTENT_MAIN_MENU
} MVC_pause_intent;

typedef struct MVC_pause_pad {
    uint16_t game;
    uint16_t menu;
} MVC_pause_pad;

typedef struct MVC_pause_input {
    MVC_pause_pad pad[2];
    uint8_t safe;      /* nonzero only at a scheduler-verified safe boundary */
    uint8_t openers;   /* bit 0 = P1 may pause, bit 1 = P2; 0 outside pausable play */
} MVC_pause_input;

/* Caller-owned. Treat the fields as private. */
typedef struct MVC_pause_state {
    uint16_t previous[2];
    uint16_t last_game[2];
    uint16_t serial;   /* changes on each Move List opening */
    uint8_t items;     /* one bit per MVC_pause_item */
    uint8_t screen;
    uint8_t owner;
    uint8_t index;
    uint8_t page;
    uint8_t pages;
    uint8_t through;   /* 1: resume at once and mask held buttons one by one.
                        * 0: wait until both pads are neutral. Set it only in
                        * GAME with a zero mask. init clears it. */
    uint16_t mask[2];  /* paused: attacks held without a break since the last
                        * delivered sample. GAME: attacks hidden until let go. */
} MVC_pause_state;

typedef struct MVC_pause_decision {
    uint16_t game[2];        /* valid only when deliver is 1 */
    uint16_t menu_edges;     /* owner's new presses on a stable practice screen */
    uint8_t deliver;         /* 0: run no game update, do not queue the sample */
    uint8_t service;         /* always 1: pad, sound, video, disc, slave go on */
    uint8_t screen;
    uint8_t owner;           /* 0, 1 or MVC_PAUSE_NO_OWNER */
    uint8_t intent;
    uint8_t unclaimed_start; /* Start presses left to the game (join), bit per player */
} MVC_pause_decision;

/* held may be NULL. Otherwise it gives the menu words held on entry, so a
 * button carried over from another screen does not count as a new press. */
MVC_pause_status mvc_pause_init(MVC_pause_state *state, uint8_t capabilities,
                                const uint16_t held[2]);

/* Call once per input sample. On error the state is unchanged and the
 * decision withholds the sample. */
/* With through set, report every sample that mvc_pause_poll does not get
 * while paused. A press made then is never a menu edge, and a button let go
 * then is no longer held from before the pause. */
void mvc_pause_observe(MVC_pause_state *state, const MVC_pause_pad pad[2]);

MVC_pause_status mvc_pause_poll(MVC_pause_state *state,
                                const MVC_pause_input *input,
                                MVC_pause_decision *decision);

/* The runtime refused the navigation (for example, missing files).
 * Returns to the menu. Only valid during HANDOFF. */
MVC_pause_status mvc_pause_handoff_reject(MVC_pause_state *state);

uint8_t mvc_pause_item_count(const MVC_pause_state *state);
MVC_pause_item mvc_pause_item_at(const MVC_pause_state *state, uint8_t index);

/* Saturn active-low pad word (bit order of saturn/rt/pad.c) to a menu word.
 * A accepts and B cancels. Bits 0..2 are ignored. */
uint16_t mvc_pause_menu_from_saturn(uint16_t raw);

/* ---- Move lists ---- */

#define MVC_PAUSE_PROFILE_CLASSIC 0u

typedef enum MVC_pause_button {
    MVC_PAUSE_BUTTON_UNBOUND = 0,
    MVC_PAUSE_BUTTON_A, MVC_PAUSE_BUTTON_B, MVC_PAUSE_BUTTON_C,
    MVC_PAUSE_BUTTON_X, MVC_PAUSE_BUTTON_Y, MVC_PAUSE_BUTTON_Z,
    MVC_PAUSE_BUTTON_L, MVC_PAUSE_BUTTON_R,
    MVC_PAUSE_BUTTON_COUNT
} MVC_pause_button;

typedef struct MVC_pause_bindings {
    uint8_t attack[6];  /* LP MP HP LK MK HK, each an MVC_pause_button */
    uint8_t tag, partner;   /* HOME-04 shortcut buttons, 0 = unbound. A bound
                             * one must not share a button with another field. */
} MVC_pause_bindings;

/* Command tokens. Directions are relative to the fighter's facing. */
typedef enum MVC_pause_token {
    MVC_PAUSE_TOKEN_UP = 1, MVC_PAUSE_TOKEN_DOWN,
    MVC_PAUSE_TOKEN_FORWARD, MVC_PAUSE_TOKEN_BACK,
    MVC_PAUSE_TOKEN_UP_FORWARD, MVC_PAUSE_TOKEN_UP_BACK,
    MVC_PAUSE_TOKEN_DOWN_FORWARD, MVC_PAUSE_TOKEN_DOWN_BACK,
    MVC_PAUSE_TOKEN_LP = 0x10, MVC_PAUSE_TOKEN_MP, MVC_PAUSE_TOKEN_HP,
    MVC_PAUSE_TOKEN_LK, MVC_PAUSE_TOKEN_MK, MVC_PAUSE_TOKEN_HK,
    MVC_PAUSE_TOKEN_ANY_PUNCH = 0x18, MVC_PAUSE_TOKEN_ANY_KICK,
    MVC_PAUSE_TOKEN_PLUS = 0x20, MVC_PAUSE_TOKEN_THEN, MVC_PAUSE_TOKEN_OR,
    MVC_PAUSE_TOKEN_HOLD, MVC_PAUSE_TOKEN_RELEASE
} MVC_pause_token;

typedef enum MVC_pause_kind {
    MVC_PAUSE_KIND_SPECIAL = 0, MVC_PAUSE_KIND_HYPER,
    MVC_PAUSE_KIND_LAUNCHER, MVC_PAUSE_KIND_TEAM,
    MVC_PAUSE_KIND_COUNT
} MVC_pause_kind;

#define MVC_PAUSE_NEEDS_AIR     0x01u
#define MVC_PAUSE_NEEDS_GROUND  0x02u
#define MVC_PAUSE_NEEDS_CHARGE  0x04u
#define MVC_PAUSE_NEEDS_PARTNER 0x08u
#define MVC_PAUSE_NEEDS_MASK    0x0fu

typedef struct MVC_pause_move {
    const char *name;        /* ASCII 0x20..0x5f, no lower case */
    const uint8_t *tokens;
    uint8_t token_count;
    uint8_t kind;
    uint8_t needs;
    uint8_t meter_level;     /* least on-screen LEVEL, 0 = no requirement, max 9 */
} MVC_pause_move;

typedef struct MVC_pause_point {
    uint8_t fighter;         /* actual game ID, 0x02..0x2c even */
    uint8_t variant;         /* catalog key chosen by the data owner */
    uint8_t form;            /* catalog key, current transformation */
} MVC_pause_point;

typedef struct MVC_pause_move_set {
    MVC_pause_point context;
    uint8_t profile;
    uint8_t count;
    const MVC_pause_move *moves;
} MVC_pause_move_set;

typedef enum MVC_pause_facing {
    MVC_PAUSE_FACING_RELATIVE = 0,   /* print FW and BK */
    MVC_PAUSE_FACING_RIGHT, MVC_PAUSE_FACING_LEFT   /* print LF and RT */
} MVC_pause_facing;

/* Snapshot for both players. The menu owner selects which one is used. */
typedef struct MVC_pause_moves_request {
    MVC_pause_point point[2];          /* fighter on point now, not first pick */
    MVC_pause_bindings bindings[2];
    uint8_t profile[2];
    uint8_t facing[2];
    const MVC_pause_move_set *sets;
    size_t set_count;
    const MVC_pause_move *shared;      /* Classic team mechanics, required */
    uint8_t shared_count;
} MVC_pause_moves_request;

/* Caller-owned. The move data it points to must outlive it. */
typedef struct MVC_pause_moves_view {
    const MVC_pause_move *moves;
    const MVC_pause_move *shared;
    MVC_pause_bindings bindings;
    uint16_t serial;
    uint16_t count;
    uint8_t move_count;
    uint8_t owner;
    uint8_t facing;
    uint8_t side;            /* logical side captured at list open */
    MVC_pause_point point;   /* context the rows were chosen for */
} MVC_pause_moves_view;

/* Tag and partner assist, from the MAME evidence in configs/mvscur1.yaml.
 * Pass this table itself as shared, not a copy: only its own rows also show
 * the owner's shortcut ("HOLD Z+C OR HOLD L"), or the shortcut alone when
 * the manual input has an unbound attack. */
#define MVC_PAUSE_CLASSIC_SHARED_COUNT 2u
extern const MVC_pause_move mvc_pause_classic_shared[MVC_PAUSE_CLASSIC_SHARED_COUNT];

int mvc_pause_fighter_valid(uint8_t fighter);
MVC_pause_status mvc_pause_bindings_default(MVC_pause_bindings *bindings);

/* Call after LOAD_MOVES, while the Move List is open. Every row is checked
 * before anything is shown. On error the view is empty. */
MVC_pause_status mvc_pause_moves_open(MVC_pause_state *state,
                                      const MVC_pause_moves_request *request,
                                      MVC_pause_moves_view *view);

/* ---- Text: 6 rows of 24 cells, the diagnostic readout's geometry ---- */

#define MVC_PAUSE_TEXT_ROWS 6u
#define MVC_PAUSE_TEXT_COLUMNS 24u
#define MVC_PAUSE_TEXT_ROW_BYTES 768u    /* 192 x 8 dots at 4 bits */
#define MVC_PAUSE_MOVES_PER_PAGE 2u

typedef struct MVC_pause_text {
    char row[MVC_PAUSE_TEXT_ROWS][MVC_PAUSE_TEXT_COLUMNS + 1u];
} MVC_pause_text;

MVC_pause_status mvc_pause_move_text(const MVC_pause_moves_view *view,
                                     uint16_t index,
                                     char name[MVC_PAUSE_TEXT_COLUMNS + 1u],
                                     char command[MVC_PAUSE_TEXT_COLUMNS + 1u]);

/* view and controls may be NULL. A missing, stale or other player's view is
 * shown as NOT AVAILABLE. controls is the owner's current binding set. When
 * given, a Move List opened with other bindings is also NOT AVAILABLE.
 * The four practice body rows are left blank for their owner to fill. */
MVC_pause_status mvc_pause_render(const MVC_pause_state *state,
                                  const MVC_pause_moves_view *view,
                                  const MVC_pause_bindings *controls,
                                  MVC_pause_text *text);

/* Same screens, with a Move List shown only if the owner's fighter, variant,
 * form, profile, facing and bindings in current still match the view.
 * Fill current afresh for each call, indexed as for mvc_pause_moves_open.
 * Its sets and shared rows are not read. NULL means the context is unknown.
 * After a change, call mvc_pause_moves_open again to show the new list. */
MVC_pause_status mvc_pause_render_current(const MVC_pause_state *state,
                                          const MVC_pause_moves_view *view,
                                          const MVC_pause_moves_request *current,
                                          MVC_pause_text *text);

/* Opt-in fallback, not a Move List: TEAM MOVES with only the built-in tag and
 * assist rows. Nothing calls it for you. Use it on the MOVES screen when the
 * fighter's own list is not qualified, and only while the owner's pad drives
 * the owner's team. profile and controls are the owner's current ones, read
 * afresh for each call. Pass MVC_PAUSE_PROFILE_UNKNOWN if not known.
 * ERR_STATE for a bad state or another screen leaves the text blank. Every
 * other refusal leaves the MOVES / NOT AVAILABLE page: an open personal list
 * (pages not 0, also ERR_STATE), a profile other than Classic, missing or
 * conflicting controls, or either command without an input. */
#define MVC_PAUSE_PROFILE_UNKNOWN 0xffu
MVC_pause_status mvc_pause_render_shared(const MVC_pause_state *state,
                                         uint8_t profile,
                                         const MVC_pause_bindings *controls,
                                         MVC_pause_text *text);

/* Bit per row that differs, so only changed textures are repainted. */
uint8_t mvc_pause_text_changes(const MVC_pause_text *before,
                               const MVC_pause_text *after);
/* Rows with text = sprite commands needed. 0 while the menu is closed. */
uint8_t mvc_pause_text_commands(const MVC_pause_text *text);

#endif
