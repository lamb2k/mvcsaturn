/* HOST tests for HOME-02. Setup values and the toy game are synthetic. */
#include "home_training.h"

#include <stdio.h>
#include <string.h>

static unsigned checks;
static unsigned failures;

#define CHECK(condition) check((condition) ? 1 : 0, #condition, __LINE__)

static void check(int passed, const char *text, int line)
{
    checks++;
    if (!passed) {
        failures++;
        printf("FAIL line %d: %s\n", line, text);
    }
}

#define SEQ_COUNT 4u
static const mvc_training_sample sequence[SEQ_COUNT] = {
    {0x0011u, 0x0011u}, {0x0011u, 0u}, {0u, 0x0020u}, {0x0302u, 0x0300u}};
static const mvc_training_sample idle = {0u, 0u};

static mvc_training_sample sample_of(unsigned held, unsigned edge)
{
    mvc_training_sample s;
    s.held = (uint16_t)held;
    s.edge = (uint16_t)edge;
    return s;
}

static int equal(mvc_training_sample a, mvc_training_sample b)
{
    return a.held == b.held && a.edge == b.edge;
}

static mvc_training_setup make_setup(void)
{
    mvc_training_setup s = {0};
    unsigned i, j;
    s.content_id = 0x12345678u;
    s.settings_id = 7u;
    s.seed = 1234u;
    s.fighter[0][0] = 6u;
    s.fighter[0][1] = 12u;
    s.fighter[1][0] = 20u;
    s.fighter[1][1] = 8u;
    for (i = 0; i < 2u; i++) {
        s.bindings_id[i] = 100u + i;
        s.profile_version[i] = 1u;
        s.partner[i] = (uint16_t)(40u + i);
        s.partner_uses[i] = 1u;
        for (j = 0; j < 2u; j++) {
            s.position[i][j][0] = i == 0u ? -64 : 64;
            s.health[i][j] = 144u;
            s.facing[i][j] = (int8_t)(i == 0u ? 1 : -1);
        }
    }
    s.stage = 3u;
    s.timer = 99u;
    return s;
}

/* Finish the outstanding restore and check why it was asked for. */
static void finish(mvc_training *t, unsigned reason)
{
    mvc_training_intent intent;
    CHECK(mvc_training_get_intent(t, &intent) == MVC_TRAINING_OK);
    CHECK(intent.kind == MVC_TRAINING_INTENT_RESTORE_SETUP);
    CHECK(intent.reason == reason);
    CHECK(intent.setup == &t->setup);
    CHECK(mvc_training_restore_complete(t, intent.token, 1u) == MVC_TRAINING_OK);
}

static void start(mvc_training *t, unsigned player)
{
    mvc_training_setup setup = make_setup();
    CHECK(mvc_training_init(t) == MVC_TRAINING_OK);
    CHECK(mvc_training_configure(t, &setup, (uint8_t)player) == MVC_TRAINING_OK);
    finish(t, MVC_TRAINING_REASON_CONFIGURE);
    CHECK(t->mode == MVC_TRAINING_MODE_LIVE);
}

static void begin_record(mvc_training *t)
{
    CHECK(mvc_training_control_opponent(t) == MVC_TRAINING_OK);
    CHECK(mvc_training_record(t) == MVC_TRAINING_OK);
    finish(t, MVC_TRAINING_REASON_RECORD);
    CHECK(t->mode == MVC_TRAINING_MODE_RECORD);
}

static void record_take(mvc_training *t)
{
    mvc_training_output out;
    unsigned i;
    begin_record(t);
    for (i = 0; i < SEQ_COUNT; i++) {
        CHECK(mvc_training_consume(t, sequence[i], 1u, &out) == MVC_TRAINING_OK);
    }
    CHECK(mvc_training_stop(t) == MVC_TRAINING_OK);
    finish(t, MVC_TRAINING_REASON_STOP);
    CHECK(mvc_training_count(t) == SEQ_COUNT);
}

static void record_sequence(mvc_training *t, unsigned player)
{
    start(t, player);
    record_take(t);
}

static void begin_play(mvc_training *t, unsigned loop)
{
    CHECK(mvc_training_play(t, (uint8_t)loop) == MVC_TRAINING_OK);
    finish(t, MVC_TRAINING_REASON_PLAY);
}

static void test_routing(void)
{
    static mvc_training t;
    mvc_training_output out;
    mvc_training_setup before;
    unsigned side, i;
    for (side = 0; side < 2u; side++) {
        start(&t, side);
        before = t.setup;
        CHECK(mvc_training_consume(&t, sequence[0], 1u, &out) == MVC_TRAINING_OK);
        CHECK(out.deliver == 1u && out.sample_index == MVC_TRAINING_NO_INDEX);
        CHECK(equal(out.player[side], sequence[0]) && equal(out.player[1u - side], idle));

        CHECK(mvc_training_control_opponent(&t) == MVC_TRAINING_OK);
        CHECK(mvc_training_consume(&t, sequence[0], 1u, &out) == MVC_TRAINING_OK);
        CHECK(equal(out.player[side], idle) && equal(out.player[1u - side], sequence[0]));
        CHECK(mvc_training_count(&t) == 0u);

        CHECK(mvc_training_record(&t) == MVC_TRAINING_OK);
        finish(&t, MVC_TRAINING_REASON_RECORD);
        for (i = 0; i < SEQ_COUNT; i++) {
            /* Freeze: no sample, no delivery, and the pad is not inspected. */
            CHECK(mvc_training_consume(&t, sample_of(0xffffu, 0u), 0u, &out) == MVC_TRAINING_OK);
            CHECK(out.deliver == 0u && mvc_training_count(&t) == i);
            CHECK(mvc_training_consume(&t, sequence[i], 1u, &out) == MVC_TRAINING_OK);
            CHECK(out.deliver == 1u && out.sample_index == i);
            CHECK(equal(out.player[side], idle) && equal(out.player[1u - side], sequence[i]));
        }
        CHECK(t.slot[0] == 1u && t.slot[1] == 1u - side);
        CHECK(t.slot[2] == 0u && t.slot[3] == SEQ_COUNT);
        CHECK(t.slot[4] == 0u && t.slot[5] == 0x11u && t.slot[7] == 0x11u);
        CHECK(mvc_training_stop(&t) == MVC_TRAINING_OK);
        finish(&t, MVC_TRAINING_REASON_STOP);

        begin_play(&t, 0u);
        for (i = 0; i < SEQ_COUNT; i++) {
            CHECK(mvc_training_consume(&t, idle, 0u, &out) == MVC_TRAINING_OK);
            CHECK(out.deliver == 0u && t.cursor == i);
            CHECK(mvc_training_consume(&t, sample_of(2u, 0u), 1u, &out) == MVC_TRAINING_OK);
            CHECK(equal(out.player[side], sample_of(2u, 0u)));
            CHECK(equal(out.player[1u - side], sequence[i]) && out.sample_index == i);
            CHECK(out.events == (i + 1u == SEQ_COUNT ? MVC_TRAINING_EVENT_PLAYBACK_ENDED : 0u));
        }
        CHECK(t.mode == MVC_TRAINING_MODE_LIVE);
        CHECK(mvc_training_consume(&t, sequence[1], 1u, &out) == MVC_TRAINING_OK);
        CHECK(equal(out.player[side], sequence[1]) && equal(out.player[1u - side], idle));
        CHECK(t.setup.fighter[0][0] == before.fighter[0][0] &&
              t.setup.fighter[1][0] == before.fighter[1][0] && t.player == side);
    }
}

/* Toy deterministic game: order and side of inputs both affect the state. */
static uint32_t game_step(uint32_t state, const mvc_training_output *out)
{
    unsigned i;
    for (i = 0; i < 2u; i++) {
        state = (state ^ out->player[i].held) * 16777619u;
        state = (state ^ out->player[i].edge) * 16777619u;
    }
    return state;
}

static void test_loop_and_divergence(void)
{
    static mvc_training t;
    static uint32_t hashes[SEQ_COUNT];
    mvc_training_trace trace;
    mvc_training_output out;
    mvc_training_intent intent;
    uint32_t state;
    unsigned pass, i;
    record_sequence(&t, 0u);
    CHECK(mvc_training_trace_init(&trace, hashes, SEQ_COUNT) == MVC_TRAINING_OK);
    CHECK(mvc_training_trace_begin(&trace) == MVC_TRAINING_ERR_EMPTY);
    CHECK(mvc_training_trace_finish(&trace) == MVC_TRAINING_ERR_EMPTY);

    begin_play(&t, 1u);
    state = t.setup.seed;
    for (pass = 0; pass < 3u; pass++) {
        if (pass != 0u) {
            /* Final sample was delivered; only now does the boundary reset. */
            CHECK(mvc_training_consume(&t, idle, 0u, &out) == MVC_TRAINING_OK);
            CHECK(t.mode == MVC_TRAINING_MODE_LOOP);
            CHECK(mvc_training_consume(&t, idle, 1u, &out) == MVC_TRAINING_WAIT);
            CHECK(out.deliver == 0u);
            CHECK(mvc_training_consume(&t, idle, 1u, &out) == MVC_TRAINING_WAIT);
            CHECK(mvc_training_get_intent(&t, &intent) == MVC_TRAINING_OK);
            finish(&t, MVC_TRAINING_REASON_LOOP);
            state = intent.setup->seed;
            CHECK(mvc_training_trace_begin(&trace) == MVC_TRAINING_OK);
        }
        for (i = 0; i < SEQ_COUNT; i++) {
            CHECK(mvc_training_consume(&t, idle, 1u, &out) == MVC_TRAINING_OK);
            CHECK(equal(out.player[1], sequence[i]));
            state = game_step(state, &out);
            if (pass == 0u) {
                CHECK(mvc_training_trace_reference(&trace, state) == MVC_TRAINING_OK);
            } else {
                CHECK(mvc_training_trace_compare(&trace, state) == MVC_TRAINING_OK);
            }
        }
        if (pass != 0u) CHECK(mvc_training_trace_finish(&trace) == MVC_TRAINING_OK);
    }
    CHECK(mvc_training_trace_reference(&trace, 0u) == MVC_TRAINING_ERR_BUFFER);

    /* Control that must fail: one input changed in the stored take. */
    CHECK(mvc_training_stop(&t) == MVC_TRAINING_OK);
    finish(&t, MVC_TRAINING_REASON_STOP);
    t.slot[MVC_TRAINING_SLOT_HEADER_BYTES + 2u * MVC_TRAINING_SAMPLE_BYTES + 1u] ^= 1u;
    begin_play(&t, 0u);
    state = t.setup.seed;
    CHECK(mvc_training_trace_begin(&trace) == MVC_TRAINING_OK);
    for (i = 0; i < SEQ_COUNT; i++) {
        CHECK(mvc_training_consume(&t, idle, 1u, &out) == MVC_TRAINING_OK);
        state = game_step(state, &out);
        CHECK(mvc_training_trace_compare(&trace, state) ==
              (i < 2u ? MVC_TRAINING_OK : MVC_TRAINING_ERR_DIVERGED));
    }
    CHECK(trace.divergence == 2u);
    CHECK(mvc_training_trace_finish(&trace) == MVC_TRAINING_ERR_DIVERGED);

    /* Control that must fail: the same inputs one update late. */
    state = t.setup.seed;
    CHECK(mvc_training_trace_begin(&trace) == MVC_TRAINING_OK);
    out.player[0] = idle;
    out.player[1] = idle;
    state = game_step(state, &out);
    CHECK(mvc_training_trace_compare(&trace, state) == MVC_TRAINING_ERR_DIVERGED);
    CHECK(trace.divergence == 0u);

    /* A short pass and an overlong pass are also divergences. */
    CHECK(mvc_training_trace_begin(&trace) == MVC_TRAINING_OK);
    CHECK(mvc_training_trace_compare(&trace, hashes[0]) == MVC_TRAINING_OK);
    CHECK(mvc_training_trace_finish(&trace) == MVC_TRAINING_ERR_DIVERGED);
    CHECK(trace.divergence == 1u);
    CHECK(mvc_training_trace_begin(&trace) == MVC_TRAINING_OK);
    for (i = 0; i < SEQ_COUNT; i++) {
        CHECK(mvc_training_trace_compare(&trace, hashes[i]) == MVC_TRAINING_OK);
    }
    CHECK(mvc_training_trace_compare(&trace, 0u) == MVC_TRAINING_ERR_DIVERGED);
    CHECK(trace.divergence == SEQ_COUNT);
}

static void test_slot_full(void)
{
    static mvc_training t;
    mvc_training_output out;
    unsigned i;
    record_sequence(&t, 0u);
    begin_record(&t);
    CHECK(mvc_training_count(&t) == 0u);
    for (i = 0; i < MVC_TRAINING_SAMPLE_LIMIT; i++) {
        CHECK(mvc_training_consume(&t, sample_of(i, 0u), 1u, &out) == MVC_TRAINING_OK);
        CHECK(out.events == (i == 510u ? MVC_TRAINING_EVENT_SLOT_FULL : 0u));
    }
    CHECK(mvc_training_count(&t) == 511u);
    CHECK(t.slot[2046] == 0u && t.slot[2047] == 0u); /* last sample edge */
    CHECK(mvc_training_consume(&t, sample_of(1u, 0u), 1u, &out) == MVC_TRAINING_WAIT);
    CHECK(out.deliver == 0u);
    finish(&t, MVC_TRAINING_REASON_SLOT_FULL);
    CHECK(mvc_training_consume(&t, sample_of(1u, 0u), 1u, &out) == MVC_TRAINING_OK);
    CHECK(equal(out.player[0], sample_of(1u, 0u)) && equal(out.player[1], idle));
    CHECK(t.mode == MVC_TRAINING_MODE_LIVE && mvc_training_count(&t) == 511u);
    begin_play(&t, 0u);
    for (i = 0; i < MVC_TRAINING_SAMPLE_LIMIT; i++) {
        CHECK(mvc_training_consume(&t, idle, 1u, &out) == MVC_TRAINING_OK);
        CHECK(out.player[1].held == i);
    }
    CHECK(t.mode == MVC_TRAINING_MODE_LIVE);
}

static void expect_invalidated(const mvc_training_setup *changed, unsigned player)
{
    static mvc_training t;
    record_sequence(&t, 0u);
    begin_play(&t, 1u);
    CHECK(mvc_training_configure(&t, changed, (uint8_t)player) == MVC_TRAINING_OK);
    CHECK(mvc_training_count(&t) == 0u);
    finish(&t, MVC_TRAINING_REASON_CONFIGURE);
    CHECK(t.mode == MVC_TRAINING_MODE_LIVE && t.player == player);
    CHECK(t.slot[1] == 1u - player);
    CHECK(mvc_training_play(&t, 0u) == MVC_TRAINING_ERR_EMPTY);
}

#define CHANGED(statement)               \
    do {                                 \
        mvc_training_setup s = make_setup(); \
        statement;                       \
        expect_invalidated(&s, 0u);      \
    } while (0)

static void test_compatibility(void)
{
    static mvc_training t;
    mvc_training_setup setup = make_setup();
    uint32_t token;

    CHANGED(s.content_id++);
    CHANGED(s.settings_id++);
    CHANGED(s.seed = 1u);
    CHANGED(s.position[1][1][1] = -1);
    CHANGED(s.camera[1] = 1);
    CHANGED(s.bindings_id[1]++);
    CHANGED(s.profile_version[1]++);
    CHANGED(s.fighter[1][0] = 8u; s.fighter[1][1] = 20u);
    CHANGED(s.form[1][0] = 1u);
    CHANGED(s.health[0][1]--);
    CHANGED(s.meter[1] = 1u);
    CHANGED(s.partner[0]++);
    CHANGED(s.partner_uses[1]++);
    CHANGED(s.stage++);
    CHANGED(s.timer--);
    CHANGED(s.speed = 1u);
    CHANGED(s.facing[0][0] = -1);
    CHANGED(s.point[1] = 1u);
    expect_invalidated(&setup, 1u);

    /* Reapplying the same setup must not disturb playback. */
    record_sequence(&t, 0u);
    begin_play(&t, 1u);
    token = t.token;
    CHECK(mvc_training_configure(&t, &setup, 0u) == MVC_TRAINING_OK);
    CHECK(t.mode == MVC_TRAINING_MODE_LOOP && t.token == token);

    /* Rejected setups leave the session alone. */
    setup.profile_kind[1] = 1u;
    CHECK(mvc_training_configure(&t, &setup, 0u) == MVC_TRAINING_ERR_UNSUPPORTED);
    setup = make_setup();
    setup.profile_version[0] = 0u;
    CHECK(mvc_training_configure(&t, &setup, 0u) == MVC_TRAINING_ERR_ARGUMENT);
    setup = make_setup();
    setup.facing[1][1] = 0;
    CHECK(mvc_training_configure(&t, &setup, 0u) == MVC_TRAINING_ERR_ARGUMENT);
    setup = make_setup();
    setup.point[0] = 2u;
    CHECK(mvc_training_configure(&t, &setup, 0u) == MVC_TRAINING_ERR_ARGUMENT);
    setup = make_setup();
    CHECK(mvc_training_configure(&t, &setup, 2u) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(t.mode == MVC_TRAINING_MODE_LOOP && mvc_training_count(&t) == SEQ_COUNT);
}

static void test_commands_and_masks(void)
{
    static mvc_training t;
    mvc_training_output out;
    unsigned bit;
    start(&t, 0u);
    CHECK(mvc_training_record(&t) == MVC_TRAINING_ERR_STATE);
    CHECK(mvc_training_play(&t, 0u) == MVC_TRAINING_ERR_EMPTY);
    CHECK(mvc_training_play(&t, 2u) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_retry_restore(&t) == MVC_TRAINING_ERR_STATE);
    begin_record(&t);
    for (bit = 10u; bit < 16u; bit++) {
        out.deliver = 1u;
        CHECK(mvc_training_consume(&t, sample_of(1u << bit, 0u), 1u, &out) ==
              MVC_TRAINING_ERR_INPUT);
        CHECK(out.deliver == 0u);
        CHECK(mvc_training_consume(&t, sample_of(0u, 1u << bit), 1u, &out) ==
              MVC_TRAINING_ERR_INPUT);
    }
    CHECK(mvc_training_consume(&t, idle, 2u, &out) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_play(&t, 0u) == MVC_TRAINING_ERR_STATE);
    CHECK(mvc_training_record(&t) == MVC_TRAINING_ERR_STATE);
    CHECK(mvc_training_control_opponent(&t) == MVC_TRAINING_ERR_STATE);
    CHECK(mvc_training_count(&t) == 0u);
    CHECK(mvc_training_consume(&t, sample_of(0x3ffu, 0x3ffu), 1u, &out) == MVC_TRAINING_OK);
    CHECK(mvc_training_count(&t) == 1u);
}

static void test_restore_protocol(void)
{
    static mvc_training t;
    mvc_training_setup setup = make_setup();
    mvc_training_output out;
    mvc_training_intent intent;
    mvc_training_sample stored;
    uint32_t old;

    record_sequence(&t, 0u);
    CHECK(mvc_training_restore_complete(&t, t.token, 1u) == MVC_TRAINING_ERR_STALE);

    /* A failed record restore blocks delivery and keeps the old take. */
    CHECK(mvc_training_control_opponent(&t) == MVC_TRAINING_OK);
    CHECK(mvc_training_record(&t) == MVC_TRAINING_OK);
    old = t.token;
    CHECK(mvc_training_restore_complete(&t, old, 2u) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_restore_complete(&t, old, 0u) == MVC_TRAINING_OK);
    CHECK(t.mode == MVC_TRAINING_MODE_BLOCKED && mvc_training_count(&t) == SEQ_COUNT);
    CHECK(mvc_training_consume(&t, sequence[0], 1u, &out) == MVC_TRAINING_WAIT);
    CHECK(out.deliver == 0u);
    CHECK(mvc_training_get_intent(&t, &intent) == MVC_TRAINING_OK);
    CHECK(intent.kind == MVC_TRAINING_INTENT_NONE && intent.setup == NULL);
    CHECK(mvc_training_restore_complete(&t, old, 1u) == MVC_TRAINING_ERR_STALE);

    /* Retry makes a new token and remembers the destination. */
    CHECK(mvc_training_retry_restore(&t) == MVC_TRAINING_OK);
    CHECK(mvc_training_restore_complete(&t, old, 1u) == MVC_TRAINING_ERR_STALE);
    old = t.token;

    /* Stop replaces it and the take survives. A second stop is idempotent. */
    CHECK(mvc_training_stop(&t) == MVC_TRAINING_OK);
    CHECK(mvc_training_restore_complete(&t, old, 1u) == MVC_TRAINING_ERR_STALE);
    old = t.token;
    CHECK(mvc_training_stop(&t) == MVC_TRAINING_OK && t.token == old);
    finish(&t, MVC_TRAINING_REASON_STOP);
    CHECK(mvc_training_get_sample(&t, 0u, &stored) == MVC_TRAINING_OK);
    CHECK(equal(stored, sequence[0]));
    CHECK(mvc_training_get_sample(&t, SEQ_COUNT, &stored) == MVC_TRAINING_ERR_ARGUMENT);

    /* Loop failure, retry and recovery from sample zero. */
    begin_play(&t, 1u);
    while (mvc_training_consume(&t, idle, 1u, &out) == MVC_TRAINING_OK) {
        CHECK(out.deliver == 1u);
    }
    CHECK(mvc_training_restore_complete(&t, t.token, 0u) == MVC_TRAINING_OK);
    CHECK(mvc_training_retry_restore(&t) == MVC_TRAINING_OK);
    finish(&t, MVC_TRAINING_REASON_LOOP);
    CHECK(mvc_training_consume(&t, idle, 1u, &out) == MVC_TRAINING_OK);
    CHECK(out.sample_index == 0u && equal(out.player[1], sequence[0]));

    /* End cancels an intent; its completion cannot affect a later session. */
    CHECK(mvc_training_stop(&t) == MVC_TRAINING_OK);
    old = t.token;
    CHECK(mvc_training_end(&t) == MVC_TRAINING_OK);
    CHECK(mvc_training_consume(&t, sequence[0], 1u, &out) == MVC_TRAINING_ERR_STATE);
    CHECK(out.deliver == 0u && mvc_training_count(&t) == 0u);
    CHECK(mvc_training_stop(&t) == MVC_TRAINING_ERR_STATE);
    CHECK(mvc_training_configure(&t, &setup, 0u) == MVC_TRAINING_OK);
    CHECK(mvc_training_restore_complete(&t, old, 1u) == MVC_TRAINING_ERR_STALE);
    finish(&t, MVC_TRAINING_REASON_CONFIGURE);

    t.token = UINT32_MAX; /* wrap skips the reserved zero */
    CHECK(mvc_training_stop(&t) == MVC_TRAINING_OK && t.token == 1u);
}

/* A poll that must deliver nothing, to either side, and change no state. */
static void quiet(mvc_training *t, mvc_training_delivery *d, uint32_t id,
                  mvc_training_sample live, unsigned consumed, mvc_training_status status,
                  unsigned events)
{
    static mvc_training t_before;
    mvc_training_delivery d_before;
    mvc_training_output out;
    memcpy(&t_before, t, sizeof t_before);
    memcpy(&d_before, d, sizeof d_before);
    memset(&out, 0xff, sizeof out);
    CHECK(mvc_training_deliver(t, d, id, live, (uint8_t)consumed, &out) == status);
    CHECK(out.deliver == 0u && out.events == events);
    CHECK(out.sample_index == MVC_TRAINING_NO_INDEX);
    CHECK(equal(out.player[0], idle) && equal(out.player[1], idle));
    CHECK(memcmp(&t_before, t, sizeof t_before) == 0);
    CHECK(memcmp(&d_before, d, sizeof d_before) == 0);
}

/* One new consumption surrounded by every poll that must not count. */
static void deliver_guarded(mvc_training *t, mvc_training_delivery *d, uint32_t id,
                            mvc_training_sample live, mvc_training_output *out)
{
    const mvc_training_sample bad = sample_of(0xffffu, 0xffffu);
    const mvc_training_sample other = sample_of(0x3ffu, 0x3ffu);
    quiet(t, d, id, bad, 0u, MVC_TRAINING_OK, 0u);       /* freeze */
    quiet(t, d, id + 99u, bad, 0u, MVC_TRAINING_OK, 0u); /* identity unused */
    quiet(t, d, id, live, 2u, MVC_TRAINING_ERR_ARGUMENT, 0u);
    quiet(t, d, id, bad, 1u, MVC_TRAINING_ERR_INPUT, 0u);
    quiet(t, d, id + 1u, other, 1u, MVC_TRAINING_ERR_SEQUENCE, 0u);
    quiet(t, d, id - 2u, other, 1u, MVC_TRAINING_ERR_STALE, 0u);
    CHECK(mvc_training_deliver(t, d, id, live, 1u, out) == MVC_TRAINING_OK);
    CHECK(out->deliver == 1u);
    quiet(t, d, id, other, 1u, MVC_TRAINING_OK, MVC_TRAINING_EVENT_REPEAT);
    quiet(t, d, id, bad, 1u, MVC_TRAINING_OK, MVC_TRAINING_EVENT_REPEAT);
    quiet(t, d, id - 1u, other, 1u, MVC_TRAINING_ERR_STALE, 0u);
    quiet(t, d, id + 2u, other, 1u, MVC_TRAINING_ERR_SEQUENCE, 0u);
}

static void test_delivery_order(void)
{
    static mvc_training t;
    mvc_training_delivery d;
    mvc_training_output out;
    mvc_training_sample stored;
    unsigned side, i;
    for (side = 0; side < 2u; side++) {
        uint32_t id = UINT32_MAX - 1u; /* wraps inside the take */
        memset(&d, 0, sizeof d);
        start(&t, side);
        begin_record(&t);
        quiet(&t, &d, id, sequence[0], 1u, MVC_TRAINING_ERR_STALE, 0u); /* unbound */
        CHECK(mvc_training_delivery_begin(&d, &t, id) == MVC_TRAINING_OK);
        quiet(&t, &d, id - 1u, sequence[0], 1u, MVC_TRAINING_ERR_STALE, 0u);
        for (i = 0; i < SEQ_COUNT; i++) {
            deliver_guarded(&t, &d, id++, sequence[i], &out);
            CHECK(out.sample_index == i && mvc_training_count(&t) == i + 1u);
            CHECK(equal(out.player[side], idle) && equal(out.player[1u - side], sequence[i]));
        }
        CHECK(t.slot[1] == 1u - side);
        for (i = 0; i < SEQ_COUNT; i++) {
            CHECK(mvc_training_get_sample(&t, (uint16_t)i, &stored) == MVC_TRAINING_OK);
            CHECK(equal(stored, sequence[i])); /* includes the edge-only tap */
        }

        /* A manual restore ends the binding, even for the expected identity. */
        CHECK(mvc_training_stop(&t) == MVC_TRAINING_OK);
        quiet(&t, &d, id, sequence[0], 1u, MVC_TRAINING_WAIT, 0u);
        quiet(&t, &d, id, sequence[0], 0u, MVC_TRAINING_WAIT, 0u);
        finish(&t, MVC_TRAINING_REASON_STOP);
        quiet(&t, &d, id, sequence[0], 1u, MVC_TRAINING_ERR_STALE, 0u);

        begin_play(&t, 0u);
        CHECK(mvc_training_delivery_begin(&d, &t, 50u) == MVC_TRAINING_OK);
        for (i = 0; i < SEQ_COUNT; i++) {
            deliver_guarded(&t, &d, 50u + i, sample_of(2u, 0u), &out);
            CHECK(out.sample_index == i);
            CHECK(out.events == (i + 1u == SEQ_COUNT ? MVC_TRAINING_EVENT_PLAYBACK_ENDED : 0u));
            CHECK(equal(out.player[side], sample_of(2u, 0u)));
            CHECK(equal(out.player[1u - side], sequence[i]));
        }
        CHECK(t.mode == MVC_TRAINING_MODE_LIVE);
        deliver_guarded(&t, &d, 50u + SEQ_COUNT, sequence[0], &out);
        CHECK(equal(out.player[side], sequence[0]) && equal(out.player[1u - side], idle));
    }

    /* Control: without an identity a second poll records the update twice. */
    start(&t, 0u);
    begin_record(&t);
    CHECK(mvc_training_consume(&t, sequence[0], 1u, &out) == MVC_TRAINING_OK);
    CHECK(mvc_training_consume(&t, sequence[0], 1u, &out) == MVC_TRAINING_OK);
    CHECK(mvc_training_count(&t) == 2u);
}

static void play_to_boundary(mvc_training *t, mvc_training_delivery *d, uint32_t id)
{
    mvc_training_output out;
    unsigned i;
    begin_play(t, 1u);
    CHECK(mvc_training_delivery_begin(d, t, id) == MVC_TRAINING_OK);
    for (i = 0; i < SEQ_COUNT; i++) {
        CHECK(mvc_training_deliver(t, d, id + i, idle, 1u, &out) == MVC_TRAINING_OK);
        CHECK(out.sample_index == i && equal(out.player[1u - t->player], sequence[i]));
    }
    CHECK(t->mode == MVC_TRAINING_MODE_LOOP); /* last sample delivered, no reset yet */
}

static void test_delivery_loop(void)
{
    static mvc_training t;
    const mvc_training_sample press = sample_of(0x0200u, 0x0200u);
    const mvc_training_sample bad = sample_of(0xffffu, 0u);
    const uint32_t at = 10u + SEQ_COUNT; /* interrupted consumption */
    mvc_training_delivery d;
    mvc_training_output out;
    unsigned side;
    uint32_t old;
    for (side = 0; side < 2u; side++) {
        memset(&d, 0, sizeof d);
        record_sequence(&t, side);
        play_to_boundary(&t, &d, 10u);
        CHECK(mvc_training_deliver(&t, &d, at, press, 1u, &out) == MVC_TRAINING_WAIT);
        CHECK(out.deliver == 0u && equal(out.player[0], idle) && equal(out.player[1], idle));
        old = t.token;
        quiet(&t, &d, at, idle, 1u, MVC_TRAINING_WAIT, 0u);
        quiet(&t, &d, at, bad, 1u, MVC_TRAINING_WAIT, 0u);
        quiet(&t, &d, at - 1u, idle, 1u, MVC_TRAINING_WAIT, 0u);
        quiet(&t, &d, at + 1u, idle, 1u, MVC_TRAINING_ERR_SEQUENCE, 0u);
        CHECK(mvc_training_delivery_begin(&d, &t, at + 1u) == MVC_TRAINING_WAIT);

        /* The sample survives a failed restore and its replacement token. */
        CHECK(mvc_training_restore_complete(&t, old, 0u) == MVC_TRAINING_OK);
        quiet(&t, &d, at, idle, 1u, MVC_TRAINING_WAIT, 0u);
        CHECK(mvc_training_retry_restore(&t) == MVC_TRAINING_OK);
        CHECK(mvc_training_restore_complete(&t, old, 1u) == MVC_TRAINING_ERR_STALE);
        quiet(&t, &d, at, idle, 1u, MVC_TRAINING_WAIT, 0u);
        finish(&t, MVC_TRAINING_REASON_LOOP);
        quiet(&t, &d, at, bad, 0u, MVC_TRAINING_OK, 0u); /* freeze before the retry */
        quiet(&t, &d, at + 1u, idle, 1u, MVC_TRAINING_ERR_SEQUENCE, 0u);
        CHECK(mvc_training_deliver(&t, &d, at, idle, 1u, &out) == MVC_TRAINING_OK);
        CHECK(out.deliver == 1u && out.sample_index == 0u);
        CHECK(equal(out.player[side], press) && equal(out.player[1u - side], sequence[0]));
        quiet(&t, &d, at, press, 1u, MVC_TRAINING_OK, MVC_TRAINING_EVENT_REPEAT);
        CHECK(mvc_training_deliver(&t, &d, at + 1u, idle, 1u, &out) == MVC_TRAINING_OK);
        CHECK(equal(out.player[side], idle) && equal(out.player[1u - side], sequence[1]));

        /* Stop replaces the loop restore and drops the held press. */
        CHECK(mvc_training_stop(&t) == MVC_TRAINING_OK);
        finish(&t, MVC_TRAINING_REASON_STOP);
        play_to_boundary(&t, &d, 10u);
        CHECK(mvc_training_deliver(&t, &d, at, press, 1u, &out) == MVC_TRAINING_WAIT);
        old = t.token;
        CHECK(mvc_training_stop(&t) == MVC_TRAINING_OK);
        CHECK(mvc_training_restore_complete(&t, old, 1u) == MVC_TRAINING_ERR_STALE);
        finish(&t, MVC_TRAINING_REASON_STOP);
        quiet(&t, &d, at, press, 1u, MVC_TRAINING_ERR_STALE, 0u);
        CHECK(mvc_training_delivery_begin(&d, &t, at) == MVC_TRAINING_OK);
        CHECK(mvc_training_deliver(&t, &d, at, idle, 1u, &out) == MVC_TRAINING_OK);
        CHECK(equal(out.player[0], idle) && equal(out.player[1], idle));
        CHECK(mvc_training_count(&t) == SEQ_COUNT);
    }
}

static void test_delivery_slot_full(void)
{
    static mvc_training t;
    const mvc_training_sample press = sample_of(0x0010u, 0x0010u);
    mvc_training_delivery d;
    mvc_training_output out;
    mvc_training_sample stored;
    unsigned stopped, i;
    for (stopped = 0; stopped < 2u; stopped++) {
        memset(&d, 0, sizeof d);
        start(&t, 0u);
        begin_record(&t);
        CHECK(mvc_training_delivery_begin(&d, &t, 0u) == MVC_TRAINING_OK);
        for (i = 0; i < MVC_TRAINING_SAMPLE_LIMIT; i++) {
            CHECK(mvc_training_deliver(&t, &d, i, sample_of(i, 0u), 1u, &out) == MVC_TRAINING_OK);
            CHECK(out.events == (i == 510u ? MVC_TRAINING_EVENT_SLOT_FULL : 0u));
        }
        quiet(&t, &d, 510u, press, 1u, MVC_TRAINING_OK, MVC_TRAINING_EVENT_REPEAT);
        CHECK(mvc_training_deliver(&t, &d, 511u, press, 1u, &out) == MVC_TRAINING_WAIT);
        CHECK(out.deliver == 0u && mvc_training_count(&t) == 511u);
        if (stopped) CHECK(mvc_training_stop(&t) == MVC_TRAINING_OK);
        finish(&t, MVC_TRAINING_REASON_SLOT_FULL);
        if (stopped) {
            /* Stop shares the restore already running but drops the press. */
            quiet(&t, &d, 511u, press, 1u, MVC_TRAINING_ERR_STALE, 0u);
            CHECK(mvc_training_delivery_begin(&d, &t, 511u) == MVC_TRAINING_OK);
        }
        CHECK(mvc_training_deliver(&t, &d, 511u, idle, 1u, &out) == MVC_TRAINING_OK);
        CHECK(equal(out.player[0], stopped ? idle : press) && equal(out.player[1], idle));
        CHECK(mvc_training_count(&t) == 511u);
        CHECK(mvc_training_get_sample(&t, 510u, &stored) == MVC_TRAINING_OK);
        CHECK(equal(stored, sample_of(510u, 0u)));
    }
}

static void test_delivery_binding(void)
{
    static mvc_training t;
    mvc_training_setup setup = make_setup();
    mvc_training_delivery d;
    mvc_training_output out;
    memset(&d, 0, sizeof d);
    CHECK(mvc_training_init(&t) == MVC_TRAINING_OK);
    CHECK(mvc_training_delivery_begin(&d, &t, 1u) == MVC_TRAINING_ERR_STATE);
    quiet(&t, &d, 1u, sequence[0], 1u, MVC_TRAINING_ERR_STATE, 0u);
    CHECK(mvc_training_configure(&t, &setup, 0u) == MVC_TRAINING_OK);
    CHECK(mvc_training_delivery_begin(&d, &t, 1u) == MVC_TRAINING_WAIT);
    CHECK(d.epoch == 0u);
    finish(&t, MVC_TRAINING_REASON_CONFIGURE);
    CHECK(mvc_training_delivery_begin(NULL, &t, 1u) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_delivery_begin(&d, NULL, 1u) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_delivery_begin(&d, &t, 1u) == MVC_TRAINING_OK);

    /* Binding again cannot skip a consumption. */
    CHECK(mvc_training_delivery_begin(&d, &t, 2u) == MVC_TRAINING_ERR_STATE && d.next == 1u);
    CHECK(mvc_training_deliver(&t, NULL, 1u, idle, 1u, &out) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_deliver(NULL, &d, 1u, idle, 1u, &out) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_deliver(&t, &d, 1u, idle, 1u, NULL) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(d.next == 1u);
    deliver_guarded(&t, &d, 1u, sequence[0], &out);

    /* Routing without a restore, and an identical setup, keep the binding. */
    CHECK(mvc_training_control_opponent(&t) == MVC_TRAINING_OK);
    CHECK(mvc_training_configure(&t, &setup, 0u) == MVC_TRAINING_OK);
    quiet(&t, &d, 1u, sequence[0], 1u, MVC_TRAINING_OK, MVC_TRAINING_EVENT_REPEAT);
    deliver_guarded(&t, &d, 2u, sequence[0], &out);
    CHECK(equal(out.player[0], idle) && equal(out.player[1], sequence[0]));

    /* A later session does not inherit the binding. */
    CHECK(mvc_training_end(&t) == MVC_TRAINING_OK);
    quiet(&t, &d, 3u, sequence[0], 1u, MVC_TRAINING_ERR_STATE, 0u);
    CHECK(mvc_training_configure(&t, &setup, 0u) == MVC_TRAINING_OK);
    finish(&t, MVC_TRAINING_REASON_CONFIGURE);
    quiet(&t, &d, 3u, sequence[0], 1u, MVC_TRAINING_ERR_STALE, 0u);

    t.epoch = UINT16_MAX; /* wrap skips the unbound value */
    CHECK(mvc_training_stop(&t) == MVC_TRAINING_OK && t.epoch == 1u);
}

static uint32_t test_crc(const uint8_t *p, size_t size)
{
    uint32_t crc = 0xffffffffu;
    size_t i;
    unsigned bit;
    for (i = 0; i < size; i++) {
        crc ^= p[i];
        for (bit = 0; bit < 8u; bit++) crc = (crc >> 1) ^ ((crc & 1u) * 0xedb88320u);
    }
    return ~crc;
}

static void seal(uint8_t *bytes, size_t size)
{
    uint32_t crc = test_crc(bytes, size - 4u);
    bytes[size - 4u] = (uint8_t)(crc >> 24);
    bytes[size - 3u] = (uint8_t)((crc >> 16) & 0xffu);
    bytes[size - 2u] = (uint8_t)((crc >> 8) & 0xffu);
    bytes[size - 1u] = (uint8_t)(crc & 0xffu);
}

static void test_codec(void)
{
    static mvc_training t;
    static mvc_training copy;
    static uint8_t bytes[MVC_TRAINING_CODEC_MAX_BYTES];
    const size_t slot_at = MVC_TRAINING_CODEC_HEADER_BYTES + MVC_TRAINING_SETUP_BYTES;
    const size_t expected = slot_at + 4u + SEQ_COUNT * 4u + 4u;
    mvc_training_setup setup = make_setup();
    mvc_training_sample sample;
    size_t written, i;

    record_sequence(&t, 0u);
    CHECK(mvc_training_export(&t, bytes, expected - 1u, &written) == MVC_TRAINING_ERR_BUFFER);
    CHECK(written == 0u && bytes[0] == 0u);
    CHECK(mvc_training_export(&t, bytes, sizeof bytes, &written) == MVC_TRAINING_OK);
    CHECK(written == expected);
    CHECK(bytes[0] == 0x4du && bytes[4] == 0u && bytes[5] == 1u);
    CHECK(bytes[12] == 0x12u && bytes[15] == 0x78u); /* content_id, big endian */

    start(&copy, 0u);
    CHECK(mvc_training_export(&copy, bytes, sizeof bytes, &written) == MVC_TRAINING_ERR_EMPTY);
    CHECK(mvc_training_import(&copy, bytes, expected) == MVC_TRAINING_OK);
    CHECK(mvc_training_count(&copy) == SEQ_COUNT);
    for (i = 0; i < SEQ_COUNT; i++) {
        CHECK(mvc_training_get_sample(&copy, (uint16_t)i, &sample) == MVC_TRAINING_OK);
        CHECK(equal(sample, sequence[i]));
    }

    /* Every single damaged byte and every truncation is refused. */
    for (i = 0; i < expected; i++) {
        bytes[i] ^= 0x10u;
        CHECK(mvc_training_import(&copy, bytes, expected) != MVC_TRAINING_OK);
        bytes[i] ^= 0x10u;
        CHECK(mvc_training_import(&copy, bytes, i) == MVC_TRAINING_ERR_CORRUPT);
    }
    CHECK(mvc_training_import(&copy, bytes, expected + 1u) == MVC_TRAINING_ERR_CORRUPT);

    /* Correct checksum, invalid content. */
    bytes[slot_at + 4u] = 0x04u;
    seal(bytes, expected);
    CHECK(mvc_training_import(&copy, bytes, expected) == MVC_TRAINING_ERR_CORRUPT);
    bytes[slot_at + 4u] = 0u;
    bytes[slot_at + 2u] = 0xffu;
    seal(bytes, expected);
    CHECK(mvc_training_import(&copy, bytes, expected) == MVC_TRAINING_ERR_CORRUPT);
    bytes[slot_at + 2u] = 0u;
    bytes[slot_at + 1u] = 0u;
    seal(bytes, expected);
    CHECK(mvc_training_import(&copy, bytes, expected) == MVC_TRAINING_ERR_CORRUPT);
    bytes[slot_at + 1u] = 1u;
    bytes[5] = 2u;
    seal(bytes, expected);
    CHECK(mvc_training_import(&copy, bytes, expected) == MVC_TRAINING_ERR_UNSUPPORTED);
    bytes[5] = 1u;
    seal(bytes, expected);
    CHECK(mvc_training_count(&copy) == SEQ_COUNT);
    CHECK(mvc_training_get_sample(&copy, 0u, &sample) == MVC_TRAINING_OK);
    CHECK(equal(sample, sequence[0]));
    CHECK(mvc_training_import(&copy, bytes, expected) == MVC_TRAINING_OK);

    /* Valid bytes for another side, setup or mode. */
    start(&copy, 1u);
    CHECK(mvc_training_import(&copy, bytes, expected) == MVC_TRAINING_ERR_INCOMPATIBLE);
    setup.form[1][0] = 1u;
    CHECK(mvc_training_configure(&copy, &setup, 0u) == MVC_TRAINING_OK);
    CHECK(mvc_training_import(&copy, bytes, expected) == MVC_TRAINING_ERR_STATE);
    finish(&copy, MVC_TRAINING_REASON_CONFIGURE);
    CHECK(mvc_training_import(&copy, bytes, expected) == MVC_TRAINING_ERR_INCOMPATIBLE);
    CHECK(mvc_training_count(&copy) == 0u);
    begin_play(&t, 1u);
    CHECK(mvc_training_export(&t, bytes, sizeof bytes, &written) == MVC_TRAINING_ERR_STATE);
    CHECK(mvc_training_import(&t, bytes, expected) == MVC_TRAINING_ERR_STATE);
}

/* One starting identity change on either team, for either session owner. */
static void identity_transition(unsigned owner, unsigned team, unsigned secret, unsigned change)
{
    /* Secret IDs in home_secrets.h order, each with its regular counterpart. */
    static const uint16_t ids[6][2] = {{0x10u, 0x20u}, {0x24u, 0x0cu}, {0x26u, 0x06u},
                                       {0x28u, 0x02u}, {0x2au, 0x16u}, {0x2cu, 0x1eu}};
    static mvc_training t;
    static uint8_t bytes[MVC_TRAINING_CODEC_MAX_BYTES];
    const mvc_training_sample press = sample_of(0x0200u, 0x0200u);
    const uint32_t at = 10u + SEQ_COUNT;
    const unsigned reserve = (secret + 1u) % 6u;
    mvc_training_setup base = make_setup();
    mvc_training_setup changed;
    mvc_training_delivery d;
    mvc_training_output out;
    size_t written;
    uint32_t old;

    base.fighter[team][0] = ids[secret][0];
    base.fighter[team][1] = ids[reserve][0];
    changed = base;
    switch (change) {
    case 0u: changed.fighter[team][0] = ids[secret][1]; break;
    case 1u: changed.fighter[team][1] = ids[reserve][1]; break;
    case 2u: /* same pair, reversed */
        changed.fighter[team][0] = base.fighter[team][1];
        changed.fighter[team][1] = base.fighter[team][0];
        break;
    case 3u: changed.point[team] = 1u; break;
    case 4u: changed.form[team][0] = 1u; break;
    default: changed.form[team][1] = 1u; break;
    }

    memset(&d, 0, sizeof d);
    start(&t, owner);
    CHECK(mvc_training_configure(&t, &base, (uint8_t)owner) == MVC_TRAINING_OK);
    finish(&t, MVC_TRAINING_REASON_CONFIGURE);
    record_take(&t);
    CHECK(mvc_training_export(&t, bytes, sizeof bytes, &written) == MVC_TRAINING_OK);

    /* Change setup while a loop restore still holds a live press. */
    play_to_boundary(&t, &d, 10u);
    CHECK(mvc_training_deliver(&t, &d, at, press, 1u, &out) == MVC_TRAINING_WAIT);
    old = t.token;
    CHECK(mvc_training_configure(&t, &changed, (uint8_t)owner) == MVC_TRAINING_OK);
    CHECK(mvc_training_restore_complete(&t, old, 1u) == MVC_TRAINING_ERR_STALE);
    quiet(&t, &d, at, press, 1u, MVC_TRAINING_WAIT, 0u);
    finish(&t, MVC_TRAINING_REASON_CONFIGURE);
    quiet(&t, &d, at, press, 1u, MVC_TRAINING_ERR_STALE, 0u);
    CHECK(mvc_training_import(&t, bytes, written) == MVC_TRAINING_ERR_INCOMPATIBLE);
    CHECK(mvc_training_count(&t) == 0u);
    CHECK(mvc_training_play(&t, 1u) == MVC_TRAINING_ERR_EMPTY);

    /* Neither the held press nor the old take reaches the new session. */
    CHECK(mvc_training_delivery_begin(&d, &t, at) == MVC_TRAINING_OK);
    CHECK(mvc_training_deliver(&t, &d, at, idle, 1u, &out) == MVC_TRAINING_OK);
    CHECK(out.deliver == 1u && out.sample_index == MVC_TRAINING_NO_INDEX);
    CHECK(equal(out.player[0], idle) && equal(out.player[1], idle));

    /* Going back does not revive the take, but its export matches again. */
    CHECK(mvc_training_configure(&t, &base, (uint8_t)owner) == MVC_TRAINING_OK);
    finish(&t, MVC_TRAINING_REASON_CONFIGURE);
    CHECK(mvc_training_count(&t) == 0u);
    CHECK(mvc_training_import(&t, bytes, written) == MVC_TRAINING_OK);
    CHECK(mvc_training_count(&t) == SEQ_COUNT);
    play_to_boundary(&t, &d, 10u);
}

static void test_identity_transitions(void)
{
    unsigned owner, team, secret, change;
    for (owner = 0; owner < 2u; owner++)
        for (team = 0; team < 2u; team++)
            for (secret = 0; secret < 6u; secret++)
                for (change = 0; change < 6u; change++)
                    identity_transition(owner, team, secret, change);
}

static void test_null_arguments(void)
{
    static mvc_training t;
    mvc_training_setup setup = make_setup();
    mvc_training_output out;
    mvc_training_trace trace;
    uint32_t hash = 0u;
    size_t written = 1u;
    uint8_t byte = 0u;
    start(&t, 0u);
    CHECK(mvc_training_init(NULL) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_configure(NULL, &setup, 0u) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_configure(&t, NULL, 0u) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_end(NULL) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_get_intent(&t, NULL) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_consume(NULL, idle, 1u, &out) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_consume(&t, idle, 1u, NULL) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_count(NULL) == 0u);
    CHECK(mvc_training_export(&t, NULL, 0u, &written) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(written == 0u);
    CHECK(mvc_training_export(&t, &byte, 1u, NULL) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_import(&t, NULL, 0u) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_trace_init(&trace, NULL, 1u) == MVC_TRAINING_ERR_ARGUMENT);
    CHECK(mvc_training_trace_init(&trace, &hash, 0u) == MVC_TRAINING_ERR_ARGUMENT);
}

int main(void)
{
    test_routing();
    test_loop_and_divergence();
    test_slot_full();
    test_compatibility();
    test_commands_and_masks();
    test_restore_protocol();
    test_delivery_order();
    test_delivery_loop();
    test_delivery_slot_full();
    test_delivery_binding();
    test_codec();
    test_identity_transitions();
    test_null_arguments();
    printf("training: %u checks, %u failures, state %u bytes\n", checks, failures,
           (unsigned)sizeof(mvc_training));
    return failures == 0u ? 0 : 1;
}
