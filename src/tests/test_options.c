#include "home_options.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

#ifdef NDEBUG
#error This test needs assertions
#endif

typedef struct {
    uint8_t bytes[MVC_secrets_RECORD_BYTES];
    unsigned writes;
    int present, full, read_error, ignored;
} Store;

static int read_option(void *ctx, uint8_t *bytes, size_t capacity, size_t *length)
{
    Store *s = ctx;
    assert(capacity >= sizeof s->bytes);
    if (s->read_error) return MVC_secrets_ERR_STORAGE;
    if (!s->present) return MVC_secrets_ERR_MISSING;
    memcpy(bytes, s->bytes, sizeof s->bytes);
    *length = sizeof s->bytes;
    return MVC_secrets_OK;
}

static int write_option(void *ctx, const uint8_t *bytes, size_t length)
{
    Store *s = ctx;
    assert(length == sizeof s->bytes);
    ++s->writes;
    if (s->full) return MVC_secrets_ERR_STORAGE;
    if (!s->ignored) {
        memcpy(s->bytes, bytes, length);
        s->present = 1;
    }
    return MVC_secrets_OK;
}

static void edit(MVC_home_options *menu, uint8_t option)
{
    assert(mvc_options_open(menu) == MVC_secrets_OK);
    assert(mvc_options_choose(menu, option) == MVC_secrets_OK);
}

static void storage(void)
{
    Store s = {0};
    MVC_secrets_storage io = {&s, read_option, write_option};
    MVC_home_options m;
    assert(mvc_options_boot(&m, NULL) == MVC_secrets_ERR_STORAGE);
    assert(!strcmp(mvc_options_choice(&m), "Original"));
    edit(&m, MVC_secrets_ALWAYS);
    assert(mvc_options_commit(&m, NULL) == MVC_secrets_ERR_STORAGE);
    assert(m.applied == MVC_secrets_ALWAYS && !strcmp(mvc_options_status(&m), "Not saved"));
    assert(mvc_options_boot(&m, &io) == MVC_secrets_ERR_MISSING);
    assert(m.applied == MVC_secrets_ORIGINAL && !strcmp(mvc_options_status(&m), "No save"));
    assert(mvc_options_choose(&m, MVC_secrets_ALWAYS) == MVC_secrets_ERR_STATE);
    edit(&m, MVC_secrets_ALWAYS);
    assert(mvc_options_choose(&m, 2) == MVC_secrets_ERR_ARGUMENT);
    assert(!strcmp(mvc_options_choice(&m), "Always Available"));
    assert(!strcmp(mvc_options_status(&m), "Unsaved changes"));
    assert(mvc_options_cancel(&m) == MVC_secrets_OK);
    assert(!strcmp(mvc_options_choice(&m), "Original"));
    assert(mvc_options_commit(&m, &io) == MVC_secrets_ERR_STATE && !s.writes);
    edit(&m, MVC_secrets_ALWAYS);
    assert(mvc_options_commit(&m, &io) == MVC_secrets_OK && s.writes == 1);
    assert(mvc_options_boot(&m, &io) == MVC_secrets_OK && m.applied == MVC_secrets_ALWAYS);
    assert(!strcmp(mvc_options_status(&m), "Saved"));
    s.full = 1;
    edit(&m, MVC_secrets_ORIGINAL);
    assert(mvc_options_commit(&m, &io) == MVC_secrets_ERR_STORAGE);
    assert(m.applied == MVC_secrets_ORIGINAL && !strcmp(mvc_options_status(&m), "Not saved"));
    assert(mvc_options_boot(&m, &io) == MVC_secrets_OK && m.applied == MVC_secrets_ALWAYS);
    s.full = 0;
    s.ignored = 1;
    edit(&m, MVC_secrets_ORIGINAL);
    assert(mvc_options_commit(&m, &io) == MVC_secrets_ERR_VERIFY);
    assert(m.applied == MVC_secrets_ORIGINAL && !strcmp(mvc_options_status(&m), "Save unverified"));
    s.ignored = 0;
    s.read_error = 1;
    edit(&m, MVC_secrets_ALWAYS);
    assert(mvc_options_commit(&m, &io) == MVC_secrets_ERR_VERIFY);
    assert(mvc_options_boot(&m, &io) == MVC_secrets_ERR_STORAGE && !m.applied);
    s.read_error = 0;
    s.bytes[7] ^= 1;
    assert(mvc_options_boot(&m, &io) == MVC_secrets_ERR_CORRUPT && !m.applied);
    assert(!strcmp(mvc_options_status(&m), "Invalid save") && s.writes == 4);
}

static uint32_t original(MVC_home_options *m)
{
    const uint16_t picks[4] = {0x10, 0x14, 0x18, 0x2a};
    const uint16_t partners[2] = {4, 8};
    const uint16_t idle[2] = {0, 0};
    MVC_selection_intent intent;
    assert(mvc_selection_update(&m->selection, idle, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_RUN_ARCADE);
    assert(mvc_selection_import_arcade(&m->selection, picks, partners, &intent)
           == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_COMMIT);
    return intent.token;
}

static void select_modes(void)
{
    MVC_home_options m;
    MVC_secrets_config policy;
    MVC_selection_config b = {0};
    MVC_selection_observed obs = {0};
    MVC_selection_intent intent;
    b.fighter_mask = MVC_selection_ALL_FIGHTERS;
    b.partner_mask = MVC_selection_NAMED_PARTNERS;
    b.confirm_mask = MVC_selection_BUTTON1;
    b.cancel_mask = MVC_selection_BUTTON4;
    b.pad[1] = 1;
    b.seed = 42;
    b.flags = MVC_selection_SECRETS_ALWAYS; /* stale caller flag */
    mvc_secrets_default_config(&policy);
    policy.supported_modes = 3;
    policy.qualified[MVC_secrets_VERSUS] = UINT32_C(1) << MVC_secrets_REGULAR_COUNT;
    policy.qualified[MVC_secrets_PRACTICE] = MVC_secrets_SECRET_MASK;
    policy.qualified[MVC_secrets_ARCADE] = MVC_secrets_SECRET_MASK;
    assert(mvc_options_boot(&m, NULL) == MVC_secrets_ERR_STORAGE);
    assert(mvc_options_select(&m, &b, &policy, MVC_secrets_VERSUS) == MVC_selection_OK);
    obs.token = original(&m);
    edit(&m, MVC_secrets_ALWAYS);
    assert(mvc_selection_report_load(&m.selection, &obs, &intent) == MVC_selection_BAD_PHASE);
    assert(mvc_options_select(&m, &b, &policy, MVC_secrets_VERSUS) == MVC_selection_BAD_PHASE);
    assert(mvc_options_commit(&m, NULL) == MVC_secrets_ERR_STORAGE);
    assert(mvc_options_select(&m, &b, &policy, MVC_secrets_VERSUS) == MVC_selection_OK);
    for (uint8_t p = 0; p < 2; ++p) {
        assert(mvc_selection_can_pick(&m.selection, p, MVC_secrets_ROLL));
        assert(!mvc_selection_can_pick(&m.selection, p, MVC_secrets_VENOM2));
    }
    b.fighter_mask &= ~MVC_selection_FIGHTER_BIT(MVC_secrets_LILITH);
    assert(mvc_options_select(&m, &b, &policy, MVC_secrets_PRACTICE) == MVC_selection_OK);
    for (uint8_t p = 0; p < 2; ++p) {
        assert(mvc_selection_can_pick(&m.selection, p, MVC_secrets_VENOM2));
        assert(!mvc_selection_can_pick(&m.selection, p, MVC_secrets_LILITH));
    }
    assert(mvc_options_select(&m, &b, &policy, MVC_secrets_ARCADE) == MVC_selection_OK);
    assert(original(&m) != obs.token);
    assert(mvc_selection_report_load(&m.selection, &obs, &intent) == MVC_selection_STALE);
    policy.supported_modes = 7;
    assert(mvc_options_select(&m, &b, &policy, MVC_secrets_ARCADE) == MVC_selection_OK);
    assert(mvc_selection_can_pick(&m.selection, 1, MVC_secrets_SHADOW_LADY));
    assert(mvc_options_select(&m, &b, &policy, MVC_secrets_MODE_COUNT) == MVC_selection_BAD_CONFIG);
    assert(!mvc_selection_can_pick(&m.selection, 1, MVC_secrets_SHADOW_LADY));
    edit(&m, MVC_secrets_ORIGINAL);
    assert(mvc_options_commit(&m, NULL) == MVC_secrets_ERR_STORAGE);
    assert(mvc_options_select(&m, &b, &policy, MVC_secrets_ARCADE) == MVC_selection_OK);
    obs.token = original(&m);
    obs.resident = MVC_selection_ALL_RESOURCES;
    obs.stage = 8;
    memcpy(obs.fighters, m.selection.setup.fighters, sizeof obs.fighters);
    memcpy(obs.partner, m.selection.setup.partner, sizeof obs.partner);
    obs.fighters[0][0] = MVC_secrets_LILITH;
    assert(mvc_selection_report_load(&m.selection, &obs, &intent) == MVC_selection_MISMATCH);
    assert(intent.kind == MVC_selection_INTENT_NONE);
    obs.fighters[0][0] = MVC_secrets_ROLL;
    assert(mvc_selection_report_load(&m.selection, &obs, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_START);
}

typedef struct {
    MVC_home_options *menu;
    mvc_controls_state controls;
    uint8_t connected;
} Pads;

static void connect_pads(Pads *pads, MVC_home_options *menu)
{
    mvc_controls_settings profile;
    mvc_controls_defaults(&profile);
    for (uint8_t p = 0; p < 2; ++p) {
        assert(mvc_controls_swap(&profile, p, MVC_controls_BTN_X,
                                 MVC_controls_BTN_A, 1) == MVC_controls_OK);
        assert(mvc_controls_assign(&profile, p, MVC_controls_BTN_R,
            MVC_controls_ACT_TWO_PUNCH, 1, NULL) == MVC_controls_OK);
    }
    assert(mvc_controls_init(&pads->controls, &profile) == MVC_controls_OK);
    assert(mvc_controls_set_route(&pads->controls, 1, 0) == MVC_controls_OK);
    pads->menu = menu;
    pads->connected = 3;
}

static mvc_controls_input sample(uint16_t p1, uint16_t p2, uint8_t connected)
{
    mvc_controls_input in = {0};
    in.raw[0] = (uint16_t)~p1;
    in.raw[1] = (uint16_t)~p2;
    in.connected = connected;
    in.start_mode = MVC_controls_START_JOIN;
    in.credit_play = 1;
    return in;
}

static MVC_selection_intent pads(Pads *pad, uint16_t p1, uint16_t p2)
{
    MVC_selection_intent intent;
    mvc_controls_input in = sample(p1, p2, pad->connected);
    assert(mvc_options_poll(pad->menu, &pad->controls, &in, &intent) == MVC_selection_OK);
    assert(!in.menu_active);
    return intent;
}

static void tap(Pads *pad, uint16_t p1, uint16_t p2)
{
    assert(pads(pad, p1, p2).kind == MVC_selection_INTENT_NONE);
    assert(pads(pad, 0, 0).kind == MVC_selection_INTENT_NONE);
}

static void physical_inputs(void)
{
    /* Literal saturn/rt/pad.c masks so a mistaken change in either mapping fails. */
    const uint16_t faces[] = {0x0040, 0x0020, 0x0010, 0x0400, 0x0100, 0x0200};
    const uint16_t ignored = 0x0800 | 0x0008 | 0x0080; /* Start, coin, shortcut */
    const uint16_t lr = 0xc000, ud = 0x3000;
    MVC_home_options m;
    MVC_selection_config b = {0};
    MVC_secrets_config policy;
    MVC_selection_view view;
    Pads pad;
    connect_pads(&pad, &m);
    mvc_secrets_default_config(&policy);
    policy.supported_modes = 1;
    policy.qualified[MVC_secrets_VERSUS] = MVC_secrets_SECRET_MASK;
    b.fighter_mask = MVC_selection_ALL_FIGHTERS;
    b.partner_mask = 5;
    b.pad[1] = 1;
    b.seed = 42;
    b.confirm_mask = MVC_selection_BUTTON1;
    b.cancel_mask = MVC_selection_BUTTON4;
    assert(mvc_options_boot(&m, NULL) == MVC_secrets_ERR_STORAGE);
    assert(mvc_options_select(&m, &b, &policy, MVC_secrets_VERSUS) == MVC_selection_OK);
    assert(pads(&pad, ignored, ignored).kind == MVC_selection_INTENT_RUN_ARCADE);
    edit(&m, MVC_secrets_ALWAYS);
    assert(mvc_options_commit(&m, NULL) == MVC_secrets_ERR_STORAGE);
    for (unsigned i = 0; i < 6; ++i) {
        b.confirm_mask = (uint16_t)(MVC_selection_BUTTON1 << i);
        b.cancel_mask = i ? MVC_selection_BUTTON1 : MVC_selection_BUTTON4;
        assert(mvc_options_select(&m, &b, &policy, MVC_secrets_VERSUS) == MVC_selection_OK);
        assert(!pads(&pad, faces[i], faces[i]).changed);
        assert(!pads(&pad, faces[i], faces[i]).changed);
        assert(!pads(&pad, 0, 0).changed);
        assert(!pads(&pad, ignored, ignored).changed);
        assert(!pads(&pad, 0, 0).changed);
        assert(pads(&pad, faces[i], faces[i]).changed == 3);
        for (uint8_t p = 0; p < 2; ++p) {
            assert(mvc_selection_get_view(&m.selection, p, &view) == MVC_selection_OK);
            assert(view.step == MVC_selection_STEP_SECOND);
        }
    }
    b.confirm_mask = MVC_selection_BUTTON1;
    b.cancel_mask = MVC_selection_BUTTON4;
    assert(mvc_options_select(&m, &b, &policy, MVC_secrets_VERSUS) == MVC_selection_OK);
    assert(!pads(&pad, 0, 0).changed);
    assert(!pads(&pad, lr, ud).changed);
    assert(!pads(&pad, 0x4000, 0x1000).changed);
    assert(!pads(&pad, 0, 0).changed);
    assert(pads(&pad, 0x4000, 0x1000).changed == 3);
    assert(!pads(&pad, lr, ud).changed); /* staggered opposing press */
    assert(!pads(&pad, 0x8000, 0x2000).changed);
    assert(!pads(&pad, 0, 0).changed);
    assert(pads(&pad, 0x8000, 0x2000).changed == 3);
    pad.connected = 0;
    assert(!pads(&pad, faces[0], faces[0]).changed);
    pad.connected = 3;
    assert(!pads(&pad, faces[0], faces[0]).changed);
    assert(!pads(&pad, 0, faces[0]).changed);
    assert(pads(&pad, faces[0], faces[0]).changed == 1);
    assert(!pads(&pad, faces[0], 0).changed);
    assert(pads(&pad, faces[0], faces[0]).changed == 2);
}

static void sample_payload(void)
{
    MVC_home_sample slot = {{0}, 0xff}, before;
    mvc_controls_input in = sample(0, 0, 3);
    /* All pad bits must round-trip, even when absent or released. */
    for (uint8_t mask = 0; mask <= 3; ++mask) {
        for (uint32_t p1 = 0; p1 <= UINT16_MAX; ++p1) {
            uint32_t p2 = p1 ^ UINT32_C(0x5aa5);
            assert(mvc_options_capture(&slot, (p2 << 16) | p1, mask));
            assert(mvc_options_unpack(&slot, &in));
            assert(in.raw[0] == p1 && in.raw[1] == p2 && in.connected == mask);
            assert(in.credit_play && !in.menu_active && in.start_mode == MVC_controls_START_JOIN);
        }
    }
    before = slot;
    assert(!mvc_options_capture(&slot, 0, 4));
    assert(!memcmp(&slot, &before, sizeof slot));
    slot.connected = 0xff;
    in = sample(0, 0, 0);
    assert(!mvc_options_unpack(&slot, &in));
    assert(!in.connected && in.raw[0] == UINT16_MAX && in.raw[1] == UINT16_MAX);
    assert(!mvc_options_capture(NULL, 0, 0) && !mvc_options_unpack(NULL, &in));
    assert(!mvc_options_unpack(&slot, NULL));
}

/* Host-only model of a run of admitted interrupts without quiet passes.
 * The cap forces delivery before the next enqueue, then quiet passes drain
 * the tail. No state in the production adapter duplicates the IRQ queue. */
typedef struct {
    MVC_home_sample raw[4];
    unsigned head, count;
} Fixture;

enum { HOT = 1, STEADY = 2 };

static const struct {
    uint16_t hot, steady; /* active-high buttons for readability */
    uint8_t presence, changed;
} sequence[] = {
    {0, 0, 3, 0},
    {MVC_controls_PAD_X, 0, 3, HOT}, /* real press queued before unplug */
    {0, MVC_controls_PAD_X, STEADY, STEADY}, /* missing and idle both read ffff */
    {MVC_controls_PAD_X, MVC_controls_PAD_X, 3, 0}, /* reconnect held */
    {MVC_controls_PAD_X, 0, 3, 0},
    {MVC_controls_PAD_X, MVC_controls_PAD_X, 3, STEADY},
    {0, 0, 3, 0}, /* rearm only on connected release */
    {MVC_controls_PAD_X, 0, 3, HOT},
    {0, 0, 3, 0}
};

static uint8_t by_port(uint8_t bits, unsigned hot)
{
    return hot ? (uint8_t)(((bits & HOT) << 1) | ((bits & STEADY) >> 1)) : bits;
}

static void deliver(Fixture *q, Pads *pad, unsigned hot)
{
    MVC_selection_intent intent;
    mvc_controls_input in = sample(0, 0, 0);
    unsigned i = q->head;
    MVC_home_sample current;
    uint16_t expected_hot, expected_steady;
    assert(q->count && i < sizeof sequence / sizeof sequence[0]);
    current = q->raw[i & 3u];
    ++q->head;
    --q->count;
    assert(mvc_options_unpack(&current, &in));
    assert(in.connected == by_port(sequence[i].presence, hot));
    expected_hot = (uint16_t)~sequence[i].hot;
    expected_steady = (uint16_t)~sequence[i].steady;
    assert(in.raw[hot] == expected_hot && in.raw[hot ^ 1u] == expected_steady);
    assert(mvc_options_poll(pad->menu, &pad->controls, &in, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_NONE);
    assert(intent.changed == by_port(sequence[i].changed, hot));
}

static void deferred_inputs(void)
{
    MVC_home_options m;
    MVC_selection_config b = {0};
    MVC_secrets_config policy;
    mvc_secrets_default_config(&policy);
    policy.supported_modes = 1;
    policy.qualified[MVC_secrets_VERSUS] = MVC_secrets_SECRET_MASK;
    b.fighter_mask = MVC_selection_ALL_FIGHTERS;
    b.partner_mask = 5;
    b.pad[1] = 1;
    b.seed = 42;
    b.confirm_mask = MVC_selection_BUTTON1;
    b.cancel_mask = MVC_selection_BUTTON4;
    assert(mvc_options_boot(&m, NULL) == MVC_secrets_ERR_STORAGE);
    edit(&m, MVC_secrets_ALWAYS);
    assert(mvc_options_commit(&m, NULL) == MVC_secrets_ERR_STORAGE);
    for (unsigned hot = 0; hot < 2; ++hot) {
        for (unsigned cap = 1; cap <= 4; ++cap) {
            Fixture q = {0};
            Pads pad;
            connect_pads(&pad, &m);
            assert(mvc_options_select(&m, &b, &policy, MVC_secrets_VERSUS) == MVC_selection_OK);
            for (unsigned i = 0; i < sizeof sequence / sizeof sequence[0]; ++i) {
                uint8_t oreg[8] = {0};
                size_t n = 0;
                uint32_t raw = 0;
                uint8_t mask = 0;
                for (unsigned p = 0; p < 2; ++p) {
                    unsigned role = p == hot ? HOT : STEADY;
                    if (!(sequence[i].presence & role)) {
                        oreg[n++] = 0xf0;
                        continue;
                    }
                    uint16_t held = p == hot ? sequence[i].hot : sequence[i].steady;
                    uint16_t word = (uint16_t)~held;
                    oreg[n++] = 0xf1;
                    oreg[n++] = 0x02;
                    oreg[n++] = (uint8_t)(word >> 8);
                    oreg[n++] = (uint8_t)word;
                }
                /* Poll first, including when admission forces an older
                 * sample to be delivered before this slot can be written. */
                assert(mvc_home_smpc_decode(0, 0, oreg, n, &raw, &mask));
                assert(mask == by_port(sequence[i].presence, hot));
                if (q.count == cap) deliver(&q, &pad, hot);
                assert(mvc_options_capture(&q.raw[(q.head + q.count) & 3u], raw, mask));
                ++q.count;
            }
            while (q.count) deliver(&q, &pad, hot);
            assert(q.head == sizeof sequence / sizeof sequence[0]);
            for (uint8_t p = 0; p < 2; ++p) {
                MVC_selection_view view;
                assert(mvc_selection_get_view(&m.selection, p, &view) == MVC_selection_OK);
                assert(view.step == MVC_selection_STEP_ORDER);
            }
        }
    }
    puts("Deferred two-port input passed, 5 bytes per slot");
}

enum { CARRY, RELEASED, ABSENT };

/* Feed one publication from the original ring. Its raw data is unpacked
 * with the current policy, but ownership follows the cut made at START. */
static void play_delivery(Fixture *q, Pads *pad, unsigned pending,
                          unsigned hot, unsigned ending)
{
    mvc_controls_input in = sample(0, 0, 0);
    mvc_controls_output out;
    mvc_controls_cps2_words words;
    unsigned side = hot ^ 1u; /* connect_pads swaps gameplay sides */
    unsigned i = q->head;
    assert(q->count && mvc_options_unpack(&q->raw[i & 3u], &in));
    ++q->head;
    --q->count;
    assert(mvc_options_play_sample(pad->menu, &pad->controls, &in, &out) == MVC_selection_OK);
    assert(!out.start_held && !out.coin_held && !out.pause_request);
    assert(!out.menu_pressed[0] && !out.menu_pressed[1]);
    if (i < pending) {
        assert(!out.deliver && !mvc_controls_to_cps2(&out, &words));
        return;
    }
    assert(out.deliver && mvc_controls_to_cps2(&out, &words));
    i -= pending;
    /* Steady side's first Z is new even when the other port is held. */
    assert(out.held[hot] == (i < 2 ? MVC_controls_HP : 0u));
    assert(out.pressed[hot] == (i == 0 ? MVC_controls_HP : 0u));
    if (i == 3 || (i < 2 && ending == RELEASED)) {
        assert(out.held[side] == MVC_controls_LK); /* X remapped to LK */
        assert(out.pressed[side] == (i == 1 ? 0u : MVC_controls_LK));
    } else {
        assert(!out.held[side] && !out.pressed[side]);
    }
}

static void start_boundary(const MVC_home_options *started, const Pads *last)
{
    const uint16_t extra = MVC_controls_PAD_R | MVC_controls_PAD_L | MVC_controls_PAD_START;
    const uint16_t x = MVC_controls_PAD_X;
    for (unsigned hot = 0; hot < 2; ++hot)
    for (unsigned cap = 1; cap <= 4; ++cap)
    for (unsigned quiet = 0; quiet <= 1; ++quiet)
    for (unsigned ending = CARRY; ending <= ABSENT; ++ending) {
        /* Snapshot the real saved Roll fixture immediately after START.
         * The final poll held Y on P1 and X on P2, plus Start/L/R. */
        MVC_home_options menu = *started;
        Pads pad = *last;
        Fixture q = {0};
        unsigned pending = cap;
        mvc_controls_input in = sample(0, 0, 3);
        mvc_controls_output out;
        MVC_selection_intent intent;
        pad.menu = &menu;
        assert(mvc_options_play_sample(&menu, &pad.controls, &in, &out) == MVC_selection_BAD_PHASE);
        assert(!out.deliver);
        for (unsigned i = 0; i < pending; ++i) {
            /* Old presses include shortcuts and directions, plus release
             * before a new X. Last sample covers all three handoffs. */
            uint16_t a = (uint16_t)((i & 1u) ? 0 : (MVC_controls_PAD_UP | extra));
            uint16_t b = (uint16_t)((i & 1u) ? MVC_controls_PAD_A : 0);
            uint8_t mask = 3;
            if (i + 1u == pending) {
                a = (uint16_t)(ending == CARRY ? (x | extra) : 0);
                b = 0;
                if (ending == ABSENT) mask = by_port(STEADY, hot);
            }
            in = sample(hot ? b : a, hot ? a : b, mask);
            assert(mvc_options_capture(&q.raw[i], ((uint32_t)in.raw[1] << 16) | in.raw[0], mask));
            ++q.count;
        }
        assert(mvc_options_start_play(&menu, 5) == MVC_selection_BAD_INPUT);
        assert(mvc_options_start_play(&menu, q.count) == MVC_selection_OK);
        assert(mvc_options_start_play(&menu, 0) == MVC_selection_BAD_PHASE);
        assert(mvc_options_poll(&menu, &pad.controls, &in, &intent) == MVC_selection_BAD_PHASE);
        in.connected = 4;
        assert(mvc_options_play_sample(&menu, &pad.controls, &in, &out) == MVC_selection_BAD_INPUT);
        assert(!out.deliver);
        if (quiet)
            while (q.count) play_delivery(&q, &pad, pending, hot, ending);
        for (unsigned i = 0; i < 4; ++i) {
            /* Missing in the last menu sample, then connected with X held
             * on the first game sample. Switching to Y is still nonneutral. */
            uint16_t a = (uint16_t)(i == 2 ? 0 : x);
            uint16_t b = (uint16_t)(i < 2 ? MVC_controls_PAD_Z : 0);
            if (ending == ABSENT && i == 1) a = MVC_controls_PAD_Y;
            if (ending == CARRY && i < 2) a |= extra;
            in = sample(hot ? b : a, hot ? a : b, 3);
            /* A forced oldest delivery happens after polling the next
             * sample. Never extend the old prefix to include this one. */
            if (q.count == cap) play_delivery(&q, &pad, pending, hot, ending);
            assert(mvc_options_capture(&q.raw[(q.head + q.count) & 3u],
                                       ((uint32_t)in.raw[1] << 16) | in.raw[0], 3));
            ++q.count;
            if (quiet) play_delivery(&q, &pad, pending, hot, ending);
        }
        while (q.count) play_delivery(&q, &pad, pending, hot, ending);
        assert(q.head == pending + 4u);
    }
    puts("Deferred selection to gameplay passed");
}

static void forced_start(const MVC_home_options *loading, const Pads *last,
                         const MVC_selection_observed *ready)
{
    for (unsigned hot = 0; hot < 2; ++hot)
    for (unsigned count_poll = 0; count_poll <= 1; ++count_poll) {
        MVC_home_options menu = *loading;
        mvc_controls_state controls = last->controls;
        MVC_selection_intent intent;
        mvc_controls_input in = sample(0, 0, 3);
        mvc_controls_output out;
        mvc_controls_cps2_words words;
        Fixture q = {0};
        MVC_home_sample polled;
        unsigned side = hot ^ 1u; /* swapped gameplay routes */
        uint32_t raw = UINT32_MAX ^ ((uint32_t)MVC_controls_PAD_X << (16u * hot));

        /* Cap one. Poll X before forcing the queued neutral interrupt.
         * Its load completes inside delivery, before X enters the ring. */
        assert(mvc_options_capture(&q.raw[0], UINT32_MAX, 3));
        ++q.count;
        assert(mvc_options_capture(&polled, raw, 3));
        assert(mvc_options_unpack(&q.raw[q.head & 3u], &in));
        ++q.head;
        --q.count;
        assert(mvc_options_poll(&menu, &controls, &in, &intent) == MVC_selection_OK);
        assert(intent.kind == MVC_selection_INTENT_NONE);
        assert(mvc_selection_report_load(&menu.selection, ready, &intent) == MVC_selection_OK);
        assert(intent.kind == MVC_selection_INTENT_START);
        assert(mvc_options_start_play(&menu, q.count + count_poll) == MVC_selection_OK);
        q.raw[(q.head + q.count) & 3u] = polled;
        ++q.count;

        /* Quiet delivery of the pre-polled X. Counting iq_n alone must
         * reproduce a leaked attack or this control is insensitive. */
        assert(q.count == 1 && mvc_options_unpack(&q.raw[q.head & 3u], &in));
        ++q.head;
        --q.count;
        assert(mvc_options_play_sample(&menu, &controls, &in, &out) == MVC_selection_OK);
        if (!count_poll) {
            assert(out.deliver && mvc_controls_to_cps2(&out, &words));
            assert(out.pressed[side] == MVC_controls_LK);
            continue;
        }
        assert(!out.deliver && !mvc_controls_to_cps2(&out, &words));
        in.raw[hot ^ 1u] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_Z; /* X remains held */
        assert(mvc_options_play_sample(&menu, &controls, &in, &out) == MVC_selection_OK);
        assert(out.deliver && !out.held[side] && !out.pressed[side]);
        assert(out.pressed[hot] == MVC_controls_HP);
        in = sample(0, 0, 3);
        assert(mvc_options_play_sample(&menu, &controls, &in, &out) == MVC_selection_OK);
        assert(out.deliver && !out.held[0] && !out.held[1]);
        in.raw[hot] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_X;
        assert(mvc_options_play_sample(&menu, &controls, &in, &out) == MVC_selection_OK);
        assert(out.deliver && out.pressed[side] == MVC_controls_LK && !out.held[hot]);
    }
    puts("Cap-one forced START and omitted pre-poll control passed");
}

static void rejected_pause_sample(MVC_home_options *menu, mvc_controls_state *controls,
                                  MVC_pause_state *pause, uint8_t openers,
                                  MVC_pause_status expected)
{
    MVC_home_options before;
    mvc_controls_state router;
    MVC_pause_state prior;
    mvc_controls_input neutral = sample(0, 0, 3);
    MVC_pause_decision d;
    mvc_controls_output out;
    memcpy(&before, menu, sizeof before);
    memcpy(&router, controls, sizeof router);
    memcpy(&prior, pause, sizeof prior);
    assert(mvc_options_pause_sample(menu, pause, controls, &neutral, 1, openers, &d, &out)
           == expected);
    assert(d.service && !d.deliver && !out.deliver && d.intent == MVC_PAUSE_INTENT_NONE);
    assert(!memcmp(&before, menu, sizeof before));
    assert(!memcmp(&router, controls, sizeof router));
    assert(!memcmp(&prior, pause, sizeof prior));
}

static void pause_after_selection(const MVC_home_options *started, const Pads *last)
{
    enum { NO_QUEUE, OLD_START, RECONNECT, OLD_RELEASE };
    for (unsigned owner = 0; owner < 2; ++owner)
    for (unsigned path = NO_QUEUE; path <= OLD_RELEASE; ++path) {
        MVC_home_options menu = *started;
        mvc_controls_state controls = last->controls;
        MVC_pause_state pause, invalid = {0};
        MVC_pause_decision d;
        mvc_controls_output out;
        mvc_controls_input in = sample(0, 0, 3);
        unsigned other = owner ^ 1u;
        unsigned pending = path == NO_QUEUE ? 0u : 2u;
        unsigned freezes = 0, resumes = 0;
        assert(mvc_pause_init(&pause, 0, NULL) == MVC_PAUSE_OK);
        rejected_pause_sample(&menu, &controls, &pause, 3, MVC_PAUSE_ERR_STATE);
        assert(mvc_options_start_play(&menu, pending) == MVC_selection_OK);
        rejected_pause_sample(&menu, &controls, &pause, 4, MVC_PAUSE_ERR_ARGUMENT);
        rejected_pause_sample(&menu, &controls, &invalid, 3, MVC_PAUSE_ERR_STATE);
        for (unsigned i = 0; i < pending; ++i) {
            MVC_home_sample old;
            in = sample(0, 0, 3);
            if (i == (path == OLD_RELEASE ? 0u : 1u)) in.raw[owner] ^= MVC_controls_PAD_START;
            if (path == RECONNECT && i == 1) in.connected = (uint8_t)(1u << other);
            assert(mvc_options_capture(&old, ((uint32_t)in.raw[1] << 16) | in.raw[0], in.connected));
            assert(mvc_options_unpack(&old, &in));
            assert(mvc_options_pause_sample(&menu, &pause, &controls, &in, 1, 3, &d, &out)
                   == MVC_PAUSE_OK);
            assert(d.service && !out.deliver && !d.deliver && d.intent == MVC_PAUSE_INTENT_NONE);
        }
        /* Rejected neutral must not clear either a held Start or hotplug guard. */
        rejected_pause_sample(&menu, &controls, &invalid, 3, MVC_PAUSE_ERR_STATE);
        /* A queued release makes the very first gameplay Start legitimate.
         * Otherwise hold Start through two game updates before releasing. */
        for (unsigned i = path == OLD_RELEASE ? 3u : 0u; i < 11; ++i) {
            in = sample(0, 0, 3);
            if (i < 2 || i == 3 || i == 4) in.raw[owner] ^= MVC_controls_PAD_START;
            if (i < 2) in.raw[other] ^= MVC_controls_PAD_Z;
            if (i == 6) {
                in.raw[owner] ^= MVC_controls_PAD_A; /* request Resume */
                in.connected = (uint8_t)(1u << owner);
            }
            if (i == 7) in.raw[other] ^= MVC_controls_PAD_START; /* reconnect held */
            if (i >= 9) in.raw[owner] ^= MVC_controls_PAD_Z;
            assert(mvc_options_pause_sample(&menu, &pause, &controls, &in,
                   (uint8_t)(i != 3), 3, &d, &out) == MVC_PAUSE_OK);
            assert(d.service && !out.pause_request && !d.unclaimed_start && !out.start_held);
            assert(d.deliver == out.deliver);
            if (d.intent == MVC_PAUSE_INTENT_FREEZE) ++freezes;
            if (d.intent == MVC_PAUSE_INTENT_RESUME) ++resumes;
            if (i < 3) {
                assert(out.deliver && d.screen == MVC_PAUSE_SCREEN_GAME);
                assert(!out.held[other]); /* routes are swapped */
                assert(out.pressed[owner] == (i == 0 ? MVC_controls_HP : 0u));
            } else if (i == 3) {
                assert(out.deliver && d.screen == MVC_PAUSE_SCREEN_PENDING && d.owner == owner);
            } else if (i < 6) {
                assert(!out.deliver && d.screen == MVC_PAUSE_SCREEN_MENU && d.owner == owner);
                if (i == 4) assert(d.intent == MVC_PAUSE_INTENT_FREEZE);
            } else if (i < 8) {
                assert(!out.deliver && d.screen == MVC_PAUSE_SCREEN_RELEASE);
            } else if (i == 8) {
                assert(d.intent == MVC_PAUSE_INTENT_RESUME && out.deliver);
                assert(!out.held[0] && !out.held[1]);
            } else {
                assert(out.deliver && d.screen == MVC_PAUSE_SCREEN_GAME);
                assert(out.held[other] == MVC_controls_HP);
                assert(out.pressed[other] == (i == 9 ? MVC_controls_HP : 0u));
            }
        }
        assert(freezes == 1 && resumes == 1);
    }
    puts("Selection drain, reconnect and pause ownership passed");
}

static void reject_depth(MVC_home_options *menu, MVC_pause_state *pause,
                         mvc_controls_state *controls, uint32_t depth, uint8_t forced)
{
    MVC_home_options before;
    MVC_pause_state prior;
    mvc_controls_state router;
    mvc_controls_input in = sample(0, 0, 3);
    MVC_pause_decision d;
    mvc_controls_output out;
    memcpy(&before, menu, sizeof before);
    memcpy(&prior, pause, sizeof prior);
    memcpy(&router, controls, sizeof router);
    assert(mvc_options_pause_queued(menu, pause, controls, &in, 1, 3, depth,
                                    forced, &d, &out) == MVC_PAUSE_ERR_ARGUMENT);
    assert(d.service && !d.deliver && !out.deliver && d.intent == MVC_PAUSE_INTENT_NONE);
    assert(!memcmp(&before, menu, sizeof before));
    assert(!memcmp(&prior, pause, sizeof prior));
    assert(!memcmp(&router, controls, sizeof router));
}

static void queued_pause(const MVC_home_options *started, const Pads *last)
{
    /* Old DOWN/A would navigate or accept if replayed after FREEZE.
     * Navigation polls after Resume include a misleading first neutral. */
    static const uint16_t samples[] = {
        0, MVC_controls_PAD_X, MVC_controls_PAD_START,
        MVC_controls_PAD_DOWN, MVC_controls_PAD_A, MVC_controls_PAD_A,
        0, MVC_controls_PAD_A, 0, MVC_controls_PAD_A, 0,
        MVC_controls_PAD_Z, MVC_controls_PAD_Z
    };
    enum { PREMATURE, QUIET, FORCED, HELD };
    for (unsigned owner = 0; owner < 2; ++owner)
    for (unsigned path = PREMATURE; path <= HELD; ++path) {
        MVC_home_options menu = *started;
        mvc_controls_state controls = last->controls;
        MVC_pause_state pause;
        unsigned side = owner ^ 1u; /* reversed routes */
        unsigned freezes = 0, resumes = 0;
        uint8_t forced = (uint8_t)(path == FORCED || path == HELD);
        assert(mvc_pause_init(&pause, 0, NULL) == MVC_PAUSE_OK);
        assert(mvc_options_start_play(&menu, 0) == MVC_selection_OK);
        for (unsigned i = 0; i < sizeof samples / sizeof samples[0]; ++i) {
            mvc_controls_input in = sample(0, 0, 3);
            mvc_controls_output out;
            MVC_pause_decision d;
            mvc_controls_cps2_words words;
            uint8_t pre = 0;
            unsigned queued = 0;
            in.raw[owner] ^= samples[i];
            if (i == 2 || i == 7) {
                /* Depth after pop excludes the current interrupt. A forced
                 * poll is already admitted but still awaiting enqueue. */
                pre = forced;
                queued = (i == 2 ? 2u : 3u) - pre;
                if (i == 7 && path == PREMATURE) queued = 0;
            }
            if (i == 3) {
                queued = 1;
                reject_depth(&menu, &pause, &controls, 4, 1);
                reject_depth(&menu, &pause, &controls, 0, 2);
            }
            if (i == 8 || i == 9) queued = 10u - i;
            if (i == 8) reject_depth(&menu, &pause, &controls, UINT32_MAX, 1);
            if (path == FORCED && (i == 3 || i == 4 || (i >= 8 && i <= 10)))
                queued = 3; /* new arrivals cannot refresh the snapshot */
            if (path == HELD && i == 10)
                in.raw[side] ^= MVC_controls_PAD_A; /* other pad blocks release */
            assert(mvc_options_pause_queued(&menu, &pause, &controls, &in, 1, 3,
                                            queued, pre, &d, &out) == MVC_PAUSE_OK);
            assert(d.service && !out.pause_request && !d.unclaimed_start);
            assert(out.deliver == d.deliver && mvc_controls_to_cps2(&out, &words) == d.deliver);
            if (d.intent == MVC_PAUSE_INTENT_FREEZE) ++freezes;
            if (d.intent == MVC_PAUSE_INTENT_RESUME) ++resumes;
            if (i == 1) assert(out.pressed[side] == MVC_controls_LK);
            if (i >= 2 && i <= 6) {
                assert(!out.deliver && d.screen == MVC_PAUSE_SCREEN_MENU && d.owner == owner);
                assert(mvc_pause_item_at(&pause, pause.index) == MVC_PAUSE_ITEM_RESUME);
                assert(d.intent == (i == 2 ? MVC_PAUSE_INTENT_FREEZE : MVC_PAUSE_INTENT_NONE));
            }
            if (i == 7) assert(!out.deliver && d.screen == MVC_PAUSE_SCREEN_RELEASE);
            if (path == PREMATURE && i == 8) {
                assert(d.intent == MVC_PAUSE_INTENT_RESUME && out.deliver);
            } else if (path == PREMATURE && i == 9) {
                /* Negative control. Queued menu A leaked as remapped LP. */
                assert(out.deliver && out.pressed[side] == MVC_controls_LP);
                break;
            } else if (i == 8 || i == 9) {
                assert(!out.deliver && d.screen == MVC_PAUSE_SCREEN_RELEASE);
            } else if (i == 10) {
                if (path == HELD) {
                    assert(!out.deliver && d.screen == MVC_PAUSE_SCREEN_RELEASE);
                    in = sample(0, 0, 3);
                    assert(mvc_options_pause_queued(&menu, &pause, &controls, &in, 1, 3,
                                                    0, 0, &d, &out) == MVC_PAUSE_OK);
                    assert(d.service && d.intent == MVC_PAUSE_INTENT_RESUME);
                    ++resumes;
                }
                assert(out.deliver && d.intent == MVC_PAUSE_INTENT_RESUME);
                assert(out.released[side] == MVC_controls_LK && !out.held[0] && !out.held[1]);
            } else if (i >= 11) {
                assert(out.deliver && out.held[side] == MVC_controls_HP);
                assert(out.pressed[side] == (i == 11 ? MVC_controls_HP : 0u));
            }
        }
        assert(freezes == 1 && resumes == 1);
    }
    puts("Queued FREEZE and RESUME plus premature resume controls passed");
}

/* A delivered result belongs to exactly one consumer. This fixture uses
 * the same four slots across play, the offer, teardown and release. */
static MVC_home_sample result_poll(unsigned hot, uint16_t first, uint16_t peer,
                                   uint8_t mask)
{
    MVC_home_sample slot = {{0}, 0};
    mvc_controls_input in = sample(hot ? peer : first, hot ? first : peer,
                                   by_port(mask, hot));
    assert(mvc_options_capture(&slot, ((uint32_t)in.raw[1] << 16) | in.raw[0],
                               in.connected));
    return slot;
}

static void result_push(Fixture *q, MVC_home_sample slot)
{
    assert(q->count < 4);
    q->raw[(q->head + q->count) & 3u] = slot;
    ++q->count;
}

static mvc_controls_input result_pop(Fixture *q)
{
    mvc_controls_input in = sample(0, 0, 0);
    assert(q->count && mvc_options_unpack(&q->raw[q->head & 3u], &in));
    ++q->head;
    --q->count;
    return in;
}

static uint8_t same_setup(void *context, const mvc_reset_setup *candidate)
{
    return (uint8_t)!mvc_reset_setup_diff(context, candidate);
}

/* Reference for the unsafe logical-only release control. */
static void result_held(const mvc_controls_state *controls,
                        const mvc_controls_input *in, uint16_t held[2])
{
    assert(in->connected == 3 && controls->route[0] == 1 && controls->route[1] == 0);
    for (uint8_t p = 0; p < 2; ++p) {
        mvc_controls_test_view view;
        assert(mvc_controls_button_test(&controls->active, p, in->raw[p], in->credit_play,
                                        &view) == MVC_controls_OK);
        assert(!view.start && !view.coin);
        held[controls->route[p]] = view.logical;
    }
}

/* Synthetic readback after initialization, written out by hand. Never build
 * it from the setup, or a wrong setup would verify itself. The buttons are
 * the confirming presses in saved_direct_start, after P2 swaps order. */
static const mvc_reset_start_state result_state = {
    .profiles = {8, 11}, .seed = 42, .health = {144, 144, 144, 144},
    .teams = {{MVC_secrets_ROLL, 0x14}, {0x0c, 0x0e}}, .partners = {2, 0},
    .facing = {1, 1, -1, -1}, .point = {0, 2}, .stage = 8, .speed = 2, .timer = 99
};
static const mvc_reset_setting result_buttons[4] = {{1, 1}, {2, 0}, {3, 1}, {4, 0}};

/* The host side of one result callback. Only a translated final reaches the
 * verdict, with the tokens captured when that match began. */
static mvc_reset_result result_report(mvc_reset_session *reset, mvc_scoring_state *score,
    uint32_t serial, uint32_t token, const mvc_scoring_observation *seen,
    const uint16_t held[2], MVC_home_offer_input *input, mvc_scoring_result *report)
{
    mvc_scoring_verdict verdict = mvc_scoring_translate(seen);
    if (verdict.status != MVC_SCORING_OK) {
        assert(verdict.event == MVC_SCORING_EVENT_NONE && verdict.winner == MVC_SCORING_NO_SIDE);
        report->status = verdict.status;
        report->intents = 0;
        return verdict.status == MVC_SCORING_NOT_FINAL ? MVC_reset_WAITING : MVC_reset_BAD_ARGUMENT;
    }
    return mvc_home_verdict(reset, score, serial, token, verdict.event, verdict.winner,
                            held, input, report);
}

/* Nothing short of the game's complete verdict may touch a live match. */
static void result_unfinished(mvc_reset_session *reset, mvc_scoring_state *score,
    uint32_t serial, uint32_t token, const uint16_t held[2])
{
    static const struct {
        mvc_scoring_observation seen;
        uint8_t status;
    } cases[] = {
        {{MVC_SCORING_SCOPE_FIGHTER, MVC_SCORING_CAUSE_KO, MVC_SCORING_OUTCOME_UNKNOWN}, MVC_SCORING_NOT_FINAL},
        {{MVC_SCORING_SCOPE_FIGHTER, MVC_SCORING_CAUSE_KO, MVC_SCORING_OUTCOME_P1}, MVC_SCORING_NOT_FINAL},
        {{MVC_SCORING_SCOPE_FIGHTER, MVC_SCORING_CAUSE_KO, MVC_SCORING_OUTCOME_P2}, MVC_SCORING_NOT_FINAL},
        {{MVC_SCORING_SCOPE_ROUND, MVC_SCORING_CAUSE_KO, MVC_SCORING_OUTCOME_P1}, MVC_SCORING_NOT_FINAL},
        {{MVC_SCORING_SCOPE_ROUND, MVC_SCORING_CAUSE_TIMEOUT, MVC_SCORING_OUTCOME_P2}, MVC_SCORING_NOT_FINAL},
        {{MVC_SCORING_SCOPE_UNKNOWN, MVC_SCORING_CAUSE_KO, MVC_SCORING_OUTCOME_P1}, MVC_SCORING_NOT_FINAL},
        {{MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_UNKNOWN, MVC_SCORING_OUTCOME_P2}, MVC_SCORING_NOT_FINAL},
        {{MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_KO, MVC_SCORING_OUTCOME_UNKNOWN}, MVC_SCORING_NOT_FINAL},
        {{MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_TIMEOUT, MVC_SCORING_OUTCOME_UNKNOWN}, MVC_SCORING_NOT_FINAL},
        {{MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_ABANDON, MVC_SCORING_OUTCOME_P1}, MVC_SCORING_BAD_ARGUMENT},
        /* Translates, but leaving a match belongs to restart or exit. */
        {{MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_ABANDON, MVC_SCORING_OUTCOME_UNKNOWN}, MVC_SCORING_BAD_ARGUMENT},
        {{MVC_SCORING_SCOPE_COUNT, MVC_SCORING_CAUSE_KO, MVC_SCORING_OUTCOME_P1}, MVC_SCORING_BAD_ARGUMENT}
    };
    const MVC_home_offer_input empty = {0};
    MVC_home_offer_input guard = {0};
    mvc_reset_session session;
    mvc_scoring_state tally;
    mvc_scoring_result report;
    memcpy(&session, reset, sizeof session);
    memcpy(&tally, score, sizeof tally);
    assert(score->match_phase == MVC_SCORING_MATCH_LIVE && reset->phase == MVC_reset_PHASE_PLAY);
    for (unsigned i = 0; i < sizeof cases / sizeof cases[0]; ++i) {
        assert(result_report(reset, score, serial, token, &cases[i].seen, held, &guard, &report)
               == (cases[i].status == MVC_SCORING_NOT_FINAL ? MVC_reset_WAITING : MVC_reset_BAD_ARGUMENT));
        assert(report.status == cases[i].status && !report.intents);
    }
    for (uint8_t side = 0; side < 2; ++side) {
        assert(mvc_home_verdict(reset, score, serial, token, MVC_SCORING_EVENT_FIGHTER_KO,
            side, held, &guard, &report) == MVC_reset_WAITING);
        assert(report.status == MVC_SCORING_NOT_FINAL && !report.intents);
    }
    assert(!memcmp(&session, reset, sizeof session) && !memcmp(&tally, score, sizeof tally));
    assert(!memcmp(&empty, &guard, sizeof guard));
}

/* Load and initialize through the verified readback. Every wrong button or
 * profile reissues the work and keeps the match closed. score is NULL for
 * the first match, which has no result to protect yet. */
static void result_load(mvc_reset_session *reset, const mvc_reset_manifest *manifest,
                        const mvc_reset_residency *resident, mvc_scoring_state *score,
                        uint32_t token)
{
    static const uint16_t neutral[2] = {0, 0};
    mvc_reset_plan_result plan;
    mvc_scoring_state tally = {0};
    uint32_t mismatch, serial = reset->match_serial;
    uint16_t old;
    uint8_t action = reset->action;
    if (score) memcpy(&tally, score, sizeof tally);
    assert(mvc_reset_service_load(reset, reset->token, manifest, resident, NULL, 0,
                                  &plan) == MVC_reset_OK);
    assert(!plan.missing && plan.retained == resident->count);
    for (unsigned bad = 0; bad < 9; ++bad) {
        mvc_reset_start_state observed = result_state;
        mvc_reset_setting settings[4];
        size_t count = 4;
        uint32_t expected = bad >= 4 && bad < 7 ? MVC_reset_STATE_IDENTITY : MVC_reset_STATE_SETTINGS;
        memcpy(settings, result_buttons, sizeof settings);
        if (bad < 4) settings[bad].value ^= 1; /* each pick in turn */
        else if (bad < 6) ++observed.profiles[bad - 4u];
        else if (bad == 6) { /* both known, on the wrong sides */
            observed.profiles[0] = result_state.profiles[1];
            observed.profiles[1] = result_state.profiles[0];
        } else if (bad == 7) count = 3;
        else settings[3] = settings[2];
        old = reset->token;
        if (expected == MVC_reset_STATE_SETTINGS) {
            /* Negative control. The older call cannot see a wrong button. */
            mvc_reset_session unseen = *reset;
            assert(mvc_reset_complete_initialize(&unseen, old, &observed, &mismatch) == MVC_reset_OK);
            assert(unseen.phase == MVC_reset_PHASE_RELEASE);
        }
        assert(mvc_reset_complete_initialize_verified(reset, old, &observed, settings, count,
                                                       &mismatch) == MVC_reset_STATE_MISMATCH);
        assert(mismatch == expected && reset->phase == MVC_reset_PHASE_INITIALIZE);
        /* A correct readback of the refused attempt is already too late. */
        assert(reset->token != old);
        assert(mvc_reset_complete_initialize_verified(reset, old, &result_state, result_buttons,
                                                       4, &mismatch) == MVC_reset_STALE);
        assert(mvc_reset_release_match(reset, reset->token, neutral, 0, manifest, resident)
               == MVC_reset_BAD_PHASE);
        if (score) {
            MVC_rematch_guard guard = {0};
            MVC_home_offer_input offer = {0};
            mvc_scoring_observation late = {MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_KO, 0};
            mvc_scoring_result report;
            assert(mvc_options_rematch_begin(&guard, reset, score, reset->token, token, 0, 0)
                   == MVC_reset_BAD_PHASE);
            assert(!guard.release_token && !guard.score_token);
            for (late.outcome = MVC_SCORING_OUTCOME_P1; late.outcome <= MVC_SCORING_OUTCOME_DRAW;
                 ++late.outcome) {
                assert(result_report(reset, score, serial, token, &late, neutral, &offer, &report)
                       == MVC_reset_BAD_PHASE && !report.intents);
            }
        }
        /* The players' decision outlives every failed attempt. */
        assert(reset->action == action && reset->match_serial == serial);
        assert(!mvc_reset_setup_diff(&manifest->setup, &reset->setup));
    }
    old = reset->token;
    assert(mvc_reset_complete_initialize_verified(reset, old, &result_state, result_buttons, 4,
                                                   &mismatch) == MVC_reset_OK);
    assert(!mismatch && reset->phase == MVC_reset_PHASE_RELEASE && reset->action == action);
    assert(mvc_reset_complete_initialize_verified(reset, old, &result_state, result_buttons, 4,
                                                   &mismatch) == MVC_reset_BAD_PHASE);
    if (score) assert(!memcmp(&tally, score, sizeof tally));
}

/* Only a new connected neutral can cross this barrier. All rejected
 * samples, including a resource retry, leave controls history untouched. */
static uint32_t captured_release(Fixture *q, MVC_home_sample outstanding,
    unsigned hot, mvc_reset_session *reset, mvc_scoring_state *score, uint32_t token,
    MVC_home_options *menu, mvc_controls_state *controls,
    const mvc_reset_manifest *manifest, const mvc_reset_residency *resident)
{
    const uint16_t a = MVC_controls_PAD_A, old_release = reset->token;
    uint16_t held[2] = {0, 0};
    MVC_rematch_guard guard = {0}, old;
    MVC_home_offer_input duplicate = {0};
    mvc_scoring_observation again = {MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_KO,
                                     MVC_SCORING_OUTCOME_P1};
    mvc_scoring_result report;
    mvc_controls_input in;
    mvc_controls_state before = *controls;
    mvc_reset_residency partial = *resident;
    mvc_reset_session wrong_reset;
    mvc_scoring_state wrong_score;
    uint32_t fresh = 0, early = 0;
    uint32_t serial = reset->match_serial;
    if (hot) again.outcome = MVC_SCORING_OUTCOME_P2;
    assert(q->count == 3);
    assert(mvc_options_rematch_begin(&guard, reset, score, old_release, token, 4, 1)
           == MVC_reset_BAD_ARGUMENT);
    assert(mvc_options_rematch_begin(&guard, reset, score, old_release, token, 0, 2)
           == MVC_reset_BAD_ARGUMENT);
    assert(mvc_options_rematch_begin(&guard, reset, score, 0, token, q->count, 1)
           == MVC_reset_STALE);
    assert(mvc_options_rematch_begin(&guard, reset, score, old_release, token + 1u, q->count, 1)
           == MVC_reset_STALE);
    assert(mvc_options_rematch_begin(&guard, reset, score, old_release, token, q->count, 1)
           == MVC_reset_OK);
    assert(mvc_options_rematch_begin(&guard, reset, score, old_release, token, 0, 0)
           == MVC_reset_BAD_PHASE);
    assert(guard.remaining == 4);
    result_push(q, outstanding);
    while (q->count) {
        in = result_pop(q);
        result_held(controls, &in, held);
        if (q->count == 3) {
            old = guard;
            ++old.score_token;
            assert(mvc_options_rematch_sample(&old, reset, score, menu, controls, &in,
                q->count, 0, manifest, resident, &fresh) == MVC_reset_STALE);
            assert(old.remaining == 4);
            assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in,
                4, 1, manifest, resident, &fresh) == MVC_reset_BAD_ARGUMENT);
            assert(guard.remaining == 4);
        }
        if (!q->count) {
            /* Without the forced pre-poll the old neutral starts play. */
            wrong_reset = *reset;
            wrong_score = *score;
            assert(mvc_home_rematch_release(&wrong_reset, &wrong_score, old_release, token,
                held, 0, manifest, resident, &early) == MVC_reset_OK && early != token);
        }
        assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in,
            q->count, 0, manifest, resident, &fresh) == MVC_reset_WAITING);
        assert(guard.remaining == q->count && !fresh && reset->phase == MVC_reset_PHASE_RELEASE);
        assert(result_report(reset, score, serial, token, &again, held, &duplicate, &report)
               == MVC_reset_BAD_PHASE && !report.intents);
        assert(score->match_serial == token);
    }
    /* Neither an absent pad nor a reconnect held at any defined button
     * (including Start and coin) is a connected release. */
    result_push(q, result_poll(hot, 0, 0, STEADY));
    in = result_pop(q);
    assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in, 0, 0,
                                     manifest, resident, &fresh) == MVC_reset_WAITING);
    for (unsigned bit = 8; bit <= 0x8000u; bit <<= 1) {
        result_push(q, result_poll(hot, (uint16_t)bit, 0, 3));
        in = result_pop(q);
        assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in, 0, 0,
                                         manifest, resident, &fresh) == MVC_reset_WAITING);
    }
    result_push(q, result_poll(hot, MVC_controls_PAD_L, 0, 3));
    in = result_pop(q);
    in.credit_play = 0; /* unbound L is invisible in both logical words */
    result_held(controls, &in, held);
    assert(!held[0] && !held[1]);
    wrong_reset = *reset;
    wrong_score = *score;
    assert(mvc_home_rematch_release(&wrong_reset, &wrong_score, old_release, token, held,
        0, manifest, resident, &early) == MVC_reset_OK);
    assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in, 0, 0,
                                     manifest, resident, &fresh) == MVC_reset_WAITING);
    /* A fresh neutral cannot pass another admitted input. */
    result_push(q, result_poll(hot, 0, 0, 3));
    result_push(q, result_poll(hot, 0, 0, 3));
    outstanding = result_poll(hot, a, 0, 3);
    while (q->count) {
        in = result_pop(q);
        assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in,
            q->count, (uint8_t)!q->count, manifest, resident, &fresh) == MVC_reset_WAITING);
    }
    result_push(q, outstanding);
    in = result_pop(q);
    assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in, 0, 0,
                                     manifest, resident, &fresh) == MVC_reset_WAITING);
    assert(!fresh && !guard.remaining && !memcmp(&before, controls, sizeof before));
    {
        mvc_controls_state invalid = before;
        mvc_reset_manifest changed = *manifest;
        invalid.route[0] = invalid.route[1]; /* duplicated physical claims */
        --changed.setup.timer;
        result_push(q, result_poll(hot, 0, 0, 3));
        in = result_pop(q);
        assert(mvc_options_rematch_sample(&guard, reset, score, menu, &invalid, &in,
            0, 0, manifest, resident, &fresh) == MVC_reset_BAD_INPUT);
        assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in,
            0, 0, &changed, resident, &fresh) == MVC_reset_SETUP_CHANGED);
        assert(!fresh && guard.release_token == old_release && reset->token == old_release);
        assert(!memcmp(&before, controls, sizeof before));
    }
    old = guard;
    --partial.count;
    result_push(q, result_poll(hot, 0, 0, 3));
    in = result_pop(q);
    assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in, 0, 0,
        manifest, &partial, &fresh) == MVC_reset_RESOURCES_MISSING);
    assert(!guard.release_token && !guard.score_token && !fresh);
    assert(reset->phase == MVC_reset_PHASE_LOAD && reset->match_serial == serial);
    assert(!memcmp(&before, controls, sizeof before));
    result_push(q, result_poll(hot, 0, 0, 3)); /* captured during reload */
    result_load(reset, manifest, resident, score, token);
    assert(old_release != reset->token);
    assert(mvc_options_rematch_begin(&guard, reset, score, old_release, token, q->count, 0)
           == MVC_reset_STALE);
    assert(mvc_options_rematch_begin(&guard, reset, score, reset->token, token, q->count, 0)
           == MVC_reset_OK);
    in = result_pop(q);
    assert(mvc_options_rematch_sample(&old, reset, score, menu, controls, &in, 0, 0,
                                     manifest, resident, &fresh) == MVC_reset_STALE);
    assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in, 0, 0,
                                     manifest, resident, &fresh) == MVC_reset_WAITING);
    assert(!fresh && !guard.remaining && !memcmp(&before, controls, sizeof before));
    result_push(q, result_poll(hot, 0, 0, 3));
    in = result_pop(q);
    assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in, 0, 0,
                                     manifest, resident, &fresh) == MVC_reset_OK);
    assert(fresh && fresh != token && reset->match_serial != serial);
    assert(!memcmp(&before.active, &controls->active, sizeof before.active));
    assert(!memcmp(before.route, controls->route, sizeof before.route));
    assert(mvc_options_rematch_sample(&guard, reset, score, menu, controls, &in, 0, 0,
                                     manifest, resident, &early) == MVC_reset_STALE);
    assert(score->match_serial == fresh);
    return fresh;
}

/* Everything a release may change, so one comparison covers all of it. */
typedef struct {
    mvc_reset_session reset;
    mvc_scoring_state score;
    MVC_home_options menu;
    mvc_controls_state controls;
} ReleaseState;

static void release_refused(mvc_reset_result expected, MVC_rematch_guard *guard,
    ReleaseState *s, const mvc_controls_input *in, uint8_t queued, uint8_t prepolled,
    const mvc_reset_manifest *manifest, const mvc_reset_residency *report)
{
    ReleaseState before;
    uint32_t token = UINT32_MAX;
    memcpy(&before, s, sizeof before);
    assert(mvc_options_rematch_sample(guard, &s->reset, &s->score, &s->menu, &s->controls,
        in, queued, prepolled, manifest, report, &token) == expected);
    assert(token == UINT32_MAX && !memcmp(&before, s, sizeof before));
}

static mvc_controls_input release_poll(Fixture *q, unsigned hot)
{
    result_push(q, result_poll(hot, 0, 0, 3));
    return result_pop(q);
}

/* Required partner art reported in two versions, for each side and in both
 * list orders. Work on copies. Then either the copies agree on the same
 * release token, or the art is gone and only a reloaded token may start. */
static void partner_conflicts(const ReleaseState *ready, const Fixture *queue,
    MVC_home_sample polled, uint8_t hot, uint32_t token,
    const mvc_reset_manifest *manifest, const mvc_reset_residency *resident)
{
    assert(resident->count == 5 && queue->count == 3);
    for (unsigned variant = 0; variant < 8; ++variant) {
        const unsigned side = variant & 1u, order = (variant >> 1) & 1u, missing = variant >> 2;
        const unsigned real = 2u + side + order, extra = order ? 0u : 5u;
        const uint16_t release = ready->reset.token;
        mvc_reset_resource live[6];
        mvc_reset_residency report = *resident;
        const mvc_reset_residency *usable = &report;
        ReleaseState s;
        Fixture q = *queue;
        MVC_rematch_guard guard = {0}, old;
        MVC_home_sample outstanding;
        mvc_reset_intent intent;
        mvc_controls_input in;
        mvc_controls_output out;
        uint32_t fresh = 0;
        unsigned attacker;
        memcpy(&s, ready, sizeof s);
        memcpy(live + order, resident->resources, 5u * sizeof live[0]);
        live[extra] = live[real];
        ++live[extra].version;
        report.resources = live;
        report.count = 6;
        assert(live[real].kind == MVC_reset_RESOURCE_ART && live[real].id == 5u + side);
        assert(mvc_options_rematch_begin(&guard, &s.reset, &s.score, release, token,
                                         q.count, 1) == MVC_reset_OK);
        result_push(&q, polled);
        while (q.count) {
            in = result_pop(&q);
            release_refused(MVC_reset_WAITING, &guard, &s, &in, (uint8_t)q.count, 0,
                            manifest, &report);
        }
        assert(!guard.remaining);
        /* Input is ready now, so only the report can refuse. Asking again
         * neither spends the token nor settles the ambiguity. */
        for (unsigned i = 0; i < 2; ++i) {
            in = release_poll(&q, hot);
            release_refused(MVC_reset_BAD_MANIFEST, &guard, &s, &in, 0, 0, manifest, &report);
            assert(guard.release_token == release && guard.score_token == token);
            assert(mvc_reset_get_intent(&s.reset, &intent) == MVC_reset_OK);
            assert(intent.kind == MVC_reset_INTENT_HOLD_FOR_RELEASE && !intent.gameplay_enabled);
        }
        if (missing) live[real] = live[extra] = live[order]; /* equal logic copies */
        else live[extra].version = live[real].version;
        /* A settled report cannot pass a forced pre-poll or its held A. */
        outstanding = result_poll(hot, MVC_controls_PAD_A, 0, 3);
        in = release_poll(&q, hot);
        release_refused(MVC_reset_WAITING, &guard, &s, &in, 0, 1, manifest, &report);
        result_push(&q, outstanding);
        in = result_pop(&q);
        release_refused(MVC_reset_WAITING, &guard, &s, &in, 0, 0, manifest, &report);
        old = guard;
        if (missing) {
            in = release_poll(&q, hot);
            assert(mvc_options_rematch_sample(&guard, &s.reset, &s.score, &s.menu, &s.controls,
                &in, 0, 0, manifest, &report, &fresh) == MVC_reset_RESOURCES_MISSING);
            assert(!fresh && !guard.release_token && !guard.score_token);
            assert(s.reset.phase == MVC_reset_PHASE_LOAD && s.reset.token != release);
            assert(s.reset.match_serial == ready->reset.match_serial);
            assert(!memcmp(&s.score, &ready->score, sizeof s.score));
            assert(!memcmp(&s.menu, &ready->menu, sizeof s.menu));
            assert(!memcmp(&s.controls, &ready->controls, sizeof s.controls));
            outstanding = result_poll(hot, 0, 0, 3); /* polled during reload */
            usable = resident;
            result_load(&s.reset, manifest, usable, &s.score, token);
            assert(s.reset.token != release);
            assert(mvc_options_rematch_begin(&guard, &s.reset, &s.score, release, token, 0, 1)
                   == MVC_reset_STALE);
            assert(mvc_options_rematch_begin(&guard, &s.reset, &s.score, s.reset.token, token,
                                             0, 1) == MVC_reset_OK);
            result_push(&q, outstanding);
            in = result_pop(&q);
            release_refused(MVC_reset_STALE, &old, &s, &in, 0, 0, manifest, usable);
            release_refused(MVC_reset_WAITING, &guard, &s, &in, 0, 0, manifest, usable);
            old = guard;
        }
        in = release_poll(&q, hot);
        assert(mvc_options_rematch_sample(&guard, &s.reset, &s.score, &s.menu, &s.controls,
            &in, 0, 0, manifest, usable, &fresh) == MVC_reset_OK);
        assert(fresh && fresh != token && s.score.match_serial == fresh);
        assert(s.reset.phase == MVC_reset_PHASE_PLAY &&
               s.reset.match_serial == ready->reset.match_serial + 1u);
        assert(s.score.match_phase == MVC_SCORING_MATCH_LIVE &&
               !memcmp(s.score.wins, ready->score.wins, sizeof s.score.wins));
        /* Neither the spent guard nor its captured copy starts another match. */
        in = release_poll(&q, hot);
        release_refused(MVC_reset_STALE, &guard, &s, &in, 0, 0, manifest, usable);
        release_refused(MVC_reset_STALE, &old, &s, &in, 0, 0, manifest, usable);
        /* This owner's A was held in the old history. It must be a new press. */
        attacker = s.controls.route[hot];
        assert(attacker == (hot ^ 1u));
        for (unsigned i = 0; i < 2; ++i) {
            result_push(&q, result_poll(hot, MVC_controls_PAD_A, 0, 3));
            in = result_pop(&q);
            assert(mvc_options_play_sample(&s.menu, &s.controls, &in, &out) == MVC_selection_OK);
            assert(out.deliver && out.held[attacker] == MVC_controls_LP);
            assert(out.pressed[attacker] == (i ? 0u : MVC_controls_LP));
            assert(!out.held[attacker ^ 1u] && !out.pressed[attacker ^ 1u]);
        }
    }
}

static void captured_rematch(const MVC_selection_intent *start,
                             const MVC_home_options *started, const Pads *last,
                             uint8_t hot)
{
    static const mvc_reset_resource assets[] = {
        {1, 2, MVC_reset_RESOURCE_LOGIC}, {2, 3, MVC_reset_RESOURCE_ART},
        {5, 7, MVC_reset_RESOURCE_ART}, {6, 8, MVC_reset_RESOURCE_ART}, /* P1, P2 partner */
        {3, 4, MVC_reset_RESOURCE_AUDIO}
    };
    const uint16_t a = MVC_controls_PAD_A, neutral[2] = {0, 0};
    mvc_reset_manifest manifest = {0};
    mvc_reset_residency resident = {42, assets, 5};
    ReleaseState ready;
    mvc_reset_session reset;
    mvc_scoring_state score;
    mvc_scoring_result report;
    MVC_home_options menu = *started;
    mvc_controls_state controls = last->controls;
    mvc_controls_output out;
    mvc_controls_input in;
    Fixture q = {0};
    uint32_t token = 0;
    /* Synthetic resources, profile identities and settings keys. Preserve
     * the selected order, partners, stage and palette-selection buttons. */
    manifest.build_id = resident.build_id;
    manifest.required = assets;
    manifest.required_count = resident.count;
    manifest.setup.profiles[0] = 8;
    manifest.setup.profiles[1] = 11;
    manifest.setup.speed = 2;
    manifest.setup.timer = 99;
    for (unsigned i = 0; i < 4; ++i) {
        manifest.setup.facing[i] = (int8_t)(i < 2 ? 1 : -1);
        manifest.setup.health[i] = 144;
    }
    assert(mvc_home_selected_setup(&menu.selection, start->token, &manifest.setup) == MVC_reset_OK);
    assert(manifest.setup.stage == start->setup.stage && manifest.setup.seed == start->setup.seed);
    assert(!memcmp(manifest.setup.teams, start->setup.fighters, sizeof manifest.setup.teams));
    assert(!memcmp(manifest.setup.partners, start->setup.partner, sizeof manifest.setup.partners));
    assert(manifest.setup.setting_count == 4);
    for (unsigned i = 0; i < 4; ++i) {
        assert(manifest.setup.settings[i].key == i + 1u);
        assert(manifest.setup.settings[i].value == start->setup.buttons[i / 2u][i % 2u]);
    }
    assert(mvc_reset_session_init(&reset) == MVC_reset_OK);
    assert(mvc_reset_start(&reset, &manifest.setup, same_setup, &manifest.setup) == MVC_reset_OK);
    result_load(&reset, &manifest, &resident, NULL, 0);
    assert(mvc_reset_release_match(&reset, reset.token, neutral, 0, &manifest, &resident)
           == MVC_reset_OK);
    assert(mvc_scoring_init(&score, MVC_SCORING_MODE_FIRST_TO_2).status == MVC_SCORING_OK);
    assert(mvc_scoring_match_begin(&score, MVC_SCORING_CONTEXT_VERSUS, &token).status
           == MVC_SCORING_OK);
    /* Clear selection holds before the first delivered attack. */
    assert(mvc_options_start_play(&menu, 0) == MVC_selection_OK);
    result_push(&q, result_poll(hot, 0, 0, 3));
    in = result_pop(&q);
    assert(mvc_options_play_sample(&menu, &controls, &in, &out) == MVC_selection_OK);
    assert(out.deliver && !out.held[0] && !out.held[1]);
    for (unsigned final = 0; final < 2; ++final) {
        MVC_home_offer_input guard = {0}, short_count;
        mvc_reset_session wrong_reset;
        mvc_scoring_state wrong_score;
        MVC_home_sample polled;
        uint32_t serial = reset.match_serial, fresh;
        mvc_controls_state previous;
        /* Win by KO, then by timeout. other names the losing side. */
        mvc_scoring_observation ended = {MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_KO,
                                         MVC_SCORING_OUTCOME_P1};
        mvc_scoring_observation other;
        if (final) ended.cause = MVC_SCORING_CAUSE_TIMEOUT;
        if (hot) ended.outcome = MVC_SCORING_OUTCOME_P2;
        other = ended;
        other.outcome = (uint8_t)(hot ? MVC_SCORING_OUTCOME_P1 : MVC_SCORING_OUTCOME_P2);
        /* At cap four, poll neutral before the verdict IRQ frees a slot.
         * The arriving sample wraps onto the just-retired slot. */
        result_push(&q, result_poll(hot, a, a, 3));
        result_push(&q, result_poll(hot, a, a, 3));
        result_push(&q, result_poll(hot, 0, 0, 3));
        result_push(&q, result_poll(hot, a, a, 3));
        polled = result_poll(hot, 0, 0, 3);
        in = result_pop(&q);
        assert(mvc_options_play_sample(&menu, &controls, &in, &out) == MVC_selection_OK);
        assert(out.deliver && out.held[0] == MVC_controls_LP && out.held[1] == MVC_controls_LP);
        result_unfinished(&reset, &score, serial, token, out.held);
        assert(result_report(&reset, &score, serial, token, &ended, out.held, &guard, &report)
               == MVC_reset_OK);
        assert(score.wins[hot] == final + 1u && !score.wins[hot ^ 1u]);
        assert(report.status == (final ? MVC_SCORING_SET_WON : MVC_SCORING_AWARDED));
        short_count = guard;
        wrong_reset = reset;
        wrong_score = score;
        /* Repeats and contradictions leave the award and the offer alone. */
        assert(result_report(&reset, &score, serial, token, &ended, out.held, &guard, &report)
               == MVC_reset_BAD_PHASE);
        assert(report.status == MVC_SCORING_ALREADY_LATCHED && !report.intents);
        assert(result_report(&reset, &score, serial, token, &other, out.held, &guard, &report)
               == MVC_reset_BAD_PHASE);
        assert(report.status == MVC_SCORING_CONFLICT && !report.intents);
        assert(!memcmp(&score, &wrong_score, sizeof score) && !memcmp(&guard, &short_count, sizeof guard));
        assert(reset.phase == MVC_reset_PHASE_OFFER && reset.token == wrong_reset.token);
        assert(mvc_home_offer_begin(&short_count, q.count, 0) == MVC_reset_OK);
        assert(mvc_home_offer_begin(&guard, q.count, 1) == MVC_reset_OK);
        result_push(&q, polled);
        for (unsigned i = 0; i < 6; ++i) {
            if (i == 4) result_push(&q, result_poll(hot, a, a, 3));
            if (i == 5) result_push(&q, result_poll(hot, 0, 0, 3));
            in = result_pop(&q);
            assert(mvc_home_offer_sample(&reset, &score, serial, token, &in, q.count, 0,
                                          &guard, &report) == MVC_reset_WAITING);
            assert(!reset.votes[0].choice && !reset.votes[1].choice && !report.intents);
            if (!final && i < 5) {
                /* Negative control. Omit the outstanding poll and the last
                 * old neutral arms the first held pair as two votes. */
                assert(mvc_home_offer_sample(&wrong_reset, &wrong_score, serial, token,
                    &in, q.count, 0, &short_count, &report)
                    == (i == 4 ? MVC_reset_OK : MVC_reset_WAITING));
            }
        }
        if (!final) assert(wrong_reset.phase == MVC_reset_PHASE_TEARDOWN);
        if (final) {
            /* Continue, then New Set. Each release occurs under a forced
             * poll at cap one. Its old-screen pair can never vote. */
            for (unsigned clear = 0; clear < 2; ++clear) {
                result_push(&q, result_poll(hot, a, 0, 3));
                in = result_pop(&q);
                assert(mvc_home_offer_sample(&reset, &score, serial, token, &in, q.count, 0,
                                              &guard, &report) == MVC_reset_WAITING);
                result_push(&q, result_poll(hot, 0, 0, 3));
                polled = result_poll(hot, a, a, 3);
                in = result_pop(&q);
                assert(mvc_home_offer_sample(&reset, &score, serial, token, &in, q.count, 1,
                                              &guard, &report) == MVC_reset_OK);
                assert(score.set_phase == (clear ? MVC_SCORING_SET_OPEN : MVC_SCORING_SET_FINISHED));
                result_push(&q, polled);
                result_push(&q, result_poll(hot, a, a, 3));
                result_push(&q, result_poll(hot, 0, 0, 3));
                while (q.count) {
                    in = result_pop(&q);
                    assert(mvc_home_offer_sample(&reset, &score, serial, token, &in, q.count, 0,
                                                  &guard, &report) == MVC_reset_WAITING);
                    assert(!reset.votes[0].choice && !reset.votes[1].choice);
                }
            }
        }
        /* Disconnect and return with A held, all captured before delivery.
         * Only the uninterrupted port has a fresh edge on the pair. */
        result_push(&q, result_poll(hot, 0, 0, STEADY));
        result_push(&q, result_poll(hot, a, a, 3));
        result_push(&q, result_poll(hot, 0, 0, 3));
        result_push(&q, result_poll(hot, a, 0, 3));
        for (unsigned i = 0; i < 4; ++i) {
            /* Keep a full ring during these four forced deliveries. The
             * poll coinciding with the decisive vote is still offer input. */
            if (i == 0 || i == 2) polled = result_poll(hot, a, 0, 3);
            else polled = result_poll(hot, 0, 0, 3);
            in = result_pop(&q);
            assert(q.count == 3);
            assert(mvc_home_offer_sample(&reset, &score, serial, token, &in, q.count, 1,
                &guard, &report) == (i == 3 ? MVC_reset_OK : MVC_reset_WAITING));
            if (i < 3) result_push(&q, polled);
            if (i < 3) assert(!reset.votes[hot].choice);
            if (i) assert(reset.votes[hot ^ 1u].choice == MVC_reset_ACTION_REMATCH);
        }
        assert(reset.phase == MVC_reset_PHASE_TEARDOWN && reset.action == MVC_reset_ACTION_REMATCH);
        assert(q.count == 3); /* last pre-poll still waiting to enqueue */
        assert(mvc_reset_complete_teardown(&reset, reset.token) == MVC_reset_OK);
        result_load(&reset, &manifest, &resident, &score, token);
        memset(&ready, 0, sizeof ready);
        ready.reset = reset;
        ready.score = score;
        ready.menu = menu;
        ready.controls = controls;
        partner_conflicts(&ready, &q, polled, hot, token, &manifest, &resident);
        previous = controls;
        fresh = captured_release(&q, polled, hot, &reset, &score, token,
                                 &menu, &controls, &manifest, &resident);
        assert(fresh && fresh != token && reset.match_serial != serial);
        assert(reset.phase == MVC_reset_PHASE_PLAY && !mvc_reset_setup_diff(&manifest.setup, &reset.setup));
        /* A late final needs both of its own match's tokens. Neither a full
         * old pair nor one refreshed half can score in the new match. */
        for (unsigned half = 0; half < 3; ++half) {
            assert(result_report(&reset, &score, half == 1 ? reset.match_serial : serial,
                half == 2 ? fresh : token, &ended, neutral, &guard, &report) == MVC_reset_STALE);
            assert(report.status == MVC_SCORING_STALE_MATCH && !report.intents);
        }
        assert(reset.phase == MVC_reset_PHASE_PLAY && score.match_serial == fresh &&
               score.match_phase == MVC_SCORING_MATCH_LIVE && score.set_phase == MVC_SCORING_SET_OPEN);
        assert(score.mode == MVC_SCORING_MODE_FIRST_TO_2);
        assert(score.wins[hot] == (final ? 0 : 1) && !score.wins[hot ^ 1u]);
        token = fresh;
        {
            result_push(&q, result_poll(hot, a, a, 3));
            in = result_pop(&q);
            mvc_controls_step(&previous, &in, &out);
            assert(!out.pressed[0] && !out.pressed[1]); /* old history swallows A */
            assert(mvc_options_play_sample(&menu, &controls, &in, &out) == MVC_selection_OK);
            assert(out.deliver && out.pressed[0] == MVC_controls_LP &&
                   out.pressed[1] == MVC_controls_LP && !out.start_pressed && !out.coin_pressed);
            result_push(&q, result_poll(hot, a, a, 3));
            in = result_pop(&q);
            assert(mvc_options_play_sample(&menu, &controls, &in, &out) == MVC_selection_OK);
            assert(out.deliver && !out.pressed[0] && !out.pressed[1]);
            assert(out.held[0] == MVC_controls_LP && out.held[1] == MVC_controls_LP);
        }
    }
    assert(!q.count && q.head > 8);
}

static void saved_direct_start(void)
{
    const uint16_t x = MVC_controls_PAD_X, y = MVC_controls_PAD_Y;
    const uint16_t extra = MVC_controls_PAD_START | MVC_controls_PAD_L | MVC_controls_PAD_R;
    const uint8_t teams[2][2] = {{MVC_secrets_ROLL, 0x14}, {0x0c, 0x0e}};
    const uint8_t buttons[2][2] = {{1, 0}, {1, 0}};
    Store s = {0};
    MVC_secrets_storage io = {&s, read_option, write_option};
    MVC_home_options first, m;
    MVC_selection_config build = {0};
    MVC_secrets_config policy;
    MVC_selection_observed obs = {0};
    MVC_selection_intent intent;
    MVC_selection_view view;
    Pads pad;
    mvc_controls_input in;
    mvc_controls_output out;
    uint32_t token;
    connect_pads(&pad, &m);
    assert(mvc_options_boot(&first, &io) == MVC_secrets_ERR_MISSING);
    edit(&first, MVC_secrets_ALWAYS);
    assert(mvc_options_commit(&first, &io) == MVC_secrets_OK);
    assert(mvc_options_boot(&m, &io) == MVC_secrets_OK);
    assert(m.applied == MVC_secrets_ALWAYS);
    mvc_secrets_default_config(&policy);
    policy.supported_modes = 1;
    policy.qualified[MVC_secrets_VERSUS] = UINT32_C(1) << MVC_secrets_REGULAR_COUNT;
    build.fighter_mask = MVC_selection_ALL_FIGHTERS;
    build.partner_mask = 5; /* synthetic qualified helper indices 0 and 2 */
    build.confirm_mask = MVC_selection_BUTTON1 | MVC_selection_BUTTON2;
    build.cancel_mask = MVC_selection_BUTTON4;
    build.pad[1] = 1;
    build.seed = 42;
    build.stage_mask = 1u << 8;
    assert(mvc_options_select(&m, &build, &policy, MVC_secrets_ARCADE) == MVC_selection_OK);
    obs.token = original(&m);
    assert(mvc_options_select(&m, &build, &policy, MVC_secrets_VERSUS) == MVC_selection_OK);
    assert(mvc_selection_set_stage(&m.selection, 8) == MVC_selection_OK);
    /* Confirm carried from the options screen must not select either fighter. */
    tap(&pad, y, x);
    for (uint8_t p = 0; p < 2; ++p) {
        assert(mvc_selection_get_view(&m.selection, p, &view) == MVC_selection_OK);
        assert(view.step == MVC_selection_STEP_FIRST && view.active);
    }
    /* From Ryu go left, wrap to Random, then up past locked Gold War Machine. */
    tap(&pad, MVC_controls_PAD_LEFT, 0);
    tap(&pad, MVC_controls_PAD_UP, 0);
    tap(&pad, MVC_controls_PAD_UP, 0);
    assert(mvc_selection_get_view(&m.selection, 0, &view) == MVC_selection_OK);
    assert(view.fighter == MVC_secrets_ROLL);
    assert(pads(&pad, y, x).kind == MVC_selection_INTENT_NONE);
    assert(!pads(&pad, y, x).changed); /* holding cannot pick the reserve */
    assert(pads(&pad, 0, 0).kind == MVC_selection_INTENT_NONE);
    tap(&pad, x, y);
    tap(&pad, 0, MVC_controls_PAD_RIGHT); /* P2 swaps order, including buttons */
    tap(&pad, x, x);
    tap(&pad, MVC_controls_PAD_RIGHT, 0);
    intent = pads(&pad, y, x);
    assert(intent.kind == MVC_selection_INTENT_COMMIT);
    assert(!memcmp(intent.setup.fighters, teams, sizeof teams));
    assert(!memcmp(intent.setup.buttons, buttons, sizeof buttons));
    assert(intent.setup.partner[0] == 2 && intent.setup.partner[1] == 0);
    token = intent.token;
    assert(token != obs.token);
    assert(pads(&pad, y | extra, x | extra).kind == MVC_selection_INTENT_NONE);
    memcpy(obs.fighters, teams, sizeof teams);
    obs.partner[0] = 2;
    obs.stage = 8;
    obs.resident = MVC_selection_ALL_RESOURCES;
    assert(mvc_selection_report_load(&m.selection, &obs, &intent) == MVC_selection_STALE);
    assert(intent.kind == MVC_selection_INTENT_NONE);
    obs.token = token;
    obs.resident ^= MVC_selection_RESOURCE(0, 1); /* Roll art still loading */
    assert(mvc_selection_report_load(&m.selection, &obs, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_NONE && intent.missing == MVC_selection_RESOURCE(0, 1));
    assert(mvc_options_start_play(&m, 0) == MVC_selection_BAD_PHASE);
    obs.resident = MVC_selection_ALL_RESOURCES;
    forced_start(&m, &pad, &obs);
    assert(mvc_selection_report_load(&m.selection, &obs, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_START && intent.token == token);
    assert(!memcmp(intent.setup.fighters, teams, sizeof teams));
    assert(!memcmp(intent.setup.buttons, buttons, sizeof buttons));
    assert(intent.setup.partner[0] == 2 && intent.setup.partner[1] == 0);
    assert(intent.setup.stage == 8 && m.applied == MVC_secrets_ALWAYS && s.writes == 1);
    for (uint8_t hot = 0; hot < 2; ++hot)
        captured_rematch(&intent, &m, &pad, hot);
    puts("Captured two-port verdict, rematch, guarded release and first attack passed");
    puts("Rematch pinned tokens, raw neutral, reload and single attack edge passed");
    puts("Translated final verdicts and verified buttons and profiles passed");
    puts("Conflicting partner art, agreed retry and reload before rematch passed");
    assert(mvc_selection_report_load(&m.selection, &obs, &intent) == MVC_selection_BAD_PHASE);
    assert(intent.kind == MVC_selection_INTENT_NONE);
    assert(pads(&pad, y | extra, x | extra).kind == MVC_selection_INTENT_NONE);
    start_boundary(&m, &pad);
    pause_after_selection(&m, &pad);
    queued_pause(&m, &pad);
    assert(mvc_options_start_play(&m, 0) == MVC_selection_OK);
    in = sample(y | extra, x | extra, 3);
    assert(mvc_options_play_sample(&m, &pad.controls, &in, &out) == MVC_selection_OK);
    assert(out.deliver && !out.held[0] && !out.held[1] && !out.start_held && !out.coin_held);
    in = sample(0, 0, 3);
    assert(mvc_options_play_sample(&m, &pad.controls, &in, &out) == MVC_selection_OK);
    in = sample(y, x, 3);
    assert(mvc_options_play_sample(&m, &pad.controls, &in, &out) == MVC_selection_OK);
    /* Gameplay gets its swapped sides and remapped X back after release. */
    assert(out.pressed[0] == MVC_controls_LK && out.pressed[1] == MVC_controls_MP);
    puts("Saved Always Available to direct START passed");
}

/* Interleave the two controllers, then reverse just P2 at load. Readback
 * is independent of the selection state so swapping the sides is observable. */
static void confirmed_restart(void)
{
    static const uint16_t picks[4] = {0x12, 0x14, 0x0e, 0x0c}, partners[2] = {8, 0};
    static const uint16_t neutral[2] = {0, 0};
    static const uint16_t buttons[4] = {MVC_selection_BUTTON6, MVC_selection_BUTTON1,
                                       MVC_selection_BUTTON2, MVC_selection_BUTTON5};
    static const unsigned pick_order[4] = {2, 0, 1, 3};
    static const mvc_reset_setting correct[4] = {{1, 5}, {2, 0}, {3, 4}, {4, 1}};
    static const mvc_reset_setting swapped[4] = {{1, 4}, {2, 1}, {3, 5}, {4, 0}};
    static const mvc_reset_resource resources[] = {
        {1, 2, MVC_reset_RESOURCE_LOGIC}, {2, 3, MVC_reset_RESOURCE_ART},
        {3, 4, MVC_reset_RESOURCE_AUDIO}
    };
    MVC_selection_config c = {0};
    MVC_selection_state s;
    MVC_selection_intent intent;
    MVC_selection_observed obs = {0};
    mvc_reset_manifest manifest = {0};
    mvc_reset_residency resident = {42, resources, 3};
    mvc_reset_session reset;
    mvc_reset_plan_result plan;
    mvc_reset_start_state readback = result_state;
    uint32_t token, mismatch;
    uint16_t refused;
    c.fighter_mask = MVC_selection_ALL_FIGHTERS;
    c.partner_mask = MVC_selection_NAMED_PARTNERS;
    c.flags = MVC_selection_USE_ARCADE | MVC_selection_ALLOW_VS_SWAP;
    c.confirm_mask = MVC_selection_BUTTON1;
    c.cancel_mask = MVC_selection_BUTTON4;
    c.seed = 42;
    c.session = 7;
    c.pad[1] = 1;
    assert(mvc_selection_begin(&s, &c, NULL, NULL) == MVC_selection_OK);
    assert(mvc_selection_update(&s, neutral, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_RUN_ARCADE);
    token = intent.token;
    assert(mvc_selection_capture_begin(&s, token, 10) == MVC_selection_OK);
    for (unsigned i = 0; i < 4; ++i) {
        unsigned j = pick_order[i];
        MVC_selection_confirmation e = {token, 11u+i, 11u+i, picks[j], buttons[j],
                                         (uint8_t)(j/2), (uint8_t)(j%2), 0, 0};
        assert(mvc_selection_capture_observe(&s, &e) == MVC_selection_OK);
    }
    assert(mvc_selection_import_captured(&s, token, picks, partners, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_COMMIT && intent.token == token);
    readback.teams[0][0] = 0x12;
    obs.token = token;
    obs.stage = 8;
    obs.resident = MVC_selection_ALL_RESOURCES;
    memcpy(obs.fighters, readback.teams, sizeof obs.fighters);
    memcpy(obs.partner, readback.partners, sizeof obs.partner);
    assert(mvc_selection_report_load(&s, &obs, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_START && intent.changed == 2);
    manifest.build_id = resident.build_id;
    manifest.required = resources;
    manifest.required_count = resident.count;
    manifest.setup.profiles[0] = 8;
    manifest.setup.profiles[1] = 11;
    manifest.setup.speed = 2;
    manifest.setup.timer = 99;
    for (unsigned i = 0; i < 4; ++i) {
        manifest.setup.health[i] = 144;
        manifest.setup.facing[i] = (int8_t)(i < 2 ? 1 : -1);
    }
    assert(mvc_home_selected_setup(&s, token, &manifest.setup) == MVC_reset_OK);
    assert(mvc_reset_session_init(&reset) == MVC_reset_OK);
    assert(mvc_reset_start(&reset, &manifest.setup, same_setup, &manifest.setup) == MVC_reset_OK);
    assert(mvc_reset_service_load(&reset, reset.token, &manifest, &resident, NULL, 0,
                                  &plan) == MVC_reset_OK);
    refused = reset.token;
    assert(mvc_reset_complete_initialize_verified(&reset, refused, &readback, swapped, 4,
                                                  &mismatch) == MVC_reset_STATE_MISMATCH);
    assert(mismatch == MVC_reset_STATE_SETTINGS && reset.token != refused);
    assert(mvc_reset_release_match(&reset, reset.token, neutral, 0, &manifest, &resident)
           == MVC_reset_BAD_PHASE);
    assert(mvc_reset_complete_initialize_verified(&reset, refused, &readback, correct, 4,
                                                  &mismatch) == MVC_reset_STALE);
    assert(mvc_reset_complete_initialize_verified(&reset, reset.token, &readback, correct, 4,
                                                  &mismatch) == MVC_reset_OK);
    assert(!mismatch);
    assert(mvc_reset_release_match(&reset, reset.token, neutral, 0, &manifest, &resident)
           == MVC_reset_OK);
    assert(reset.phase == MVC_reset_PHASE_PLAY);
}

int main(void)
{
    storage();
    select_modes();
    physical_inputs();
    sample_payload();
    deferred_inputs();
    puts("HOME SMPC capture, deferred hotplug and both port orders passed");
    saved_direct_start();
    confirmed_restart();
    printf("HOME options passed, menu state %u bytes\n", (unsigned)sizeof(MVC_home_options));
    return 0;
}
