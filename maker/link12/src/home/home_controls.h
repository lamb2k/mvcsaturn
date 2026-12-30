/* HOME-04 saved P1/P2 controls and assignable shortcuts. Portable C11, host only.
   No hardware, game memory, OS or heap access. All state is owned by the caller.
   Contracts, assumptions and open integration work: NOTES.md. */
#ifndef MVC_controls_H
#define MVC_controls_H

#include <stddef.h>
#include <stdint.h>

/* Logical gameplay masks, active high, in the bit order of saturn/rt/pad.c. */
#define MVC_controls_RIGHT 0x0001u
#define MVC_controls_LEFT 0x0002u
#define MVC_controls_DOWN 0x0004u
#define MVC_controls_UP 0x0008u
#define MVC_controls_LP 0x0010u /* arcade button 1 */
#define MVC_controls_MP 0x0020u
#define MVC_controls_HP 0x0040u
#define MVC_controls_LK 0x0080u
#define MVC_controls_MK 0x0100u
#define MVC_controls_HK 0x0200u /* arcade button 6 */
#define MVC_controls_LOGICAL_ALL 0x03ffu

/* Saturn pad word bits. The raw word is active low. Menu masks in
   mvc_controls_output use these same bits, active high, and are never remapped. */
#define MVC_controls_PAD_RIGHT 0x8000u
#define MVC_controls_PAD_LEFT 0x4000u
#define MVC_controls_PAD_DOWN 0x2000u
#define MVC_controls_PAD_UP 0x1000u
#define MVC_controls_PAD_START 0x0800u
#define MVC_controls_PAD_A 0x0400u
#define MVC_controls_PAD_C 0x0200u
#define MVC_controls_PAD_B 0x0100u
#define MVC_controls_PAD_R 0x0080u
#define MVC_controls_PAD_X 0x0040u
#define MVC_controls_PAD_Y 0x0020u
#define MVC_controls_PAD_Z 0x0010u
#define MVC_controls_PAD_L 0x0008u
#define MVC_controls_PAD_ALL 0xfff8u
#define MVC_controls_PAD_NEUTRAL 0xffffu

#define MVC_controls_PORTS 2u
#define MVC_controls_NO_SIDE 0xffu
#define MVC_controls_NO_BUTTON 0xffu

/* Stable button indices. They are part of the save format. Do not reorder. */
enum {
    MVC_controls_BTN_A = 0,
    MVC_controls_BTN_B,
    MVC_controls_BTN_C,
    MVC_controls_BTN_X,
    MVC_controls_BTN_Y,
    MVC_controls_BTN_Z,
    MVC_controls_BTN_L,
    MVC_controls_BTN_R,
    MVC_controls_BTN_COUNT,
    MVC_controls_BTN_START = MVC_controls_BTN_COUNT /* fixed, never assignable */
};

/* Stable action values. They are part of the save format. Do not reorder. */
enum {
    MVC_controls_ACT_NONE = 0,
    MVC_controls_ACT_LP,
    MVC_controls_ACT_MP,
    MVC_controls_ACT_HP,
    MVC_controls_ACT_LK,
    MVC_controls_ACT_MK,
    MVC_controls_ACT_HK,
    MVC_controls_ACT_TAG,          /* HP+HK */
    MVC_controls_ACT_PARTNER,      /* MP+MK */
    MVC_controls_ACT_TWO_PUNCH,    /* LP+MP, the player still enters any motion */
    MVC_controls_ACT_THREE_PUNCH,  /* LP+MP+HP */
    MVC_controls_ACT_COUNT,
    MVC_controls_ACT_COIN = 0xfe   /* reported by effective queries, never saved */
};

enum {
    MVC_controls_PROFILE_CLASSIC = 0,
    MVC_controls_PROFILE_MODERN = 1 /* reserved for HOME-01, always rejected here */
};

enum {
    MVC_controls_START_IGNORE = 0,
    MVC_controls_START_JOIN,  /* Start reaches the game's start input */
    MVC_controls_START_PAUSE  /* Start becomes a pause request, hidden from the game */
};

/* Why an edit, route or activation was refused. */
typedef enum {
    MVC_controls_OK = 0,
    MVC_controls_BAD_ARGUMENT,
    MVC_controls_BAD_ACTION,
    MVC_controls_START_FIXED,
    MVC_controls_COIN_RESERVED,
    MVC_controls_DUPLICATE,
    MVC_controls_MISSING_ATTACK,
    MVC_controls_MODERN_UNAVAILABLE,
    MVC_controls_SIDE_TAKEN
} mvc_controls_reason;

typedef struct {
    uint8_t profile;
    uint8_t action[MVC_controls_BTN_COUNT]; /* indexed by MVC_controls_BTN_* */
} mvc_controls_port;

typedef struct {
    mvc_controls_port port[MVC_controls_PORTS];
} mvc_controls_settings;

/* Live routing state. Treat the fields as private. */
typedef struct {
    mvc_controls_settings active;
    uint8_t route[MVC_controls_PORTS];
    uint8_t start_mode;
    uint8_t credit_play;
    uint8_t start_prev;
    uint8_t coin_prev;
    uint16_t pad_prev[MVC_controls_PORTS];
    uint16_t blocked[MVC_controls_PORTS];
    uint16_t side_prev[MVC_controls_PORTS];
} mvc_controls_state;

typedef struct {
    uint16_t raw[MVC_controls_PORTS]; /* active-low pad words, by physical port */
    uint8_t connected;   /* bit 0 port 0, bit 1 port 1. Absent pads read neutral. */
    uint8_t menu_active; /* nonzero: the menu owns all input */
    uint8_t start_mode;  /* MVC_controls_START_* */
    uint8_t credit_play; /* nonzero: L is the coin button on both ports */
} mvc_controls_input;

typedef struct {
    uint8_t deliver; /* 0: withhold this sample from the game. Do not send neutral. */
    uint8_t routed_sides;  /* sides that have a port. Bit 0 side 0, bit 1 side 1. */
    uint8_t start_held;    /* by side */
    uint8_t start_pressed; /* by side */
    uint8_t coin_held;     /* by side */
    uint8_t coin_pressed;  /* by side */
    uint8_t pause_request; /* by PORT, one shot per Start press */
    uint16_t held[MVC_controls_PORTS];     /* by side, logical bits */
    uint16_t pressed[MVC_controls_PORTS];
    uint16_t released[MVC_controls_PORTS];
    uint16_t menu_held[MVC_controls_PORTS]; /* by PORT, fixed pad bits, menu only */
    uint16_t menu_pressed[MVC_controls_PORTS];
} mvc_controls_output;

/* Active-low CPS2 words. in2 bit 0 is the EEPROM data line. It is returned as 1
   and the adapter must replace it with the live value, as pad.c does. */
typedef struct {
    uint16_t in0;
    uint16_t in1;
    uint16_t in2;
} mvc_controls_cps2_words;

typedef struct {
    uint16_t buttons; /* held assignable buttons, bit n = MVC_controls_BTN_n */
    uint16_t logical; /* what the game would receive */
    uint8_t start;
    uint8_t coin;
} mvc_controls_test_view;

/* ---- Settings. Edit a caller-owned draft, then activate it. ---- */
void mvc_controls_defaults(mvc_controls_settings *settings);
mvc_controls_reason mvc_controls_restore_port(mvc_controls_settings *settings,
                                              uint8_t port);
/* A refused edit changes nothing. holder may be NULL. On DUPLICATE it receives
   the button already using the action, otherwise MVC_controls_NO_BUTTON. */
mvc_controls_reason mvc_controls_assign(mvc_controls_settings *settings,
                                        uint8_t port, uint8_t button,
                                        uint8_t action, uint8_t credit_play,
                                        uint8_t *holder);
mvc_controls_reason mvc_controls_swap(mvc_controls_settings *settings,
                                      uint8_t port, uint8_t first,
                                      uint8_t second, uint8_t credit_play);
mvc_controls_reason mvc_controls_set_profile(mvc_controls_settings *settings,
                                             uint8_t port, uint8_t profile);
/* Complete check used before activation and saving. */
mvc_controls_reason mvc_controls_validate(const mvc_controls_settings *settings);

/* ---- Prompts and live button test ---- */
uint8_t mvc_controls_effective_action(const mvc_controls_settings *settings,
                                      uint8_t port, uint8_t button,
                                      uint8_t credit_play);
uint8_t mvc_controls_button_for_action(const mvc_controls_settings *settings,
                                       uint8_t port, uint8_t action,
                                       uint8_t credit_play);
uint16_t mvc_controls_action_mask(uint8_t action);
mvc_controls_reason mvc_controls_button_test(const mvc_controls_settings *settings,
                                             uint8_t port, uint16_t raw,
                                             uint8_t credit_play,
                                             mvc_controls_test_view *view);
const char *mvc_controls_button_text(uint8_t button);
const char *mvc_controls_action_text(uint8_t action);
const char *mvc_controls_reason_text(mvc_controls_reason reason);

/* ---- Routing ---- */
/* Invalid or NULL settings give defaults and return the reason. */
mvc_controls_reason mvc_controls_init(mvc_controls_state *state,
                                      const mvc_controls_settings *settings);
/* Buttons held on a changed port stay silent until released. */
mvc_controls_reason mvc_controls_activate(mvc_controls_state *state,
                                          const mvc_controls_settings *settings);
/* Each side is 0, 1 or MVC_controls_NO_SIDE. Two ports cannot share a side. */
mvc_controls_reason mvc_controls_set_route(mvc_controls_state *state,
                                           uint8_t port0_side,
                                           uint8_t port1_side);
/* Call once per sample the game consumes, and once per poll while a menu is
   active. Never call for a poll that will be delivered later. */
void mvc_controls_step(mvc_controls_state *state, const mvc_controls_input *input,
                       mvc_controls_output *output);
/* Returns 0 and leaves words alone when the sample must be withheld. */
int mvc_controls_to_cps2(const mvc_controls_output *output,
                         mvc_controls_cps2_words *words);

/* ---- Saved record ---- */
#define MVC_controls_RECORD_VERSION 1u
#define MVC_controls_RECORD_SIZE 30u
#define MVC_controls_RECORD_MAX 64u /* read buffer, also the cap for later versions */

typedef enum {
    MVC_controls_STORE_OK = 0,      /* loaded */
    MVC_controls_STORE_MISSING,     /* no record, defaults in use */
    MVC_controls_STORE_RECOVERED,   /* loaded one copy, the other is damaged */
    MVC_controls_STORE_CORRUPT,     /* no good copy, defaults in use */
    MVC_controls_STORE_NEWER,       /* a later format is present and was kept */
    MVC_controls_STORE_READ_FAILED,
    MVC_controls_STORE_SAVED,
    MVC_controls_STORE_UNCHANGED,   /* already stored, nothing written */
    MVC_controls_STORE_FULL,
    MVC_controls_STORE_WRITE_FAILED,
    MVC_controls_STORE_VERIFY_FAILED,
    MVC_controls_STORE_INVALID,     /* settings or arguments refused */
    MVC_controls_STORE_AMBIGUOUS    /* two good copies differ and cannot be ordered.
                                       Load gives defaults. Both copies are kept. */
} mvc_controls_store_status;

typedef enum {
    MVC_controls_IO_OK = 0,
    MVC_controls_IO_MISSING,
    MVC_controls_IO_FULL,
    MVC_controls_IO_ERROR
} mvc_controls_io_result;

/* slot is 0 or 1, two independent records. Writing one must not touch the other.
   read copies at most capacity bytes and reports the full stored size. */
typedef mvc_controls_io_result (*mvc_controls_read_fn)(void *user, uint8_t slot,
                                                       uint8_t *data, size_t capacity,
                                                       size_t *size);
typedef mvc_controls_io_result (*mvc_controls_write_fn)(void *user, uint8_t slot,
                                                        const uint8_t *data,
                                                        size_t size);

typedef struct {
    void *user;
    mvc_controls_read_fn read;
    mvc_controls_write_fn write;
} mvc_controls_storage;

uint32_t mvc_controls_crc32(const uint8_t *data, size_t size);
/* Returns bytes written, or 0 if refused. */
size_t mvc_controls_encode(const mvc_controls_settings *settings,
                           uint16_t generation, uint8_t *data, size_t capacity);
/* Returns OK, CORRUPT, NEWER or INVALID. Outputs change only on OK. */
mvc_controls_store_status mvc_controls_decode(const uint8_t *data, size_t size,
                                              mvc_controls_settings *settings,
                                              uint16_t *generation);
/* settings is always valid afterwards, whatever the status. */
mvc_controls_store_status mvc_controls_load(const mvc_controls_storage *storage,
                                            mvc_controls_settings *settings);
/* Never changes settings and never overwrites the newest good copy. replace_newer
   must be an explicit player decision, made after seeing NEWER or AMBIGUOUS.
   Without it those saves are refused and nothing is written. */
mvc_controls_store_status mvc_controls_save(const mvc_controls_storage *storage,
                                            const mvc_controls_settings *settings,
                                            uint8_t replace_newer);
const char *mvc_controls_store_text(mvc_controls_store_status status);

#endif
