/* HOST tests for home_pause. Fighter move data here is synthetic. */
#include "home_pause.h"
#include <stdio.h>
#include <string.h>

#define UP MVC_PAUSE_MENU_UP
#define DOWN MVC_PAUSE_MENU_DOWN
#define LEFT MVC_PAUSE_MENU_LEFT
#define RIGHT MVC_PAUSE_MENU_RIGHT
#define START MVC_PAUSE_MENU_START
#define OKAY MVC_PAUSE_MENU_ACCEPT
#define BACK MVC_PAUSE_MENU_CANCEL
#define EXITS (MVC_PAUSE_CAP_RESTART | MVC_PAUSE_CAP_CHARACTER_SELECT | MVC_PAUSE_CAP_MAIN_MENU)

static int failures, checks;
static MVC_pause_state state;
static MVC_pause_decision out;

static void check(int ok, const char *text, int line)
{
    checks++;
    if (!ok) {
        failures++;
        printf("test_pause.c:%d: FAILED %s\n", line, text);
    }
}
#define CHECK(x) check((x) != 0, #x, __LINE__)

static void begin(unsigned capabilities)
{
    CHECK(mvc_pause_init(&state, (uint8_t)capabilities, NULL) == MVC_PAUSE_OK);
}

static MVC_pause_status sample(unsigned g1, unsigned m1, unsigned g2, unsigned m2,
                               unsigned safe, unsigned openers)
{
    MVC_pause_input in;
    MVC_pause_status status;
    in.pad[0].game = (uint16_t)g1;
    in.pad[0].menu = (uint16_t)m1;
    in.pad[1].game = (uint16_t)g2;
    in.pad[1].menu = (uint16_t)m2;
    in.safe = (uint8_t)safe;
    in.openers = (uint8_t)openers;
    status = mvc_pause_poll(&state, &in, &out);
    CHECK(out.service == 1);
    if (!out.deliver)
        CHECK(out.game[0] == 0 && out.game[1] == 0);
    return status;
}

static void menu(unsigned m1, unsigned m2)
{
    CHECK(sample(0, m1, 0, m2, 1, 3) == MVC_PAUSE_OK);
}

static void tap(unsigned m1)   /* press then let go */
{
    menu(m1, 0);
    menu(0, 0);
}

static void choose(MVC_pause_item item)   /* leaves accept held */
{
    unsigned guard = 0;
    while (mvc_pause_item_at(&state, state.index) != item && guard++ < 10u)
        tap(DOWN);
    CHECK(mvc_pause_item_at(&state, state.index) == item);
    menu(OKAY, 0);
}

static void test_passthrough(void)
{
    unsigned word;
    begin(0);
    for (word = 0; word <= MVC_PAUSE_GAME_MASK; word++) {
        CHECK(sample(word, word & 0xefu, word ^ 0x3ffu, OKAY, 0, 3) == MVC_PAUSE_OK);
        CHECK(out.deliver && out.game[0] == word && out.game[1] == (word ^ 0x3ffu));
        CHECK(out.intent == MVC_PAUSE_INTENT_NONE && out.owner == MVC_PAUSE_NO_OWNER);
    }
}

static void test_deferred_open(void)
{
    begin(0);
    sample(MVC_PAUSE_GAME_UP, 0, MVC_PAUSE_GAME_MK, 0, 1, 3);
    sample(MVC_PAUSE_GAME_LK, 0, 0, START, 0, 3);
    CHECK(out.screen == MVC_PAUSE_SCREEN_PENDING && out.owner == 1);
    CHECK(out.deliver && out.game[0] == MVC_PAUSE_GAME_UP && out.game[1] == MVC_PAUSE_GAME_MK);
    sample(0, START, 0, 0, 0, 3);
    CHECK(out.owner == 1 && out.deliver && out.game[1] == MVC_PAUSE_GAME_MK);
    sample(0, 0, 0, OKAY, 1, 3);
    CHECK(out.screen == MVC_PAUSE_SCREEN_MENU && !out.deliver);
    CHECK(out.intent == MVC_PAUSE_INTENT_FREEZE);
    menu(0, OKAY);       /* still held: not a new press */
    CHECK(out.screen == MVC_PAUSE_SCREEN_MENU && out.intent == MVC_PAUSE_INTENT_NONE);
    menu(BACK, DOWN);    /* other player cannot drive the menu */
    CHECK(out.owner == 1 && state.index == 1);
}

static void test_openers(void)
{
    uint16_t held[2] = {START, 0};
    begin(0);
    sample(0, START, 0, START, 1, 2);
    CHECK(out.owner == 1);
    begin(0);
    sample(0, 0, 5, START, 1, 1);      /* P2 Start is a join request */
    CHECK(out.deliver && out.game[1] == 5 && out.unclaimed_start == 2);
    sample(0, 0, 0, START, 1, 3);      /* held Start does not open later */
    CHECK(out.deliver && out.unclaimed_start == 0);

    begin(0);
    sample(1, START, 0, 0, 0, 1);
    CHECK(out.screen == MVC_PAUSE_SCREEN_PENDING);
    sample(2, START, 0, 0, 1, 0);      /* match ended first */
    CHECK(out.screen == MVC_PAUSE_SCREEN_GAME && out.deliver && out.game[0] == 2);
    CHECK(out.intent == MVC_PAUSE_INTENT_NONE && out.owner == MVC_PAUSE_NO_OWNER);

    CHECK(mvc_pause_init(&state, 0, held) == MVC_PAUSE_OK);
    menu(START, 0);
    CHECK(out.deliver);
    menu(0, 0);
    menu(START, 0);
    CHECK(out.screen == MVC_PAUSE_SCREEN_MENU);
}

static void test_release_barrier(void)
{
    begin(0);
    menu(START, START);
    CHECK(out.owner == 0);
    menu(0, 0);
    menu(BACK, 0);
    CHECK(out.screen == MVC_PAUSE_SCREEN_RELEASE && !out.deliver);
    menu(0, MVC_PAUSE_MENU_OTHER);
    CHECK(!out.deliver);
    sample(0, 0, MVC_PAUSE_GAME_DOWN, 0, 1, 3);
    CHECK(!out.deliver);
    sample(0, 0, 0, 0, 0, 3);
    CHECK(!out.deliver && out.intent == MVC_PAUSE_INTENT_NONE);
    sample(0, 0, 0, 0, 1, 3);
    CHECK(out.deliver && out.game[0] == 0 && out.game[1] == 0);
    CHECK(out.intent == MVC_PAUSE_INTENT_RESUME && out.owner == MVC_PAUSE_NO_OWNER);
    sample(MVC_PAUSE_GAME_LP, 0, 0, 0, 1, 3);
    CHECK(out.deliver && out.game[0] == MVC_PAUSE_GAME_LP);
    CHECK(out.intent == MVC_PAUSE_INTENT_NONE);
}

static void attack(unsigned g1, unsigned g2, unsigned safe)   /* buttons without a menu meaning */
{
    CHECK(sample(g1, 0, g2, 0, safe, 3) == MVC_PAUSE_OK);
}

/* through: play resumes at once. An attack held since before the pause goes on
 * without a new press, any other held attack waits for its own release. */
static void test_resume_through(void)
{
    const unsigned lp = MVC_PAUSE_GAME_LP, mk = MVC_PAUSE_GAME_MK, hk = MVC_PAUSE_GAME_HK;
    unsigned owner, other;
    for (owner = 0; owner < 2u; owner++) {
        const unsigned s1 = owner ? 0 : START, s2 = owner ? START : 0;
        const unsigned b1 = owner ? 0 : BACK, b2 = owner ? BACK : 0;
        MVC_pause_pad pads[2] = {{0, 0}, {0, 0}};
        for (other = 0; other < 2u; other++) {
#define PADS(x, y, safe) attack(other ? (y) : (x), other ? (x) : (y), (safe))
            /* Continuing hold, with a direction on the other pad. */
            begin(0);
            state.through = 1;
            PADS(lp, 0, 1);
            CHECK(sample(other ? 0 : lp, s1, other ? lp : 0, s2, 1, 3) == MVC_PAUSE_OK);
            PADS(lp, 0, 1);
            CHECK(out.screen == MVC_PAUSE_SCREEN_MENU && out.owner == owner && !out.deliver);
            CHECK(sample(other ? 0 : lp, b1, other ? lp : 0, b2, 1, 3) == MVC_PAUSE_OK);
            CHECK(out.screen == MVC_PAUSE_SCREEN_RELEASE && !out.deliver);
            PADS(lp, MVC_PAUSE_GAME_LEFT, 0);
            CHECK(!out.deliver);
            PADS(lp | hk, MVC_PAUSE_GAME_LEFT, 1);   /* hk was pressed while paused */
            CHECK(out.deliver && out.intent == MVC_PAUSE_INTENT_RESUME);
            CHECK(out.game[other] == lp && out.game[1u - other] == MVC_PAUSE_GAME_LEFT);
            PADS(lp | hk, 0, 1);
            CHECK(out.deliver && out.game[other] == lp);
            PADS(hk, 0, 1);
            CHECK(out.game[other] == 0);
            PADS(0, 0, 1);
            PADS(hk | lp, 0, 1);
            CHECK(out.game[other] == (hk | lp));
            /* Let go and pressed again while paused: no longer the old hold. */
            begin(0);
            state.through = 1;
            PADS(mk, 0, 1);
            CHECK(sample(other ? 0 : mk, s1, other ? mk : 0, s2, 1, 3) == MVC_PAUSE_OK);
            PADS(0, 0, 1);
            PADS(mk, 0, 1);
            CHECK(sample(other ? 0 : mk, b1, other ? mk : 0, b2, 1, 3) == MVC_PAUSE_OK);
            PADS(mk, 0, 1);
            CHECK(out.deliver && out.game[other] == 0);
            PADS(0, 0, 1);
            PADS(mk, 0, 1);
            CHECK(out.deliver && out.game[other] == mk);
            /* The same, with the release seen only by observe. */
            begin(0);
            state.through = 1;
            PADS(mk, 0, 1);
            CHECK(sample(other ? 0 : mk, s1, other ? mk : 0, s2, 1, 3) == MVC_PAUSE_OK);
            PADS(mk, 0, 1);
            mvc_pause_observe(&state, pads);
            CHECK(sample(other ? 0 : mk, b1, other ? mk : 0, b2, 1, 3) == MVC_PAUSE_OK);
            PADS(mk, 0, 1);
            CHECK(out.deliver && out.game[other] == 0);
#undef PADS
        }
        /* A press seen only by observe is not a menu edge. */
        begin(0);
        state.through = 1;
        menu(s1, s2);
        menu(0, 0);
        CHECK(out.screen == MVC_PAUSE_SCREEN_MENU);
        pads[owner].menu = BACK;
        mvc_pause_observe(&state, pads);
        menu(b1, b2);
        CHECK(out.screen == MVC_PAUSE_SCREEN_MENU);
        menu(0, 0);
        menu(b1, b2);
        CHECK(out.screen == MVC_PAUSE_SCREEN_RELEASE);
    }
    /* Without through nothing changes: observe is inert and release is needed. */
    begin(0);
    menu(START, 0);
    menu(0, 0);
    {
        MVC_pause_state before = state;
        MVC_pause_pad pads[2] = {{MVC_PAUSE_GAME_LP, BACK}, {0, 0}};
        mvc_pause_observe(&state, pads);
        CHECK(!memcmp(&before, &state, sizeof state));
    }
    menu(BACK, 0);
    attack(lp, 0, 1);
    CHECK(!out.deliver && out.screen == MVC_PAUSE_SCREEN_RELEASE);
}

/* A synthetic game: its state hash advances only when a sample is delivered. */
static void test_no_time_advance(void)
{
    static const uint16_t menus[7] = {0, START, 0, BACK, OKAY, 0, 0};
    static const uint16_t games[7] = {0x80, 0, 0, 0x100, 0x80, 0, 4};
    static const uint16_t expected[3] = {0x80, 0, 4};
    unsigned i, updates = 0, faulty = 0, hash = 1, reference = 1, bad = 1;
    begin(0);
    for (i = 0; i < 7; i++) {
        sample(games[i], menus[i], 0, 0, 1, 3);
        if (out.deliver) {
            updates++;
            hash = hash * 33u + out.game[0];
        }
        faulty++;   /* control: an adapter that feeds neutral while paused */
        bad = bad * 33u + out.game[0];
    }
    for (i = 0; i < 3; i++)
        reference = reference * 33u + expected[i];
    CHECK(updates == 3 && hash == reference);
    CHECK(faulty != updates && bad != reference);
}

static void test_items(void)
{
    unsigned caps, i;
    for (caps = 0; caps <= MVC_PAUSE_CAP_MASK; caps++) {
        unsigned expected = 3;
        for (i = 0; i < 4; i++)
            expected += (caps >> i) & 1u;
        begin(caps);
        CHECK(mvc_pause_item_count(&state) == expected);
        CHECK(mvc_pause_item_at(&state, 0) == MVC_PAUSE_ITEM_RESUME);
        CHECK(mvc_pause_item_at(&state, (uint8_t)expected) == MVC_PAUSE_ITEM_NONE);
        for (i = 1; i < expected; i++)
            CHECK(mvc_pause_item_at(&state, (uint8_t)i) >
                  mvc_pause_item_at(&state, (uint8_t)(i - 1u)));
    }
    begin(EXITS);
    for (i = 0; i < mvc_pause_item_count(&state); i++)
        CHECK(mvc_pause_item_at(&state, (uint8_t)i) != MVC_PAUSE_ITEM_PRACTICE);
    tap(START);
    tap(UP);
    CHECK(mvc_pause_item_at(&state, state.index) == MVC_PAUSE_ITEM_MAIN_MENU);
    tap(DOWN);
    CHECK(state.index == 0);
    tap(UP | DOWN);
    CHECK(state.index == 0);
    menu(OKAY, 0);
    CHECK(out.screen == MVC_PAUSE_SCREEN_RELEASE);
}

static void test_navigation(void)
{
    static const MVC_pause_item items[3] = {MVC_PAUSE_ITEM_RESTART,
        MVC_PAUSE_ITEM_CHARACTER_SELECT, MVC_PAUSE_ITEM_MAIN_MENU};
    static const MVC_pause_intent intents[3] = {MVC_PAUSE_INTENT_RESTART,
        MVC_PAUSE_INTENT_CHARACTER_SELECT, MVC_PAUSE_INTENT_MAIN_MENU};
    unsigned i;
    for (i = 0; i < 3; i++) {
        begin(EXITS);
        tap(START);
        choose(items[i]);
        CHECK(out.screen == MVC_PAUSE_SCREEN_CONFIRM && out.intent == 0);
        menu(OKAY, 0);                       /* held: no confirmation */
        CHECK(out.screen == MVC_PAUSE_SCREEN_CONFIRM && out.intent == 0);
        menu(0, 0);
        menu(OKAY | BACK, 0);                /* cancel wins */
        CHECK(out.screen == MVC_PAUSE_SCREEN_MENU && out.intent == 0);
        menu(0, 0);
        tap(OKAY);
        sample(0, OKAY, 0, 0, 0, 3);         /* not safe: refused, not queued */
        CHECK(out.screen == MVC_PAUSE_SCREEN_CONFIRM && out.intent == 0);
        menu(OKAY, 0);
        CHECK(out.intent == 0);
        menu(0, OKAY);                       /* other player cannot confirm */
        CHECK(out.intent == 0);
        menu(OKAY, 0);
        CHECK(out.intent == intents[i] && out.screen == MVC_PAUSE_SCREEN_HANDOFF);
        CHECK(!out.deliver);
        menu(0, 0);
        CHECK(out.intent == 0 && !out.deliver);
        menu(OKAY | START, 0);
        CHECK(out.intent == 0 && out.screen == MVC_PAUSE_SCREEN_HANDOFF);
        CHECK(mvc_pause_handoff_reject(&state) == MVC_PAUSE_OK);
        CHECK(mvc_pause_handoff_reject(&state) == MVC_PAUSE_ERR_STATE);
        menu(0, 0);
        CHECK(out.screen == MVC_PAUSE_SCREEN_MENU && !out.deliver);
    }
}

static void test_practice(void)
{
    begin(MVC_PAUSE_CAP_PRACTICE);
    tap(START);
    choose(MVC_PAUSE_ITEM_PRACTICE);
    CHECK(out.intent == MVC_PAUSE_INTENT_OPEN_PRACTICE && out.menu_edges == 0);
    menu(OKAY, 0);
    CHECK(out.intent == 0 && out.menu_edges == 0);
    menu(DOWN, UP);
    CHECK(out.menu_edges == DOWN);
    menu(BACK, 0);
    CHECK(out.screen == MVC_PAUSE_SCREEN_MENU && out.menu_edges == 0);
}

static void test_invalid(void)
{
    MVC_pause_state before;
    MVC_pause_input in;
    uint16_t bad_held[2] = {0x100, 0};
    memset(&in, 0, sizeof(in));
    memset(&state, 0, sizeof(state));
    CHECK(mvc_pause_poll(&state, &in, &out) == MVC_PAUSE_ERR_STATE);
    CHECK(!out.deliver && out.service);
    CHECK(mvc_pause_init(NULL, 0, NULL) == MVC_PAUSE_ERR_ARGUMENT);
    CHECK(mvc_pause_init(&state, 0x10, NULL) == MVC_PAUSE_ERR_ARGUMENT);
    CHECK(mvc_pause_init(&state, 0, bad_held) == MVC_PAUSE_ERR_ARGUMENT);
    begin(0);
    before = state;
    CHECK(sample(0x400, START, 0, 0, 1, 3) == MVC_PAUSE_ERR_ARGUMENT && !out.deliver);
    CHECK(sample(0, START, 0, 0x100, 1, 3) == MVC_PAUSE_ERR_ARGUMENT);
    CHECK(sample(0, START, 0, 0, 1, 4) == MVC_PAUSE_ERR_ARGUMENT);
    CHECK(mvc_pause_poll(&state, NULL, &out) == MVC_PAUSE_ERR_ARGUMENT);
    CHECK(mvc_pause_poll(&state, &in, NULL) == MVC_PAUSE_ERR_ARGUMENT);
    CHECK(memcmp(&before, &state, sizeof(state)) == 0);
    CHECK(mvc_pause_handoff_reject(&state) == MVC_PAUSE_ERR_STATE);
    state.owner = 2;
    state.screen = MVC_PAUSE_SCREEN_MENU;
    CHECK(mvc_pause_poll(&state, &in, &out) == MVC_PAUSE_ERR_STATE && !out.deliver);
}

static void test_saturn_word(void)
{
    static const uint16_t bits[13] = {0x8000, 0x4000, 0x2000, 0x1000, 0x0800, 0x0400,
        0x0200, 0x0100, 0x0080, 0x0040, 0x0020, 0x0010, 0x0008};
    static const uint16_t expected[13] = {RIGHT, LEFT, DOWN, UP, START, OKAY,
        MVC_PAUSE_MENU_OTHER, BACK, MVC_PAUSE_MENU_OTHER, MVC_PAUSE_MENU_OTHER,
        MVC_PAUSE_MENU_OTHER, MVC_PAUSE_MENU_OTHER, MVC_PAUSE_MENU_OTHER};
    unsigned i;
    for (i = 0; i < 13; i++)
        CHECK(mvc_pause_menu_from_saturn((uint16_t)(0xffffu ^ bits[i])) == expected[i]);
    CHECK(mvc_pause_menu_from_saturn(0xffff) == 0);
    CHECK(mvc_pause_menu_from_saturn(0xfff8) == 0);
    CHECK(mvc_pause_menu_from_saturn(0) == MVC_PAUSE_MENU_MASK);
}

/* ---- Move lists ---- */

static const uint8_t motion[] = {MVC_PAUSE_TOKEN_DOWN, MVC_PAUSE_TOKEN_THEN,
    MVC_PAUSE_TOKEN_DOWN_FORWARD, MVC_PAUSE_TOKEN_THEN, MVC_PAUSE_TOKEN_FORWARD,
    MVC_PAUSE_TOKEN_PLUS, MVC_PAUSE_TOKEN_LP};
static const uint8_t any_kick[] = {MVC_PAUSE_TOKEN_BACK, MVC_PAUSE_TOKEN_PLUS,
    MVC_PAUSE_TOKEN_ANY_KICK};
static MVC_pause_move base_moves[3], hidden_moves[1];
static MVC_pause_move_set sets[3];
static MVC_pause_moves_request request;
static MVC_pause_moves_view view;
static char name[MVC_PAUSE_TEXT_COLUMNS + 1u], command[MVC_PAUSE_TEXT_COLUMNS + 1u];

static void set_move(MVC_pause_move *move, const char *label, const uint8_t *tokens,
                     size_t count, unsigned kind, unsigned needs, unsigned meter)
{
    move->name = label;
    move->tokens = tokens;
    move->token_count = (uint8_t)count;
    move->kind = (uint8_t)kind;
    move->needs = (uint8_t)needs;
    move->meter_level = (uint8_t)meter;
}

static void set_point(MVC_pause_point *point, unsigned fighter, unsigned form)
{
    point->fighter = (uint8_t)fighter;
    point->variant = 0;
    point->form = (uint8_t)form;
}

static void setup_moves(void)
{
    set_move(&base_moves[0], "TEST ONE", motion, sizeof(motion), MVC_PAUSE_KIND_SPECIAL, 0, 0);
    set_move(&base_moves[1], "TEST TWO", motion, sizeof(motion), MVC_PAUSE_KIND_HYPER,
             MVC_PAUSE_NEEDS_AIR, 2);
    set_move(&base_moves[2], "TEST THREE", any_kick, sizeof(any_kick), MVC_PAUSE_KIND_LAUNCHER,
             MVC_PAUSE_NEEDS_GROUND, 0);
    set_move(&hidden_moves[0], "HIDDEN", any_kick, sizeof(any_kick), MVC_PAUSE_KIND_SPECIAL, 0, 0);
    memset(sets, 0, sizeof(sets));
    set_point(&sets[0].context, 0x12, 0);
    sets[0].moves = base_moves;
    sets[0].count = 3;
    set_point(&sets[1].context, 0x2a, 1);
    sets[1].moves = hidden_moves;
    sets[1].count = 1;
    set_point(&sets[2].context, 0x10, 0);
    memset(&request, 0, sizeof(request));
    request.point[0] = sets[0].context;
    request.point[1] = sets[1].context;
    mvc_pause_bindings_default(&request.bindings[0]);
    mvc_pause_bindings_default(&request.bindings[1]);
    request.bindings[1].attack[0] = MVC_PAUSE_BUTTON_R;
    request.sets = sets;
    request.set_count = 2;
    request.shared = mvc_pause_classic_shared;
    request.shared_count = MVC_PAUSE_CLASSIC_SHARED_COUNT;
}

static void enter_moves(unsigned owner)
{
    begin(0);
    menu(owner ? 0 : START, owner ? START : 0);
    menu(0, 0);
    menu(owner ? 0 : DOWN, owner ? DOWN : 0);
    menu(owner ? 0 : OKAY, owner ? OKAY : 0);
    CHECK(out.screen == MVC_PAUSE_SCREEN_MOVES && out.owner == owner);
    CHECK(out.intent == MVC_PAUSE_INTENT_LOAD_MOVES);
    menu(0, 0);
    CHECK(out.intent == 0);
}

static MVC_pause_status open_moves(void)
{
    return mvc_pause_moves_open(&state, &request, &view);
}

static void refused(MVC_pause_status expected, int line)
{
    MVC_pause_text text;
    check(open_moves() == expected, "refusal status", line);
    check(view.count == 0 && state.pages == 0, "refusal leaves nothing", line);
    CHECK(mvc_pause_render(&state, &view, NULL, &text) == MVC_PAUSE_OK);
    check(strcmp(text.row[2], "NOT AVAILABLE") == 0, "refusal text", line);
    setup_moves();
}
#define REFUSED(status) refused(status, __LINE__)

static int row_is(uint16_t index, const char *a, const char *b)
{
    return mvc_pause_move_text(&view, index, name, command) == MVC_PAUSE_OK &&
           strcmp(name, a) == 0 && strcmp(command, b) == 0;
}

static void test_move_context(void)
{
    setup_moves();
    enter_moves(0);
    CHECK(open_moves() == MVC_PAUSE_OK && view.count == 5 && state.pages == 3);
    CHECK(row_is(0, "TEST ONE", "DN,DF,FW+X"));
    CHECK(row_is(1, "TEST TWO HYP AIR LV2", "DN,DF,FW+X"));
    CHECK(row_is(2, "TEST THREE LCH GND", "BK+A/B/C"));
    CHECK(row_is(3, "TAG OUT TEAM", "HOLD Z+C"));
    CHECK(row_is(4, "PARTNER ASSIST TEAM", "Y+B"));
    CHECK(mvc_pause_move_text(&view, 5, name, command) == MVC_PAUSE_ERR_ARGUMENT);

    request.facing[0] = MVC_PAUSE_FACING_RIGHT;
    CHECK(open_moves() == MVC_PAUSE_OK && row_is(0, "TEST ONE", "DN,DR,RT+X"));
    request.facing[0] = MVC_PAUSE_FACING_LEFT;
    CHECK(open_moves() == MVC_PAUSE_OK && row_is(0, "TEST ONE", "DN,DL,LF+X"));

    enter_moves(1);
    CHECK(open_moves() == MVC_PAUSE_OK && view.owner == 1);
    CHECK(row_is(0, "HIDDEN", "BK+A/B/C"));
    request.point[1] = request.point[0];        /* tag: new point, own bindings */
    CHECK(open_moves() == MVC_PAUSE_OK && row_is(0, "TEST ONE", "DN,DF,FW+R"));
}

static void test_move_refusals(void)
{
    setup_moves();
    enter_moves(0);
    request.point[0].form = 1;             REFUSED(MVC_PAUSE_ERR_MISSING);
    request.point[0].variant = 1;          REFUSED(MVC_PAUSE_ERR_MISSING);
    request.point[0].fighter = 0x14;       REFUSED(MVC_PAUSE_ERR_MISSING);
    request.point[0].fighter = 0x22;       REFUSED(MVC_PAUSE_ERR_CONTEXT);
    request.point[0].fighter = 0x13;       REFUSED(MVC_PAUSE_ERR_CONTEXT);
    request.profile[0] = 1;                REFUSED(MVC_PAUSE_ERR_PROFILE);
    request.facing[0] = 3;                 REFUSED(MVC_PAUSE_ERR_ARGUMENT);
    request.sets = NULL;                   REFUSED(MVC_PAUSE_ERR_ARGUMENT);
    request.set_count = 0;                 REFUSED(MVC_PAUSE_ERR_MISSING);
    request.shared_count = 0;              REFUSED(MVC_PAUSE_ERR_MISSING);
    sets[0].count = 0;                     REFUSED(MVC_PAUSE_ERR_MISSING);
    sets[1].context = sets[0].context;     REFUSED(MVC_PAUSE_ERR_DUPLICATE);
    request.bindings[0].attack[5] = 0;     REFUSED(MVC_PAUSE_ERR_UNBOUND);
    request.bindings[0].attack[0] = 9;     REFUSED(MVC_PAUSE_ERR_ARGUMENT);
    base_moves[2].name = "lower";          REFUSED(MVC_PAUSE_ERR_TEXT);
    base_moves[2].name = "";               REFUSED(MVC_PAUSE_ERR_ARGUMENT);
    base_moves[1].name = "THIRTEEN CHAR";   /* 13 + " HYP AIR LV2" = 25 */
    REFUSED(MVC_PAUSE_ERR_TEXT);
    base_moves[1].needs = MVC_PAUSE_NEEDS_AIR | MVC_PAUSE_NEEDS_GROUND;
    REFUSED(MVC_PAUSE_ERR_ARGUMENT);
    {
        static const uint8_t unknown[1] = {0x7f};
        base_moves[0].tokens = unknown;
        base_moves[0].token_count = 1;
        REFUSED(MVC_PAUSE_ERR_TEXT);
    }
    {
        static const uint8_t wide[5] = {MVC_PAUSE_TOKEN_HOLD, MVC_PAUSE_TOKEN_HOLD,
            MVC_PAUSE_TOKEN_HOLD, MVC_PAUSE_TOKEN_HOLD, MVC_PAUSE_TOKEN_ANY_PUNCH};
        base_moves[0].tokens = wide;       /* 25 cells */
        base_moves[0].token_count = 5;
        REFUSED(MVC_PAUSE_ERR_TEXT);
    }
    base_moves[1].name = "TWELVE CHARS";    /* exactly 24 cells */
    CHECK(open_moves() == MVC_PAUSE_OK && row_is(1, "TWELVE CHARS HYP AIR LV2", "DN,DF,FW+X"));
    setup_moves();
    /* Only the owner's data decides. */
    request.point[1].fighter = 0;
    request.profile[1] = 1;
    CHECK(open_moves() == MVC_PAUSE_OK);
    tap(BACK);
    CHECK(open_moves() == MVC_PAUSE_ERR_STATE && view.count == 0);
    CHECK(mvc_pause_moves_open(&state, &request, NULL) == MVC_PAUSE_ERR_ARGUMENT);
}

static void test_fighter_ids(void)
{
    unsigned id, valid = 0;
    for (id = 0; id < 256; id++)
        valid += mvc_pause_fighter_valid((uint8_t)id) ? 1u : 0u;
    CHECK(valid == 21);
    for (id = 0x24; id <= 0x2c; id += 2)
        CHECK(mvc_pause_fighter_valid((uint8_t)id));
    CHECK(mvc_pause_fighter_valid(0x10) && !mvc_pause_fighter_valid(0));
    CHECK(!mvc_pause_fighter_valid(0x2e));
}

static void test_render(void)
{
    MVC_pause_text a, b;
    unsigned i;
    setup_moves();
    begin(0xf);
    CHECK(mvc_pause_render(&state, NULL, NULL, &a) == MVC_PAUSE_OK);
    CHECK(mvc_pause_text_commands(&a) == 0);
    sample(0, START, 0, 0, 0, 3);          /* pending draws nothing */
    mvc_pause_render(&state, NULL, NULL, &b);
    CHECK(mvc_pause_text_commands(&b) == 0 && mvc_pause_text_changes(&a, &b) == 0);
    menu(0, 0);
    mvc_pause_render(&state, NULL, NULL, &a);
    CHECK(strcmp(a.row[0], "PAUSED P1 1/7") == 0 && strcmp(a.row[1], "> RESUME") == 0);
    CHECK(mvc_pause_text_commands(&a) == 6 && mvc_pause_text_changes(&b, &a) == 0x3f);
    tap(DOWN);
    mvc_pause_render(&state, NULL, NULL, &b);
    CHECK(mvc_pause_text_changes(&a, &b) == 0x07);
    for (i = 0; i < 5; i++)
        tap(DOWN);
    mvc_pause_render(&state, NULL, NULL, &b);
    CHECK(strcmp(b.row[4], "> MAIN MENU") == 0 && strcmp(b.row[0], "PAUSED P1 7/7") == 0);
    tap(OKAY);
    mvc_pause_render(&state, NULL, NULL, &b);
    CHECK(strcmp(b.row[0], "CONFIRM P1") == 0 && strcmp(b.row[2], "MAIN MENU") == 0);
    tap(BACK);
    tap(DOWN);
    tap(DOWN);
    tap(DOWN);
    CHECK(mvc_pause_item_at(&state, state.index) == MVC_PAUSE_ITEM_CONTROLS);
    tap(OKAY);
    request.bindings[0].attack[4] = MVC_PAUSE_BUTTON_UNBOUND;
    mvc_pause_render(&state, NULL, &request.bindings[0], &b);
    CHECK(strcmp(b.row[1], "LP X    LK A") == 0 && strcmp(b.row[2], "MP Y    MK --") == 0);
    request.bindings[0].attack[4] = 200;
    mvc_pause_render(&state, NULL, &request.bindings[0], &b);
    CHECK(strcmp(b.row[2], "NOT AVAILABLE") == 0 && b.row[1][0] == 0);
    mvc_pause_render(&state, NULL, NULL, &b);
    CHECK(strcmp(b.row[2], "NOT AVAILABLE") == 0);
    tap(BACK);
    menu(BACK, 0);
    mvc_pause_render(&state, NULL, NULL, &b);
    CHECK(strcmp(b.row[2], "RELEASE ALL BUTTONS") == 0);
    menu(0, 0);
    mvc_pause_render(&state, NULL, NULL, &b);
    CHECK(out.deliver && mvc_pause_text_commands(&b) == 0);
    CHECK(mvc_pause_render(&state, NULL, NULL, NULL) == MVC_PAUSE_ERR_ARGUMENT);
}

static void test_move_pages(void)
{
    MVC_pause_text text;
    MVC_pause_moves_view stale;
    setup_moves();
    enter_moves(0);
    CHECK(open_moves() == MVC_PAUSE_OK);
    mvc_pause_render(&state, &view, NULL, &text);
    CHECK(strcmp(text.row[0], "MOVES P1 1/3") == 0 && strcmp(text.row[1], "TEST ONE") == 0);
    CHECK(strcmp(text.row[4], "DN,DF,FW+X") == 0 && mvc_pause_text_commands(&text) == 6);
    tap(LEFT);
    mvc_pause_render(&state, &view, NULL, &text);
    CHECK(strcmp(text.row[0], "MOVES P1 3/3") == 0);
    CHECK(strcmp(text.row[1], "PARTNER ASSIST TEAM") == 0 && text.row[3][0] == 0);
    tap(RIGHT);
    CHECK(state.page == 0);
    tap(LEFT | RIGHT);
    CHECK(state.page == 0);

    stale = view;       /* kept by mistake across a close and reopen */
    tap(BACK);
    tap(OKAY);
    mvc_pause_render(&state, &stale, NULL, &text);
    CHECK(strcmp(text.row[2], "NOT AVAILABLE") == 0);
    CHECK(open_moves() == MVC_PAUSE_OK);
    mvc_pause_render(&state, &stale, NULL, &text);
    CHECK(strcmp(text.row[2], "NOT AVAILABLE") == 0);
    mvc_pause_render(&state, &view, NULL, &text);
    CHECK(strcmp(text.row[1], "TEST ONE") == 0);
    stale = view;
    stale.owner = 1;
    mvc_pause_render(&state, &stale, NULL, &text);
    CHECK(strcmp(text.row[2], "NOT AVAILABLE") == 0);
}

/* ---- Context changed between the snapshot and the render ---- */

static void press(unsigned owner, unsigned word)
{
    menu(owner ? 0 : word, owner ? word : 0);
    menu(0, 0);
}

#define CHANGES 10u
static void change(MVC_pause_moves_request *r, unsigned player, unsigned which)
{
    switch (which) {
    case 0: r->point[player].fighter = 0x10; break;
    case 1: r->point[player].variant = 1; break;
    case 2: r->point[player].form = 1; break;
    case 3: r->facing[player] = MVC_PAUSE_FACING_LEFT; break;
    case 4: r->facing[player] = MVC_PAUSE_FACING_RELATIVE; break;
    case 5: r->profile[player] = 1; break;
    case 6: r->bindings[player].attack[0] = MVC_PAUSE_BUTTON_L; break;
    case 7: r->bindings[player].attack[0] = MVC_PAUSE_BUTTON_UNBOUND; break;
    case 8: r->bindings[player].tag = MVC_PAUSE_BUTTON_L; break;
    default: r->bindings[player].partner = MVC_PAUSE_BUTTON_L; break;
    }
}

static int withheld(const MVC_pause_text *text, unsigned owner)
{
    return strcmp(text->row[0], owner ? "MOVES P2" : "MOVES P1") == 0 &&
           strcmp(text->row[2], "NOT AVAILABLE") == 0 && !text->row[1][0] &&
           !text->row[3][0] && !text->row[4][0] && strcmp(text->row[5], "B BACK") == 0;
}

static void test_context_changes(void)
{
    MVC_pause_moves_request live;
    MVC_pause_text shown, text;
    unsigned owner, which;
    for (owner = 0; owner < 2u; owner++) {
        setup_moves();
        request.point[0] = request.point[1] = sets[0].context;
        request.facing[0] = request.facing[1] = MVC_PAUSE_FACING_RIGHT;
        enter_moves(owner);
        CHECK(open_moves() == MVC_PAUSE_OK);
        CHECK(mvc_pause_render_current(&state, &view, &request, &shown) == MVC_PAUSE_OK);
        CHECK(strcmp(shown.row[0], owner ? "MOVES P2 1/3" : "MOVES P1 1/3") == 0);
        CHECK(strcmp(shown.row[1], "TEST ONE") == 0);
        CHECK(strcmp(shown.row[2], owner ? "DN,DR,RT+R" : "DN,DR,RT+X") == 0);
        for (which = 0; which < CHANGES; which++) {
            live = request;
            change(&live, owner, which);
            CHECK(mvc_pause_render_current(&state, &view, &live, &text) == MVC_PAUSE_OK);
            CHECK(withheld(&text, owner));
            /* Control: without the live context the old rows still appear. */
            mvc_pause_render(&state, &view, NULL, &text);
            CHECK(mvc_pause_text_changes(&shown, &text) == 0);
            /* The plain render can detect only the binding changes. */
            mvc_pause_render(&state, &view, &live.bindings[owner], &text);
            CHECK(withheld(&text, owner) == (which >= 6u));

            live = request;
            change(&live, 1u - owner, which);   /* the other player's change */
            mvc_pause_render_current(&state, &view, &live, &text);
            CHECK(mvc_pause_text_changes(&shown, &text) == 0);
        }
    }
}

static void test_context_reopen(void)
{
    MVC_pause_moves_view old;
    MVC_pause_text text;
    unsigned owner;
    for (owner = 0; owner < 2u; owner++) {
        setup_moves();
        request.point[owner] = sets[0].context;
        set_point(&sets[2].context, 0x12, 1);   /* same fighter, shorter list */
        sets[2].moves = hidden_moves;
        sets[2].count = 1;
        request.set_count = 3;
        enter_moves(owner);
        CHECK(open_moves() == MVC_PAUSE_OK);
        press(owner, LEFT);
        mvc_pause_render_current(&state, &view, &request, &text);
        CHECK(strcmp(text.row[0], owner ? "MOVES P2 3/3" : "MOVES P1 3/3") == 0);

        /* The form changes on the last page, which the new list lacks. */
        old = view;
        request.point[owner].form = 1;
        mvc_pause_render_current(&state, &view, &request, &text);
        CHECK(withheld(&text, owner));
        CHECK(open_moves() == MVC_PAUSE_OK && state.page == 0 && state.pages == 2);
        mvc_pause_render_current(&state, &view, &request, &text);
        CHECK(strcmp(text.row[0], owner ? "MOVES P2 1/2" : "MOVES P1 1/2") == 0);
        CHECK(strcmp(text.row[1], "HIDDEN") == 0 && strcmp(text.row[2], "BK+A/B/C") == 0);
        CHECK(strcmp(text.row[3], "TAG OUT TEAM") == 0 && strcmp(text.row[4], "HOLD Z+C") == 0);
        mvc_pause_render_current(&state, &old, &request, &text);   /* same serial */
        CHECK(withheld(&text, owner));

        /* LP becomes unbound. This form does not list it, the base form does. */
        request.bindings[owner].attack[0] = MVC_PAUSE_BUTTON_UNBOUND;
        mvc_pause_render_current(&state, &view, &request, &text);
        CHECK(withheld(&text, owner));
        CHECK(open_moves() == MVC_PAUSE_OK);
        mvc_pause_render_current(&state, &view, &request, &text);
        CHECK(strcmp(text.row[1], "HIDDEN") == 0);
        request.point[owner].form = 0;
        CHECK(open_moves() == MVC_PAUSE_ERR_UNBOUND);
        mvc_pause_render_current(&state, &view, &request, &text);
        CHECK(withheld(&text, owner));
    }
}

static int hidden(const MVC_pause_moves_view *kept, unsigned owner)
{
    MVC_pause_text text;
    return mvc_pause_render_current(&state, kept, &request, &text) == MVC_PAUSE_OK &&
           withheld(&text, owner);
}

/* Regular fighter, secret, its other form and back again. The IDs are the six
 * HOME-08 secrets. Their lists and form keys are synthetic. */
static void test_secret_reopen(void)
{
    static const uint8_t secrets[6] = {0x10, 0x24, 0x26, 0x28, 0x2a, 0x2c};
    static const uint8_t route[4] = {1, 2, 1, 0};   /* indexes into sets */
    static const char *const first[3] = {"TEST ONE", "HIDDEN", "TEST THREE LCH GND"};
    static const char *const third[3] =
        {"TEST TWO HYP AIR LV2", "TAG OUT TEAM", "TAG OUT TEAM"};
    MVC_pause_moves_view old, kept;
    MVC_pause_text text;
    unsigned owner, id, resume, step;
    for (owner = 0; owner < 2u; owner++)
    for (id = 0; id < 6u; id++)
    for (resume = 0; resume < 2u; resume++) {   /* refresh in place, or play between */
        setup_moves();
        set_point(&sets[1].context, secrets[id], 0);
        set_point(&sets[2].context, secrets[id], 1);
        sets[2].moves = &base_moves[2];
        sets[2].count = 1;
        request.set_count = 3;
        request.point[owner] = sets[0].context;
        enter_moves(owner);
        CHECK(open_moves() == MVC_PAUSE_OK);
        for (step = 0; step < 4u; step++) {
            const unsigned now = route[step];
            const unsigned pages = now ? 2u : 3u;
            press(owner, LEFT);                 /* leave from the last page */
            CHECK(state.page != 0 && state.page + 1u == state.pages);
            old = view;
            if (resume) {
                press(owner, BACK);
                press(owner, BACK);
                CHECK(out.screen == MVC_PAUSE_SCREEN_GAME);
            }
            /* The other player now has the context this one leaves. */
            request.point[1u - owner] = request.point[owner];
            request.point[owner] = sets[now].context;
            if (resume) {
                mvc_pause_render_current(&state, &old, &request, &text);
                CHECK(mvc_pause_text_commands(&text) == 0);
                press(owner, START);
                press(owner, DOWN);
                press(owner, OKAY);
                CHECK(out.screen == MVC_PAUSE_SCREEN_MOVES && state.pages == 0);
            }
            CHECK(hidden(&old, owner));
            CHECK(open_moves() == MVC_PAUSE_OK && view.owner == owner);
            CHECK(state.page == 0 && state.pages == pages);
            CHECK(hidden(&old, owner));
            mvc_pause_render_current(&state, &view, &request, &text);
            CHECK(strncmp(text.row[0], owner ? "MOVES P2 1/" : "MOVES P1 1/", 11) == 0);
            CHECK(strcmp(text.row[1], first[now]) == 0);
            CHECK(strcmp(text.row[2], now ? "BK+A/B/C" :
                         owner ? "DN,DF,FW+R" : "DN,DF,FW+X") == 0);
            CHECK(strcmp(text.row[3], third[now]) == 0);

            /* Only near matches remain: another variant, form or player. */
            kept = view;
            sets[now].context.variant = 1;
            CHECK(open_moves() == MVC_PAUSE_ERR_MISSING);
            CHECK(view.count == 0 && state.pages == 0);
            press(owner, RIGHT);
            CHECK(state.page == 0);
            CHECK(hidden(&view, owner) && hidden(&kept, owner) && hidden(&old, owner));
            sets[now].context.variant = 0;
            CHECK(open_moves() == MVC_PAUSE_OK && state.pages == pages);
        }
    }
}

static void test_current_screens(void)
{
    MVC_pause_text text;
    setup_moves();
    enter_moves(1);
    CHECK(open_moves() == MVC_PAUSE_OK);
    CHECK(mvc_pause_render_current(&state, &view, NULL, &text) == MVC_PAUSE_OK);
    CHECK(withheld(&text, 1));
    mvc_pause_render_current(&state, NULL, &request, &text);
    CHECK(withheld(&text, 1));
    press(1, BACK);
    mvc_pause_render_current(&state, &view, NULL, &text);
    CHECK(strcmp(text.row[0], "PAUSED P2 2/3") == 0);
    press(1, DOWN);
    press(1, OKAY);
    mvc_pause_render_current(&state, NULL, &request, &text);
    CHECK(strcmp(text.row[1], "LP R    LK A") == 0);
    mvc_pause_render_current(&state, NULL, NULL, &text);
    CHECK(strcmp(text.row[2], "NOT AVAILABLE") == 0);
    CHECK(mvc_pause_render_current(&state, &view, &request, NULL) == MVC_PAUSE_ERR_ARGUMENT);
    CHECK(mvc_pause_render_current(NULL, &view, &request, &text) == MVC_PAUSE_ERR_STATE);
    begin(0);                                  /* no owner */
    CHECK(mvc_pause_render_current(&state, &view, &request, &text) == MVC_PAUSE_OK);
    CHECK(mvc_pause_text_commands(&text) == 0);
}

/* Control Opponent: the pad owner reads the other side's list. The bridge sets
 * view.side after opening, so the tests do the same. */
static void test_routed_title(void)
{
    static MVC_pause_move many[255];
    static const char *const same[2][3] = {
        {"MOVES P1 1/2", "MOVES P1 2/2", "MOVES P1 255/255"},
        {"MOVES P2 1/2", "MOVES P2 2/2", "MOVES P2 255/255"}};
    static const char *const swapped[2][3] = {
        {"MOVES PAD1 TEAM2 1/2", "MOVES PAD1 TEAM2 2/2", "MOVES PAD1 TEAM2 255/255"},
        {"MOVES PAD2 TEAM1 1/2", "MOVES PAD2 TEAM1 2/2", "MOVES PAD2 TEAM1 255/255"}};
    static const uint8_t invalid[3] = {2, 128, MVC_PAUSE_NO_OWNER};
    MVC_pause_moves_request live;
    MVC_pause_moves_view old;
    MVC_pause_state before;
    MVC_pause_text shown, text;
    unsigned owner, step, i;
    for (i = 0; i < 255u; i++)
        set_move(&many[i], "TEST ONE", motion, sizeof(motion), MVC_PAUSE_KIND_SPECIAL, 0, 0);
    for (owner = 0; owner < 2u; owner++) {
        const uint8_t other = (uint8_t)(1u - owner);
        setup_moves();
        request.point[owner] = sets[1].context;
        enter_moves(owner);
        for (step = 0; step < 3u; step++) {   /* first page, last page, 255/255 */
            if (step == 2u) {
                sets[1].moves = request.shared = many;
                sets[1].count = request.shared_count = 255;
            }
            if (step != 1u)
                CHECK(open_moves() == MVC_PAUSE_OK && view.side == owner);
            if (step != 0u)
                press(owner, LEFT);
            CHECK(state.pages == (step == 2u ? 255u : 2u));
            CHECK(state.page == (step ? state.pages - 1u : 0u));
            view.side = (uint8_t)owner;
            mvc_pause_render_current(&state, &view, &request, &shown);
            CHECK(strcmp(shown.row[0], same[owner][step]) == 0);

            view.side = other;
            memcpy(&before, &state, sizeof(before));
            memcpy(&old, &view, sizeof(old));
            for (i = 0; i < 3u; i++) {
                CHECK(mvc_pause_render_current(&state, &view, &request, &text) == MVC_PAUSE_OK);
                CHECK(strcmp(text.row[0], swapped[owner][step]) == 0);
                CHECK(mvc_pause_text_changes(&shown, &text) == 1);   /* row 0 only */
                mvc_pause_render(&state, &view, NULL, &text);
                CHECK(strcmp(text.row[0], swapped[owner][step]) == 0);
            }
            CHECK(memcmp(&before, &state, sizeof(before)) == 0);
            CHECK(memcmp(&old, &view, sizeof(old)) == 0);

            /* A stale swapped view names no team. */
            live = request;
            change(&live, owner, 3);
            mvc_pause_render_current(&state, &view, &live, &text);
            CHECK(withheld(&text, owner));
            old.serial = (uint16_t)(old.serial ^ 1u);
            CHECK(hidden(&old, owner));
            old = view;
            old.owner = other;
            CHECK(hidden(&old, owner));
            old = view;
            for (i = 0; i < 3u; i++) {
                old.side = invalid[i];
                CHECK(hidden(&old, owner));
                mvc_pause_render(&state, &old, NULL, &text);
                CHECK(withheld(&text, owner));
            }
            view.side = (uint8_t)owner;       /* the route goes back */
            mvc_pause_render_current(&state, &view, &request, &text);
            CHECK(mvc_pause_text_changes(&shown, &text) == 0);
        }
        CHECK(strlen(swapped[owner][2]) == MVC_PAUSE_TEXT_COLUMNS);
    }
}

/* ---- HOME-04 shortcuts on the built-in team rows ---- */

/* setup_moves gives P2 LP on R, so each player has a different free button. */
static void setup_shortcuts(unsigned owner)
{
    setup_moves();
    request.point[0] = request.point[1] = sets[0].context;
    request.bindings[owner].tag = MVC_PAUSE_BUTTON_L;
    request.bindings[owner].partner =
        (uint8_t)(owner ? MVC_PAUSE_BUTTON_X : MVC_PAUSE_BUTTON_R);
}

static void test_shortcut_rows(void)
{
    MVC_pause_move copied[MVC_PAUSE_CLASSIC_SHARED_COUNT];
    MVC_pause_bindings cleared;
    unsigned owner;
    memset(&cleared, 0xff, sizeof(cleared));
    CHECK(mvc_pause_bindings_default(&cleared) == MVC_PAUSE_OK);
    CHECK(cleared.tag == 0 && cleared.partner == 0);
    for (owner = 0; owner < 2u; owner++) {
        MVC_pause_bindings *mine = &request.bindings[owner];
        const char *lone = owner ? "X" : "R";
        const char *both = owner ? "Y+B OR X" : "Y+B OR R";
        setup_shortcuts(owner);
        request.bindings[1u - owner].tag = 200;   /* not the owner's data */
        enter_moves(owner);
        CHECK(open_moves() == MVC_PAUSE_OK);
        CHECK(row_is(0, "TEST ONE", owner ? "DN,DF,FW+R" : "DN,DF,FW+X"));
        CHECK(row_is(2, "TEST THREE LCH GND", "BK+A/B/C"));
        CHECK(row_is(3, "TAG OUT TEAM", "HOLD Z+C OR HOLD L"));
        CHECK(row_is(4, "PARTNER ASSIST TEAM", both));

        mine->partner = 0;                        /* each row uses its own */
        CHECK(open_moves() == MVC_PAUSE_OK);
        CHECK(row_is(3, "TAG OUT TEAM", "HOLD Z+C OR HOLD L"));
        CHECK(row_is(4, "PARTNER ASSIST TEAM", "Y+B"));
        setup_shortcuts(owner);
        mine->tag = 0;
        CHECK(open_moves() == MVC_PAUSE_OK);
        CHECK(row_is(3, "TAG OUT TEAM", "HOLD Z+C"));
        CHECK(row_is(4, "PARTNER ASSIST TEAM", both));

        /* No manual input: the shortcut stands alone. */
        setup_shortcuts(owner);
        mine->attack[1] = mine->attack[2] = 0;
        CHECK(open_moves() == MVC_PAUSE_OK);
        CHECK(row_is(3, "TAG OUT TEAM", "HOLD L"));
        CHECK(row_is(4, "PARTNER ASSIST TEAM", lone));
        mine->tag = 0;                         REFUSED(MVC_PAUSE_ERR_UNBOUND);
        setup_shortcuts(owner);
        mine->attack[1] = mine->partner = 0;   REFUSED(MVC_PAUSE_ERR_UNBOUND);
        setup_shortcuts(owner);                /* a listed kick is still needed */
        mine->attack[5] = 0;                   REFUSED(MVC_PAUSE_ERR_UNBOUND);

        /* Caller rows stay manual only, even with the same content. */
        setup_shortcuts(owner);
        copied[0] = mvc_pause_classic_shared[0];
        copied[1] = mvc_pause_classic_shared[1];
        request.shared = copied;
        CHECK(open_moves() == MVC_PAUSE_OK);
        CHECK(row_is(3, "TAG OUT TEAM", "HOLD Z+C"));
        CHECK(row_is(4, "PARTNER ASSIST TEAM", "Y+B"));
        mine->attack[2] = 0;                   REFUSED(MVC_PAUSE_ERR_UNBOUND);
        setup_shortcuts(owner);                /* so do authored rows */
        sets[0].moves = mvc_pause_classic_shared;
        sets[0].count = MVC_PAUSE_CLASSIC_SHARED_COUNT;
        CHECK(open_moves() == MVC_PAUSE_OK);
        CHECK(row_is(0, "TAG OUT TEAM", "HOLD Z+C"));
        CHECK(row_is(1, "PARTNER ASSIST TEAM", "Y+B"));
        CHECK(row_is(2, "TAG OUT TEAM", "HOLD Z+C OR HOLD L"));
        CHECK(row_is(3, "PARTNER ASSIST TEAM", both));
    }
}

static void test_shortcut_refusals(void)
{
    unsigned owner;
    for (owner = 0; owner < 2u; owner++) {
        MVC_pause_bindings *mine = &request.bindings[owner];
        setup_shortcuts(owner);
        enter_moves(owner);
        mine->tag = MVC_PAUSE_BUTTON_COUNT;    REFUSED(MVC_PAUSE_ERR_ARGUMENT);
        setup_shortcuts(owner);
        mine->partner = 255;                   REFUSED(MVC_PAUSE_ERR_ARGUMENT);
        setup_shortcuts(owner);
        mine->partner = mine->tag;             REFUSED(MVC_PAUSE_ERR_ARGUMENT);
        setup_shortcuts(owner);
        mine->tag = mine->attack[1];           REFUSED(MVC_PAUSE_ERR_ARGUMENT);
        setup_shortcuts(owner);
        mine->partner = mine->attack[5];       REFUSED(MVC_PAUSE_ERR_ARGUMENT);
        setup_shortcuts(owner);                /* not hidden by the unbound HP */
        mine->attack[2] = 0;
        mine->attack[5] = MVC_PAUSE_BUTTON_COUNT;
        REFUSED(MVC_PAUSE_ERR_ARGUMENT);

        setup_shortcuts(owner);                /* damaged after opening */
        CHECK(open_moves() == MVC_PAUSE_OK);
        view.bindings.tag = 200;
        CHECK(mvc_pause_move_text(&view, 3, name, command) == MVC_PAUSE_ERR_ARGUMENT);
        CHECK(name[0] == 0 && command[0] == 0);
    }
}

static void test_shortcut_stale(void)
{
    MVC_pause_moves_request live;
    MVC_pause_moves_view old;
    MVC_pause_text shown, text;
    unsigned owner, which;
    for (owner = 0; owner < 2u; owner++) {
        setup_shortcuts(owner);
        enter_moves(owner);
        CHECK(open_moves() == MVC_PAUSE_OK);
        press(owner, LEFT);
        mvc_pause_render_current(&state, &view, &request, &text);
        CHECK(strcmp(text.row[2], owner ? "Y+B OR X" : "Y+B OR R") == 0);
        press(owner, LEFT);
        mvc_pause_render_current(&state, &view, &request, &shown);
        CHECK(strcmp(shown.row[3], "TAG OUT TEAM") == 0);
        CHECK(strcmp(shown.row[4], "HOLD Z+C OR HOLD L") == 0);
        for (which = 0; which < 4u; which++) {
            MVC_pause_bindings *now;
            live = request;
            now = &live.bindings[owner];
            if (which == 0u) {
                now->tag = 0;
            } else if (which == 1u) {
                now->partner = 0;
            } else if (which == 2u) {          /* the two change places */
                now->tag = request.bindings[owner].partner;
                now->partner = request.bindings[owner].tag;
            } else {
                now->tag = 200;
            }
            mvc_pause_render_current(&state, &view, &live, &text);
            CHECK(withheld(&text, owner));
            mvc_pause_render(&state, &view, now, &text);
            CHECK(withheld(&text, owner));

            live = request;                    /* the other player's change */
            live.bindings[1u - owner].tag = MVC_PAUSE_BUTTON_L;
            live.bindings[1u - owner].partner = (uint8_t)which;
            mvc_pause_render_current(&state, &view, &live, &text);
            CHECK(mvc_pause_text_changes(&shown, &text) == 0);
        }
        old = view;
        request.bindings[owner].tag = 0;
        CHECK(open_moves() == MVC_PAUSE_OK && row_is(3, "TAG OUT TEAM", "HOLD Z+C"));
        mvc_pause_render_current(&state, &old, &request, &text);   /* same serial */
        CHECK(withheld(&text, owner));
        mvc_pause_render_current(&state, &view, &request, &text);
        CHECK(strcmp(text.row[1], "TEST ONE") == 0);
    }
}

/* ---- One action per button, with and without shortcuts ---- */

static void setup_bindings(unsigned owner, unsigned shortcuts)
{
    setup_shortcuts(owner);
    if (!shortcuts)
        request.bindings[owner].tag = request.bindings[owner].partner = 0;
    /* The other player's bad map must never matter. */
    request.bindings[1u - owner].attack[1] = request.bindings[1u - owner].attack[0];
}

static void test_binding_moves(void)
{
    static const uint8_t remap[6] = {MVC_PAUSE_BUTTON_C, MVC_PAUSE_BUTTON_B,
        MVC_PAUSE_BUTTON_A, MVC_PAUSE_BUTTON_Z, MVC_PAUSE_BUTTON_Y, MVC_PAUSE_BUTTON_X};
    MVC_pause_text text;
    unsigned owner, shortcuts, i, j;
    for (owner = 0; owner < 2u; owner++) {
        MVC_pause_bindings *mine = &request.bindings[owner];
        for (shortcuts = 0; shortcuts < 2u; shortcuts++) {
            setup_bindings(owner, shortcuts);
            enter_moves(owner);
            for (i = 0; i < 6u; i++) {
                for (j = i + 1u; j < 6u; j++) {
                    setup_bindings(owner, shortcuts);
                    mine->attack[j] = mine->attack[i];
                    REFUSED(MVC_PAUSE_ERR_ARGUMENT);
                }
                setup_bindings(owner, shortcuts);
                mine->attack[i] = MVC_PAUSE_BUTTON_COUNT;
                REFUSED(MVC_PAUSE_ERR_ARGUMENT);
                setup_bindings(owner, shortcuts);
                mine->attack[i] = 255;
                REFUSED(MVC_PAUSE_ERR_ARGUMENT);
            }

            /* This list never prints LP: unbound is fine, a bad LP is not. */
            setup_bindings(owner, shortcuts);
            request.point[owner] = sets[1].context;
            mine->attack[0] = 0;
            CHECK(open_moves() == MVC_PAUSE_OK && row_is(0, "HIDDEN", "BK+A/B/C"));
            mine->attack[0] = MVC_PAUSE_BUTTON_COUNT;
            REFUSED(MVC_PAUSE_ERR_ARGUMENT);
            setup_bindings(owner, shortcuts);
            request.point[owner] = sets[1].context;
            mine->attack[0] = mine->attack[1];
            REFUSED(MVC_PAUSE_ERR_ARGUMENT);

            /* The view is damaged after opening. */
            for (i = 0; i < 2u; i++) {
                setup_bindings(owner, shortcuts);
                CHECK(open_moves() == MVC_PAUSE_OK);
                view.bindings.attack[0] =
                    (uint8_t)(i ? MVC_PAUSE_BUTTON_COUNT : view.bindings.attack[4]);
                for (j = 0; j < view.count; j++) {
                    CHECK(mvc_pause_move_text(&view, (uint16_t)j, name, command) ==
                          MVC_PAUSE_ERR_ARGUMENT);
                    CHECK(name[0] == 0 && command[0] == 0);
                }
                mvc_pause_render(&state, &view, NULL, &text);
                CHECK(strcmp(text.row[1], "NOT AVAILABLE") == 0 && text.row[2][0] == 0);
                CHECK(strcmp(text.row[3], "NOT AVAILABLE") == 0 && text.row[4][0] == 0);
            }

            /* The live bindings are damaged after opening. */
            setup_bindings(owner, shortcuts);
            CHECK(open_moves() == MVC_PAUSE_OK);
            mine->attack[0] = mine->attack[4];
            mvc_pause_render_current(&state, &view, &request, &text);
            CHECK(withheld(&text, owner));
            REFUSED(MVC_PAUSE_ERR_ARGUMENT);

            setup_bindings(owner, shortcuts);
            memcpy(mine->attack, remap, sizeof(remap));
            if (shortcuts)
                mine->partner = MVC_PAUSE_BUTTON_R;
            CHECK(open_moves() == MVC_PAUSE_OK);
            CHECK(row_is(0, "TEST ONE", "DN,DF,FW+C"));
            CHECK(row_is(2, "TEST THREE LCH GND", "BK+Z/Y/X"));
            CHECK(row_is(3, "TAG OUT TEAM", shortcuts ? "HOLD A+X OR HOLD L" : "HOLD A+X"));
            CHECK(row_is(4, "PARTNER ASSIST TEAM", shortcuts ? "B+Y OR R" : "B+Y"));
        }
    }
}

static int controls_are(unsigned owner, const char *first, const char *second,
                        const char *third)
{
    MVC_pause_text text;
    return mvc_pause_render_current(&state, NULL, &request, &text) == MVC_PAUSE_OK &&
           strcmp(text.row[0], owner ? "CONTROLS P2" : "CONTROLS P1") == 0 &&
           strcmp(text.row[1], first) == 0 && strcmp(text.row[2], second) == 0 &&
           strcmp(text.row[3], third) == 0 && !text.row[4][0] &&
           strcmp(text.row[5], "B BACK") == 0;
}
#define CONTROLS_WITHHELD() CHECK(controls_are(owner, "", "NOT AVAILABLE", ""))

static void test_binding_controls(void)
{
    unsigned owner, shortcuts, i, j;
    for (owner = 0; owner < 2u; owner++) {
        MVC_pause_bindings *mine = &request.bindings[owner];
        begin(0);
        press(owner, START);
        press(owner, DOWN);
        press(owner, DOWN);
        press(owner, OKAY);
        CHECK(out.screen == MVC_PAUSE_SCREEN_CONTROLS && out.owner == owner);
        for (shortcuts = 0; shortcuts < 2u; shortcuts++) {
            setup_bindings(owner, shortcuts);
            CHECK(controls_are(owner, owner ? "LP R    LK A" : "LP X    LK A",
                               "MP Y    MK B", "HP Z    HK C"));
            for (i = 0; i < 6u; i++) {
                for (j = i + 1u; j < 6u; j++) {
                    setup_bindings(owner, shortcuts);
                    mine->attack[j] = mine->attack[i];
                    CONTROLS_WITHHELD();
                }
                setup_bindings(owner, shortcuts);
                mine->attack[i] = MVC_PAUSE_BUTTON_COUNT;
                CONTROLS_WITHHELD();
                mine->attack[i] = 255;
                CONTROLS_WITHHELD();
            }
            setup_bindings(owner, shortcuts);   /* several unbound is legitimate */
            mine->attack[0] = mine->attack[3] = 0;
            CHECK(controls_are(owner, "LP --   LK --", "MP Y    MK B", "HP Z    HK C"));
            setup_bindings(owner, shortcuts);   /* a distinct remap */
            mine->attack[1] = MVC_PAUSE_BUTTON_C;
            mine->attack[5] = MVC_PAUSE_BUTTON_Y;
            CHECK(controls_are(owner, owner ? "LP R    LK A" : "LP X    LK A",
                               "MP C    MK B", "HP Z    HK Y"));
        }
        setup_bindings(owner, 1);               /* shortcuts obey the same rule */
        mine->tag = mine->attack[1];
        CONTROLS_WITHHELD();
        mine->tag = mine->partner;
        CONTROLS_WITHHELD();
        mine->tag = MVC_PAUSE_BUTTON_COUNT;
        CONTROLS_WITHHELD();
        mine->tag = 0;                          /* credit play takes L away */
        CHECK(controls_are(owner, owner ? "LP R    LK A" : "LP X    LK A",
                           "MP Y    MK B", "HP Z    HK C"));
    }
}

/* ---- Team moves only, for a fighter without a qualified list ---- */

static MVC_pause_text team;   /* last page from mvc_pause_render_shared */

/* Each call starts from dirty text and must leave the pause state alone. */
static MVC_pause_status render_team(unsigned profile, const MVC_pause_bindings *controls)
{
    const MVC_pause_state before = state;
    MVC_pause_status status;
    memset(&team, 'Z', sizeof(team));
    status = mvc_pause_render_shared(&state, (uint8_t)profile, controls, &team);
    CHECK(memcmp(&before, &state, sizeof(state)) == 0);
    return status;
}

static void put_row(MVC_pause_text *text, unsigned row, const char *value)
{
    memcpy(text->row[row], value, strlen(value) + 1u);
}

static void team_shown(unsigned owner, const char *tag, const char *assist, int line)
{
    MVC_pause_text expected;
    memset(&expected, 0, sizeof(expected));
    put_row(&expected, 0, owner ? "TEAM MOVES P2" : "TEAM MOVES P1");
    put_row(&expected, 1, "TAG OUT TEAM");
    put_row(&expected, 2, tag);
    put_row(&expected, 3, "PARTNER ASSIST TEAM");
    put_row(&expected, 4, assist);
    put_row(&expected, 5, "B BACK");
    check(render_team(MVC_PAUSE_PROFILE_CLASSIC, &request.bindings[owner]) == MVC_PAUSE_OK,
          "team page status", line);
    check(memcmp(&expected, &team, sizeof(team)) == 0, "team page text", line);
}
#define TEAM_SHOWN(tag, assist) team_shown(owner, tag, assist, __LINE__)

static void team_refused(MVC_pause_status expected, unsigned owner, unsigned profile,
                         const MVC_pause_bindings *controls, int line)
{
    check(render_team(profile, controls) == expected, "team refusal status", line);
    check(withheld(&team, owner), "team refusal text", line);
}
#define TEAM_REFUSED(status) \
    team_refused(status, owner, MVC_PAUSE_PROFILE_CLASSIC, &request.bindings[owner], __LINE__)

static int team_blank(void)
{
    static const MVC_pause_text blank = {{{0}}};
    return render_team(MVC_PAUSE_PROFILE_CLASSIC, &request.bindings[0]) == MVC_PAUSE_ERR_STATE &&
           memcmp(&blank, &team, sizeof(team)) == 0;
}

static void test_team_page(void)
{
    MVC_pause_text before;
    unsigned owner;
    for (owner = 0; owner < 2u; owner++) {
        MVC_pause_bindings *mine = &request.bindings[owner];
        const char *lone = owner ? "X" : "R";
        const char *both = owner ? "Y+B OR X" : "Y+B OR R";
        setup_shortcuts(owner);
        request.point[owner].fighter = 0;          /* personal data unknown */
        enter_moves(owner);
        TEAM_SHOWN("HOLD Z+C OR HOLD L", both);    /* before any open */
        CHECK(open_moves() == MVC_PAUSE_ERR_CONTEXT);
        TEAM_SHOWN("HOLD Z+C OR HOLD L", both);    /* and after a refused one */
        before = team;
        mvc_pause_render_current(&state, &view, &request, &team);
        CHECK(withheld(&team, owner));             /* the fallback stays opt-in */

        mine->tag = 0;                             /* rebind while the page is up */
        TEAM_SHOWN("HOLD Z+C", both);
        CHECK(mvc_pause_text_changes(&before, &team) == 0x04);
        mine->partner = 0;
        TEAM_SHOWN("HOLD Z+C", "Y+B");
        mine->attack[2] = MVC_PAUSE_BUTTON_C;
        mine->attack[5] = MVC_PAUSE_BUTTON_Z;
        TEAM_SHOWN("HOLD C+Z", "Y+B");
        mine->attack[0] = 0;                       /* LP is not used here */
        TEAM_SHOWN("HOLD C+Z", "Y+B");
        setup_shortcuts(owner);
        mine->attack[1] = mine->attack[2] = 0;
        TEAM_SHOWN("HOLD L", lone);
    }
}

static void test_team_refusals(void)
{
    MVC_pause_text text;
    MVC_pause_state good;
    unsigned owner, i, j;
    for (owner = 0; owner < 2u; owner++) {
        MVC_pause_bindings *mine = &request.bindings[owner];
        setup_shortcuts(owner);
        enter_moves(owner);
        team_refused(MVC_PAUSE_ERR_PROFILE, owner, 1, mine, __LINE__);
        team_refused(MVC_PAUSE_ERR_PROFILE, owner, MVC_PAUSE_PROFILE_UNKNOWN, mine, __LINE__);
        team_refused(MVC_PAUSE_ERR_ARGUMENT, owner, MVC_PAUSE_PROFILE_CLASSIC, NULL, __LINE__);

        /* One button with two actions, including actions this page never names. */
        for (i = 0; i < 6u; i++) {
            for (j = i + 1u; j < 6u; j++) {
                setup_shortcuts(owner);
                mine->attack[j] = mine->attack[i];
                TEAM_REFUSED(MVC_PAUSE_ERR_ARGUMENT);
            }
            setup_shortcuts(owner);
            mine->tag = mine->attack[i];
            TEAM_REFUSED(MVC_PAUSE_ERR_ARGUMENT);
            setup_shortcuts(owner);
            mine->partner = mine->attack[i];
            TEAM_REFUSED(MVC_PAUSE_ERR_ARGUMENT);
            setup_shortcuts(owner);
            mine->attack[i] = MVC_PAUSE_BUTTON_COUNT;
            TEAM_REFUSED(MVC_PAUSE_ERR_ARGUMENT);
        }
        setup_shortcuts(owner);
        mine->partner = mine->tag;
        TEAM_REFUSED(MVC_PAUSE_ERR_ARGUMENT);
        mine->partner = 255;
        TEAM_REFUSED(MVC_PAUSE_ERR_ARGUMENT);

        setup_shortcuts(owner);                    /* no way to enter one of them */
        mine->attack[2] = mine->tag = 0;
        TEAM_REFUSED(MVC_PAUSE_ERR_UNBOUND);
        setup_shortcuts(owner);                    /* the tag row alone is not kept */
        mine->attack[4] = mine->partner = 0;
        TEAM_REFUSED(MVC_PAUSE_ERR_UNBOUND);

        setup_shortcuts(owner);                    /* a personal list is open */
        CHECK(open_moves() == MVC_PAUSE_OK && state.pages == 3);
        TEAM_REFUSED(MVC_PAUSE_ERR_STATE);
        press(owner, LEFT);
        TEAM_REFUSED(MVC_PAUSE_ERR_STATE);
        mvc_pause_render_current(&state, &view, &request, &text);
        CHECK(strcmp(text.row[0], owner ? "MOVES P2 3/3" : "MOVES P1 3/3") == 0);
        request.point[owner].form = 1;             /* its context is lost */
        CHECK(open_moves() == MVC_PAUSE_ERR_MISSING);
        TEAM_SHOWN("HOLD Z+C OR HOLD L", owner ? "Y+B OR X" : "Y+B OR R");

        good = state;
        state.page = 1;                            CHECK(team_blank());
        state.pages = 1;                           CHECK(team_blank());
        state = good;
        state.owner = 2;                           CHECK(team_blank());
        state.owner = MVC_PAUSE_NO_OWNER;          CHECK(team_blank());
        state = good;
        state.index = 3;                           CHECK(team_blank());
        state = good;
        state.items = 0;                           CHECK(team_blank());
        state = good;
        for (i = 0; i <= MVC_PAUSE_SCREEN_COUNT; i++) {
            state.screen = (uint8_t)i;
            if (i != MVC_PAUSE_SCREEN_MOVES)
                CHECK(team_blank());
        }
        state = good;
        memset(&text, 'Z', sizeof(text));
        CHECK(mvc_pause_render_shared(NULL, MVC_PAUSE_PROFILE_CLASSIC, mine, &text) ==
              MVC_PAUSE_ERR_STATE && mvc_pause_text_commands(&text) == 0);
        CHECK(mvc_pause_render_shared(&state, MVC_PAUSE_PROFILE_CLASSIC, mine, NULL) ==
              MVC_PAUSE_ERR_ARGUMENT);
    }
}

/* Game, pause, team moves, controls, rebind, team moves again and resume. */
static void test_team_menu(void)
{
    MVC_pause_text text;
    unsigned owner;
    for (owner = 0; owner < 2u; owner++) {
        MVC_pause_bindings *mine = &request.bindings[owner];
        setup_shortcuts(owner);
        request.set_count = 0;                     /* no personal lists at all */
        begin(0);
        CHECK(team_blank());
        sample(0, owner ? 0 : START, 0, owner ? START : 0, 0, 3);
        CHECK(out.screen == MVC_PAUSE_SCREEN_PENDING && team_blank());
        menu(0, 0);
        CHECK(out.intent == MVC_PAUSE_INTENT_FREEZE && out.owner == owner && team_blank());
        press(owner, DOWN);
        menu(owner ? 0 : OKAY, owner ? OKAY : 0);
        CHECK(out.intent == MVC_PAUSE_INTENT_LOAD_MOVES && !out.deliver);
        CHECK(open_moves() == MVC_PAUSE_ERR_MISSING);
        menu(0, 0);
        TEAM_SHOWN("HOLD Z+C OR HOLD L", owner ? "Y+B OR X" : "Y+B OR R");

        press(1u - owner, BACK);                   /* not the other player's menu */
        press(owner, RIGHT);                       /* and only one page */
        press(owner, LEFT);
        CHECK(out.screen == MVC_PAUSE_SCREEN_MOVES && !out.deliver);
        CHECK(state.page == 0 && state.pages == 0);
        TEAM_SHOWN("HOLD Z+C OR HOLD L", owner ? "Y+B OR X" : "Y+B OR R");

        press(owner, BACK);
        CHECK(out.screen == MVC_PAUSE_SCREEN_MENU && team_blank());
        mvc_pause_render_current(&state, NULL, &request, &text);
        CHECK(strcmp(text.row[0], owner ? "PAUSED P2 2/3" : "PAUSED P1 2/3") == 0);
        press(owner, DOWN);
        press(owner, OKAY);
        CHECK(out.screen == MVC_PAUSE_SCREEN_CONTROLS && team_blank());
        mine->attack[1] = MVC_PAUSE_BUTTON_B;
        mine->attack[4] = MVC_PAUSE_BUTTON_Y;
        mine->tag = mine->partner;
        mine->partner = MVC_PAUSE_BUTTON_L;
        CHECK(controls_are(owner, owner ? "LP R    LK A" : "LP X    LK A",
                           "MP B    MK Y", "HP Z    HK C"));
        press(owner, BACK);
        press(owner, UP);
        press(owner, OKAY);
        CHECK(out.screen == MVC_PAUSE_SCREEN_MOVES);
        CHECK(open_moves() == MVC_PAUSE_ERR_MISSING);
        TEAM_SHOWN(owner ? "HOLD Z+C OR HOLD X" : "HOLD Z+C OR HOLD R", "B+Y OR L");

        press(owner, BACK);
        menu(owner ? 0 : BACK, owner ? BACK : 0);
        CHECK(out.screen == MVC_PAUSE_SCREEN_RELEASE && !out.deliver && team_blank());
        menu(0, 0);
        CHECK(out.intent == MVC_PAUSE_INTENT_RESUME && out.deliver && team_blank());
    }
}

int main(void)
{
    test_passthrough();
    test_deferred_open();
    test_openers();
    test_release_barrier();
    test_resume_through();
    test_no_time_advance();
    test_items();
    test_navigation();
    test_practice();
    test_invalid();
    test_saturn_word();
    test_move_context();
    test_move_refusals();
    test_fighter_ids();
    test_render();
    test_move_pages();
    test_context_changes();
    test_context_reopen();
    test_secret_reopen();
    test_current_screens();
    test_routed_title();
    test_shortcut_rows();
    test_shortcut_refusals();
    test_shortcut_stale();
    test_binding_moves();
    test_binding_controls();
    test_team_page();
    test_team_refusals();
    test_team_menu();
    printf("home_pause: %d checks, %d failures\n", checks, failures);
    return failures ? 1 : 0;
}
