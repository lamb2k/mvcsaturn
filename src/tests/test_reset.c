/* HOST unit tests. Setup numbers, resource ids and versions are fixtures. */
#include "home_reset.h"
#include <stdio.h>

#define ACCEPT MVC_reset_KEY_ACCEPT
#define CANCEL MVC_reset_KEY_CANCEL
#define UP MVC_reset_KEY_UP
#define DOWN MVC_reset_KEY_DOWN

static unsigned checks, failures;

static void check(int passed, const char *text, int line)
{
    checks++;
    if (!passed) {
        failures++;
        printf("FAIL line %d: %s\n", line, text);
    }
}
#define CHECK(x) check((x) ? 1 : 0, #x, __LINE__)

static const mvc_reset_resource base_keys[3] = {
    {101, 1, MVC_reset_RESOURCE_LOGIC},
    {103, 2, MVC_reset_RESOURCE_ART},
    {103, 1, MVC_reset_RESOURCE_AUDIO}
};

static mvc_reset_setup fixture(void)
{
    static const mvc_reset_setup value = {
        {0x10001u, 0x20001u}, 0x89abcdefu,
        {{-64, 0}, {-128, 0}, {64, 0}, {128, -2}},
        {144, 144, 144, 144}, {1, 2}, {-3, 4},
        {{1, 7}, {9, 0}},
        {{6, 12}, {20, 8}}, {40, 72}, {3, 5}, {1, 1, -1, -1}, 3, 1, 99, 2
    };
    return value;
}

static mvc_reset_manifest manifest_for(const mvc_reset_setup *setup,
    const mvc_reset_resource *keys, uint16_t count)
{
    mvc_reset_manifest manifest;
    manifest.setup = *setup;
    manifest.build_id = 77;
    manifest.required = keys;
    manifest.required_count = count;
    return manifest;
}

static mvc_reset_residency live_set(const mvc_reset_resource *keys, uint16_t count)
{
    mvc_reset_residency live;
    live.build_id = 77;
    live.resources = keys;
    live.count = count;
    return live;
}

/* Context is the refused point fighter for P1, or NULL to accept everything. */
static uint8_t eligible(void *context, const mvc_reset_setup *candidate)
{
    const uint8_t *refused = (const uint8_t *)context;
    return (uint8_t)(!refused || candidate->teams[0][0] != *refused);
}

static mvc_reset_result poll(mvc_reset_session *session, unsigned p1, unsigned p2)
{
    uint16_t held[2];
    held[0] = (uint16_t)p1;
    held[1] = (uint16_t)p2;
    return mvc_reset_poll_offer(session, held);
}

/* LOAD through PLAY with everything resident. */
static void finish_load(mvc_reset_session *session)
{
    static const uint16_t neutral[2] = {0, 0};
    mvc_reset_manifest manifest = manifest_for(&session->setup, base_keys, 3);
    mvc_reset_residency live = live_set(base_keys, 3);
    mvc_reset_plan_result plan;
    mvc_reset_start_state state;
    uint32_t bits = 99;
    CHECK(mvc_reset_service_load(session, session->token, &manifest, &live, NULL, 0, &plan)
        == MVC_reset_OK);
    CHECK(mvc_reset_restore(&session->setup, &state) == MVC_reset_OK);
    CHECK(mvc_reset_complete_initialize(session, session->token, &state, &bits)
        == MVC_reset_OK);
    CHECK(bits == 0);
    CHECK(mvc_reset_release_match(session, session->token, neutral, 0, &manifest, &live)
        == MVC_reset_OK);
    CHECK(session->phase == MVC_reset_PHASE_PLAY);
}

static mvc_reset_session playing(void)
{
    mvc_reset_session session;
    mvc_reset_setup setup = fixture();
    CHECK(mvc_reset_session_init(&session) == MVC_reset_OK);
    CHECK(mvc_reset_start(&session, &setup, eligible, NULL) == MVC_reset_OK);
    finish_load(&session);
    return session;
}

static mvc_reset_session offered(void)
{
    static const uint16_t neutral[2] = {0, 0};
    mvc_reset_session session = playing();
    CHECK(mvc_reset_match_complete(&session, session.match_serial, neutral) == MVC_reset_OK);
    return session;
}

static void test_votes(void)
{
    /* Expected action by [p1][p2]: none, rematch, team, stage, exit, confirmed exit. */
    static const uint8_t expected[6][6] = {
        {0, 0, 2, 3, 0, 4},
        {0, 1, 2, 3, 0, 4},
        {2, 2, 2, 2, 0, 4},
        {3, 3, 2, 3, 0, 4},
        {0, 0, 0, 0, 0, 4},
        {4, 4, 4, 4, 4, 4}
    };
    static const mvc_reset_vote votes[6] = {{0, 0}, {1, 0}, {2, 0}, {3, 0}, {4, 0}, {4, 1}};
    mvc_reset_vote bad;
    uint8_t action;
    unsigned i, j;
    for (i = 0; i < 6u; i++)
        for (j = 0; j < 6u; j++) {
            action = 99;
            CHECK(mvc_reset_resolve(votes[i], votes[j], &action) == MVC_reset_OK);
            CHECK(action == expected[i][j]);
        }
    action = 99;
    bad.choice = MVC_reset_ACTION_TEAM; bad.confirmed = 1;
    CHECK(mvc_reset_resolve(bad, votes[0], &action) == MVC_reset_BAD_VOTE);
    bad.choice = MVC_reset_ACTION_START; bad.confirmed = 0;
    CHECK(mvc_reset_resolve(votes[0], bad, &action) == MVC_reset_BAD_VOTE);
    bad.choice = MVC_reset_ACTION_EXIT; bad.confirmed = 2;
    CHECK(mvc_reset_resolve(votes[0], bad, &action) == MVC_reset_BAD_VOTE);
    CHECK(action == 99);
    CHECK(mvc_reset_resolve(votes[0], votes[0], NULL) == MVC_reset_BAD_ARGUMENT);
    for (i = 1; i <= 4u; i++) CHECK(mvc_reset_action_label((uint8_t)i) != NULL);
    CHECK(mvc_reset_action_label(0) == NULL);
    CHECK(mvc_reset_action_label(MVC_reset_ACTION_RESTART) == NULL);
}

static void test_setup_validation(void)
{
    mvc_reset_setup s = fixture();
    CHECK(mvc_reset_setup_validate(&s) == MVC_reset_OK);
    CHECK(mvc_reset_setup_validate(NULL) == MVC_reset_BAD_ARGUMENT);
    s.profiles[1] = 0; CHECK(mvc_reset_setup_validate(&s) == MVC_reset_BAD_SETUP);
    s = fixture(); s.speed = 0; CHECK(mvc_reset_setup_validate(&s) == MVC_reset_BAD_SETUP);
    s = fixture(); s.timer = 100; CHECK(mvc_reset_setup_validate(&s) == MVC_reset_BAD_SETUP);
    s = fixture(); s.facing[2] = 0; CHECK(mvc_reset_setup_validate(&s) == MVC_reset_BAD_SETUP);
    s = fixture(); s.settings[1].key = 1;
    CHECK(mvc_reset_setup_validate(&s) == MVC_reset_BAD_SETUP);
    s = fixture(); s.settings[0].key = 10;
    CHECK(mvc_reset_setup_validate(&s) == MVC_reset_BAD_SETUP);
    s = fixture(); s.settings[5].value = 1;
    CHECK(mvc_reset_setup_validate(&s) == MVC_reset_BAD_SETUP);
    s = fixture(); s.setting_count = 9;
    CHECK(mvc_reset_setup_validate(&s) == MVC_reset_BAD_SETUP);
}

static void test_setup_diff(void)
{
    mvc_reset_setup a = fixture(), b = fixture();
    CHECK(mvc_reset_setup_diff(&a, &b) == 0);
    b.teams[1][0] = 8; b.teams[1][1] = 20;       /* order alone is a change */
    CHECK(mvc_reset_setup_diff(&a, &b) == MVC_reset_DIFF_TEAMS);
#define ONE(change, bit) \
    b = fixture(); change; CHECK(mvc_reset_setup_diff(&a, &b) == (bit))
    ONE(b.partners[1]++, MVC_reset_DIFF_PARTNERS);
    ONE(b.stage++, MVC_reset_DIFF_STAGE);
    ONE(b.profiles[0]++, MVC_reset_DIFF_PROFILES);
    ONE(b.speed++, MVC_reset_DIFF_SPEED);
    ONE(b.seed++, MVC_reset_DIFF_SEED);
    ONE(b.positions[3][1]++, MVC_reset_DIFF_POSITIONS);
    ONE(b.facing[3] = 1, MVC_reset_DIFF_FACING);
    ONE(b.health[3]--, MVC_reset_DIFF_HEALTH);
    ONE(b.meter[1]++, MVC_reset_DIFF_METER);
    ONE(b.uses[1]++, MVC_reset_DIFF_USES);
    ONE(b.camera[1]++, MVC_reset_DIFF_CAMERA);
    ONE(b.timer--, MVC_reset_DIFF_TIMER);
    ONE(b.settings[1].value++, MVC_reset_DIFF_SETTINGS);
#undef ONE
}

static void test_restore(void)
{
    mvc_reset_setup setup = fixture();
    mvc_reset_start_state s;
    uint32_t bits;
    unsigned loop;
    for (loop = 0; loop < 5u; loop++) {
        CHECK(mvc_reset_restore(&setup, &s) == MVC_reset_OK);
        CHECK(mvc_reset_compare_start(&setup, &s, &bits) == MVC_reset_OK);
        CHECK(bits == 0);
        CHECK(s.point[0] == 0 && s.point[1] == 2);
        CHECK(s.uses[0] == 3 && s.teams[1][0] == 20 && s.positions[0][0] == -64);
        /* A tag, a Hyper and a KO leave all of this behind. */
        s.point[0] = 1; s.point[1] = 3; s.meter[1] = 0; s.uses[0] = 0; s.health[0] = 0;
        s.timer = 0; s.seed = 0; s.positions[1][0] = 92; s.camera[0] = 92; s.facing[0] = -1;
        s.history[0] = 1; s.effects = 1; s.helpers = 1; s.projectiles = 1; s.teams[0][0] = 99;
        CHECK(mvc_reset_compare_start(&setup, &s, &bits) == MVC_reset_STATE_MISMATCH);
        CHECK(bits == 0x3fffu);
    }
#define ONE(change, bit) \
    CHECK(mvc_reset_restore(&setup, &s) == MVC_reset_OK); change; \
    CHECK(mvc_reset_compare_start(&setup, &s, &bits) == MVC_reset_STATE_MISMATCH); \
    CHECK(bits == (bit))
    ONE(s.profiles[1]++, MVC_reset_STATE_IDENTITY);
    ONE(s.partners[0]++, MVC_reset_STATE_IDENTITY);
    ONE(s.stage++, MVC_reset_STATE_IDENTITY);
    ONE(s.speed++, MVC_reset_STATE_IDENTITY);
    ONE(s.positions[3][1]++, MVC_reset_STATE_POSITIONS);
    ONE(s.facing[3] = 1, MVC_reset_STATE_FACING);
    ONE(s.health[3]--, MVC_reset_STATE_HEALTH);
    ONE(s.meter[0]++, MVC_reset_STATE_METER);
    ONE(s.uses[1]--, MVC_reset_STATE_USES);
    ONE(s.camera[1]++, MVC_reset_STATE_CAMERA);
    ONE(s.timer--, MVC_reset_STATE_TIMER);
    ONE(s.seed++, MVC_reset_STATE_SEED);
    ONE(s.point[1] = 3, MVC_reset_STATE_POINT);
    ONE(s.projectiles++, MVC_reset_STATE_PROJECTILES);
    ONE(s.helpers++, MVC_reset_STATE_HELPERS);
    ONE(s.effects++, MVC_reset_STATE_EFFECTS);
    ONE(s.history[1]++, MVC_reset_STATE_HISTORY);
#undef ONE
    setup.speed = 0;
    CHECK(mvc_reset_restore(&setup, &s) == MVC_reset_BAD_SETUP);
}

static void test_resources(void)
{
    mvc_reset_setup setup = fixture();
    mvc_reset_resource keys[4], many[MVC_reset_MAX_REQUIRED + 1u];
    mvc_reset_manifest m = manifest_for(&setup, base_keys, 3);
    mvc_reset_residency live = live_set(NULL, 0);
    mvc_reset_plan_result plan = {9, 9};
    uint8_t kept[3] = {9, 9, 9};
    unsigned i;
    CHECK(mvc_reset_plan(&m, &live, kept, 3, &plan) == MVC_reset_OK);
    CHECK(plan.retained == 0 && plan.missing == 3 && !kept[0] && !kept[1] && !kept[2]);
    live = live_set(base_keys, 3);
    CHECK(mvc_reset_plan(&m, &live, kept, 3, &plan) == MVC_reset_OK);
    CHECK(plan.retained == 3 && plan.missing == 0);
    /* A stale version and a wrong kind with the same id are both misses. */
    for (i = 0; i < 3u; i++) keys[i] = base_keys[i];
    keys[1].version++;
    keys[2].kind = MVC_reset_RESOURCE_LOGIC;
    live = live_set(keys, 3);
    CHECK(mvc_reset_plan(&m, &live, kept, 3, &plan) == MVC_reset_OK);
    CHECK(plan.retained == 1 && plan.missing == 2 && kept[0] && !kept[1] && !kept[2]);

    plan.retained = 42; kept[0] = 42;
    CHECK(mvc_reset_plan(&m, &live, kept, 2, &plan) == MVC_reset_CAPACITY);
    live.build_id = 78;
    CHECK(mvc_reset_plan(&m, &live, kept, 3, &plan) == MVC_reset_BUILD_MISMATCH);
    live = live_set(NULL, 1);
    CHECK(mvc_reset_plan(&m, &live, kept, 3, &plan) == MVC_reset_BAD_ARGUMENT);
    CHECK(plan.retained == 42 && kept[0] == 42);

    m.required_count = 2;                         /* no audio */
    CHECK(mvc_reset_manifest_validate(&m) == MVC_reset_BAD_MANIFEST);
    for (i = 0; i < 3u; i++) keys[i] = base_keys[i];
    keys[3] = base_keys[1]; keys[3].version = 50; /* two versions of one id */
    m = manifest_for(&setup, keys, 4);
    CHECK(mvc_reset_manifest_validate(&m) == MVC_reset_BAD_MANIFEST);
    keys[3].id = 0;
    CHECK(mvc_reset_manifest_validate(&m) == MVC_reset_BAD_MANIFEST);
    keys[3].id = 500; keys[3].kind = 4;
    CHECK(mvc_reset_manifest_validate(&m) == MVC_reset_BAD_MANIFEST);
    keys[3].kind = MVC_reset_RESOURCE_ART;
    CHECK(mvc_reset_manifest_validate(&m) == MVC_reset_OK);
    m.build_id = 0;
    CHECK(mvc_reset_manifest_validate(&m) == MVC_reset_BAD_MANIFEST);
    for (i = 0; i <= MVC_reset_MAX_REQUIRED; i++) {
        many[i].id = i + 1u; many[i].version = 0; many[i].kind = (uint8_t)(i % 3u + 1u);
    }
    m = manifest_for(&setup, many, MVC_reset_MAX_REQUIRED);
    CHECK(mvc_reset_manifest_validate(&m) == MVC_reset_OK);
    m.required_count++;
    CHECK(mvc_reset_manifest_validate(&m) == MVC_reset_BAD_MANIFEST);
}

static void test_codec(void)
{
    mvc_reset_setup setup = fixture(), out = fixture();
    uint8_t bytes[MVC_reset_CODEC_SIZE + 1u];
    size_t written = 0, i;
    unsigned bit;
    bytes[MVC_reset_CODEC_SIZE] = 0xa5;
    CHECK(mvc_reset_setup_encode(&setup, bytes, MVC_reset_CODEC_SIZE - 1u, &written)
        == MVC_reset_CAPACITY);
    CHECK(written == 0);
    CHECK(mvc_reset_setup_encode(&setup, bytes, sizeof bytes, &written) == MVC_reset_OK);
    CHECK(written == MVC_reset_CODEC_SIZE && bytes[MVC_reset_CODEC_SIZE] == 0xa5);
    CHECK(bytes[0] == 'M' && bytes[3] == 1 && bytes[5] == 92 && bytes[6] == 6);
    CHECK(bytes[22] == 0x89 && bytes[25] == 0xef);          /* big-endian seed */
    CHECK(bytes[26] == 0xff && bytes[27] == 0xc0);          /* position -64 */
    out.stage = 200;
    CHECK(mvc_reset_setup_decode(bytes, written, &out) == MVC_reset_OK);
    CHECK(mvc_reset_setup_diff(&setup, &out) == 0);
    /* Every single-bit fault is refused and leaves the output alone. */
    out.stage = 200;
    for (i = 0; i < written; i++)
        for (bit = 0; bit < 8u; bit++) {
            bytes[i] = (uint8_t)(bytes[i] ^ (1u << bit));
            CHECK(mvc_reset_setup_decode(bytes, written, &out) != MVC_reset_OK);
            bytes[i] = (uint8_t)(bytes[i] ^ (1u << bit));
        }
    for (i = 0; i < written; i++)
        CHECK(mvc_reset_setup_decode(bytes, i, &out) == MVC_reset_CORRUPT);
    CHECK(mvc_reset_setup_decode(bytes, written + 1u, &out) == MVC_reset_CORRUPT);
    bytes[3] = 2;
    CHECK(mvc_reset_setup_decode(bytes, written, &out) == MVC_reset_UNSUPPORTED_VERSION);
    CHECK(out.stage == 200);
    setup.timer = 100;
    CHECK(mvc_reset_setup_encode(&setup, bytes, sizeof bytes, &written)
        == MVC_reset_BAD_SETUP);
    /* Extremes. */
    setup = fixture();
    setup.positions[0][0] = INT16_MIN; setup.positions[0][1] = INT16_MAX;
    setup.camera[0] = -1; setup.seed = UINT32_MAX; setup.health[0] = UINT16_MAX;
    CHECK(mvc_reset_setup_encode(&setup, bytes, sizeof bytes, &written) == MVC_reset_OK);
    CHECK(mvc_reset_setup_decode(bytes, written, &out) == MVC_reset_OK);
    CHECK(mvc_reset_setup_diff(&setup, &out) == 0);
}

static void test_menu_input(void)
{
    static const uint16_t mashing[2] = {ACCEPT | DOWN, ACCEPT};
    mvc_reset_session s = playing();
    uint16_t bad[2] = {0, 0x400};
    uint16_t token;
    CHECK(mvc_reset_match_complete(&s, s.match_serial, bad) == MVC_reset_BAD_INPUT);
    CHECK(s.phase == MVC_reset_PHASE_PLAY);
    CHECK(mvc_reset_match_complete(&s, s.match_serial, mashing) == MVC_reset_OK);
    CHECK(s.cursor[0] == 0 && s.cursor[1] == 0);
    /* Buttons still held from the fight do nothing until pressed again. */
    CHECK(poll(&s, ACCEPT | DOWN, ACCEPT) == MVC_reset_WAITING);
    CHECK(s.votes[0].choice == 0 && s.votes[1].choice == 0 && s.cursor[0] == 0);
    CHECK(poll(&s, 0, 0) == MVC_reset_WAITING);
    CHECK(poll(&s, 0, 0x400) == MVC_reset_BAD_INPUT);

    CHECK(poll(&s, UP, DOWN) == MVC_reset_WAITING);
    CHECK(s.cursor[0] == 3 && s.cursor[1] == 1);            /* wrap, independent rows */
    CHECK(poll(&s, UP, DOWN) == MVC_reset_WAITING);
    CHECK(s.cursor[0] == 3 && s.cursor[1] == 1);            /* no repeat while held */
    CHECK(poll(&s, 0, 0) == MVC_reset_WAITING);
    CHECK(poll(&s, DOWN, UP) == MVC_reset_WAITING);
    CHECK(s.cursor[0] == 0 && s.cursor[1] == 0);
    CHECK(poll(&s, 0, 0) == MVC_reset_WAITING);
    CHECK(poll(&s, UP | DOWN, 0) == MVC_reset_WAITING);
    CHECK(s.cursor[0] == 0);
    CHECK(poll(&s, 0, 0) == MVC_reset_WAITING);
    CHECK(poll(&s, ACCEPT | CANCEL, 0) == MVC_reset_WAITING);
    CHECK(s.votes[0].choice == 0);
    CHECK(poll(&s, 0, 0) == MVC_reset_WAITING);

    /* One Rematch vote waits, can be withdrawn and locks the cursor. */
    CHECK(poll(&s, ACCEPT, 0) == MVC_reset_WAITING);
    CHECK(s.votes[0].choice == MVC_reset_ACTION_REMATCH);
    CHECK(poll(&s, DOWN, 0) == MVC_reset_WAITING);
    CHECK(s.cursor[0] == 0);
    CHECK(poll(&s, CANCEL, 0) == MVC_reset_WAITING);
    CHECK(s.votes[0].choice == 0);
    CHECK(poll(&s, 0, ACCEPT) == MVC_reset_WAITING);
    token = s.token;
    CHECK(poll(&s, ACCEPT, 0) == MVC_reset_OK);
    CHECK(s.phase == MVC_reset_PHASE_TEARDOWN && s.action == MVC_reset_ACTION_REMATCH);
    CHECK(s.token != token);
    CHECK(poll(&s, 0, 0) == MVC_reset_BAD_PHASE);
}

static void test_conflicts_and_exit(void)
{
    unsigned exiting;
    for (exiting = 0; exiting < 2u; exiting++) {
        mvc_reset_session s = offered();
        unsigned a = exiting ? 0 : UP, b = exiting ? UP : 0;
        CHECK(poll(&s, a, b) == MVC_reset_WAITING);
        a = exiting ? DOWN : ACCEPT; b = exiting ? ACCEPT : DOWN;
        CHECK(poll(&s, a, b) == MVC_reset_WAITING);         /* exit pending */
        CHECK(s.votes[exiting].choice == MVC_reset_ACTION_EXIT && !s.votes[exiting].confirmed);
        CHECK(poll(&s, a, b) == MVC_reset_WAITING);         /* hold does not confirm */
        CHECK(!s.votes[exiting].confirmed);
        CHECK(mvc_reset_request_exit(&s, s.token) == MVC_reset_BAD_PHASE);
        a = exiting ? ACCEPT : 0; b = exiting ? 0 : ACCEPT;
        CHECK(poll(&s, a, b) == MVC_reset_WAITING);         /* Team vote is held back */
        a = exiting ? 0 : ACCEPT; b = exiting ? ACCEPT : 0;
        CHECK(poll(&s, a, b) == MVC_reset_OK);
        CHECK(s.phase == MVC_reset_PHASE_EXIT && s.action == MVC_reset_ACTION_EXIT);
        CHECK(mvc_reset_complete_exit(&s, (uint16_t)(s.token - 1u)) == MVC_reset_STALE);
        CHECK(mvc_reset_complete_exit(&s, s.token) == MVC_reset_OK);
        CHECK(s.phase == MVC_reset_PHASE_CLOSED);
        CHECK(mvc_reset_request_exit(&s, s.token) == MVC_reset_BAD_PHASE);
    }
    {   /* Withdrawing Exit lets the other player's request through. */
        mvc_reset_session s = offered();
        CHECK(poll(&s, UP, DOWN) == MVC_reset_WAITING);
        CHECK(poll(&s, ACCEPT, ACCEPT) == MVC_reset_WAITING);
        CHECK(poll(&s, CANCEL, 0) == MVC_reset_OK);
        CHECK(s.phase == MVC_reset_PHASE_SELECT_TEAM);
    }
    {   /* Team and Stage on the same sample: Team wins. test_votes covers the swap. */
        mvc_reset_session s = offered();
        CHECK(poll(&s, DOWN, DOWN) == MVC_reset_WAITING);
        CHECK(poll(&s, 0, 0) == MVC_reset_WAITING);
        CHECK(poll(&s, DOWN, 0) == MVC_reset_WAITING);
        CHECK(poll(&s, ACCEPT, ACCEPT) == MVC_reset_OK);
        CHECK(s.phase == MVC_reset_PHASE_SELECT_TEAM);
    }
}

static void choose(mvc_reset_session *s, unsigned rows)
{
    while (rows--) {
        CHECK(poll(s, DOWN, 0) == MVC_reset_WAITING);
        CHECK(poll(s, 0, 0) == MVC_reset_WAITING);
    }
    CHECK(poll(s, ACCEPT, 0) == MVC_reset_OK);
}

static void test_selection(void)
{
    static const uint16_t held_accept[2] = {ACCEPT, 0};
    static uint8_t refused = 12;
    mvc_reset_session s = offered();
    mvc_reset_setup next = fixture();
    uint16_t token;
    choose(&s, 1);
    CHECK(s.phase == MVC_reset_PHASE_SELECT_TEAM);
    token = s.token;
    next.teams[0][0] = 12; next.teams[0][1] = 6;
    next.stage = 5;
    CHECK(mvc_reset_submit_setup(&s, token, &next, eligible, NULL) == MVC_reset_SCOPE);
    next.stage = 3; next.profiles[0]++;
    CHECK(mvc_reset_submit_setup(&s, token, &next, eligible, NULL) == MVC_reset_SCOPE);
    next.profiles[0]--; next.uses[0] = 2; next.partners[0] = 72;
    CHECK(mvc_reset_submit_setup(&s, token, &next, eligible, &refused) == MVC_reset_INELIGIBLE);
    CHECK(mvc_reset_submit_setup(&s, token, &next, NULL, NULL) == MVC_reset_BAD_ARGUMENT);
    CHECK(mvc_reset_submit_setup(&s, (uint16_t)(token - 1u), &next, eligible, NULL)
        == MVC_reset_STALE);
    next.timer = 120;
    CHECK(mvc_reset_submit_setup(&s, token, &next, eligible, NULL) == MVC_reset_BAD_SETUP);
    next.timer = 99;
    CHECK(s.setup.teams[0][0] == 6 && s.token == token);    /* refusals change nothing */

    /* Backing out clears votes; the held button cannot vote again. */
    CHECK(mvc_reset_cancel_select(&s, token, held_accept) == MVC_reset_OK);
    CHECK(s.phase == MVC_reset_PHASE_OFFER && s.cursor[0] == 0 && s.votes[0].choice == 0);
    CHECK(poll(&s, ACCEPT, 0) == MVC_reset_WAITING);
    CHECK(s.votes[0].choice == 0);
    CHECK(poll(&s, 0, 0) == MVC_reset_WAITING);
    choose(&s, 1);
    CHECK(mvc_reset_submit_setup(&s, token, &next, eligible, NULL) == MVC_reset_STALE);
    CHECK(mvc_reset_submit_setup(&s, s.token, &next, eligible, NULL) == MVC_reset_OK);
    CHECK(s.phase == MVC_reset_PHASE_TEARDOWN && s.setup.teams[0][0] == 12);

    s = offered();
    choose(&s, 2);
    CHECK(s.phase == MVC_reset_PHASE_SELECT_STAGE);
    CHECK(mvc_reset_submit_setup(&s, s.token, &next, eligible, NULL) == MVC_reset_SCOPE);
    next = fixture(); next.stage = 5; next.camera[0] = 11;
    CHECK(mvc_reset_submit_setup(&s, s.token, &next, eligible, NULL) == MVC_reset_OK);
    CHECK(s.setup.stage == 5 && s.setup.teams[0][0] == 6);
}

static void test_changed_stage_handoff(void)
{
    static const uint16_t neutral[2] = {0, 0}, pressing[2] = {0, MVC_reset_KEY_LEFT};
    mvc_reset_session s = offered();
    mvc_reset_setup old = fixture(), next = fixture();
    mvc_reset_resource need[3];
    mvc_reset_manifest wrong, right;
    mvc_reset_residency live = live_set(base_keys, 3);
    mvc_reset_plan_result plan;
    mvc_reset_start_state state;
    mvc_reset_intent intent;
    uint8_t kept[3];
    uint32_t bits, serial = s.match_serial;
    uint16_t token;
    next.stage = 5;
    need[0] = base_keys[0];
    need[1] = base_keys[1]; need[1].id = 105;
    need[2] = base_keys[2]; need[2].id = 105;
    wrong = manifest_for(&old, base_keys, 3);
    right = manifest_for(&next, need, 3);
    choose(&s, 2);
    CHECK(mvc_reset_submit_setup(&s, s.token, &next, eligible, NULL) == MVC_reset_OK);
    token = s.token;
    CHECK(mvc_reset_service_load(&s, token, &right, &live, kept, 3, &plan)
        == MVC_reset_BAD_PHASE);
    CHECK(mvc_reset_complete_teardown(&s, token) == MVC_reset_OK);
    CHECK(mvc_reset_complete_teardown(&s, token) == MVC_reset_BAD_PHASE);
    CHECK(mvc_reset_service_load(&s, token, &right, &live, kept, 3, &plan) == MVC_reset_STALE);
    token = s.token;
    CHECK(mvc_reset_service_load(&s, token, &wrong, &live, kept, 3, &plan)
        == MVC_reset_SETUP_CHANGED);
    CHECK(mvc_reset_service_load(&s, token, &right, &live, kept, 3, &plan)
        == MVC_reset_RESOURCES_MISSING);
    CHECK(plan.retained == 1 && plan.missing == 2 && kept[0] && !kept[1] && !kept[2]);
    CHECK(s.phase == MVC_reset_PHASE_LOAD && s.token == token);
    live = live_set(need, 3);
    CHECK(mvc_reset_service_load(&s, token, &right, &live, kept, 3, &plan) == MVC_reset_OK);

    /* Leftover helper: not handed over, and initialization is requested again. */
    CHECK(mvc_reset_restore(&next, &state) == MVC_reset_OK);
    state.helpers = 1;
    token = s.token;
    CHECK(mvc_reset_complete_initialize(&s, token, &state, &bits) == MVC_reset_STATE_MISMATCH);
    CHECK(bits == MVC_reset_STATE_HELPERS && s.phase == MVC_reset_PHASE_INITIALIZE);
    state.helpers = 0;
    CHECK(mvc_reset_complete_initialize(&s, token, &state, &bits) == MVC_reset_STALE);
    CHECK(mvc_reset_complete_initialize(&s, s.token, &state, &bits) == MVC_reset_OK);

    token = s.token;
    CHECK(mvc_reset_get_intent(&s, &intent) == MVC_reset_OK);
    CHECK(intent.kind == MVC_reset_INTENT_HOLD_FOR_RELEASE && !intent.gameplay_enabled);
    CHECK(mvc_reset_release_match(&s, token, pressing, 0, &right, &live) == MVC_reset_WAITING);
    CHECK(mvc_reset_release_match(&s, token, neutral, 2, &right, &live) == MVC_reset_WAITING);
    CHECK(mvc_reset_release_match(&s, token, neutral, 0, &wrong, &live)
        == MVC_reset_SETUP_CHANGED);
    CHECK(s.phase == MVC_reset_PHASE_RELEASE && s.token == token);
    /* An eviction after initialization sends the flow back through LOAD. */
    live.count = 2;
    CHECK(mvc_reset_release_match(&s, token, neutral, 0, &right, &live)
        == MVC_reset_RESOURCES_MISSING);
    CHECK(s.phase == MVC_reset_PHASE_LOAD && s.match_serial == serial);
    live.count = 3;
    CHECK(mvc_reset_service_load(&s, s.token, &right, &live, NULL, 0, &plan) == MVC_reset_OK);
    CHECK(mvc_reset_complete_initialize(&s, s.token, &state, &bits) == MVC_reset_OK);
    CHECK(mvc_reset_release_match(&s, s.token, neutral, 0, &right, &live) == MVC_reset_OK);
    CHECK(s.match_serial == serial + 1u);
    CHECK(mvc_reset_get_intent(&s, &intent) == MVC_reset_OK);
    CHECK(intent.kind == MVC_reset_INTENT_RUN_MATCH && intent.gameplay_enabled);
    CHECK(intent.setup->stage == 5 && intent.action == MVC_reset_ACTION_STAGE);
}

static void test_repeated_rematch(void)
{
    static const uint16_t neutral[2] = {0, 0};
    mvc_reset_session s = playing();
    mvc_reset_setup setup = fixture();
    uint32_t serial;
    unsigned loop;
    for (loop = 0; loop < 5u; loop++) {
        serial = s.match_serial;
        CHECK(serial == loop + 1u);
        CHECK(mvc_reset_match_complete(&s, serial, neutral) == MVC_reset_OK);
        CHECK(mvc_reset_match_complete(&s, serial, neutral) == MVC_reset_BAD_PHASE);
        CHECK(poll(&s, ACCEPT, ACCEPT) == MVC_reset_OK);
        CHECK(mvc_reset_complete_teardown(&s, s.token) == MVC_reset_OK);
        finish_load(&s);
        CHECK(mvc_reset_setup_diff(&s.setup, &setup) == 0);
        /* A late result callback from the old match cannot end the new one. */
        CHECK(mvc_reset_match_complete(&s, serial, neutral) == MVC_reset_STALE);
        CHECK(mvc_reset_restart(&s, serial) == MVC_reset_STALE);
    }
}

static void test_shared_restart(void)
{
    mvc_reset_session s;
    mvc_reset_setup setup = fixture();
    static uint8_t refused = 6;
    uint16_t token;
    CHECK(mvc_reset_session_init(&s) == MVC_reset_OK);
    CHECK(mvc_reset_restart(&s, 0) == MVC_reset_BAD_PHASE);
    CHECK(mvc_reset_start(&s, &setup, eligible, &refused) == MVC_reset_INELIGIBLE);
    CHECK(mvc_reset_start(&s, &setup, NULL, NULL) == MVC_reset_BAD_ARGUMENT);
    setup.facing[0] = 0;
    CHECK(mvc_reset_start(&s, &setup, eligible, NULL) == MVC_reset_BAD_SETUP);
    CHECK(s.phase == MVC_reset_PHASE_CLOSED && s.token == 0);
    s = playing();
    setup = fixture();
    CHECK(mvc_reset_start(&s, &setup, eligible, NULL) == MVC_reset_BAD_PHASE);
    CHECK(mvc_reset_restart(&s, s.match_serial) == MVC_reset_OK);
    CHECK(s.phase == MVC_reset_PHASE_TEARDOWN && s.action == MVC_reset_ACTION_RESTART);
    CHECK(mvc_reset_complete_teardown(&s, s.token) == MVC_reset_OK);
    finish_load(&s);
    CHECK(s.match_serial == 2);
    /* A failed load can be abandoned, and the session can start again. */
    CHECK(mvc_reset_restart(&s, 2) == MVC_reset_OK);
    token = s.token;
    CHECK(mvc_reset_complete_teardown(&s, token) == MVC_reset_OK);
    CHECK(mvc_reset_request_exit(&s, token) == MVC_reset_STALE);
    CHECK(mvc_reset_request_exit(&s, s.token) == MVC_reset_OK);
    CHECK(mvc_reset_request_exit(&s, s.token) == MVC_reset_BAD_PHASE);
    CHECK(mvc_reset_complete_exit(&s, s.token) == MVC_reset_OK);
    CHECK(mvc_reset_start(&s, &setup, eligible, NULL) == MVC_reset_OK);
    finish_load(&s);
    CHECK(s.match_serial == 3);
}

static void test_guards(void)
{
    mvc_reset_session s = offered();
    mvc_reset_intent intent;
    CHECK(mvc_reset_session_init(NULL) == MVC_reset_BAD_ARGUMENT);
    CHECK(mvc_reset_get_intent(NULL, &intent) == MVC_reset_BAD_ARGUMENT);
    CHECK(mvc_reset_poll_offer(&s, NULL) == MVC_reset_BAD_ARGUMENT);
    CHECK(mvc_reset_complete_teardown(NULL, 0) == MVC_reset_BAD_ARGUMENT);
    s.votes[1].choice = 9;
    CHECK(poll(&s, ACCEPT, 0) == MVC_reset_BAD_VOTE);
    CHECK(s.phase == MVC_reset_PHASE_OFFER && s.votes[0].choice == 0);
    s.phase = 200;
    CHECK(mvc_reset_get_intent(&s, &intent) == MVC_reset_BAD_PHASE);
    CHECK(mvc_reset_request_exit(&s, s.token) == MVC_reset_BAD_PHASE);
    /* Wraparound never produces the reserved zero token or serial. */
    s = playing();
    s.token = UINT16_MAX;
    CHECK(mvc_reset_restart(&s, s.match_serial) == MVC_reset_OK);
    CHECK(s.token == 1);
    s.match_serial = UINT32_MAX;
    CHECK(mvc_reset_complete_teardown(&s, 1) == MVC_reset_OK);
    finish_load(&s);
    CHECK(s.match_serial == 1);
}

/* Synthetic buttons in the bridge's layout, plus one caller setting. */
static mvc_reset_setup confirmed_fixture(void)
{
    static const uint16_t buttons[4] = {0, 5, 2, 1};
    mvc_reset_setup setup = fixture();
    unsigned i;
    for (i = 0; i < 4u; i++) {
        setup.settings[i].key = (uint16_t)(i + 1u);
        setup.settings[i].value = buttons[i];
    }
    setup.settings[4].key = 9;
    setup.settings[4].value = 3;
    setup.setting_count = 5;
    return setup;
}

static void load_ready(mvc_reset_session *session)
{
    mvc_reset_manifest manifest = manifest_for(&session->setup, base_keys, 3);
    mvc_reset_residency live = live_set(base_keys, 3);
    mvc_reset_plan_result plan;
    CHECK(mvc_reset_service_load(session, session->token, &manifest, &live, NULL, 0, &plan)
        == MVC_reset_OK);
    CHECK(session->phase == MVC_reset_PHASE_INITIALIZE);
}

static mvc_reset_session initializing(const mvc_reset_setup *setup)
{
    mvc_reset_session session;
    CHECK(mvc_reset_session_init(&session) == MVC_reset_OK);
    CHECK(mvc_reset_start(&session, setup, eligible, NULL) == MVC_reset_OK);
    load_ready(&session);
    return session;
}

/* Fresh fighters with the given settings readback. */
static mvc_reset_result verify(mvc_reset_session *session, uint16_t token,
    const mvc_reset_setting *settings, size_t count, uint32_t *bits)
{
    mvc_reset_start_state state;
    CHECK(mvc_reset_restore(&session->setup, &state) == MVC_reset_OK);
    return mvc_reset_complete_initialize_verified(session, token, &state, settings, count, bits);
}

/* owner 0 or 1 releases a practice loop while holding Left; 2 is a neutral release. */
static mvc_reset_result release(mvc_reset_session *session, unsigned owner)
{
    mvc_reset_manifest manifest = manifest_for(&session->setup, base_keys, 3);
    mvc_reset_residency live = live_set(base_keys, 3);
    uint16_t held[2] = {0, 0};
    if (owner > 1u)
        return mvc_reset_release_match(session, session->token, held, 0, &manifest, &live);
    held[owner] = MVC_reset_KEY_LEFT;
    return mvc_reset_release_loop(session, session->token, (uint8_t)owner, held,
        MVC_reset_KEY_LEFT, 0, &manifest, &live);
}

/* One restore: refuse a wrong button on this side, then accept the real ones. */
static void verify_after_fault(mvc_reset_session *session, unsigned side, unsigned owner)
{
    const mvc_reset_setup good = confirmed_fixture();
    mvc_reset_setup seen = good;
    unsigned slot;
    for (slot = side * 2u; slot < side * 2u + 2u; slot++) {
        uint32_t bits = 0, serial = session->match_serial;
        uint16_t token = session->token;
        seen = good;
        seen.settings[slot].value = (uint16_t)((seen.settings[slot].value + 1u) % 6u);
        CHECK(verify(session, token, seen.settings, 5, &bits) == MVC_reset_STATE_MISMATCH);
        CHECK(bits == MVC_reset_STATE_SETTINGS);
        CHECK(session->phase == MVC_reset_PHASE_INITIALIZE && session->token != token);
        CHECK(release(session, owner) == MVC_reset_BAD_PHASE);
        CHECK(session->match_serial == serial);
        CHECK(verify(session, token, good.settings, 5, &bits) == MVC_reset_STALE);
    }
    {
        uint32_t bits = 99;
        CHECK(verify(session, session->token, good.settings, 5, &bits) == MVC_reset_OK);
        CHECK(bits == 0 && session->phase == MVC_reset_PHASE_RELEASE);
    }
    CHECK(release(session, owner) == MVC_reset_OK);
    CHECK(session->phase == MVC_reset_PHASE_PLAY);
    CHECK(mvc_reset_setup_diff(&session->setup, &good) == 0);
}

static void test_verified_faults(void)
{
    const mvc_reset_setup good = confirmed_fixture();
    mvc_reset_session s = initializing(&good);
    mvc_reset_start_state state;
    uint32_t bits;
    uint16_t token;
    unsigned i, j;
    for (i = 0; i < 15u; i++) {
        mvc_reset_setup seen = good;
        mvc_reset_setting swap = good.settings[0];
        size_t count = good.setting_count;
        switch (i) {
        case 0: case 1: case 2: case 3:                     /* each pick */
            seen.settings[i].value = (uint16_t)((seen.settings[i].value + 1u) % 6u); break;
        case 4: seen.settings[0].value = 0xff; break;       /* never observed */
        case 5: seen.settings[4].value++; break;            /* caller setting */
        case 6: count--; break;                             /* last one missing */
        case 7:                                             /* key 2 missing */
            for (j = 1; j < 4u; j++) seen.settings[j] = seen.settings[j + 1u];
            count--; break;
        case 8: seen.settings[1] = seen.settings[0]; break; /* duplicate, same count */
        case 9:                                             /* out of order */
            seen.settings[0] = seen.settings[1]; seen.settings[1] = swap; break;
        case 10:                                            /* P2 buttons exchanged */
            seen.settings[2].value = good.settings[3].value;
            seen.settings[3].value = good.settings[2].value; break;
        case 11: seen.settings[5].key = 10; count++; break; /* undeclared extra */
        case 12: count = 0; break;
        case 13: count += 256u; break;                      /* must not truncate */
        default: count = MVC_reset_MAX_SETTINGS + 1u; break;
        }
        bits = 0;
        token = s.token;
        CHECK(verify(&s, token, seen.settings, count, &bits) == MVC_reset_STATE_MISMATCH);
        CHECK(bits == MVC_reset_STATE_SETTINGS);
        CHECK(s.phase == MVC_reset_PHASE_INITIALIZE && s.token != token);
    }
    bits = 0;
    CHECK(verify(&s, s.token, NULL, 0, &bits) == MVC_reset_STATE_MISMATCH);
    CHECK(bits == MVC_reset_STATE_SETTINGS);

    /* Correct settings do not excuse other state, and both faults are reported. */
    CHECK(mvc_reset_restore(&good, &state) == MVC_reset_OK);
    state.teams[1][0]++;
    CHECK(mvc_reset_complete_initialize_verified(&s, s.token, &state, good.settings, 5, &bits)
        == MVC_reset_STATE_MISMATCH);
    CHECK(bits == MVC_reset_STATE_IDENTITY);
    state.helpers = 1;
    CHECK(mvc_reset_complete_initialize_verified(&s, s.token, &state, good.settings, 4, &bits)
        == MVC_reset_STATE_MISMATCH);
    CHECK(bits == (MVC_reset_STATE_IDENTITY | MVC_reset_STATE_HELPERS | MVC_reset_STATE_SETTINGS));
    CHECK(s.phase == MVC_reset_PHASE_INITIALIZE);

    /* Refused calls change neither the session nor the output. */
    CHECK(mvc_reset_restore(&good, &state) == MVC_reset_OK);
    token = s.token;
    bits = 99;
    CHECK(verify(&s, token, NULL, 5, &bits) == MVC_reset_BAD_ARGUMENT);
    CHECK(verify(&s, token, good.settings, 5, NULL) == MVC_reset_BAD_ARGUMENT);
    CHECK(mvc_reset_complete_initialize_verified(&s, token, NULL, good.settings, 5, &bits)
        == MVC_reset_BAD_ARGUMENT);
    CHECK(mvc_reset_complete_initialize_verified(NULL, token, &state, good.settings, 5, &bits)
        == MVC_reset_BAD_ARGUMENT);
    CHECK(verify(&s, (uint16_t)(token - 1u), good.settings, 5, &bits) == MVC_reset_STALE);
    CHECK(bits == 99 && s.token == token && s.phase == MVC_reset_PHASE_INITIALIZE);
    CHECK(verify(&s, token, good.settings, 5, &bits) == MVC_reset_OK);
    CHECK(bits == 0 && s.phase == MVC_reset_PHASE_RELEASE);
    CHECK(verify(&s, s.token, good.settings, 5, &bits) == MVC_reset_BAD_PHASE);
}

static void test_verified_setups(void)
{
    mvc_reset_setup setup;
    mvc_reset_start_state state;
    uint32_t bits;
    unsigned i;
    /* Keys 1..4 are all or nothing and hold attacks 0..5. The generic path still
       accepts these setups, so the refusal comes from the new check alone. */
    for (i = 0; i < 4u; i++) {
        mvc_reset_session s;
        uint16_t token;
        setup = confirmed_fixture();
        if (i == 0) setup.settings[3].value = 6;
        else if (i == 1) setup.settings[0].value = 0xff;
        else if (i == 2) setup.settings[3].key = 5;         /* only keys 1..3 */
        else setup = fixture();                            /* only key 1, value 7 */
        s = initializing(&setup);
        token = s.token;
        bits = 99;
        CHECK(verify(&s, token, setup.settings, setup.setting_count, &bits)
            == MVC_reset_BAD_SETUP);
        CHECK(bits == 99 && s.token == token && s.phase == MVC_reset_PHASE_INITIALIZE);
        CHECK(mvc_reset_restore(&setup, &state) == MVC_reset_OK);
        CHECK(mvc_reset_complete_initialize(&s, token, &state, &bits) == MVC_reset_OK);
        CHECK(bits == 0);
    }
    /* A setup without confirmation keys: no settings, then one caller setting. */
    for (i = 0; i < 2u; i++) {
        mvc_reset_session s;
        setup = fixture();
        setup.settings[0].key = (uint16_t)(i ? 9u : 0u);
        setup.settings[0].value = (uint16_t)(i ? 300u : 0u);
        setup.settings[1].key = setup.settings[1].value = 0;
        setup.setting_count = (uint8_t)i;
        s = initializing(&setup);
        if (i) {
            mvc_reset_setting changed = setup.settings[0];
            changed.value++;
            CHECK(verify(&s, s.token, &changed, 1, &bits) == MVC_reset_STATE_MISMATCH);
            CHECK(bits == MVC_reset_STATE_SETTINGS);
        }
        CHECK(verify(&s, s.token, i ? setup.settings : NULL, i, &bits) == MVC_reset_OK);
        CHECK(bits == 0);
        CHECK(release(&s, 2) == MVC_reset_OK);
    }
}

static void test_verified_rematch(void)
{
    static const uint16_t neutral[2] = {0, 0};
    const mvc_reset_setup good = confirmed_fixture();
    mvc_reset_session s = initializing(&good);
    uint32_t bits = 99;
    unsigned loop;
    verify_after_fault(&s, 0, 2);
    for (loop = 0; loop < 6u; loop++) {
        uint16_t old = (uint16_t)(s.token - 2u);            /* its accepted INITIALIZE */
        CHECK(s.match_serial == loop + 1u);
        CHECK(mvc_reset_match_complete(&s, s.match_serial, neutral) == MVC_reset_OK);
        CHECK(poll(&s, ACCEPT, ACCEPT) == MVC_reset_OK);
        CHECK(mvc_reset_complete_teardown(&s, s.token) == MVC_reset_OK);
        CHECK(verify(&s, s.token, good.settings, 5, &bits) == MVC_reset_BAD_PHASE);
        load_ready(&s);
        /* A correct readback from the previous match is still stale. */
        CHECK(verify(&s, old, good.settings, 5, &bits) == MVC_reset_STALE);
        CHECK(bits == 99);
        verify_after_fault(&s, loop & 1u, 2);
    }
    CHECK(s.match_serial == 7);
}

static void test_verified_practice(void)
{
    const mvc_reset_setup good = confirmed_fixture();
    unsigned side, loop;
    for (side = 0; side < 2u; side++) {
        mvc_reset_session s = initializing(&good);
        verify_after_fault(&s, side, 2);
        for (loop = 0; loop < 4u; loop++) {
            CHECK(mvc_reset_restart(&s, s.match_serial) == MVC_reset_OK);
            CHECK(mvc_reset_complete_teardown(&s, s.token) == MVC_reset_OK);
            load_ready(&s);
            /* Player and dummy teams, with a manual restart as the last one. */
            verify_after_fault(&s, side ^ (loop & 1u), loop == 3u ? 2u : side);
            CHECK(s.action == MVC_reset_ACTION_RESTART);
        }
        CHECK(s.match_serial == 5);
    }
}

/* Synthetic art for partner codes 40 (P1) and 72 (P2). P2 requests version zero. */
static const mvc_reset_resource partner_keys[5] = {
    {101, 1, MVC_reset_RESOURCE_LOGIC},
    {103, 2, MVC_reset_RESOURCE_ART},
    {103, 1, MVC_reset_RESOURCE_AUDIO},
    {240, 7, MVC_reset_RESOURCE_ART},
    {272, 0, MVC_reset_RESOURCE_ART}
};

/* Restart with one partner's art reported twice, at both ends of the list.
   order picks which version comes first. With stale set, neither one matches. */
static void ambiguous_partner(unsigned player, unsigned order, unsigned stale)
{
    static const uint16_t neutral[2] = {0, 0};
    const unsigned slot = 3u + player;
    mvc_reset_session s = playing();
    mvc_reset_manifest m = manifest_for(&s.setup, partner_keys, 5);
    mvc_reset_resource bad[6], good[6];
    mvc_reset_residency conflict, live;
    mvc_reset_plan_result plan = {42, 43};
    mvc_reset_start_state state;
    uint8_t kept[5] = {0xa5, 0xa5, 0xa5, 0xa5, 0xa5};
    uint32_t bits = 99;
    uint16_t token;
    unsigned i, j;
    for (i = 0, j = 1; i < 5u; i++)
        if (i != slot) good[j++] = partner_keys[i];
    good[0] = good[5] = partner_keys[slot];                 /* equal duplicates */
    for (i = 0; i < 6u; i++) bad[i] = good[i];
    bad[0].version += stale + order;
    bad[5].version += stale + (order ^ 1u);
    conflict = live_set(bad, 6);
    live = live_set(good, 6);

    CHECK(mvc_reset_restart(&s, 1) == MVC_reset_OK);
    CHECK(mvc_reset_complete_teardown(&s, s.token) == MVC_reset_OK);
    token = s.token;
    CHECK(mvc_reset_plan(&m, &conflict, kept, 5, &plan) == MVC_reset_BAD_MANIFEST);
    CHECK(mvc_reset_plan(&m, &conflict, NULL, 0, &plan) == MVC_reset_BAD_MANIFEST);
    CHECK(mvc_reset_service_load(&s, token, &m, &conflict, kept, 5, &plan)
        == MVC_reset_BAD_MANIFEST);
    CHECK(plan.retained == 42 && plan.missing == 43);
    for (i = 0; i < 5u; i++) CHECK(kept[i] == 0xa5);
    CHECK(s.phase == MVC_reset_PHASE_LOAD && s.token == token && s.match_serial == 1);
    CHECK(mvc_reset_restore(&s.setup, &state) == MVC_reset_OK);
    CHECK(mvc_reset_complete_initialize(&s, token, &state, &bits) == MVC_reset_BAD_PHASE);

    CHECK(mvc_reset_service_load(&s, token, &m, &live, kept, 5, &plan) == MVC_reset_OK);
    CHECK(plan.retained == 5 && plan.missing == 0);
    for (i = 0; i < 5u; i++) CHECK(kept[i] == 1);
    CHECK(mvc_reset_complete_initialize(&s, s.token, &state, &bits) == MVC_reset_OK);

    /* The report can also go bad after loading. Neither release accepts it. */
    token = s.token;
    CHECK(mvc_reset_release_match(&s, token, neutral, 0, &m, &conflict)
        == MVC_reset_BAD_MANIFEST);
    CHECK(mvc_reset_release_loop(&s, token, (uint8_t)player, neutral, 0, 0, &m, &conflict)
        == MVC_reset_BAD_MANIFEST);
    CHECK(s.phase == MVC_reset_PHASE_RELEASE && s.token == token && s.match_serial == 1);
    if (order)
        CHECK(mvc_reset_release_loop(&s, token, (uint8_t)player, neutral, 0, 0, &m, &live)
            == MVC_reset_OK);
    else
        CHECK(mvc_reset_release_match(&s, token, neutral, 0, &m, &live) == MVC_reset_OK);
    CHECK(s.phase == MVC_reset_PHASE_PLAY && s.match_serial == 2);
}

static void test_ambiguous_residency(void)
{
    mvc_reset_setup setup = fixture();
    mvc_reset_manifest m = manifest_for(&setup, partner_keys, 5);
    mvc_reset_resource keys[8], many[MVC_reset_MAX_REQUIRED];
    mvc_reset_resource seen[MVC_reset_MAX_REQUIRED + 1u];
    mvc_reset_residency live;
    mvc_reset_plan_result plan;
    uint8_t kept[MVC_reset_MAX_REQUIRED];
    unsigned i;
    for (i = 0; i < 8u; i++) ambiguous_partner(i & 1u, (i >> 1) & 1u, i >> 2);

    /* Conflicts on an id nobody requires, and the same id under another kind. */
    for (i = 0; i < 5u; i++) keys[i] = partner_keys[i];
    keys[5].id = 999; keys[5].version = 1; keys[5].kind = MVC_reset_RESOURCE_ART;
    keys[6] = keys[5]; keys[6].version = 2;
    keys[7] = partner_keys[3]; keys[7].version = 9; keys[7].kind = MVC_reset_RESOURCE_LOGIC;
    live = live_set(keys, 8);
    CHECK(mvc_reset_plan(&m, &live, kept, 5, &plan) == MVC_reset_OK);
    CHECK(plan.retained == 5 && plan.missing == 0);
    /* One stale version, reported twice, is an ordinary miss. */
    keys[4].version = 1;
    keys[7] = keys[4];
    CHECK(mvc_reset_plan(&m, &live, kept, 5, &plan) == MVC_reset_OK);
    CHECK(plan.retained == 4 && plan.missing == 1 && kept[3] == 1 && kept[4] == 0);

    /* Largest manifest: misses land on the right entries, and a conflict on the
       last one is still found before anything is written. */
    for (i = 0; i < MVC_reset_MAX_REQUIRED; i++) {
        many[i].id = i + 1u; many[i].version = 0; many[i].kind = (uint8_t)(i % 3u + 1u);
        seen[i] = many[i];
        kept[i] = 0xa5;
    }
    seen[MVC_reset_MAX_REQUIRED] = many[MVC_reset_MAX_REQUIRED - 1u];
    seen[MVC_reset_MAX_REQUIRED].version = 1;
    m = manifest_for(&setup, many, MVC_reset_MAX_REQUIRED);
    live = live_set(seen, MVC_reset_MAX_REQUIRED + 1u);
    plan.retained = 42; plan.missing = 43;
    CHECK(mvc_reset_plan(&m, &live, kept, sizeof kept, &plan) == MVC_reset_BAD_MANIFEST);
    CHECK(plan.retained == 42 && plan.missing == 43);
    for (i = 0; i < MVC_reset_MAX_REQUIRED; i++) CHECK(kept[i] == 0xa5);
    live.count = MVC_reset_MAX_REQUIRED;
    seen[0].version = seen[31].version = seen[32].version = seen[63].version = 1;
    CHECK(mvc_reset_plan(&m, &live, kept, sizeof kept, &plan) == MVC_reset_OK);
    CHECK(plan.retained == MVC_reset_MAX_REQUIRED - 4u && plan.missing == 4);
    for (i = 0; i < MVC_reset_MAX_REQUIRED; i++)
        CHECK(kept[i] == (i != 0 && i != 31u && i != 32u && i != 63u));
}

/* HOME-08 identities in the roster order of home_secrets.h. Only the numbers are
   used here: these tests do not qualify a fighter or its resources. */
static const uint8_t secret_ids[6] = {0x10, 0x24, 0x26, 0x28, 0x2a, 0x2c};

/* Case n puts secret n / 4 in team position n % 4. The four buttons are distinct.
   Case n - 1 has another profile on each side and another button in each position. */
static mvc_reset_setup secret_setup(unsigned n)
{
    mvc_reset_setup setup = confirmed_fixture();
    unsigned i;
    setup.teams[(n % 4u) / 2u][n % 2u] = secret_ids[n / 4u];
    setup.profiles[0] += n;
    setup.profiles[1] += n;
    for (i = 0; i < 4u; i++)
        setup.settings[i].value = (uint16_t)((n / 4u + n % 4u + i) % 6u);
    return setup;
}

/* In INITIALIZE: every wrong readback is refused and keeps the setup to retry. */
static void secret_faults(mvc_reset_session *s, unsigned n)
{
    const mvc_reset_setup good = secret_setup(n), previous = secret_setup((n + 23u) % 24u);
    const unsigned side = (n % 4u) / 2u, slot = n % 2u, first = side * 2u;
    const uint32_t serial = s->match_serial;
    unsigned i;
    for (i = 0; i < 8u; i++) {
        mvc_reset_setup seen = good;                        /* settings readback */
        mvc_reset_start_state state;
        uint32_t expected = MVC_reset_STATE_IDENTITY, bits = 0;
        uint16_t token = s->token;
        CHECK(mvc_reset_restore(&good, &state) == MVC_reset_OK);
        if (i == 1u || i == 2u) {                           /* point and reserve swapped */
            state.teams[side][0] = good.teams[side][1];
            state.teams[side][1] = good.teams[side][0];
        }
        if (i == 2u || i == 3u) {                           /* their buttons swapped */
            seen.settings[first].value = good.settings[first + 1u].value;
            seen.settings[first + 1u].value = good.settings[first].value;
            expected = i == 2u ? MVC_reset_STATE_IDENTITY | MVC_reset_STATE_SETTINGS
                : MVC_reset_STATE_SETTINGS;
        }
        switch (i) {
        case 0: state.teams[side][slot] = secret_ids[(n / 4u + 1u) % 6u]; break;
        case 4:                                             /* secret on the other team */
            state.teams[side][slot] = good.teams[side ^ 1u][slot];
            state.teams[side ^ 1u][slot] = good.teams[side][slot]; break;
        case 5: state.point[side]++; expected = MVC_reset_STATE_POINT; break;
        case 6: state.profiles[side] = previous.profiles[side]; break;
        case 7: seen = previous; expected = MVC_reset_STATE_SETTINGS; break;
        default: break;
        }
        CHECK(mvc_reset_complete_initialize_verified(s, token, &state, seen.settings,
            seen.setting_count, &bits) == MVC_reset_STATE_MISMATCH);
        CHECK(bits == expected);
        CHECK(s->phase == MVC_reset_PHASE_INITIALIZE && s->token != token);
        CHECK(verify(s, token, good.settings, 5, &bits) == MVC_reset_STALE);
        CHECK(release(s, 2) == MVC_reset_BAD_PHASE);        /* neutral is too early */
        CHECK(s->match_serial == serial && mvc_reset_setup_diff(&s->setup, &good) == 0);
    }
}

/* LOAD through PLAY, with one eviction at release that repeats the whole restore. */
static void secret_match(mvc_reset_session *s, unsigned n)
{
    const mvc_reset_setup good = secret_setup(n);
    const unsigned side = (n % 4u) / 2u, slot = n % 2u;
    const uint32_t serial = s->match_serial;
    mvc_reset_resource need[4], have[4];
    mvc_reset_manifest right, swapped, stale;
    mvc_reset_residency live;
    mvc_reset_plan_result plan = {0, 0};
    mvc_reset_intent intent;
    uint8_t kept[4];
    uint16_t held[2] = {0, 0};
    uint16_t token = s->token, old = 0;
    uint32_t bits;
    unsigned i, pass;
    for (i = 0; i < 3u; i++) need[i] = base_keys[i];
    need[3].id = 0x200u + secret_ids[n / 4u];               /* synthetic art per secret */
    need[3].version = 1;
    need[3].kind = MVC_reset_RESOURCE_ART;
    for (i = 0; i < 4u; i++) have[i] = need[i];
    live = live_set(have, 4);
    right =swapped = stale = manifest_for(&good, need, 4);
    swapped.setup.teams[side][0] = good.teams[side][1];
    swapped.setup.teams[side][1] = good.teams[side][0];
    stale.setup.settings[n % 4u].value = (uint16_t)((good.settings[n % 4u].value + 1u) % 6u);

    CHECK(mvc_reset_service_load(s, token, &swapped, &live, kept, 4, &plan)
        == MVC_reset_SETUP_CHANGED);
    CHECK(mvc_reset_service_load(s, token, &stale, &live, kept, 4, &plan)
        == MVC_reset_SETUP_CHANGED);
    live.build_id++;
    CHECK(mvc_reset_service_load(s, token, &right, &live, kept, 4, &plan)
        == MVC_reset_BUILD_MISMATCH);
    live.build_id--;
    for (i = 0; i < 2u; i++) {                              /* other secret, old version */
        have[3] = need[3];
        if (i) have[3].version++;
        else have[3].id = 0x200u + secret_ids[(n / 4u + 1u) % 6u];
        CHECK(mvc_reset_service_load(s, token, &right, &live, kept, 4, &plan)
            == MVC_reset_RESOURCES_MISSING);
        CHECK(plan.retained == 3 && plan.missing == 1 && kept[2] == 1 && kept[3] == 0);
    }
    have[3] = need[3];
    CHECK(s->phase == MVC_reset_PHASE_LOAD && s->token == token);

    for (pass = 0; pass < 2u; pass++) {
        CHECK(mvc_reset_service_load(s, s->token, &right, &live, kept, 4, &plan)
            == MVC_reset_OK);
        secret_faults(s, n);
        bits = 99;
        CHECK(verify(s, s->token, good.settings, 5, &bits) == MVC_reset_OK);
        CHECK(bits == 0 && s->phase == MVC_reset_PHASE_RELEASE);
        token = s->token;
        for (i = 0; i < 2u; i++) {                          /* either pad still held */
            held[i] = ACCEPT;
            CHECK(mvc_reset_release_match(s, token, held, 0, &right, &live)
                == MVC_reset_WAITING);
            held[i] = 0;
        }
        CHECK(mvc_reset_release_match(s, token, held, 1, &right, &live) == MVC_reset_WAITING);
        CHECK(mvc_reset_release_match(s, token, held, 0, &swapped, &live)
            == MVC_reset_SETUP_CHANGED);
        CHECK(mvc_reset_release_match(s, token, held, 0, &stale, &live)
            == MVC_reset_SETUP_CHANGED);
        CHECK(s->phase == MVC_reset_PHASE_RELEASE && s->token == token);
        CHECK(s->match_serial == serial);
        if (!pass) {                                        /* the secret's art is evicted */
            old = token;
            live.count = 3;
            CHECK(mvc_reset_release_match(s, token, held, 0, &right, &live)
                == MVC_reset_RESOURCES_MISSING);
            live.count = 4;
            CHECK(s->phase == MVC_reset_PHASE_LOAD && s->match_serial == serial);
            CHECK(mvc_reset_setup_diff(&s->setup, &good) == 0);
        } else {                                            /* earlier neutral is void */
            CHECK(mvc_reset_release_match(s, old, held, 0, &right, &live) == MVC_reset_STALE);
            CHECK(mvc_reset_release_match(s, token, held, 0, &right, &live) == MVC_reset_OK);
        }
    }
    CHECK(s->match_serial == serial + 1u && mvc_reset_setup_diff(&s->setup, &good) == 0);
    CHECK(mvc_reset_get_intent(s, &intent) == MVC_reset_OK);
    CHECK(intent.kind == MVC_reset_INTENT_RUN_MATCH && intent.gameplay_enabled);
    CHECK(intent.setup->teams[side][slot] == secret_ids[n / 4u]);
}

/* One session plays all 24 setups, so each follows a different secret, position,
   profile pair and set of buttons. Each is started once and rematched twice. */
static void test_secret_rematch(void)
{
    static const uint16_t mashing[2] = {ACCEPT, ACCEPT};
    mvc_reset_session s;
    unsigned n, round;
    CHECK(mvc_reset_session_init(&s) == MVC_reset_OK);
    for (n = 0; n < 24u; n++) {
        const mvc_reset_setup setup = secret_setup(n);
        CHECK(mvc_reset_start(&s, &setup, eligible, NULL) == MVC_reset_OK);
        for (round = 0; round < 3u; round++) {
            if (round) {
                CHECK(mvc_reset_match_complete(&s, s.match_serial, mashing) == MVC_reset_OK);
                CHECK(poll(&s, ACCEPT, ACCEPT) == MVC_reset_WAITING);
                CHECK(poll(&s, 0, 0) == MVC_reset_WAITING);
                CHECK(poll(&s, ACCEPT, ACCEPT) == MVC_reset_OK);
                CHECK(s.action == MVC_reset_ACTION_REMATCH);
                CHECK(mvc_reset_complete_teardown(&s, s.token) == MVC_reset_OK);
            }
            secret_match(&s, n);
            CHECK(s.match_serial == n * 3u + round + 1u);
        }
        CHECK(mvc_reset_request_exit(&s, s.token) == MVC_reset_OK);
        CHECK(mvc_reset_complete_exit(&s, s.token) == MVC_reset_OK);
    }
}

/* Change Team after a secret rematch: point, reserve or partner, on either side.
   Every pick keeps its confirmation button here. The test_team_button cases below
   cover re-picking with another button. */
static void test_secret_team_change(void)
{
    static const uint16_t neutral[2] = {0, 0}, mashing[2] = {ACCEPT, ACCEPT};
    unsigned i, j, pass;
    for (i = 0; i < 6u; i++) {
        const unsigned side = i % 2u, kind = i / 2u, slot = kind == 1u;
        const unsigned n = i * 4u + side * 2u + slot, changed = kind == 2u ? 4u : 3u;
        const mvc_reset_setup old = secret_setup(n);
        mvc_reset_setup next = old;
        mvc_reset_resource had[5], need[5], wrong[5];
        mvc_reset_manifest was, right;
        mvc_reset_residency before, outdated, ready;
        mvc_reset_plan_result plan = {0, 0};
        mvc_reset_start_state state;
        mvc_reset_intent intent;
        mvc_reset_session s;
        uint8_t kept[5];
        uint16_t loading, token, evicted = 0;
        uint32_t bits;
        if (kind == 2u) {
            next.partners[side]++;
            next.uses[side]--;
        } else {
            next.teams[side][slot] = secret_ids[(i + 1u) % 6u];
        }
        for (j = 0; j < 5u; j++) {                          /* synthetic art per pick */
            had[j] = need[j] = base_keys[j < 3u ? j : 1u];
            if (j == 3u) {
                had[j].id = 0x200u + old.teams[side][slot];
                need[j].id = 0x200u + next.teams[side][slot];
            } else if (j == 4u) {
                had[j].id = 0x300u + old.partners[side];
                need[j].id = 0x300u + next.partners[side];
            }
            wrong[j] = need[j];
        }
        wrong[changed].version++;
        was = manifest_for(&old, had, 5);
        right = manifest_for(&next, need, 5);
        before = live_set(had, 5);
        outdated = live_set(wrong, 5);
        ready = live_set(need, 5);

        CHECK(mvc_reset_session_init(&s) == MVC_reset_OK);
        CHECK(mvc_reset_start(&s, &old, eligible, NULL) == MVC_reset_OK);
        secret_match(&s, n);
        CHECK(mvc_reset_match_complete(&s, 1, neutral) == MVC_reset_OK);
        CHECK(poll(&s, ACCEPT, ACCEPT) == MVC_reset_OK);
        CHECK(mvc_reset_complete_teardown(&s, s.token) == MVC_reset_OK);
        loading = s.token;                                  /* the rematch's LOAD */
        secret_match(&s, n);

        /* The changing side outvotes a Rematch. Buttons held from the fight do not. */
        CHECK(mvc_reset_match_complete(&s, 2, mashing) == MVC_reset_OK);
        CHECK(poll(&s, ACCEPT, ACCEPT) == MVC_reset_WAITING);
        CHECK(poll(&s, 0, 0) == MVC_reset_WAITING);
        CHECK(poll(&s, side ? ACCEPT : DOWN, side ? DOWN : ACCEPT) == MVC_reset_WAITING);
        CHECK(poll(&s, side ? 0 : ACCEPT, side ? ACCEPT : 0) == MVC_reset_OK);
        CHECK(s.phase == MVC_reset_PHASE_SELECT_TEAM);
        CHECK(mvc_reset_submit_setup(&s, s.token, &next, eligible, NULL) == MVC_reset_OK);
        CHECK(mvc_reset_complete_teardown(&s, s.token) == MVC_reset_OK);

        for (pass = 0; pass < 2u; pass++) {                 /* again after an eviction */
            token = s.token;
            /* Each refused reply is complete apart from the one stale part. */
            CHECK(mvc_reset_service_load(&s, loading, &right, &ready, kept, 5, &plan)
                == MVC_reset_STALE);
            CHECK(mvc_reset_service_load(&s, token, &was, &before, kept, 5, &plan)
                == MVC_reset_SETUP_CHANGED);
            for (j = 0; j < 2u; j++) {                      /* old pick, then old version */
                CHECK(mvc_reset_service_load(&s, token, &right, j ? &outdated : &before,
                    kept, 5, &plan) == MVC_reset_RESOURCES_MISSING);
                CHECK(plan.retained == 4 && plan.missing == 1 && kept[changed] == 0);
            }
            CHECK(s.phase == MVC_reset_PHASE_LOAD && s.token == token);
            CHECK(mvc_reset_service_load(&s, token, &right, &ready, kept, 5, &plan)
                == MVC_reset_OK);
            CHECK(plan.retained == 5 && plan.missing == 0 && kept[changed] == 1);

            /* The game initialized the old team. */
            token = s.token;
            bits = 0;
            CHECK(mvc_reset_restore(&old, &state) == MVC_reset_OK);
            CHECK(mvc_reset_complete_initialize_verified(&s, token, &state, old.settings,
                old.setting_count, &bits) == MVC_reset_STATE_MISMATCH);
            CHECK(bits == (kind == 2u ? MVC_reset_STATE_IDENTITY | MVC_reset_STATE_USES
                : MVC_reset_STATE_IDENTITY));
            CHECK(verify(&s, token, next.settings, 5, &bits) == MVC_reset_STALE);
            CHECK(verify(&s, s.token, next.settings, 5, &bits) == MVC_reset_OK);

            token = s.token;
            for (j = 0; j < 2u; j++) {                      /* either pad still held */
                uint16_t held[2] = {0, 0};
                held[j] = ACCEPT;
                CHECK(mvc_reset_release_match(&s, token, held, 0, &right, &ready)
                    == MVC_reset_WAITING);
            }
            CHECK(mvc_reset_release_match(&s, token, neutral, 1, &right, &ready)
                == MVC_reset_WAITING);
            CHECK(mvc_reset_release_match(&s, token, neutral, 0, &was, &before)
                == MVC_reset_SETUP_CHANGED);
            CHECK(mvc_reset_get_intent(&s, &intent) == MVC_reset_OK);
            CHECK(intent.kind == MVC_reset_INTENT_HOLD_FOR_RELEASE && !intent.gameplay_enabled);
            CHECK(s.token == token && s.match_serial == 2);
            if (!pass) {                                    /* the old pick's art is back */
                evicted = token;
                CHECK(mvc_reset_release_match(&s, token, neutral, 0, &right, &before)
                    == MVC_reset_RESOURCES_MISSING);
                CHECK(s.phase == MVC_reset_PHASE_LOAD && s.match_serial == 2);
            } else {
                CHECK(mvc_reset_release_match(&s, evicted, neutral, 0, &right, &ready)
                    == MVC_reset_STALE);
                CHECK(mvc_reset_release_match(&s, token, neutral, 0, &right, &ready)
                    == MVC_reset_OK);
            }
        }
        CHECK(mvc_reset_get_intent(&s, &intent) == MVC_reset_OK);
        CHECK(intent.kind == MVC_reset_INTENT_RUN_MATCH && intent.gameplay_enabled);
        CHECK(intent.action == MVC_reset_ACTION_TEAM && intent.match_serial == 3);
        CHECK(mvc_reset_setup_diff(intent.setup, &next) == 0);
        CHECK(mvc_reset_match_complete(&s, 2, neutral) == MVC_reset_STALE);
    }
}

/* Accepts everything and counts the calls. */
static uint8_t count_eligible(void *context, const mvc_reset_setup *candidate)
{
    (void)candidate;
    ++*(unsigned *)context;
    return 1;
}

/* One match with this setup, then P1 opens Change Team (row 1) or Stage (row 2). */
static mvc_reset_session selecting(const mvc_reset_setup *setup, unsigned row)
{
    static const uint16_t neutral[2] = {0, 0};
    mvc_reset_session s;
    CHECK(mvc_reset_session_init(&s) == MVC_reset_OK);
    CHECK(mvc_reset_start(&s, setup, eligible, NULL) == MVC_reset_OK);
    finish_load(&s);
    CHECK(mvc_reset_match_complete(&s, s.match_serial, neutral) == MVC_reset_OK);
    choose(&s, row);
    return s;
}

/* SCOPE comes before the eligibility callback and leaves the session alone. */
static void refuse_scope(mvc_reset_session *s, const mvc_reset_setup *next)
{
    const mvc_reset_session before = *s;
    unsigned calls = 0;
    CHECK(mvc_reset_submit_setup(s, s->token, next, count_eligible, &calls) == MVC_reset_SCOPE);
    CHECK(calls == 0);
    CHECK(s->phase == before.phase && s->token == before.token && s->action == before.action);
    CHECK(s->match_serial == before.match_serial);
    CHECK(mvc_reset_setup_diff(&s->setup, &before.setup) == 0);
}

static void press_next(mvc_reset_setup *setup, unsigned slot)
{
    setup->settings[slot].value = (uint16_t)((setup->settings[slot].value + 1u) % 6u);
}

static void test_team_button_change(void)
{
    const mvc_reset_setup old = confirmed_fixture();
    unsigned i, j;
    for (i = 0; i < 14u; i++) {
        const unsigned side = i % 2u, kind = i / 2u, first = side * 2u;
        const int buttons = kind < 5u;
        mvc_reset_setup next = old;
        mvc_reset_session s = selecting(&old, 1);
        uint16_t token = s.token;
        uint32_t bits = 0;
        unsigned calls = 0;
        switch (kind) {
        case 0: case 1:                                     /* new point, new reserve */
            next.teams[side][kind] = 30; press_next(&next, first + kind); break;
        case 2:                                             /* order and its buttons */
            next.settings[first].value = old.settings[first + 1u].value;
            next.settings[first + 1u].value = old.settings[first].value;
            next.teams[side][0] = old.teams[side][1];
            next.teams[side][1] = old.teams[side][0]; break;
        case 3: press_next(&next, first + 1u); break;       /* same fighters */
        case 4:                                             /* all picks, and a partner */
            for (j = 0; j < 4u; j++) {
                next.teams[j / 2u][j % 2u] = (uint8_t)(30u + j);
                press_next(&next, j);
            }
            next.partners[side]++; next.uses[side]--; break;
        case 5: next.teams[side][0] = 30; break;            /* buttons unchanged */
        default:
            next.teams[side][0] = old.teams[side][1];
            next.teams[side][1] = old.teams[side][0]; break;
        }
        CHECK(((mvc_reset_setup_diff(&old, &next) & MVC_reset_DIFF_SETTINGS) != 0) == buttons);
        CHECK(mvc_reset_submit_setup(&s, token, &next, count_eligible, &calls) == MVC_reset_OK);
        CHECK(calls == 1 && s.phase == MVC_reset_PHASE_TEARDOWN && s.token != token);
        CHECK(mvc_reset_setup_diff(&s.setup, &next) == 0);
        CHECK(mvc_reset_complete_teardown(&s, s.token) == MVC_reset_OK);
        load_ready(&s);
        if (buttons) {                                      /* the game kept the old ones */
            token = s.token;
            CHECK(verify(&s, token, old.settings, 5, &bits) == MVC_reset_STATE_MISMATCH);
            CHECK(bits == MVC_reset_STATE_SETTINGS && s.phase == MVC_reset_PHASE_INITIALIZE);
            CHECK(release(&s, 2) == MVC_reset_BAD_PHASE);
            CHECK(verify(&s, token, next.settings, 5, &bits) == MVC_reset_STALE);
        }
        bits = 99;
        CHECK(verify(&s, s.token, next.settings, 5, &bits) == MVC_reset_OK);
        CHECK(bits == 0);
        CHECK(release(&s, 2) == MVC_reset_OK);
        CHECK(s.match_serial == 2 && mvc_reset_setup_diff(&s.setup, &next) == 0);
    }
}

static void test_team_button_refusals(void)
{
    static uint8_t refused = 30;
    const mvc_reset_setup good = confirmed_fixture();
    mvc_reset_setup next, pick = good;
    mvc_reset_session s = selecting(&good, 1);
    uint16_t token = s.token;
    unsigned i;
    pick.teams[0][0] = 30;
    press_next(&pick, 0);
    /* A valid pick and button, spoiled by one other change. */
    for (i = 0; i < 16u; i++) {
        next = pick;
        switch (i) {
        case 0: case 1: case 2: case 3: next.settings[i].value = 6; break;
        case 4: next.settings[3].value = UINT16_MAX; break;
        case 5: next.settings[4].value++; break;            /* caller setting */
        case 6: next.settings[4].key = 10; break;
        case 7: next.settings[3].key = 5; break;            /* only keys 1..3 */
        case 8:                                             /* caller setting dropped */
            next.settings[4].key = next.settings[4].value = 0; next.setting_count = 4; break;
        case 9: next.settings[5].key = 10; next.setting_count = 6; break;
        case 10: next.seed++; break;
        case 11: next.stage++; break;
        case 12: next.profiles[1]++; break;
        case 13: next.speed++; break;
        case 14: next.meter[1]++; break;
        default: next.timer--; break;
        }
        refuse_scope(&s, &next);
    }
    CHECK(mvc_reset_submit_setup(&s, token, &pick, eligible, &refused) == MVC_reset_INELIGIBLE);
    CHECK(mvc_reset_submit_setup(&s, (uint16_t)(token - 1u), &pick, eligible, NULL)
        == MVC_reset_STALE);
    CHECK(s.phase == MVC_reset_PHASE_SELECT_TEAM && s.token == token);
    CHECK(mvc_reset_setup_diff(&s.setup, &good) == 0);
    CHECK(mvc_reset_submit_setup(&s, token, &pick, eligible, NULL) == MVC_reset_OK);

    /* Change Stage may not touch buttons, with or without a new stage. */
    s = selecting(&good, 2);
    next = good;
    press_next(&next, 2);
    refuse_scope(&s, &next);
    next.stage = 5;
    refuse_scope(&s, &next);
    next = good;
    next.stage = 5;
    CHECK(mvc_reset_submit_setup(&s, s.token, &next, eligible, NULL) == MVC_reset_OK);

    /* Setups without four legal buttons keep the old rule: settings are fixed,
       even if the change would repair them, and a team change alone passes. */
    for (i = 0; i < 5u; i++) {
        mvc_reset_setup old = i < 2u ? good : fixture();
        if (i == 0) old.settings[3].value = 6;
        else if (i == 1) old.settings[3].key = 5;           /* only keys 1..3 */
        else if (i == 2) old.settings[0].value = 2;         /* only key 1, legal value */
        else if (i == 3) old.settings[0].key = 5;           /* none of them */
        next = old;                                         /* 4: the set is added */
        if (i == 0) next.settings[3].value = 1;
        else if (i < 4u) next.settings[0].value = 1;
        else next = good;
        s = selecting(&old, 1);
        refuse_scope(&s, &next);
        next = old;
        next.teams[1][1] = 30;
        CHECK(mvc_reset_submit_setup(&s, s.token, &next, eligible, NULL) == MVC_reset_OK);
    }
}

int main(void)
{
    test_votes();
    test_setup_validation();
    test_setup_diff();
    test_restore();
    test_resources();
    test_codec();
    test_menu_input();
    test_conflicts_and_exit();
    test_selection();
    test_changed_stage_handoff();
    test_repeated_rematch();
    test_shared_restart();
    test_guards();
    test_verified_faults();
    test_verified_setups();
    test_verified_rematch();
    test_verified_practice();
    test_ambiguous_residency();
    test_secret_rematch();
    test_secret_team_change();
    test_team_button_change();
    test_team_button_refusals();
    printf("setup %u B, session %u B, record %u B\n", (unsigned)sizeof(mvc_reset_setup),
        (unsigned)sizeof(mvc_reset_session), (unsigned)MVC_reset_CODEC_SIZE);
    printf("%u checks, %u failures\n", checks, failures);
    return failures ? 1 : 0;
}
