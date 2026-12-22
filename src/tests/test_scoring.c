/* HOST unit tests for HOME-07. Exit code 0 means every check passed. */
#include "home_scoring.h"

#include <stdio.h>
#include <string.h>

static unsigned checks;
static unsigned failures;

static void check_at(int ok, const char *what, int line)
{
    ++checks;
    if (!ok) {
        ++failures;
        if (failures <= 20u) {
            printf("FAIL line %d: %s\n", line, what);
        }
    }
}
#define CHECK(expr) check_at((expr) ? 1 : 0, #expr, __LINE__)

static const uint8_t ft_modes[3] = {MVC_SCORING_MODE_FIRST_TO_2,
                                    MVC_SCORING_MODE_FIRST_TO_3,
                                    MVC_SCORING_MODE_FIRST_TO_5};

static mvc_scoring_state fresh(uint8_t mode)
{
    mvc_scoring_state s;
    memset(&s, 0xa5, sizeof s);
    CHECK(mvc_scoring_init(&s, mode).status == MVC_SCORING_OK);
    CHECK(mvc_scoring_state_valid(&s));
    return s;
}

static uint32_t begin(mvc_scoring_state *s)
{
    uint32_t token = 0u;
    CHECK(mvc_scoring_match_begin(s, MVC_SCORING_CONTEXT_VERSUS, &token)
              .status == MVC_SCORING_OK);
    CHECK(token != 0u);
    return token;
}

static uint8_t play(mvc_scoring_state *s, uint8_t event, uint8_t winner)
{
    uint32_t token = begin(s);
    return mvc_scoring_match_report(s, token, event, winner).status;
}

static int same(const mvc_scoring_state *a, const mvc_scoring_state *b)
{
    return memcmp(a, b, sizeof *a) == 0;
}

static int score_is(const mvc_scoring_state *s, unsigned p1, unsigned p2)
{
    return s->wins[0] == p1 && s->wins[1] == p2;
}

/* Drive a set to 'winner' with the loser one win short of the target. */
static void win_set(mvc_scoring_state *s, uint8_t winner)
{
    uint8_t target = mvc_scoring_target(s->mode);
    uint8_t loser = (uint8_t)(1u - winner);
    unsigned i;
    for (i = 1u; i < target; ++i) {
        CHECK(play(s, MVC_SCORING_EVENT_TEAM_KO, loser) ==
              MVC_SCORING_AWARDED);
        CHECK(play(s, MVC_SCORING_EVENT_TIMEOUT, winner) ==
              MVC_SCORING_AWARDED);
    }
    CHECK(play(s, MVC_SCORING_EVENT_TEAM_KO, winner) == MVC_SCORING_SET_WON);
}

static void test_targets_and_winners(void)
{
    unsigned m;
    uint8_t winner;
    CHECK(mvc_scoring_target(MVC_SCORING_MODE_LOCAL) == 0u);
    CHECK(mvc_scoring_target(MVC_SCORING_MODE_FIRST_TO_2) == 2u);
    CHECK(mvc_scoring_target(MVC_SCORING_MODE_FIRST_TO_3) == 3u);
    CHECK(mvc_scoring_target(MVC_SCORING_MODE_FIRST_TO_5) == 5u);
    CHECK(mvc_scoring_target(MVC_SCORING_MODE_COUNT) == 0u);
    CHECK(!mvc_scoring_mode_valid(MVC_SCORING_MODE_COUNT));

    for (m = 0u; m < 3u; ++m) {
        for (winner = 0u; winner < 2u; ++winner) {
            mvc_scoring_state s = fresh(ft_modes[m]);
            mvc_scoring_state before;
            mvc_scoring_view v;
            mvc_scoring_result r;
            uint32_t token = 77u;
            uint8_t target = mvc_scoring_target(ft_modes[m]);

            win_set(&s, winner);
            CHECK(s.wins[winner] == target);
            CHECK(s.wins[1u - winner] == target - 1u);
            CHECK(mvc_scoring_get_view(&s, &v) == MVC_SCORING_OK);
            CHECK(v.set_winner == winner);
            CHECK(v.target == target);
            CHECK(v.actions == MVC_SCORING_ACTION_CONTINUE);

            /* The final score holds against everything except continue. */
            before = s;
            CHECK(mvc_scoring_match_begin(&s, MVC_SCORING_CONTEXT_VERSUS,
                                          &token).status ==
                  MVC_SCORING_CONTINUE_REQUIRED);
            CHECK(token == 77u);
            CHECK(mvc_scoring_request_reset(&s).status ==
                  MVC_SCORING_CONTINUE_REQUIRED);
            CHECK(mvc_scoring_request_new_set(&s, ft_modes[m]).status ==
                  MVC_SCORING_CONTINUE_REQUIRED);
            CHECK(mvc_scoring_navigate(&s, MVC_SCORING_NAV_EXIT).status ==
                  MVC_SCORING_CONTINUE_REQUIRED);
            CHECK(same(&s, &before));

            r = mvc_scoring_continue(&s);
            CHECK(r.status == MVC_SCORING_OK);
            CHECK(r.intents == (MVC_SCORING_INTENT_HIDE_SET_RESULT |
                                MVC_SCORING_INTENT_OFFER_NEW_SET |
                                MVC_SCORING_INTENT_OFFER_NAVIGATION));
            CHECK(mvc_scoring_continue(&s).status == MVC_SCORING_UNCHANGED);
            CHECK(mvc_scoring_match_begin(&s, MVC_SCORING_CONTEXT_VERSUS,
                                          &token).status ==
                  MVC_SCORING_NEW_SET_REQUIRED);
            CHECK(mvc_scoring_navigate(&s, MVC_SCORING_NAV_REMATCH).status ==
                  MVC_SCORING_NEW_SET_REQUIRED);
            CHECK(mvc_scoring_navigate(&s, MVC_SCORING_NAV_TEAM).status ==
                  MVC_SCORING_OK);
            CHECK(s.wins[winner] == target);

            /* A finished set can start a new one in another mode at once. */
            CHECK(mvc_scoring_request_new_set(&s, MVC_SCORING_MODE_LOCAL)
                      .status == MVC_SCORING_CLEARED);
            CHECK(score_is(&s, 0u, 0u));
            CHECK(s.mode == MVC_SCORING_MODE_LOCAL);
            CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, winner) ==
                  MVC_SCORING_AWARDED);
        }
    }
}

static void test_result_latch(void)
{
    static const uint8_t finals[4][2] = {
        {MVC_SCORING_EVENT_TEAM_KO, 0u},
        {MVC_SCORING_EVENT_TEAM_KO, 1u},
        {MVC_SCORING_EVENT_TIMEOUT, 0u},
        {MVC_SCORING_EVENT_TIMEOUT, 1u}};
    unsigned i;
    for (i = 0u; i < 4u; ++i) {
        mvc_scoring_state s = fresh(MVC_SCORING_MODE_FIRST_TO_3);
        mvc_scoring_state before;
        mvc_scoring_result r;
        uint8_t event = finals[i][0];
        uint8_t winner = finals[i][1];
        uint8_t other = (uint8_t)(1u - winner);
        uint32_t token = begin(&s);
        uint32_t next;
        unsigned naive = 0u;
        unsigned n;

        /* One fighter falling on each side awards nothing. */
        before = s;
        CHECK(mvc_scoring_match_report(&s, token, MVC_SCORING_EVENT_FIGHTER_KO,
                                       winner).status ==
              MVC_SCORING_NOT_FINAL);
        CHECK(mvc_scoring_match_report(&s, token, MVC_SCORING_EVENT_FIGHTER_KO,
                                       MVC_SCORING_NO_SIDE).status ==
              MVC_SCORING_NOT_FINAL);
        CHECK(same(&s, &before));

        /* Broken control: a counter without a latch must disagree. */
        for (n = 0u; n < 4u; ++n) {
            r = mvc_scoring_match_report(&s, token, event, winner);
            ++naive;
            CHECK(r.status ==
                  (n == 0u ? MVC_SCORING_AWARDED : MVC_SCORING_ALREADY_LATCHED));
            CHECK(n == 0u ? r.intents ==
                                (MVC_SCORING_INTENT_REDRAW_SCORE |
                                 MVC_SCORING_INTENT_OFFER_NAVIGATION)
                          : r.intents == 0u);
        }
        CHECK(s.wins[winner] == 1u && s.wins[other] == 0u);
        CHECK(naive != s.wins[winner]);

        /* Disagreement and teardown after the latch change nothing. */
        before = s;
        CHECK(mvc_scoring_match_report(&s, token, event, other).status ==
              MVC_SCORING_CONFLICT);
        CHECK(mvc_scoring_match_report(&s, token, MVC_SCORING_EVENT_DRAW,
                                       MVC_SCORING_NO_SIDE).status ==
              MVC_SCORING_CONFLICT);
        CHECK(mvc_scoring_match_report(&s, token, MVC_SCORING_EVENT_ABANDON,
                                       MVC_SCORING_NO_SIDE).status ==
              MVC_SCORING_ALREADY_LATCHED);
        CHECK(same(&s, &before));

        /* A late callback of the old match cannot score in the next one. */
        next = begin(&s);
        CHECK(next != token);
        before = s;
        CHECK(mvc_scoring_match_report(&s, token, event, winner).status ==
              MVC_SCORING_STALE_MATCH);
        CHECK(mvc_scoring_match_report(&s, 0u, event, winner).status ==
              MVC_SCORING_NOT_SCORED);
        CHECK(same(&s, &before));
        CHECK(mvc_scoring_match_report(&s, next, event, winner).status ==
              MVC_SCORING_AWARDED);
        CHECK(s.wins[winner] == 2u);
    }
}

static void test_draw_abandon_and_navigation(void)
{
    uint8_t nav;
    for (nav = 0u; nav < MVC_SCORING_NAV_COUNT; ++nav) {
        mvc_scoring_state s = fresh(MVC_SCORING_MODE_FIRST_TO_2);
        uint32_t token;
        CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, 1u) == MVC_SCORING_AWARDED);
        CHECK(play(&s, MVC_SCORING_EVENT_DRAW, MVC_SCORING_NO_SIDE) ==
              MVC_SCORING_NO_AWARD);
        CHECK(score_is(&s, 0u, 1u));
        CHECK(play(&s, MVC_SCORING_EVENT_ABANDON, MVC_SCORING_NO_SIDE) ==
              MVC_SCORING_NO_AWARD);
        CHECK(score_is(&s, 0u, 1u));

        /* Between matches each choice keeps the score. */
        CHECK(mvc_scoring_navigate(&s, nav).status == MVC_SCORING_OK);
        CHECK(score_is(&s, 0u, 1u));

        /* Mid-match each choice abandons. The late result is refused. */
        token = begin(&s);
        CHECK(mvc_scoring_navigate(&s, nav).status == MVC_SCORING_NO_AWARD);
        CHECK(mvc_scoring_match_report(&s, token, MVC_SCORING_EVENT_TEAM_KO,
                                       1u).status == MVC_SCORING_CONFLICT);
        CHECK(score_is(&s, 0u, 1u));
        CHECK(play(&s, MVC_SCORING_EVENT_TIMEOUT, 1u) == MVC_SCORING_SET_WON);
    }
}

static void test_reset_and_new_set(void)
{
    mvc_scoring_state s = fresh(MVC_SCORING_MODE_FIRST_TO_3);
    mvc_scoring_state before;
    mvc_scoring_result r;
    mvc_scoring_view v;
    uint32_t token;

    CHECK(mvc_scoring_request_reset(&s).status == MVC_SCORING_UNCHANGED);
    CHECK(mvc_scoring_request_new_set(&s, MVC_SCORING_MODE_FIRST_TO_5)
              .status == MVC_SCORING_CLEARED);
    CHECK(s.mode == MVC_SCORING_MODE_FIRST_TO_5);

    token = begin(&s);
    before = s;
    CHECK(mvc_scoring_request_reset(&s).status == MVC_SCORING_MATCH_ACTIVE);
    CHECK(mvc_scoring_request_new_set(&s, MVC_SCORING_MODE_LOCAL).status ==
          MVC_SCORING_MATCH_ACTIVE);
    CHECK(same(&s, &before));
    CHECK(mvc_scoring_match_report(&s, token, MVC_SCORING_EVENT_TEAM_KO, 0u)
              .status == MVC_SCORING_AWARDED);

    /* Confirm without a request does nothing. */
    before = s;
    CHECK(mvc_scoring_confirm(&s, MVC_SCORING_CONFIRM_RESET).status ==
          MVC_SCORING_UNCHANGED);
    CHECK(mvc_scoring_cancel(&s).status == MVC_SCORING_UNCHANGED);

    r = mvc_scoring_request_reset(&s);
    CHECK(r.status == MVC_SCORING_CONFIRM_REQUIRED);
    CHECK(r.intents == MVC_SCORING_INTENT_ASK_CONFIRM);
    CHECK(score_is(&s, 1u, 0u));
    CHECK(mvc_scoring_get_view(&s, &v) == MVC_SCORING_OK);
    CHECK(v.actions == (MVC_SCORING_ACTION_CONFIRM | MVC_SCORING_ACTION_CANCEL));
    CHECK(mvc_scoring_confirm(&s, MVC_SCORING_CONFIRM_NEW_SET).status ==
          MVC_SCORING_UNCHANGED);
    CHECK(score_is(&s, 1u, 0u));
    r = mvc_scoring_cancel(&s);
    CHECK(r.intents == MVC_SCORING_INTENT_HIDE_CONFIRM);
    CHECK(same(&s, &before));

    /* Changing mode mid-set would discard a score, so it asks. */
    CHECK(mvc_scoring_request_new_set(&s, MVC_SCORING_MODE_FIRST_TO_2)
              .status == MVC_SCORING_CONFIRM_REQUIRED);
    CHECK(s.mode == MVC_SCORING_MODE_FIRST_TO_5 && score_is(&s, 1u, 0u));
    CHECK(mvc_scoring_confirm(&s, MVC_SCORING_CONFIRM_NEW_SET).status ==
          MVC_SCORING_CLEARED);
    CHECK(s.mode == MVC_SCORING_MODE_FIRST_TO_2 && score_is(&s, 0u, 0u));

    /* The last result, repeated after the clear, must not leak in. */
    CHECK(mvc_scoring_match_report(&s, token, MVC_SCORING_EVENT_TEAM_KO, 0u)
              .status == MVC_SCORING_ALREADY_LATCHED);
    CHECK(score_is(&s, 0u, 0u));

    /* Starting a match withdraws a pending reset. */
    CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, 1u) == MVC_SCORING_AWARDED);
    CHECK(mvc_scoring_request_reset(&s).status ==
          MVC_SCORING_CONFIRM_REQUIRED);
    CHECK(mvc_scoring_match_begin(&s, MVC_SCORING_CONTEXT_VERSUS, &token)
              .intents == MVC_SCORING_INTENT_HIDE_CONFIRM);
    CHECK(mvc_scoring_confirm(&s, MVC_SCORING_CONFIRM_RESET).status ==
          MVC_SCORING_UNCHANGED);
    CHECK(score_is(&s, 0u, 1u));

    /* A finished set can also be reset, with confirmation, in its mode. */
    CHECK(mvc_scoring_match_report(&s, token, MVC_SCORING_EVENT_TEAM_KO, 1u)
              .status == MVC_SCORING_SET_WON);
    CHECK(mvc_scoring_continue(&s).status == MVC_SCORING_OK);
    CHECK(mvc_scoring_request_reset(&s).status ==
          MVC_SCORING_CONFIRM_REQUIRED);
    CHECK(score_is(&s, 0u, 2u));
    CHECK(mvc_scoring_confirm(&s, MVC_SCORING_CONFIRM_RESET).status ==
          MVC_SCORING_CLEARED);
    CHECK(score_is(&s, 0u, 0u) && s.mode == MVC_SCORING_MODE_FIRST_TO_2);
    CHECK(s.set_phase == MVC_SCORING_SET_OPEN);
}

static void test_context_and_serial(void)
{
    mvc_scoring_state s = fresh(MVC_SCORING_MODE_FIRST_TO_2);
    mvc_scoring_state before;
    uint32_t token = 9u;
    uint8_t context;

    for (context = MVC_SCORING_CONTEXT_ARCADE;
         context < MVC_SCORING_CONTEXT_COUNT; ++context) {
        token = 9u;
        before = s;
        CHECK(mvc_scoring_match_begin(&s, context, &token).status ==
              MVC_SCORING_NOT_SCORED);
        CHECK(token == 0u);
        CHECK(mvc_scoring_match_report(&s, token, MVC_SCORING_EVENT_TEAM_KO,
                                       0u).status == MVC_SCORING_NOT_SCORED);
        CHECK(same(&s, &before));
    }

    /* A repeated start callback keeps the live match and its token. */
    token = begin(&s);
    before = s;
    {
        uint32_t again = token;
        CHECK(mvc_scoring_match_begin(&s, MVC_SCORING_CONTEXT_VERSUS, &again)
                  .status == MVC_SCORING_MATCH_ACTIVE);
        CHECK(again == token && same(&s, &before));
    }

    s = fresh(MVC_SCORING_MODE_LOCAL);
    CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, 0u) == MVC_SCORING_AWARDED);
    s.match_serial = UINT32_MAX;
    token = begin(&s);
    CHECK(token == 1u);
    CHECK(mvc_scoring_match_report(&s, UINT32_MAX, MVC_SCORING_EVENT_TEAM_KO,
                                   0u).status == MVC_SCORING_STALE_MATCH);
}

static void test_local_mode(void)
{
    mvc_scoring_state s = fresh(MVC_SCORING_MODE_LOCAL);
    unsigned i;
    for (i = 0u; i < 12u; ++i) {
        CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, (uint8_t)(i % 3u == 0u)) ==
              MVC_SCORING_AWARDED);
        CHECK(s.set_phase == MVC_SCORING_SET_OPEN);
    }
    CHECK(score_is(&s, 8u, 4u));
    s.wins[0] = (uint16_t)(MVC_SCORING_WINS_MAX - 1u);
    CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, 0u) == MVC_SCORING_AWARDED);
    CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, 0u) == MVC_SCORING_SATURATED);
    CHECK(score_is(&s, MVC_SCORING_WINS_MAX, 4u));
    CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, 1u) == MVC_SCORING_AWARDED);
    CHECK(score_is(&s, MVC_SCORING_WINS_MAX, 5u));
}

static void expect_bad_state(mvc_scoring_state s, int line)
{
    mvc_scoring_state before = s;
    mvc_scoring_view v;
    char text[MVC_SCORING_TEXT_CAPACITY];
    uint32_t token = 5u;
    int ok = !mvc_scoring_state_valid(&s);
    ok = ok && mvc_scoring_match_begin(&s, MVC_SCORING_CONTEXT_VERSUS, &token)
                       .status == MVC_SCORING_BAD_STATE;
    ok = ok && token == 5u;
    ok = ok && mvc_scoring_match_report(&s, 1u, MVC_SCORING_EVENT_TEAM_KO, 0u)
                       .status == MVC_SCORING_BAD_STATE;
    ok = ok && mvc_scoring_navigate(&s, MVC_SCORING_NAV_REMATCH).status ==
                   MVC_SCORING_BAD_STATE;
    ok = ok && mvc_scoring_continue(&s).status == MVC_SCORING_BAD_STATE;
    ok = ok && mvc_scoring_request_new_set(&s, MVC_SCORING_MODE_LOCAL)
                       .status == MVC_SCORING_BAD_STATE;
    ok = ok && mvc_scoring_request_reset(&s).status == MVC_SCORING_BAD_STATE;
    ok = ok && mvc_scoring_confirm(&s, MVC_SCORING_CONFIRM_RESET).status ==
                   MVC_SCORING_BAD_STATE;
    ok = ok && mvc_scoring_cancel(&s).status == MVC_SCORING_BAD_STATE;
    ok = ok && mvc_scoring_get_view(&s, &v) == MVC_SCORING_BAD_STATE;
    ok = ok && mvc_scoring_format(&s, text, sizeof text) == 0u;
    ok = ok && same(&s, &before);
    check_at(ok, "corrupt state refused unchanged", line);
}

static void test_bad_inputs(void)
{
    static const uint8_t bad_reports[10][2] = {
        {MVC_SCORING_EVENT_NONE, 0u},
        {MVC_SCORING_EVENT_COUNT, 0u},
        {MVC_SCORING_EVENT_TEAM_KO, 2u},
        {MVC_SCORING_EVENT_TEAM_KO, 0xffu},
        {MVC_SCORING_EVENT_TIMEOUT, 0xffu},
        {MVC_SCORING_EVENT_DRAW, 0u},
        {MVC_SCORING_EVENT_DRAW, 1u},
        {MVC_SCORING_EVENT_ABANDON, 0u},
        {MVC_SCORING_EVENT_FIGHTER_KO, 2u},
        {0xffu, 0xffu}};
    mvc_scoring_state s;
    mvc_scoring_state before;
    mvc_scoring_state bad;
    mvc_scoring_view v;
    uint32_t token;
    unsigned i;

    memset(&s, 0x5a, sizeof s);
    before = s;
    CHECK(mvc_scoring_init(NULL, MVC_SCORING_MODE_LOCAL).status ==
          MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_init(&s, MVC_SCORING_MODE_COUNT).status ==
          MVC_SCORING_BAD_ARGUMENT);
    CHECK(same(&s, &before));

    s = fresh(MVC_SCORING_MODE_FIRST_TO_2);
    token = begin(&s);
    before = s;
    for (i = 0u; i < 10u; ++i) {
        CHECK(mvc_scoring_match_report(&s, token, bad_reports[i][0],
                                       bad_reports[i][1]).status ==
              MVC_SCORING_BAD_ARGUMENT);
    }
    CHECK(mvc_scoring_match_begin(&s, MVC_SCORING_CONTEXT_COUNT, &token)
              .status == MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_match_begin(&s, MVC_SCORING_CONTEXT_VERSUS, NULL)
              .status == MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_navigate(&s, MVC_SCORING_NAV_COUNT).status ==
          MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_request_new_set(&s, MVC_SCORING_MODE_COUNT).status ==
          MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_confirm(&s, MVC_SCORING_CONFIRM_NONE).status ==
          MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_confirm(&s, 3u).status == MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_get_view(&s, NULL) == MVC_SCORING_BAD_ARGUMENT);
    CHECK(same(&s, &before));

    CHECK(!mvc_scoring_state_valid(NULL));
    CHECK(mvc_scoring_match_begin(NULL, 0u, &token).status ==
          MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_match_report(NULL, 1u, MVC_SCORING_EVENT_TEAM_KO, 0u)
              .status == MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_navigate(NULL, 0u).status == MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_continue(NULL).status == MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_request_new_set(NULL, 0u).status ==
          MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_request_reset(NULL).status == MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_confirm(NULL, MVC_SCORING_CONFIRM_RESET).status ==
          MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_cancel(NULL).status == MVC_SCORING_BAD_ARGUMENT);
    CHECK(mvc_scoring_get_view(NULL, &v) == MVC_SCORING_BAD_ARGUMENT);

    memset(&bad, 0, sizeof bad);
    expect_bad_state(bad, __LINE__);
    bad = before; bad.tag = 0u;
    expect_bad_state(bad, __LINE__);
    bad = before; bad.mode = MVC_SCORING_MODE_COUNT;
    expect_bad_state(bad, __LINE__);
    bad = before; bad.wins[1] = 2u; /* open set already at target */
    expect_bad_state(bad, __LINE__);
    bad = before; bad.set_phase = MVC_SCORING_SET_SHOWING;
    expect_bad_state(bad, __LINE__);
    bad = before; bad.set_phase = 3u;
    expect_bad_state(bad, __LINE__);
    bad = before; bad.match_phase = 3u;
    expect_bad_state(bad, __LINE__);
    bad = before; bad.match_phase = MVC_SCORING_MATCH_LATCHED;
    expect_bad_state(bad, __LINE__);
    bad = before; bad.match_serial = 0u;
    expect_bad_state(bad, __LINE__);
    bad = before; bad.latched_winner = 0u;
    expect_bad_state(bad, __LINE__);
    bad = before; bad.pending = MVC_SCORING_CONFIRM_RESET;
    expect_bad_state(bad, __LINE__);
    bad = before; bad.pending_mode = 1u;
    expect_bad_state(bad, __LINE__);
    bad = before; bad.reserved[2] = 1u;
    expect_bad_state(bad, __LINE__);

    /* The real state still works after every refusal. */
    CHECK(mvc_scoring_match_report(&s, token, MVC_SCORING_EVENT_TEAM_KO, 0u)
              .status == MVC_SCORING_AWARDED);
    CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, 0u) == MVC_SCORING_SET_WON);

    /* A shown set whose last match names the loser is corrupt. */
    bad = s; bad.latched_winner = 1u;
    expect_bad_state(bad, __LINE__);
    bad = s; bad.pending = MVC_SCORING_CONFIRM_RESET;
    expect_bad_state(bad, __LINE__);
}

static void test_format(void)
{
    mvc_scoring_state s = fresh(MVC_SCORING_MODE_FIRST_TO_3);
    char text[MVC_SCORING_TEXT_CAPACITY];
    char guarded[24];
    size_t length;

    CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, 1u) == MVC_SCORING_AWARDED);
    length = mvc_scoring_format(&s, text, sizeof text);
    CHECK(strcmp(text, "P1 0 - 1 P2 FIRST TO 3") == 0);
    CHECK(length == strlen(text) && length == 22u);

    /* Exact fit passes, one byte less writes only the terminator. */
    memset(guarded, '#', sizeof guarded);
    CHECK(mvc_scoring_format(&s, guarded, 23u) == 22u);
    CHECK(guarded[22] == '\0' && guarded[23] == '#');
    memset(guarded, '#', sizeof guarded);
    CHECK(mvc_scoring_format(&s, guarded, 22u) == 0u);
    CHECK(guarded[0] == '\0' && guarded[1] == '#');
    memset(guarded, '#', sizeof guarded);
    CHECK(mvc_scoring_format(&s, guarded, 0u) == 0u && guarded[0] == '#');
    CHECK(mvc_scoring_format(&s, NULL, 10u) == 0u);

    CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, 1u) == MVC_SCORING_AWARDED);
    CHECK(play(&s, MVC_SCORING_EVENT_TEAM_KO, 1u) == MVC_SCORING_SET_WON);
    (void)mvc_scoring_format(&s, text, sizeof text);
    CHECK(strcmp(text, "P2 WINS 0 - 3 FIRST TO 3") == 0);

    s = fresh(MVC_SCORING_MODE_LOCAL);
    s.wins[0] = MVC_SCORING_WINS_MAX;
    s.wins[1] = MVC_SCORING_WINS_MAX;
    CHECK(mvc_scoring_format(&s, text, sizeof text) == 25u);
    CHECK(strcmp(text, "P1 65535 - 65535 P2 LOCAL") == 0);
}

/* Deterministic random commands. The shadow score moves only on statuses that
 * promise a change, and refusals must leave every byte alone. */
static void test_random_sequences(void)
{
    mvc_scoring_state s = fresh(MVC_SCORING_MODE_FIRST_TO_2);
    uint32_t random = 0x12345678u;
    uint32_t token = 0u;
    uint32_t last_awarded = 0u;
    unsigned shadow[2] = {0u, 0u};
    unsigned awards = 0u;
    unsigned sets = 0u;
    unsigned step;

    for (step = 0u; step < 50000u; ++step) {
        mvc_scoring_state before = s;
        mvc_scoring_result r;
        unsigned op;
        uint8_t a;
        uint8_t winner = MVC_SCORING_NO_SIDE;

        random = random * 1664525u + 1013904223u;
        op = (unsigned)((random >> 16) % 12u);
        a = (uint8_t)((random >> 24) & 3u);
        switch (op) {
        case 0: case 1: case 2:
            r = mvc_scoring_match_begin(&s, MVC_SCORING_CONTEXT_VERSUS, &token);
            break;
        case 3: case 4: case 5: case 6: {
            uint8_t event = (uint8_t)(MVC_SCORING_EVENT_FIGHTER_KO + a);
            if (event <= MVC_SCORING_EVENT_TIMEOUT) {
                winner = (uint8_t)((random >> 28) & 1u);
            }
            r = mvc_scoring_match_report(&s, token, event, winner);
            break;
        }
        case 7: r = mvc_scoring_continue(&s); break;
        case 8: r = mvc_scoring_request_new_set(&s, a); break;
        case 9: r = mvc_scoring_request_reset(&s); break;
        case 10:
            r = mvc_scoring_confirm(&s, (uint8_t)(1u + (a & 1u)));
            break;
        default:
            r = a == 0u ? mvc_scoring_navigate(&s, (uint8_t)(random >> 30))
                        : mvc_scoring_cancel(&s);
            break;
        }

        if (r.status == MVC_SCORING_AWARDED || r.status == MVC_SCORING_SET_WON) {
            CHECK(winner < 2u);
            if (winner < 2u) {
                ++shadow[winner];
            }
            CHECK(token != last_awarded);
            last_awarded = token;
            ++awards;
            sets += r.status == MVC_SCORING_SET_WON ? 1u : 0u;
        } else if (r.status == MVC_SCORING_CLEARED) {
            shadow[0] = 0u;
            shadow[1] = 0u;
        }
        if (r.status >= MVC_SCORING_ALREADY_LATCHED) {
            CHECK(same(&s, &before));
        }
        CHECK(r.status < MVC_SCORING_BAD_ARGUMENT);
        CHECK(mvc_scoring_state_valid(&s));
        CHECK(score_is(&s, shadow[0], shadow[1]));
    }
    /* Guard against a run that never exercises the rules. */
    CHECK(awards > 100u);
    CHECK(sets > 10u);
}

static mvc_scoring_verdict translate(uint8_t scope, uint8_t cause,
                                     uint8_t outcome)
{
    mvc_scoring_observation seen;
    seen.scope = scope;
    seen.cause = cause;
    seen.outcome = outcome;
    return mvc_scoring_translate(&seen);
}

/* The documented caller: report only on OK. */
static uint8_t observe(mvc_scoring_state *s, uint32_t token, uint8_t scope,
                       uint8_t cause, uint8_t outcome)
{
    mvc_scoring_verdict v = translate(scope, cause, outcome);
    if (v.status != MVC_SCORING_OK) {
        return v.status;
    }
    return mvc_scoring_match_report(s, token, v.event, v.winner).status;
}

static void test_translate_table(void)
{
    /* cause, outcome, event, winner: every accepted whole-match verdict */
    static const uint8_t accepted[7][4] = {
        {MVC_SCORING_CAUSE_KO, MVC_SCORING_OUTCOME_P1,
         MVC_SCORING_EVENT_TEAM_KO, 0u},
        {MVC_SCORING_CAUSE_KO, MVC_SCORING_OUTCOME_P2,
         MVC_SCORING_EVENT_TEAM_KO, 1u},
        {MVC_SCORING_CAUSE_KO, MVC_SCORING_OUTCOME_DRAW,
         MVC_SCORING_EVENT_DRAW, MVC_SCORING_NO_SIDE},
        {MVC_SCORING_CAUSE_TIMEOUT, MVC_SCORING_OUTCOME_P1,
         MVC_SCORING_EVENT_TIMEOUT, 0u},
        {MVC_SCORING_CAUSE_TIMEOUT, MVC_SCORING_OUTCOME_P2,
         MVC_SCORING_EVENT_TIMEOUT, 1u},
        {MVC_SCORING_CAUSE_TIMEOUT, MVC_SCORING_OUTCOME_DRAW,
         MVC_SCORING_EVENT_DRAW, MVC_SCORING_NO_SIDE},
        {MVC_SCORING_CAUSE_ABANDON, MVC_SCORING_OUTCOME_UNKNOWN,
         MVC_SCORING_EVENT_ABANDON, MVC_SCORING_NO_SIDE}};
    mvc_scoring_state s = fresh(MVC_SCORING_MODE_FIRST_TO_2);
    mvc_scoring_state before;
    mvc_scoring_verdict v;
    uint32_t token = begin(&s);
    uint8_t scope;
    uint8_t cause;
    uint8_t outcome;
    unsigned i;

    /* One past each range included. Every refusal must also fail closed if
     * the caller ignores its status and reports the pair anyway. */
    before = s;
    for (scope = 0u; scope <= MVC_SCORING_SCOPE_COUNT; ++scope) {
        for (cause = 0u; cause <= MVC_SCORING_CAUSE_COUNT; ++cause) {
            for (outcome = 0u; outcome <= MVC_SCORING_OUTCOME_COUNT;
                 ++outcome) {
                uint8_t status = MVC_SCORING_NOT_FINAL;
                uint8_t event = MVC_SCORING_EVENT_NONE;
                uint8_t winner = MVC_SCORING_NO_SIDE;

                if (scope == MVC_SCORING_SCOPE_COUNT ||
                    cause == MVC_SCORING_CAUSE_COUNT ||
                    outcome == MVC_SCORING_OUTCOME_COUNT ||
                    (scope == MVC_SCORING_SCOPE_MATCH &&
                     cause == MVC_SCORING_CAUSE_ABANDON &&
                     outcome != MVC_SCORING_OUTCOME_UNKNOWN)) {
                    status = MVC_SCORING_BAD_ARGUMENT;
                }
                for (i = 0u; i < 7u; ++i) {
                    if (scope == MVC_SCORING_SCOPE_MATCH &&
                        cause == accepted[i][0] && outcome == accepted[i][1]) {
                        status = MVC_SCORING_OK;
                        event = accepted[i][2];
                        winner = accepted[i][3];
                    }
                }
                v = translate(scope, cause, outcome);
                CHECK(v.status == status);
                CHECK(v.event == event && v.winner == winner);
                if (status != MVC_SCORING_OK) {
                    CHECK(mvc_scoring_match_report(&s, token, v.event,
                                                   v.winner).status ==
                          MVC_SCORING_BAD_ARGUMENT);
                    CHECK(same(&s, &before));
                }
            }
        }
    }
    v = mvc_scoring_translate(NULL);
    CHECK(v.status == MVC_SCORING_BAD_ARGUMENT);
    CHECK(v.event == MVC_SCORING_EVENT_NONE && v.winner == MVC_SCORING_NO_SIDE);

    /* Arcade and practice hold token 0. */
    CHECK(observe(&s, 0u, MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_KO,
                  MVC_SCORING_OUTCOME_P1) == MVC_SCORING_NOT_SCORED);
    CHECK(same(&s, &before));

    /* Broken control: a fighter KO taken for a team KO latches the wrong
     * winner and loses the real verdict. The adapter keeps it scorable. */
    CHECK(mvc_scoring_match_report(&before, token, MVC_SCORING_EVENT_TEAM_KO,
                                   0u).status == MVC_SCORING_AWARDED);
    CHECK(observe(&before, token, MVC_SCORING_SCOPE_MATCH,
                  MVC_SCORING_CAUSE_KO, MVC_SCORING_OUTCOME_P2) ==
          MVC_SCORING_CONFLICT);
    CHECK(score_is(&before, 1u, 0u));
    CHECK(observe(&s, token, MVC_SCORING_SCOPE_FIGHTER, MVC_SCORING_CAUSE_KO,
                  MVC_SCORING_OUTCOME_P1) == MVC_SCORING_NOT_FINAL);
    CHECK(observe(&s, token, MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_KO,
                  MVC_SCORING_OUTCOME_P2) == MVC_SCORING_AWARDED);
    CHECK(score_is(&s, 0u, 1u));
}

/* One match as the game might narrate it. Returns its token. */
static uint32_t play_observed(mvc_scoring_state *s, uint32_t old,
                              uint8_t cause, uint8_t outcome, uint8_t expected)
{
    uint32_t token = begin(s);
    mvc_scoring_state before = *s;
    uint8_t other = (uint8_t)(outcome == MVC_SCORING_OUTCOME_P1
                                  ? MVC_SCORING_OUTCOME_P2
                                  : MVC_SCORING_OUTCOME_P1);
    uint8_t seen;

    /* The previous match's verdict arrives late. */
    CHECK(observe(s, old, MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_KO,
                  other) ==
          (old == 0u ? MVC_SCORING_NOT_SCORED : MVC_SCORING_STALE_MATCH));
    /* Fighters fall on either side or together, then a transition. */
    for (seen = 0u; seen < MVC_SCORING_OUTCOME_COUNT; ++seen) {
        CHECK(observe(s, token, MVC_SCORING_SCOPE_FIGHTER,
                      MVC_SCORING_CAUSE_KO, seen) == MVC_SCORING_NOT_FINAL);
        CHECK(observe(s, token, MVC_SCORING_SCOPE_ROUND,
                      MVC_SCORING_CAUSE_TIMEOUT, seen) ==
              MVC_SCORING_NOT_FINAL);
    }
    /* Over, but the game has not named an outcome yet. */
    CHECK(observe(s, token, MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_TIMEOUT,
                  MVC_SCORING_OUTCOME_UNKNOWN) == MVC_SCORING_NOT_FINAL);
    CHECK(same(s, &before));

    CHECK(observe(s, token, MVC_SCORING_SCOPE_MATCH, cause, outcome) ==
          expected);
    before = *s;
    CHECK(observe(s, token, MVC_SCORING_SCOPE_MATCH, cause, outcome) ==
          MVC_SCORING_ALREADY_LATCHED);
    CHECK(observe(s, token, MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_ABANDON,
                  MVC_SCORING_OUTCOME_UNKNOWN) == MVC_SCORING_ALREADY_LATCHED);
    CHECK(observe(s, token, MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_KO,
                  other) == MVC_SCORING_CONFLICT);
    CHECK(same(s, &before));
    return token;
}

/* Two sets back to back for each target and winner. The loser finishes one
 * short, with a draw and an abandoned match before every decisive one. */
static void test_translate_sets(void)
{
    unsigned m;
    uint8_t winner;
    for (m = 0u; m < 3u; ++m) {
        for (winner = 0u; winner < 2u; ++winner) {
            mvc_scoring_state s = fresh(ft_modes[m]);
            unsigned target = mvc_scoring_target(ft_modes[m]);
            unsigned last = 2u * target - 2u;
            uint32_t old = 0u;
            unsigned set;
            unsigned i;

            for (set = 0u; set < 2u; ++set) {
                unsigned wins[2] = {0u, 0u};
                uint8_t cause = MVC_SCORING_CAUSE_KO;
                uint8_t outcome = MVC_SCORING_OUTCOME_UNKNOWN;

                for (i = 0u; i <= last; ++i) {
                    unsigned side = (i == last || (i & 1u) != 0u)
                                        ? winner
                                        : 1u - winner;
                    cause = (uint8_t)(((i / 2u + set) & 1u) != 0u
                                          ? MVC_SCORING_CAUSE_TIMEOUT
                                          : MVC_SCORING_CAUSE_KO);
                    outcome = (uint8_t)(side == 0u ? MVC_SCORING_OUTCOME_P1
                                                   : MVC_SCORING_OUTCOME_P2);
                    old = play_observed(&s, old, cause,
                                        MVC_SCORING_OUTCOME_DRAW,
                                        MVC_SCORING_NO_AWARD);
                    old = play_observed(&s, old, MVC_SCORING_CAUSE_ABANDON,
                                        MVC_SCORING_OUTCOME_UNKNOWN,
                                        MVC_SCORING_NO_AWARD);
                    CHECK(score_is(&s, wins[0], wins[1]));
                    old = play_observed(&s, old, cause, outcome,
                                        (uint8_t)(i == last
                                                      ? MVC_SCORING_SET_WON
                                                      : MVC_SCORING_AWARDED));
                    ++wins[side];
                    CHECK(score_is(&s, wins[0], wins[1]));
                }
                CHECK(s.wins[winner] == target);
                CHECK(s.wins[1u - winner] == target - 1u);
                CHECK(mvc_scoring_continue(&s).status == MVC_SCORING_OK);
                CHECK(mvc_scoring_request_new_set(&s, ft_modes[m]).status ==
                      MVC_SCORING_CLEARED);
                /* The winning verdict repeats after the new set opened. */
                CHECK(observe(&s, old, MVC_SCORING_SCOPE_MATCH, cause,
                              outcome) == MVC_SCORING_ALREADY_LATCHED);
                CHECK(score_is(&s, 0u, 0u));
            }
        }
    }
}

/* Combined flows. 'want' is the whole expected view, kept by the test and
 * never read back from the module. Every step checks it. */
enum {
    FLOW_IDLE_ZERO = MVC_SCORING_ACTION_NAVIGATE | MVC_SCORING_ACTION_NEW_SET |
                     MVC_SCORING_ACTION_BEGIN,
    FLOW_IDLE_SCORED = (unsigned)FLOW_IDLE_ZERO | (unsigned)MVC_SCORING_ACTION_RESET,
    FLOW_FINISHED = MVC_SCORING_ACTION_NAVIGATE | MVC_SCORING_ACTION_NEW_SET |
                    MVC_SCORING_ACTION_RESET,
    FLOW_OFFER = MVC_SCORING_INTENT_REDRAW_SCORE |
                 MVC_SCORING_INTENT_OFFER_NAVIGATION
};

static const uint8_t side_outcome[2] = {MVC_SCORING_OUTCOME_P1,
                                        MVC_SCORING_OUTCOME_P2};

static void flow_check(const mvc_scoring_state *s, const mvc_scoring_view *want,
                       mvc_scoring_result r, unsigned status, unsigned intents,
                       int line)
{
    mvc_scoring_view v;
    memset(&v, 0xa5, sizeof v);
    check_at(r.status == status, "flow status", line);
    check_at(r.intents == intents, "flow intents", line);
    check_at(mvc_scoring_get_view(s, &v) == MVC_SCORING_OK, "flow view valid",
             line);
    check_at(score_is(s, want->wins[0], want->wins[1]) &&
                 v.wins[0] == want->wins[0] && v.wins[1] == want->wins[1],
             "flow score", line);
    check_at(v.mode == want->mode && v.target == want->target &&
                 v.set_phase == want->set_phase &&
                 v.set_winner == want->set_winner,
             "flow set view", line);
    check_at(v.last_event == want->last_event &&
                 v.last_winner == want->last_winner,
             "flow last result", line);
    check_at(v.pending == want->pending &&
                 v.pending_mode == want->pending_mode &&
                 v.actions == want->actions,
             "flow actions", line);
}

/* Translate, then report only on OK. Partial and refused events must leave
 * every byte alone. */
static void flow_report(mvc_scoring_state *s, const mvc_scoring_view *want,
                        uint32_t token, uint8_t scope, uint8_t cause,
                        uint8_t outcome, unsigned status, unsigned intents,
                        int line)
{
    mvc_scoring_state before = *s;
    mvc_scoring_verdict v = translate(scope, cause, outcome);
    mvc_scoring_result r;
    r.status = v.status;
    r.intents = 0u;
    if (v.status == MVC_SCORING_OK) {
        r = mvc_scoring_match_report(s, token, v.event, v.winner);
    }
    flow_check(s, want, r, status, intents, line);
    if (status == MVC_SCORING_NOT_FINAL ||
        status >= MVC_SCORING_ALREADY_LATCHED) {
        check_at(same(s, &before), "flow refusal unchanged", line);
    }
}

static uint32_t flow_begin(mvc_scoring_state *s, mvc_scoring_view *want,
                           int line)
{
    uint32_t token = 0u;
    mvc_scoring_result r =
        mvc_scoring_match_begin(s, MVC_SCORING_CONTEXT_VERSUS, &token);
    want->last_event = MVC_SCORING_EVENT_NONE;
    want->last_winner = MVC_SCORING_NO_SIDE;
    want->actions = MVC_SCORING_ACTION_NAVIGATE;
    flow_check(s, want, r, MVC_SCORING_OK, 0u, line);
    check_at(token != 0u, "flow token", line);
    return token;
}

/* Begin is refused and the caller's token survives. */
static void flow_no_begin(mvc_scoring_state *s, const mvc_scoring_view *want,
                          unsigned status, unsigned intents, int line)
{
    uint32_t token = 77u;
    mvc_scoring_result r =
        mvc_scoring_match_begin(s, MVC_SCORING_CONTEXT_VERSUS, &token);
    flow_check(s, want, r, status, intents, line);
    check_at(token == 77u, "flow token kept", line);
}

/* Every kind of final verdict for a match that is no longer current. */
static void flow_stale(mvc_scoring_state *s, const mvc_scoring_view *want,
                       uint32_t token, int line)
{
    uint8_t outcome;
    for (outcome = MVC_SCORING_OUTCOME_P1; outcome < MVC_SCORING_OUTCOME_COUNT;
         ++outcome) {
        flow_report(s, want, token, MVC_SCORING_SCOPE_MATCH,
                    MVC_SCORING_CAUSE_TIMEOUT, outcome, MVC_SCORING_STALE_MATCH,
                    0u, line);
    }
    flow_report(s, want, token, MVC_SCORING_SCOPE_MATCH,
                MVC_SCORING_CAUSE_ABANDON, MVC_SCORING_OUTCOME_UNKNOWN,
                MVC_SCORING_STALE_MATCH, 0u, line);
}

/* Late callbacks for the current match, already won by 'side' on 'cause'. */
static void flow_repeat(mvc_scoring_state *s, const mvc_scoring_view *want,
                        uint32_t token, uint8_t cause, uint8_t side, int line)
{
    uint8_t other_cause = (uint8_t)(cause == MVC_SCORING_CAUSE_KO
                                        ? MVC_SCORING_CAUSE_TIMEOUT
                                        : MVC_SCORING_CAUSE_KO);
    flow_report(s, want, token, MVC_SCORING_SCOPE_MATCH, cause,
                side_outcome[side], MVC_SCORING_ALREADY_LATCHED, 0u, line);
    flow_report(s, want, token, MVC_SCORING_SCOPE_MATCH, other_cause,
                side_outcome[side], MVC_SCORING_CONFLICT, 0u, line);
    flow_report(s, want, token, MVC_SCORING_SCOPE_MATCH, cause,
                side_outcome[1u - side], MVC_SCORING_CONFLICT, 0u, line);
    flow_report(s, want, token, MVC_SCORING_SCOPE_MATCH, cause,
                MVC_SCORING_OUTCOME_DRAW, MVC_SCORING_CONFLICT, 0u, line);
    flow_report(s, want, token, MVC_SCORING_SCOPE_MATCH,
                MVC_SCORING_CAUSE_ABANDON, MVC_SCORING_OUTCOME_UNKNOWN,
                MVC_SCORING_ALREADY_LATCHED, 0u, line);
    flow_report(s, want, token, MVC_SCORING_SCOPE_FIGHTER, MVC_SCORING_CAUSE_KO,
                side_outcome[side], MVC_SCORING_NOT_FINAL, 0u, line);
}

/* The other side scores a fighter KO first, then 'side' takes the match. */
static void flow_win(mvc_scoring_state *s, mvc_scoring_view *want,
                     uint32_t token, uint8_t cause, uint8_t side, int line)
{
    unsigned status = MVC_SCORING_AWARDED;
    unsigned intents = FLOW_OFFER;

    flow_report(s, want, token, MVC_SCORING_SCOPE_FIGHTER, MVC_SCORING_CAUSE_KO,
                side_outcome[1u - side], MVC_SCORING_NOT_FINAL, 0u, line);
    ++want->wins[side];
    want->last_event = (uint8_t)(cause == MVC_SCORING_CAUSE_KO
                                     ? MVC_SCORING_EVENT_TEAM_KO
                                     : MVC_SCORING_EVENT_TIMEOUT);
    want->last_winner = side;
    want->actions = FLOW_IDLE_SCORED;
    if (want->wins[side] == want->target) {
        want->set_phase = MVC_SCORING_SET_SHOWING;
        want->set_winner = side;
        want->actions = MVC_SCORING_ACTION_CONTINUE;
        status = MVC_SCORING_SET_WON;
        intents = MVC_SCORING_INTENT_REDRAW_SCORE |
                  MVC_SCORING_INTENT_SHOW_SET_RESULT;
    }
    flow_report(s, want, token, MVC_SCORING_SCOPE_MATCH, cause,
                side_outcome[side], status, intents, line);
    flow_repeat(s, want, token, cause, side, line);
}

static void run_flow(uint8_t mode, uint8_t target, uint8_t winner,
                     uint8_t cause)
{
    mvc_scoring_state s = fresh(mode);
    mvc_scoring_view want;
    uint8_t loser = (uint8_t)(1u - winner);
    uint8_t side = loser;
    uint32_t token;
    uint32_t old;
    uint32_t left;

    memset(&want, 0, sizeof want);
    want.mode = mode;
    want.target = target;
    want.set_winner = MVC_SCORING_NO_SIDE;

    /* Fighter KO, then a draw by 'cause'. The other draw cause is the same
     * event, so it repeats. A winner named later does not stand. */
    token = flow_begin(&s, &want, __LINE__);
    flow_report(&s, &want, token, MVC_SCORING_SCOPE_FIGHTER,
                MVC_SCORING_CAUSE_KO, side_outcome[winner],
                MVC_SCORING_NOT_FINAL, 0u, __LINE__);
    want.last_event = MVC_SCORING_EVENT_DRAW;
    want.actions = FLOW_IDLE_ZERO;
    flow_report(&s, &want, token, MVC_SCORING_SCOPE_MATCH, cause,
                MVC_SCORING_OUTCOME_DRAW, MVC_SCORING_NO_AWARD, FLOW_OFFER,
                __LINE__);
    flow_report(&s, &want, token, MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_KO,
                MVC_SCORING_OUTCOME_DRAW, MVC_SCORING_ALREADY_LATCHED, 0u,
                __LINE__);
    flow_report(&s, &want, token, MVC_SCORING_SCOPE_MATCH,
                MVC_SCORING_CAUSE_TIMEOUT, MVC_SCORING_OUTCOME_DRAW,
                MVC_SCORING_ALREADY_LATCHED, 0u, __LINE__);
    flow_report(&s, &want, token, MVC_SCORING_SCOPE_MATCH, MVC_SCORING_CAUSE_KO,
                side_outcome[winner], MVC_SCORING_CONFLICT, 0u, __LINE__);
    flow_check(&s, &want, mvc_scoring_navigate(&s, MVC_SCORING_NAV_REMATCH),
               MVC_SCORING_OK, 0u, __LINE__);

    /* The eventual loser takes a timeout after losing a fighter. */
    old = token;
    token = flow_begin(&s, &want, __LINE__);
    flow_stale(&s, &want, old, __LINE__);
    flow_win(&s, &want, token, MVC_SCORING_CAUSE_TIMEOUT, loser, __LINE__);
    flow_check(&s, &want, mvc_scoring_navigate(&s, MVC_SCORING_NAV_REMATCH),
               MVC_SCORING_OK, 0u, __LINE__);

    /* Change Team out of a live match, one fighter down. */
    old = token;
    left = flow_begin(&s, &want, __LINE__);
    flow_report(&s, &want, left, MVC_SCORING_SCOPE_FIGHTER,
                MVC_SCORING_CAUSE_KO, side_outcome[winner],
                MVC_SCORING_NOT_FINAL, 0u, __LINE__);
    want.last_event = MVC_SCORING_EVENT_ABANDON;
    want.actions = FLOW_IDLE_SCORED;
    flow_check(&s, &want, mvc_scoring_navigate(&s, MVC_SCORING_NAV_TEAM),
               MVC_SCORING_NO_AWARD, 0u, __LINE__);
    /* Its verdicts arrive before the next match begins. */
    flow_report(&s, &want, left, MVC_SCORING_SCOPE_MATCH, cause,
                side_outcome[winner], MVC_SCORING_CONFLICT, 0u, __LINE__);
    flow_report(&s, &want, left, MVC_SCORING_SCOPE_MATCH, cause,
                MVC_SCORING_OUTCOME_DRAW, MVC_SCORING_CONFLICT, 0u, __LINE__);
    flow_report(&s, &want, left, MVC_SCORING_SCOPE_MATCH,
                MVC_SCORING_CAUSE_ABANDON, MVC_SCORING_OUTCOME_UNKNOWN,
                MVC_SCORING_ALREADY_LATCHED, 0u, __LINE__);
    flow_stale(&s, &want, old, __LINE__);

    /* Rematch to the final score, loser one short. The abandoned match keeps
     * reporting after each later match begins and after it ends. */
    old = left;
    while (want.set_phase == MVC_SCORING_SET_OPEN) {
        side = winner;
        if (want.wins[loser] <= want.wins[winner] &&
            want.wins[loser] + 1u < target) {
            side = loser;
        }
        cause = (uint8_t)(cause == MVC_SCORING_CAUSE_KO
                              ? MVC_SCORING_CAUSE_TIMEOUT
                              : MVC_SCORING_CAUSE_KO);
        token = flow_begin(&s, &want, __LINE__);
        flow_stale(&s, &want, left, __LINE__);
        flow_stale(&s, &want, old, __LINE__);
        flow_win(&s, &want, token, cause, side, __LINE__);
        flow_stale(&s, &want, left, __LINE__);
        if (want.set_phase == MVC_SCORING_SET_OPEN) {
            old = token;
            flow_check(&s, &want,
                       mvc_scoring_navigate(&s, MVC_SCORING_NAV_REMATCH),
                       MVC_SCORING_OK, 0u, __LINE__);
        }
    }
    CHECK(side == winner);
    CHECK(want.wins[winner] == target && want.wins[loser] + 1u == target);

    /* Final display: flow_win already repeated its own verdicts. */
    flow_stale(&s, &want, old, __LINE__);
    flow_no_begin(&s, &want, MVC_SCORING_CONTINUE_REQUIRED, 0u, __LINE__);
    flow_check(&s, &want, mvc_scoring_navigate(&s, MVC_SCORING_NAV_REMATCH),
               MVC_SCORING_CONTINUE_REQUIRED, 0u, __LINE__);
    flow_check(&s, &want, mvc_scoring_navigate(&s, MVC_SCORING_NAV_TEAM),
               MVC_SCORING_CONTINUE_REQUIRED, 0u, __LINE__);

    /* Continue keeps the final score. Change Team does not unlock play. */
    want.set_phase = MVC_SCORING_SET_FINISHED;
    want.actions = FLOW_FINISHED;
    flow_check(&s, &want, mvc_scoring_continue(&s), MVC_SCORING_OK,
               MVC_SCORING_INTENT_HIDE_SET_RESULT |
                   MVC_SCORING_INTENT_OFFER_NEW_SET |
                   MVC_SCORING_INTENT_OFFER_NAVIGATION,
               __LINE__);
    flow_repeat(&s, &want, token, cause, winner, __LINE__);
    flow_stale(&s, &want, left, __LINE__);
    flow_stale(&s, &want, old, __LINE__);
    flow_check(&s, &want, mvc_scoring_navigate(&s, MVC_SCORING_NAV_REMATCH),
               MVC_SCORING_NEW_SET_REQUIRED, MVC_SCORING_INTENT_OFFER_NEW_SET,
               __LINE__);
    flow_check(&s, &want, mvc_scoring_navigate(&s, MVC_SCORING_NAV_TEAM),
               MVC_SCORING_OK, 0u, __LINE__);
    flow_no_begin(&s, &want, MVC_SCORING_NEW_SET_REQUIRED,
                  MVC_SCORING_INTENT_OFFER_NEW_SET, __LINE__);

    /* New Set clears the score and keeps the last match latched. */
    want.wins[0] = 0u;
    want.wins[1] = 0u;
    want.set_phase = MVC_SCORING_SET_OPEN;
    want.set_winner = MVC_SCORING_NO_SIDE;
    want.actions = FLOW_IDLE_ZERO;
    flow_check(&s, &want, mvc_scoring_request_new_set(&s, mode),
               MVC_SCORING_CLEARED, FLOW_OFFER, __LINE__);
    flow_repeat(&s, &want, token, cause, winner, __LINE__);
    flow_stale(&s, &want, left, __LINE__);
    flow_stale(&s, &want, old, __LINE__);

    /* Old verdicts cannot touch the new set's first match or its result. */
    old = token;
    token = flow_begin(&s, &want, __LINE__);
    flow_stale(&s, &want, old, __LINE__);
    flow_stale(&s, &want, left, __LINE__);
    flow_win(&s, &want, token, cause, winner, __LINE__);
    flow_stale(&s, &want, old, __LINE__);
    flow_stale(&s, &want, left, __LINE__);
}

static void test_combined_flows(void)
{
    static const uint8_t targets[3] = {2u, 3u, 5u};
    unsigned m;
    uint8_t winner;
    for (m = 0u; m < 3u; ++m) {
        for (winner = 0u; winner < 2u; ++winner) {
            run_flow(ft_modes[m], targets[m], winner, MVC_SCORING_CAUSE_KO);
            run_flow(ft_modes[m], targets[m], winner,
                     MVC_SCORING_CAUSE_TIMEOUT);
        }
    }
}

int main(void)
{
    CHECK(sizeof(mvc_scoring_state) <= 32u);
    test_targets_and_winners();
    test_result_latch();
    test_draw_abandon_and_navigation();
    test_reset_and_new_set();
    test_context_and_serial();
    test_local_mode();
    test_bad_inputs();
    test_format();
    test_random_sequences();
    test_translate_table();
    test_translate_sets();
    test_combined_flows();
    printf("home_scoring: %u checks, %u failures, state %u bytes\n", checks,
           failures, (unsigned)sizeof(mvc_scoring_state));
    return failures == 0u ? 0 : 1;
}
