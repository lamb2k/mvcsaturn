/* HOME-08 Secret Characters: Original / Always Available.
   Portable host logic. No allocation, globals, OS calls or game memory access.
   One thread owns each session. Pointers are required unless noted.
   A call that returns an error leaves its state unchanged unless noted. */
#ifndef HOME_SECRETS_H
#define HOME_SECRETS_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define MVC_secrets_PLAYERS 2u
#define MVC_secrets_TEAM_SIZE 2u
#define MVC_secrets_REGULAR_COUNT 15u
#define MVC_secrets_SECRET_COUNT 6u
#define MVC_secrets_ROSTER_COUNT 21u
#define MVC_secrets_COLUMNS 3u
#define MVC_secrets_ROWS 7u
#define MVC_secrets_NO_INDEX 0xffu
#define MVC_secrets_NO_FIGHTER 0xffu
#define MVC_secrets_RECORD_BYTES 8u

/* Bit n is roster index n: arcade grid order, then the six secrets. */
#define MVC_secrets_REGULAR_MASK UINT32_C(0x00007fff)
#define MVC_secrets_SECRET_MASK UINT32_C(0x001f8000)

/* Classic logical input, active high, in CPS2 port order. */
#define MVC_secrets_RIGHT 0x0001u
#define MVC_secrets_LEFT 0x0002u
#define MVC_secrets_DOWN 0x0004u
#define MVC_secrets_UP 0x0008u
#define MVC_secrets_BUTTON1 0x0010u
#define MVC_secrets_BUTTON2 0x0020u
#define MVC_secrets_BUTTON3 0x0040u
#define MVC_secrets_BUTTON4 0x0080u
#define MVC_secrets_BUTTON5 0x0100u
#define MVC_secrets_BUTTON6 0x0200u
#define MVC_secrets_ATTACKS 0x03f0u
#define MVC_secrets_INPUTS 0x03ffu

/* Actual identities from the pick words. */
enum {
    MVC_secrets_ROLL = 0x10,
    MVC_secrets_VENOM2 = 0x24,
    MVC_secrets_ORANGE_HULK = 0x26,
    MVC_secrets_GOLD_WAR_MACHINE = 0x28,
    MVC_secrets_SHADOW_LADY = 0x2a,
    MVC_secrets_LILITH = 0x2c
};

enum {
    MVC_secrets_OK = 0,
    MVC_secrets_ERR_ARGUMENT,
    MVC_secrets_ERR_STATE,      /* Wrong phase, or a superseded loader reply. */
    MVC_secrets_ERR_INELIGIBLE,
    MVC_secrets_ERR_RESOURCES,  /* Loaded teams incomplete or different. */
    MVC_secrets_ERR_MISSING,    /* No saved record. */
    MVC_secrets_ERR_CORRUPT,
    MVC_secrets_ERR_STORAGE,
    MVC_secrets_ERR_VERIFY      /* Written, but the read back differed. */
};

enum { MVC_secrets_ORIGINAL = 0, MVC_secrets_ALWAYS = 1 };

enum {
    MVC_secrets_VERSUS = 0,
    MVC_secrets_PRACTICE,
    MVC_secrets_ARCADE,
    MVC_secrets_MODE_COUNT
};

enum {
    MVC_secrets_IDLE = 0,
    MVC_secrets_ARCADE_SELECT,  /* Original: the game owns selection. */
    MVC_secrets_PICKING,
    MVC_secrets_LOADING,
    MVC_secrets_COMMITTED
};

enum {
    MVC_secrets_EVENT_NONE = 0,
    MVC_secrets_EVENT_MOVE,
    MVC_secrets_EVENT_PICK,
    MVC_secrets_EVENT_UNPICK,
    MVC_secrets_EVENT_BACK      /* Cancel with no picks. Caller may call end. */
};

enum {
    MVC_secrets_LOGIC = 1,
    MVC_secrets_ART = 2,
    MVC_secrets_AUDIO = 4,
    MVC_secrets_ALL_RESOURCES = 7
};

/* Evidence bits: the three resource bits above, plus these. */
enum {
    MVC_secrets_PALETTE = 8,
    MVC_secrets_MOVEMENT = 16,
    MVC_secrets_ALL_EVIDENCE = 31
};
#define MVC_secrets_FORM_LIMIT 8u

/* The build being judged. forms[n] lists, one bit per form, every form that
   secret n (roster order) can take. Zero means unknown: never qualified. */
typedef struct MVC_secrets_build {
    uint32_t build_id;          /* Nonzero, different for every image. */
    uint8_t forms[MVC_secrets_SECRET_COUNT];
} MVC_secrets_build;

/* One observed path. A check that was not made sets neither passed nor failed. */
typedef struct MVC_secrets_observation {
    uint32_t build_id;          /* Image that was running. */
    uint8_t mode;
    uint8_t side;               /* 0 or 1. */
    uint8_t slot;               /* 0 first pick, 1 reserve. */
    uint8_t route;              /* ORIGINAL by cursor code, ALWAYS by direct pick. */
    uint8_t fighter;            /* Secret that was asked for. */
    uint8_t loaded;             /* Identity read back from the game. */
    uint8_t form;               /* 0 to FORM_LIMIT - 1, read back as well. */
    uint8_t passed;             /* Evidence bits. */
    uint8_t failed;             /* Evidence bits. These win over passed. */
} MVC_secrets_observation;

/* qualified[mode] holds secret roster bits that passed release qualification.
   supported_modes uses bit (1 << mode). Button masks must be disjoint. */
typedef struct MVC_secrets_config {
    uint32_t qualified[MVC_secrets_MODE_COUNT];
    uint16_t confirm_buttons;
    uint16_t cancel_buttons;
    uint16_t random_buttons;    /* Zero disables Random. */
    uint8_t supported_modes;
    uint8_t allow_same_identity; /* Same fighter twice on one team. */
} MVC_secrets_config;

/* [player][pick]. Pick 0 is the first (point) pick, 1 the reserve. */
typedef struct MVC_secrets_teams {
    uint8_t id[MVC_secrets_PLAYERS][MVC_secrets_TEAM_SIZE];
} MVC_secrets_teams;

/* Immutable result of one selection. option is the one that was in effect.
   Sides outside active_mask hold NO_FIGHTER. */
typedef struct MVC_secrets_setup {
    MVC_secrets_teams teams;
    uint8_t option;
    uint8_t mode;
    uint8_t active_mask;
} MVC_secrets_setup;

/* What the loader really committed, read after the load finished. */
typedef struct MVC_secrets_loaded {
    MVC_secrets_teams teams;
    uint8_t resources[MVC_secrets_PLAYERS][MVC_secrets_TEAM_SIZE];
} MVC_secrets_loaded;

/* Treat as read only outside this module. */
typedef struct MVC_secrets_session {
    MVC_secrets_config config;
    uint32_t eligible;
    uint16_t generation;
    uint16_t previous[MVC_secrets_PLAYERS];
    uint8_t phase;
    uint8_t option;             /* Latched effective option. */
    uint8_t mode;
    uint8_t active_mask;
    uint8_t release_mask;       /* Players who must release every input. */
    uint8_t count[MVC_secrets_PLAYERS];
    uint8_t cursor[MVC_secrets_PLAYERS];
    uint8_t start[MVC_secrets_PLAYERS][MVC_secrets_TEAM_SIZE];
    MVC_secrets_teams teams;
} MVC_secrets_session;

/* Intents for the adapter. Nothing here has been applied to the game. */
typedef struct MVC_secrets_output {
    uint8_t event[MVC_secrets_PLAYERS];
    uint8_t hover[MVC_secrets_PLAYERS]; /* Fighter ID, or NO_FIGHTER. */
    uint8_t pass_mask;          /* Players whose input the game may see. */
    uint8_t load_request;       /* One on the single step that asks for a load. */
    uint16_t generation;        /* Return this with the loader result. */
    MVC_secrets_teams teams;    /* Picks so far. NO_FIGHTER where empty. */
} MVC_secrets_output;

/* Roster */
uint8_t mvc_secrets_index(uint8_t fighter);     /* NO_INDEX if not playable. */
uint8_t mvc_secrets_fighter(uint8_t index);     /* NO_FIGHTER if out of range. */
const char *mvc_secrets_name(uint8_t fighter);  /* NULL if not playable. */
int mvc_secrets_is_secret(uint8_t fighter);

/* Settings and eligibility. Defaults support and qualify nothing. */
void mvc_secrets_default_config(MVC_secrets_config *config);
int mvc_secrets_check_config(const MVC_secrets_config *config);
int mvc_secrets_effective_option(const MVC_secrets_config *config,
                                 uint8_t option, uint8_t mode, uint8_t *effective);
/* Identities offered for direct picks. Original offers the 15 regulars. */
int mvc_secrets_eligible(const MVC_secrets_config *config, uint8_t option,
                         uint8_t mode, uint32_t *mask);
/* Derives one secret mask per mode, in the layout of config.qualified. A bit
   needs all evidence on both sides, both slots, both routes and every listed
   form. Rows for the same path add up. Any failure or wrong identity on this
   build withdraws that fighter from that mode. Rows from other builds are
   ignored. Every error clears the masks, so an old result cannot survive.
   Supplying true rows and approving the result remain the caller's decisions.
   Cold path: the work grows with count times the number of listed paths. */
int mvc_secrets_qualify(const MVC_secrets_build *build,
                        const MVC_secrets_observation *rows, size_t count,
                        uint32_t qualified[MVC_secrets_MODE_COUNT]);
/* Uniform choice up to modulo bias. NO_FIGHTER for an empty mask. */
uint8_t mvc_secrets_random(uint32_t mask, uint32_t random_value);

/* Selection. init once, then begin for every selection screen. */
void mvc_secrets_init(MVC_secrets_session *session);
/* previous may be NULL. It only places cursors, and only on eligible fighters.
   The option is latched here. Later setting changes wait for the next begin. */
int mvc_secrets_begin(MVC_secrets_session *session, const MVC_secrets_config *config,
                      uint8_t option, uint8_t mode, uint8_t active_mask,
                      const MVC_secrets_setup *previous);
/* Once per consumed update, in every phase. Both players resolve together. */
int mvc_secrets_step(MVC_secrets_session *session,
                     const uint16_t held[MVC_secrets_PLAYERS],
                     const uint32_t random_value[MVC_secrets_PLAYERS],
                     MVC_secrets_output *output);
/* loaded == NULL reports a failed load. ERR_RESOURCES reopens the second pick
   of every active player. ERR_STATE means an old reply and changes nothing. */
int mvc_secrets_loader_result(MVC_secrets_session *session, uint16_t generation,
                              const MVC_secrets_loaded *loaded);
/* Original only: record the identities the game committed by itself. */
int mvc_secrets_capture_original(MVC_secrets_session *session,
                                 const MVC_secrets_teams *teams);
int mvc_secrets_get_setup(const MVC_secrets_session *session, MVC_secrets_setup *setup);
void mvc_secrets_end(MVC_secrets_session *session);

/* Checks a retained setup under its own option, whatever the setting is now.
   Resource residency is a separate check. */
int mvc_secrets_check_rematch(const MVC_secrets_config *config,
                              const MVC_secrets_setup *setup);

/* Saved option. The payload is one byte, for use inside a shared record. The
   framed form below stands alone. */
int mvc_secrets_option_from_byte(uint8_t byte, uint8_t *option);
int mvc_secrets_encode(uint8_t option, uint8_t *bytes, size_t capacity);
int mvc_secrets_decode(const uint8_t *bytes, size_t length, uint8_t *option);

/* Callbacks return OK, ERR_MISSING or ERR_STORAGE. read never writes past
   capacity and reports the full stored length. */
typedef struct MVC_secrets_storage {
    void *context;
    int (*read)(void *context, uint8_t *bytes, size_t capacity, size_t *length);
    int (*write)(void *context, const uint8_t *bytes, size_t length);
} MVC_secrets_storage;

/* On any storage or record error *option is ORIGINAL. load never writes. */
int mvc_secrets_load(const MVC_secrets_storage *storage, uint8_t *option);
int mvc_secrets_save(const MVC_secrets_storage *storage, uint8_t option);

#ifdef __cplusplus
}
#endif
#endif
