/* HOME-02 training dummy control, recording and playback.
   Portable C11, host only until an adapter exists. No allocation, OS calls or
   game memory access. See NOTES.md for the adapter contract. */
#ifndef MVC_HOME_TRAINING_H
#define MVC_HOME_TRAINING_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Logical active-high gameplay input: directions 0..3, attacks 4..9.
   Start, coin and menu shortcuts must be removed before this module. */
#define MVC_TRAINING_INPUT_MASK 0x03ffu

/* Slot layout, big endian: schema u8, recorded side u8, count u16, then
   count pairs of held u16 and edge u16. */
#define MVC_TRAINING_SLOT_BYTES 2048u
#define MVC_TRAINING_SLOT_HEADER_BYTES 4u
#define MVC_TRAINING_SAMPLE_BYTES 4u
#define MVC_TRAINING_SAMPLE_LIMIT 511u
#define MVC_TRAINING_SLOT_SCHEMA 1u

/* Optional export container: 12 byte header, setup, used slot bytes, CRC-32. */
#define MVC_TRAINING_CODEC_VERSION 1u
#define MVC_TRAINING_CODEC_HEADER_BYTES 12u
#define MVC_TRAINING_SETUP_BYTES 113u
#define MVC_TRAINING_CODEC_MAX_BYTES \
    (MVC_TRAINING_CODEC_HEADER_BYTES + MVC_TRAINING_SETUP_BYTES + MVC_TRAINING_SLOT_BYTES + 4u)

#define MVC_TRAINING_NO_INDEX 0xffffu
#define MVC_TRAINING_PROFILE_CLASSIC 0u /* the only supported profile kind */

typedef enum mvc_training_status {
    MVC_TRAINING_OK = 0,
    MVC_TRAINING_WAIT,             /* restore outstanding; hold the game update */
    MVC_TRAINING_ERR_ARGUMENT,
    MVC_TRAINING_ERR_STATE,        /* action not allowed in this mode */
    MVC_TRAINING_ERR_EMPTY,        /* no recording */
    MVC_TRAINING_ERR_INPUT,        /* bit outside MVC_TRAINING_INPUT_MASK */
    MVC_TRAINING_ERR_UNSUPPORTED,  /* profile kind or codec version */
    MVC_TRAINING_ERR_STALE,        /* completion for a superseded intent */
    MVC_TRAINING_ERR_INCOMPATIBLE, /* recording belongs to another setup */
    MVC_TRAINING_ERR_CORRUPT,
    MVC_TRAINING_ERR_BUFFER,
    MVC_TRAINING_ERR_DIVERGED,
    MVC_TRAINING_ERR_SEQUENCE      /* a game consumption was skipped */
} mvc_training_status;

enum {
    MVC_TRAINING_MODE_OFF = 0,   /* no session; module routes nothing */
    MVC_TRAINING_MODE_LIVE,      /* pad drives own team, opponent idle */
    MVC_TRAINING_MODE_OPPONENT,  /* pad drives opponent, own team idle */
    MVC_TRAINING_MODE_RECORD,    /* as OPPONENT, samples stored */
    MVC_TRAINING_MODE_ONCE,      /* pad drives own team, slot drives opponent */
    MVC_TRAINING_MODE_LOOP,
    MVC_TRAINING_MODE_RESTORING, /* waiting for restore_complete */
    MVC_TRAINING_MODE_BLOCKED    /* restore failed; retry, stop, configure or end */
};

enum {
    MVC_TRAINING_INTENT_NONE = 0,
    MVC_TRAINING_INTENT_RESTORE_SETUP
};

enum {
    MVC_TRAINING_REASON_NONE = 0,
    MVC_TRAINING_REASON_CONFIGURE,
    MVC_TRAINING_REASON_RECORD,
    MVC_TRAINING_REASON_STOP,
    MVC_TRAINING_REASON_PLAY,
    MVC_TRAINING_REASON_LOOP,
    MVC_TRAINING_REASON_SLOT_FULL
};

/* Bits in mvc_training_output.events. */
#define MVC_TRAINING_EVENT_SLOT_FULL 1u      /* this sample filled the slot */
#define MVC_TRAINING_EVENT_PLAYBACK_ENDED 2u /* final play-once sample delivered */
#define MVC_TRAINING_EVENT_REPEAT 4u         /* deliver only: identity already delivered */

typedef struct mvc_training_sample {
    uint16_t held;
    uint16_t edge; /* may contain a bit absent from held: a tap between updates */
} mvc_training_sample;

/* Complete immutable starting setup. First index is the player/team 0 or 1,
   second is the team slot. Values are opaque runtime values, not validated
   against a roster. Any difference makes an existing recording unusable. */
typedef struct mvc_training_setup {
    uint32_t content_id;         /* game/build identity */
    uint32_t settings_id;        /* identity of all remaining game settings */
    uint32_t seed;
    int32_t position[2][2][2];   /* team, slot, x/y */
    int32_t camera[2];
    uint32_t bindings_id[2];
    uint16_t profile_version[2]; /* nonzero */
    uint16_t fighter[2][2];      /* actual fighter IDs, including variants */
    uint16_t form[2][2];         /* starting form, not a later transformation */
    uint16_t health[2][2];
    uint16_t meter[2];
    uint16_t partner[2];
    uint16_t partner_uses[2];
    uint16_t stage;
    uint16_t timer;
    uint8_t profile_kind[2];
    uint8_t speed;
    int8_t facing[2][2];         /* -1 or 1 */
    uint8_t point[2];            /* starting point slot, 0 or 1 */
} mvc_training_setup;

typedef struct mvc_training_intent {
    uint8_t kind;
    uint8_t reason;
    uint32_t token;                  /* pass back to restore_complete */
    const mvc_training_setup *setup; /* valid until configure, end or init */
} mvc_training_intent;

typedef struct mvc_training_output {
    uint8_t deliver;               /* 1: apply both samples to this game update */
    uint8_t events;
    uint16_t sample_index;         /* recorded/played index or NO_INDEX */
    mvc_training_sample player[2]; /* by stable player index; replaces CPU input */
} mvc_training_output;

/* Caller-owned. Treat fields as read only outside this module. */
typedef struct mvc_training {
    mvc_training_setup setup;
    uint32_t token;
    uint16_t cursor;
    uint8_t mode;
    uint8_t next_mode;
    uint8_t reason;
    uint8_t player; /* side whose human owns the session */
    uint16_t epoch; /* changes on manual restores, not on loop or slot-full */
    uint8_t slot[MVC_TRAINING_SLOT_BYTES];
} mvc_training;

/* Caller-owned guard for mvc_training_deliver, one per session. Zero it when
   calling mvc_training_init and at no other time. Read only outside here. */
typedef struct mvc_training_delivery {
    uint32_t next;            /* identity of the next undelivered consumption */
    mvc_training_sample live; /* sample held across an automatic restore */
    uint16_t epoch;           /* zero: never bound */
    uint8_t pending;
    uint8_t delivered;        /* next - 1 was delivered in this epoch */
} mvc_training_delivery;

/* Once per storage lifetime. Do not use init to leave a session: use end. */
mvc_training_status mvc_training_init(mvc_training *t);

/* Start or change a session. An identical setup and player is a no-op.
   Otherwise the slot is erased and a restore is requested. */
mvc_training_status mvc_training_configure(mvc_training *t, const mvc_training_setup *setup,
                                           uint8_t player);

/* Leave practice. Erases the slot and cancels any intent. Routing ends. */
mvc_training_status mvc_training_end(mvc_training *t);

/* Menu actions. record, stop and play take effect after restore_complete. */
mvc_training_status mvc_training_control_opponent(mvc_training *t); /* LIVE only */
mvc_training_status mvc_training_record(mvc_training *t);           /* OPPONENT only */
mvc_training_status mvc_training_stop(mvc_training *t);             /* any session mode */
mvc_training_status mvc_training_play(mvc_training *t, uint8_t loop); /* LIVE only */

/* Read the outstanding request. Polling does not consume it. */
mvc_training_status mvc_training_get_intent(const mvc_training *t, mvc_training_intent *intent);

/* Report success only when the full setup is live and its resources resident. */
mvc_training_status mvc_training_restore_complete(mvc_training *t, uint32_t token,
                                                  uint8_t success);
mvc_training_status mvc_training_retry_restore(mvc_training *t); /* BLOCKED only */

/* Call exactly once per game input consumption, or with game_consumed == 0
   when the game took no input. live is the session owner's pad after binding
   and menu filtering. On WAIT service the intent, then call again for the
   same update. No sample is recorded, played or delivered unless OK. */
mvc_training_status mvc_training_consume(mvc_training *t, mvc_training_sample live,
                                         uint8_t game_consumed, mvc_training_output *out);

/* Exactly-once alternative to consume. Do not mix the two in one session.
   consumption is the adapter's own serial for real game input consumptions:
   plus one for each, wrapping at 32 bits, never derived from displayed fields.

   Bind after each successful configure, record, stop or play restore, naming
   the first consumption that follows it. WAIT while a restore is outstanding.
   ERR_STATE when already bound, so a gap cannot be hidden by binding again. */
mvc_training_status mvc_training_delivery_begin(mvc_training_delivery *d, const mvc_training *t,
                                                uint32_t next_consumption);

/* Safe to poll repeatedly. With game_consumed == 0 the identity and pad are
   ignored. Otherwise:
   - next identity: as consume. Only OK uses the identity up.
   - identity just delivered: OK, deliver 0, EVENT_REPEAT. Keep the words
     already published. The new pad value is ignored.
   - older identity, or not bound since a manual restore: ERR_STALE.
   - later identity: ERR_SEQUENCE. Supply the missing one or stop and restore.
   A loop or slot-full WAIT keeps the sample it interrupted, also across failed
   restores. Retry the same identity afterwards; the pad passed then is ignored.
   A manual restore drops that sample. Errors change nothing. On any result
   other than OK hold the game update. Never substitute CPU input. */
mvc_training_status mvc_training_deliver(mvc_training *t, mvc_training_delivery *d,
                                         uint32_t consumption, mvc_training_sample live,
                                         uint8_t game_consumed, mvc_training_output *out);

uint16_t mvc_training_count(const mvc_training *t);
mvc_training_status mvc_training_get_sample(const mvc_training *t, uint16_t index,
                                            mvc_training_sample *sample);

/* Optional byte codec, LIVE only. Import accepts only a recording whose setup
   and player equal the current session. Failure leaves the slot unchanged. */
mvc_training_status mvc_training_export(const mvc_training *t, uint8_t *bytes,
                                        size_t capacity, size_t *written);
mvc_training_status mvc_training_import(mvc_training *t, const uint8_t *bytes, size_t size);

/* Optional diagnostic: compare per-update state hashes across passes. Storage
   belongs to the caller and is outside the recording budget. */
typedef struct mvc_training_trace {
    uint32_t *hash;
    uint16_t capacity;
    uint16_t count;
    uint16_t cursor;
    uint16_t divergence; /* first bad index or NO_INDEX */
} mvc_training_trace;

mvc_training_status mvc_training_trace_init(mvc_training_trace *trace, uint32_t *storage,
                                            uint16_t capacity);
mvc_training_status mvc_training_trace_reference(mvc_training_trace *trace, uint32_t hash);
mvc_training_status mvc_training_trace_begin(mvc_training_trace *trace);
mvc_training_status mvc_training_trace_compare(mvc_training_trace *trace, uint32_t hash);
/* OK only for a complete, nonempty pass with no divergence. */
mvc_training_status mvc_training_trace_finish(mvc_training_trace *trace);

#ifdef __cplusplus
}
#endif

#endif
