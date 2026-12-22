/* HOST tests for HOME-08. Synthetic state only. Exit 0 means every check passed. */
#include "home_secrets.h"

#include <stdio.h>
#include <string.h>

#define CONFIRM MVC_secrets_BUTTON1
#define CHOOSE MVC_secrets_BUTTON3
#define CANCEL MVC_secrets_BUTTON4
#define NONE MVC_secrets_NO_FIGHTER
#define CHECK(condition) check((condition) != 0, __LINE__)

static unsigned checks, failures;
static MVC_secrets_output out;

static const uint8_t secrets[6] = { 0x10, 0x24, 0x26, 0x28, 0x2a, 0x2c };
static const uint8_t regulars[15] = {
    0x02, 0x04, 0x06, 0x08, 0x0a, 0x0c, 0x0e, 0x12,
    0x14, 0x16, 0x18, 0x1a, 0x1c, 0x1e, 0x20
};

static void check(int good, int line)
{
    checks++;
    if (!good) {
        failures++;
        printf("FAIL line %d\n", line);
    }
}

static MVC_secrets_config full_config(void)
{
    MVC_secrets_config c;
    unsigned mode;
    mvc_secrets_default_config(&c);
    for (mode = 0; mode < MVC_secrets_MODE_COUNT; mode++)
        c.qualified[mode] = MVC_secrets_SECRET_MASK;
    c.supported_modes = 7;
    return c;
}

static int step(MVC_secrets_session *s, unsigned p1, unsigned p2, uint32_t random_value)
{
    uint16_t held[2];
    uint32_t values[2];
    held[0] = (uint16_t)p1;
    held[1] = (uint16_t)p2;
    values[0] = values[1] = random_value;
    return mvc_secrets_step(s, held, values, &out);
}

/* Press then release. Leaves the output of the press in out. */
static void press(MVC_secrets_session *s, unsigned player, unsigned buttons)
{
    MVC_secrets_output pressed;
    CHECK(step(s, player ? 0 : buttons, player ? buttons : 0, 0) == MVC_secrets_OK);
    pressed = out;
    CHECK(step(s, 0, 0, 0) == MVC_secrets_OK);
    out = pressed;
}

static void start(MVC_secrets_session *s, const MVC_secrets_config *c,
                  uint8_t option, uint8_t mode, uint8_t active)
{
    mvc_secrets_init(s);
    CHECK(mvc_secrets_begin(s, c, option, mode, active, NULL) == MVC_secrets_OK);
    CHECK(step(s, 0, 0, 0) == MVC_secrets_OK);
}

static uint8_t hover(const MVC_secrets_session *s, unsigned player)
{
    return mvc_secrets_fighter(s->cursor[player]);
}

static int seek(MVC_secrets_session *s, unsigned player, uint8_t id)
{
    /* A locked duplicate can make a whole-column sweep end on a
       different row. Try each horizontal entry from every reachable
       start row, then replay the successful path on the real session. */
    unsigned down, right, row, i;
    for (down = 0; down < MVC_secrets_ROWS; ++down) {
        for (right = 0; right < MVC_secrets_COLUMNS; ++right) {
            MVC_secrets_session probe = *s;
            for (i = 0; i < down; ++i) press(&probe, player, MVC_secrets_DOWN);
            for (i = 0; i < right; ++i) press(&probe, player, MVC_secrets_RIGHT);
            for (row = 0; row < MVC_secrets_ROWS; ++row) {
                if (hover(&probe, player) == id) {
                    for (i = 0; i < down; ++i) press(s, player, MVC_secrets_DOWN);
                    for (i = 0; i < right; ++i) press(s, player, MVC_secrets_RIGHT);
                    for (i = 0; i < row; ++i) press(s, player, MVC_secrets_DOWN);
                    return hover(s, player) == id;
                }
                press(&probe, player, MVC_secrets_DOWN);
            }
        }
    }
    return 0;
}

static void choose(MVC_secrets_session *s, unsigned player, uint8_t id)
{
    CHECK(seek(s, player, id));
    press(s, player, CONFIRM);
    CHECK(out.event[player] == MVC_secrets_EVENT_PICK);
}

static MVC_secrets_loaded complete(const MVC_secrets_output *request)
{
    MVC_secrets_loaded loaded;
    loaded.teams = request->teams;
    memset(loaded.resources, MVC_secrets_ALL_RESOURCES, sizeof loaded.resources);
    return loaded;
}

static void test_roster(void)
{
    unsigned i, id, playable = 0, hidden = 0;
    for (i = 0; i < 6; i++) {
        CHECK(mvc_secrets_is_secret(secrets[i]));
        CHECK(mvc_secrets_index(secrets[i]) == MVC_secrets_REGULAR_COUNT + i);
    }
    for (i = 0; i < 15; i++) {
        CHECK(mvc_secrets_index(regulars[i]) < MVC_secrets_REGULAR_COUNT);
        CHECK(!mvc_secrets_is_secret(regulars[i]));
    }
    for (id = 0; id < 256; id++) {
        uint8_t index = mvc_secrets_index((uint8_t)id);
        playable += index != MVC_secrets_NO_INDEX;
        hidden += mvc_secrets_is_secret((uint8_t)id) != 0;
        CHECK((mvc_secrets_name((uint8_t)id) != NULL) == (index != MVC_secrets_NO_INDEX));
        if (index != MVC_secrets_NO_INDEX)
            CHECK(mvc_secrets_fighter(index) == id);
    }
    CHECK(playable == 21 && hidden == 6);
    /* Onslaught / none, the zero word, and one past the table. */
    CHECK(mvc_secrets_index(0x22) == MVC_secrets_NO_INDEX);
    CHECK(mvc_secrets_index(0) == MVC_secrets_NO_INDEX);
    CHECK(mvc_secrets_fighter(21) == NONE && mvc_secrets_fighter(255) == NONE);
    CHECK(strcmp(mvc_secrets_name(0x2a), "Shadow Lady") == 0);
    CHECK(strcmp(mvc_secrets_name(0x20), "Mega Man") == 0);
}

static void test_config_and_eligibility(void)
{
    MVC_secrets_config c, bad;
    uint32_t mask = 0;
    uint8_t option = 9;
    mvc_secrets_default_config(&c);
    CHECK(mvc_secrets_check_config(&c) == MVC_secrets_OK);
    CHECK(mvc_secrets_effective_option(&c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, &option) == MVC_secrets_OK);
    CHECK(option == MVC_secrets_ORIGINAL);      /* Nothing is qualified by default. */

    c.supported_modes = 1u << MVC_secrets_VERSUS;
    (void)mvc_secrets_effective_option(&c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, &option);
    CHECK(option == MVC_secrets_ORIGINAL);      /* Supported, no secret qualified. */

    c.qualified[MVC_secrets_VERSUS] = UINT32_C(1) << mvc_secrets_index(MVC_secrets_LILITH);
    c.qualified[MVC_secrets_ARCADE] = MVC_secrets_SECRET_MASK;
    CHECK(mvc_secrets_eligible(&c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, &mask) == MVC_secrets_OK);
    CHECK(mask == (MVC_secrets_REGULAR_MASK | UINT32_C(0x100000)));
    CHECK(mvc_secrets_eligible(&c, MVC_secrets_ORIGINAL, MVC_secrets_VERSUS, &mask) == MVC_secrets_OK);
    CHECK(mask == MVC_secrets_REGULAR_MASK);
    CHECK(mvc_secrets_eligible(&c, MVC_secrets_ALWAYS, MVC_secrets_ARCADE, &mask) == MVC_secrets_OK);
    CHECK(mask == MVC_secrets_REGULAR_MASK);    /* Qualified, mode unsupported. */

    CHECK(mvc_secrets_eligible(&c, 2, MVC_secrets_VERSUS, &mask) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_eligible(&c, 1, MVC_secrets_MODE_COUNT, &mask) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_eligible(&c, 1, 0, NULL) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_check_config(NULL) == MVC_secrets_ERR_ARGUMENT);
    bad = c; bad.qualified[0] = 1;              /* A regular bit. */
    CHECK(mvc_secrets_check_config(&bad) == MVC_secrets_ERR_ARGUMENT);
    bad = c; bad.qualified[0] = UINT32_C(1) << 21;
    CHECK(mvc_secrets_check_config(&bad) == MVC_secrets_ERR_ARGUMENT);
    bad = c; bad.supported_modes = 8;
    CHECK(mvc_secrets_check_config(&bad) == MVC_secrets_ERR_ARGUMENT);
    bad = c; bad.cancel_buttons = bad.confirm_buttons;
    CHECK(mvc_secrets_check_config(&bad) == MVC_secrets_ERR_ARGUMENT);
    bad = c; bad.random_buttons = MVC_secrets_UP;
    CHECK(mvc_secrets_check_config(&bad) == MVC_secrets_ERR_ARGUMENT);
    bad = c; bad.confirm_buttons = 0;
    CHECK(mvc_secrets_check_config(&bad) == MVC_secrets_ERR_ARGUMENT);
    bad = c; bad.allow_same_identity = 2;
    CHECK(mvc_secrets_check_config(&bad) == MVC_secrets_ERR_ARGUMENT);
    bad = c; bad.random_buttons = 0;
    CHECK(mvc_secrets_check_config(&bad) == MVC_secrets_OK);
}

static void test_random(void)
{
    uint32_t mask = MVC_secrets_REGULAR_MASK | (UINT32_C(1) << 15), seen = 0, value;
    for (value = 0; value < 16; value++) {
        uint8_t index = mvc_secrets_index(mvc_secrets_random(mask, value));
        CHECK(index <= 15);
        if (index <= 15)
            seen |= UINT32_C(1) << index;
    }
    CHECK(seen == mask);
    CHECK(mvc_secrets_random(mask, 16) == mvc_secrets_random(mask, 0));
    CHECK(mvc_secrets_index(mvc_secrets_random(mask, UINT32_MAX)) <= 15);
    CHECK(mvc_secrets_random(0, 5) == NONE);
    CHECK(mvc_secrets_random(UINT32_C(0xffe00000), 5) == NONE);
}

/* Every secret, both sides, point and reserve, in every mode. */
static void test_direct_matrix(void)
{
    MVC_secrets_config c = full_config();
    MVC_secrets_session s;
    MVC_secrets_loaded loaded;
    MVC_secrets_setup setup;
    MVC_secrets_output request;
    unsigned i, player, slot, mode;
    for (mode = 0; mode < MVC_secrets_MODE_COUNT; mode++)
        for (i = 0; i < 6; i++)
            for (player = 0; player < 2; player++)
                for (slot = 0; slot < 2; slot++) {
                    start(&s, &c, MVC_secrets_ALWAYS, (uint8_t)mode, (uint8_t)(1u << player));
                    CHECK(s.phase == MVC_secrets_PICKING && out.pass_mask == 0);
                    choose(&s, player, slot ? 0x14 : secrets[i]);
                    CHECK(!out.load_request);
                    choose(&s, player, slot ? secrets[i] : 0x14);
                    request = out;
                    CHECK(request.load_request && request.teams.id[player][slot] == secrets[i]);
                    CHECK(request.teams.id[player][1 - slot] == 0x14);
                    CHECK(request.teams.id[1 - player][0] == NONE);
                    loaded = complete(&request);
                    CHECK(mvc_secrets_get_setup(&s, &setup) == MVC_secrets_ERR_STATE);
                    CHECK(mvc_secrets_loader_result(&s, request.generation, &loaded) == MVC_secrets_OK);
                    CHECK(mvc_secrets_get_setup(&s, &setup) == MVC_secrets_OK);
                    CHECK(setup.teams.id[player][slot] == secrets[i]);
                    CHECK(setup.option == MVC_secrets_ALWAYS && setup.mode == mode);
                    CHECK(mvc_secrets_check_rematch(&c, &setup) == MVC_secrets_OK);
                }
}

static void test_navigation(void)
{
    MVC_secrets_config c = full_config();
    MVC_secrets_session s;
    unsigned i;
    c.qualified[0] = UINT32_C(1) << mvc_secrets_index(MVC_secrets_VENOM2);  /* Row 5, column 1. */
    start(&s, &c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, 3);
    CHECK(out.hover[0] == 0x12 && out.hover[1] == 0x0e);
    press(&s, 0, MVC_secrets_RIGHT);
    CHECK(out.event[0] == MVC_secrets_EVENT_MOVE && out.hover[0] == 0x1a && out.hover[1] == 0x0e);
    press(&s, 0, MVC_secrets_RIGHT);
    CHECK(out.hover[0] == 0x16);
    press(&s, 0, MVC_secrets_LEFT);
    CHECK(out.hover[0] == 0x1a);
    /* Column 2 has no qualified secret: up from the top wraps to Wolverine. */
    press(&s, 0, MVC_secrets_UP);
    CHECK(out.hover[0] == 0x08);
    press(&s, 0, MVC_secrets_LEFT);
    press(&s, 0, MVC_secrets_DOWN);
    CHECK(out.hover[0] == MVC_secrets_VENOM2);
    press(&s, 0, MVC_secrets_LEFT);             /* Alone in its row. */
    CHECK(out.event[0] == MVC_secrets_EVENT_NONE && out.hover[0] == MVC_secrets_VENOM2);
    press(&s, 0, MVC_secrets_DOWN);             /* Skips the locked cell below. */
    CHECK(out.hover[0] == 0x12);
    press(&s, 0, MVC_secrets_UP | MVC_secrets_DOWN);
    CHECK(out.hover[0] == 0x12);
    press(&s, 0, MVC_secrets_DOWN | MVC_secrets_RIGHT);
    CHECK(out.hover[0] == 0x14);
    for (i = 0; i < 5; i++)                     /* Holding moves once. */
        (void)step(&s, 0, MVC_secrets_DOWN, 0);
    CHECK(out.hover[1] == 0x0c);
    /* The five unqualified secrets cannot be reached. */
    for (i = 0; i < 6; i++)
        CHECK((secrets[i] == MVC_secrets_VENOM2) == seek(&s, 1, secrets[i]));
}

static void test_picks_and_cancel(void)
{
    MVC_secrets_config c = full_config();
    MVC_secrets_session s;
    uint32_t value;
    start(&s, &c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, 3);
    press(&s, 0, CANCEL);
    CHECK(out.event[0] == MVC_secrets_EVENT_BACK && s.phase == MVC_secrets_PICKING);
    choose(&s, 0, 0x14);
    /* The default second cell is taken, so the cursor moves to the next one. */
    CHECK(out.hover[0] == 0x20 && !seek(&s, 0, 0x14));
    press(&s, 0, CANCEL);
    CHECK(out.event[0] == MVC_secrets_EVENT_UNPICK && out.teams.id[0][0] == NONE);
    CHECK(out.hover[0] == 0x14);
    choose(&s, 0, MVC_secrets_ROLL);
    choose(&s, 0, 0x20);                        /* A variant and its relative may team. */
    CHECK(out.hover[0] == NONE && !out.load_request);
    press(&s, 0, CONFIRM);
    CHECK(out.event[0] == MVC_secrets_EVENT_NONE && s.count[0] == 2);

    /* Both sides may field the same fighter. A cancel beats the last pick. */
    choose(&s, 1, MVC_secrets_ROLL);
    (void)step(&s, CANCEL, CONFIRM, 0);
    CHECK(out.event[0] == MVC_secrets_EVENT_UNPICK && out.event[1] == MVC_secrets_EVENT_PICK);
    CHECK(!out.load_request && s.phase == MVC_secrets_PICKING);
    (void)step(&s, 0, 0, 0);
    (void)step(&s, CONFIRM, 0, 0);
    CHECK(out.load_request && s.phase == MVC_secrets_LOADING);
    (void)step(&s, 0, CANCEL, 0);               /* One request, no late cancel. */
    CHECK(!out.load_request && out.event[1] == MVC_secrets_EVENT_NONE && out.pass_mask == 0);

    /* Cancel has priority over confirm on the same step. */
    start(&s, &c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, 1);
    press(&s, 0, CANCEL | CONFIRM);
    CHECK(out.event[0] == MVC_secrets_EVENT_BACK && s.count[0] == 0);

    /* Random never repeats the first pick and never leaves the filter. */
    c.qualified[0] = UINT32_C(1) << mvc_secrets_index(MVC_secrets_ROLL);
    for (value = 0; value < 40; value++) {
        start(&s, &c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, 1);
        (void)step(&s, CHOOSE, 0, value);
        (void)step(&s, 0, 0, value);
        (void)step(&s, CHOOSE, 0, value);
        CHECK(out.load_request && out.teams.id[0][0] != out.teams.id[0][1]);
        CHECK(mvc_secrets_index(out.teams.id[0][0]) <= 15);
        CHECK(mvc_secrets_index(out.teams.id[0][1]) <= 15);
    }
    c.random_buttons = 0;
    start(&s, &c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, 1);
    press(&s, 0, CHOOSE);
    CHECK(out.event[0] == MVC_secrets_EVENT_NONE);

    c.allow_same_identity = 1;
    start(&s, &c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, 1);
    choose(&s, 0, MVC_secrets_ROLL);
    choose(&s, 0, MVC_secrets_ROLL);
    CHECK(out.load_request);
}

static void test_input_ownership(void)
{
    MVC_secrets_config c = full_config();
    MVC_secrets_session s, before;
    MVC_secrets_loaded loaded;
    MVC_secrets_output request;
    uint16_t held[2] = { 0, 0 };
    uint32_t values[2] = { 0, 0 };
    mvc_secrets_init(&s);
    (void)step(&s, CONFIRM, 0, 0);
    CHECK(s.phase == MVC_secrets_IDLE && out.pass_mask == 3 && out.event[0] == 0);

    /* The button that opened the screen must be released first. */
    CHECK(mvc_secrets_begin(&s, &c, 1, 0, 1, NULL) == MVC_secrets_OK);
    (void)step(&s, CONFIRM, 0, 0);
    (void)step(&s, CONFIRM | MVC_secrets_DOWN, 0, 0);
    CHECK(out.event[0] == MVC_secrets_EVENT_NONE && s.count[0] == 0);
    (void)step(&s, 0, CONFIRM, 0);
    CHECK(out.event[1] == MVC_secrets_EVENT_NONE && out.hover[1] == NONE);  /* Inactive side. */
    choose(&s, 0, MVC_secrets_LILITH);
    choose(&s, 0, 0x12);
    request = out;
    loaded = complete(&request);
    (void)step(&s, CONFIRM, 0, 0);
    CHECK(mvc_secrets_loader_result(&s, request.generation, &loaded) == MVC_secrets_OK);
    (void)step(&s, CONFIRM, 0, 0);
    CHECK(out.pass_mask == 2);                  /* The held confirm cannot become an attack. */
    (void)step(&s, 0, 0, 0);
    CHECK(out.pass_mask == 3);
    (void)step(&s, CONFIRM, 0, 0);
    CHECK(out.pass_mask == 3 && out.event[0] == MVC_secrets_EVENT_NONE);

    start(&s, &c, MVC_secrets_ALWAYS, 0, 1);
    (void)step(&s, CANCEL, 0, 0);
    mvc_secrets_end(&s);
    (void)step(&s, CANCEL, 0, 0);
    CHECK(out.pass_mask == 2 && s.phase == MVC_secrets_IDLE);

    before = s;
    held[1] = 0x0400;
    CHECK(mvc_secrets_step(&s, held, values, &out) == MVC_secrets_ERR_ARGUMENT);
    CHECK(memcmp(&s, &before, sizeof s) == 0);
    held[1] = 0;
    CHECK(mvc_secrets_step(NULL, held, values, &out) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_step(&s, held, values, NULL) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_begin(&s, &c, 1, 0, 0, NULL) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_begin(&s, &c, 1, 0, 4, NULL) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_begin(&s, &c, 1, 3, 1, NULL) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_begin(&s, NULL, 1, 0, 1, NULL) == MVC_secrets_ERR_ARGUMENT);
    CHECK(memcmp(&s, &before, sizeof s) == 0);
    s.phase = 99;
    CHECK(mvc_secrets_step(&s, held, values, &out) == MVC_secrets_ERR_STATE);
}

static void test_loader(void)
{
    MVC_secrets_config c = full_config();
    MVC_secrets_session s;
    MVC_secrets_output request;
    MVC_secrets_loaded loaded;
    MVC_secrets_setup setup;
    unsigned fault;
    for (fault = 0; fault < 5; fault++) {
        start(&s, &c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, 3);
        choose(&s, 0, 0x12);
        choose(&s, 0, MVC_secrets_SHADOW_LADY);
        choose(&s, 1, MVC_secrets_VENOM2);
        choose(&s, 1, 0x1a);
        request = out;
        loaded = complete(&request);
        CHECK(request.load_request);
        CHECK(mvc_secrets_loader_result(&s, (uint16_t)(request.generation - 1u), &loaded)
              == MVC_secrets_ERR_STATE && s.phase == MVC_secrets_LOADING);
        if (fault == 0)
            loaded.resources[0][1] = MVC_secrets_LOGIC | MVC_secrets_AUDIO;  /* No art. */
        if (fault == 1)
            loaded.teams.id[1][0] = 0x0c;       /* Venom loaded for Venom2. */
        if (fault == 2) {                       /* Pick order lost. */
            loaded.teams.id[0][0] = MVC_secrets_SHADOW_LADY;
            loaded.teams.id[0][1] = 0x12;
        }
        if (fault == 3)
            loaded.resources[1][1] = 0;
        CHECK(mvc_secrets_loader_result(&s, request.generation, fault == 4 ? NULL : &loaded)
              == MVC_secrets_ERR_RESOURCES);
        CHECK(mvc_secrets_get_setup(&s, &setup) == MVC_secrets_ERR_STATE);
        (void)step(&s, 0, 0, 0);
        CHECK(s.phase == MVC_secrets_PICKING && out.pass_mask == 0);
        CHECK(out.teams.id[0][0] == 0x12 && out.teams.id[0][1] == NONE);
        CHECK(out.hover[0] == MVC_secrets_SHADOW_LADY && out.hover[1] == 0x1a);

        /* Retry. The old reply no longer counts, even with the right teams. */
        loaded = complete(&request);
        (void)step(&s, CONFIRM, CONFIRM, 0);
        CHECK(out.load_request && out.generation != request.generation);
        CHECK(mvc_secrets_loader_result(&s, request.generation, &loaded) == MVC_secrets_ERR_STATE);
        CHECK(mvc_secrets_loader_result(&s, out.generation, &loaded) == MVC_secrets_OK);
        CHECK(mvc_secrets_loader_result(&s, out.generation, &loaded) == MVC_secrets_ERR_STATE);
    }

    /* A reply cannot outlive the screen that asked for it. */
    start(&s, &c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, 1);
    choose(&s, 0, 0x12);
    choose(&s, 0, 0x1a);
    request = out;
    loaded = complete(&request);
    mvc_secrets_end(&s);
    CHECK(mvc_secrets_begin(&s, &c, 1, 0, 1, NULL) == MVC_secrets_OK);
    (void)step(&s, 0, 0, 0);
    choose(&s, 0, 0x12);
    choose(&s, 0, 0x1a);
    CHECK(mvc_secrets_loader_result(&s, request.generation, &loaded) == MVC_secrets_ERR_STATE);
    CHECK(s.phase == MVC_secrets_LOADING);
    CHECK(mvc_secrets_loader_result(NULL, 0, &loaded) == MVC_secrets_ERR_ARGUMENT);

    s.generation = 0xffff;                      /* Wrap skips zero. */
    mvc_secrets_end(&s);
    CHECK(s.generation == 1);
}

static void test_original_and_switching(void)
{
    MVC_secrets_config c = full_config(), revoked;
    MVC_secrets_session s;
    MVC_secrets_setup original, direct, again;
    MVC_secrets_teams teams = { { { 0x2c, 0x14 }, { 0x12, 0x24 } } };
    MVC_secrets_loaded loaded;
    MVC_secrets_output request;
    unsigned input;
    start(&s, &c, MVC_secrets_ORIGINAL, MVC_secrets_VERSUS, 3);
    for (input = 0; input <= MVC_secrets_INPUTS; input++) {
        CHECK(step(&s, input, input ^ MVC_secrets_INPUTS, input) == MVC_secrets_OK);
        CHECK(out.pass_mask == 3 && !out.event[0] && !out.event[1] && !out.load_request);
    }
    CHECK(out.teams.id[0][0] == NONE && out.hover[0] == NONE);
    teams.id[1][1] = 0x22;
    CHECK(mvc_secrets_capture_original(&s, &teams) == MVC_secrets_ERR_INELIGIBLE);
    CHECK(s.phase == MVC_secrets_ARCADE_SELECT && s.teams.id[0][0] == NONE);
    teams.id[1][1] = 0x24;
    CHECK(mvc_secrets_capture_original(&s, &teams) == MVC_secrets_OK);
    CHECK(mvc_secrets_capture_original(&s, &teams) == MVC_secrets_ERR_STATE);
    CHECK(mvc_secrets_get_setup(&s, &original) == MVC_secrets_OK);
    CHECK(original.option == MVC_secrets_ORIGINAL && original.teams.id[0][0] == 0x2c);

    /* Direct selection starts on the old choices, also when made by code. */
    CHECK(mvc_secrets_begin(&s, &c, 1, 0, 3, &original) == MVC_secrets_OK);
    (void)step(&s, 0, 0, 0);
    CHECK(out.hover[0] == 0x2c && out.hover[1] == 0x12 && out.teams.id[0][0] == NONE);
    CHECK(mvc_secrets_capture_original(&s, &teams) == MVC_secrets_ERR_STATE);
    press(&s, 0, CONFIRM);
    CHECK(out.hover[0] == 0x14);
    press(&s, 0, CONFIRM);
    press(&s, 1, CONFIRM);
    CHECK(out.hover[1] == 0x24);
    press(&s, 1, CONFIRM);
    request = out;
    loaded = complete(&request);
    CHECK(mvc_secrets_loader_result(&s, request.generation, &loaded) == MVC_secrets_OK);
    CHECK(mvc_secrets_get_setup(&s, &direct) == MVC_secrets_OK);
    CHECK(memcmp(&direct.teams, &original.teams, sizeof direct.teams) == 0);

    /* Switching back: new selection is arcade only, both old setups can rematch. */
    CHECK(mvc_secrets_begin(&s, &c, 0, 0, 3, &direct) == MVC_secrets_OK);
    (void)step(&s, CONFIRM, CHOOSE, 7);
    CHECK(out.pass_mask == 3 && out.teams.id[0][0] == NONE && s.eligible == MVC_secrets_REGULAR_MASK);
    CHECK(mvc_secrets_get_setup(&s, &again) == MVC_secrets_ERR_STATE);
    CHECK(mvc_secrets_check_rematch(&c, &direct) == MVC_secrets_OK);
    CHECK(mvc_secrets_check_rematch(&c, &original) == MVC_secrets_OK);

    /* Withdrawing Lilith stops direct rematches and cursor restore only. */
    revoked = c;
    revoked.qualified[0] &= ~(UINT32_C(1) << mvc_secrets_index(MVC_secrets_LILITH));
    CHECK(mvc_secrets_check_rematch(&revoked, &direct) == MVC_secrets_ERR_INELIGIBLE);
    CHECK(mvc_secrets_check_rematch(&revoked, &original) == MVC_secrets_OK);
    CHECK(mvc_secrets_begin(&s, &revoked, 1, 0, 3, &direct) == MVC_secrets_OK);
    (void)step(&s, 0, 0, 0);
    CHECK(out.hover[0] == 0x12);
    revoked.supported_modes = 0;
    CHECK(mvc_secrets_check_rematch(&revoked, &direct) == MVC_secrets_ERR_INELIGIBLE);

    again = direct;
    again.teams.id[0][1] = again.teams.id[0][0];
    CHECK(mvc_secrets_check_rematch(&c, &again) == MVC_secrets_ERR_INELIGIBLE);
    again = direct;
    again.active_mask = 1;                      /* The inactive side still has a team. */
    CHECK(mvc_secrets_check_rematch(&c, &again) == MVC_secrets_ERR_ARGUMENT);
    again = direct;
    again.teams.id[1][0] = 0x22;
    CHECK(mvc_secrets_check_rematch(&c, &again) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_begin(&s, &c, 1, 0, 3, &again) == MVC_secrets_OK);
    (void)step(&s, 0, 0, 0);
    CHECK(out.hover[0] == 0x12);                /* A damaged setup is ignored. */

    /* A one player setup ignores the side the CPU owns. */
    start(&s, &c, MVC_secrets_ORIGINAL, MVC_secrets_ARCADE, 2);
    teams.id[0][0] = 0x22;
    CHECK(mvc_secrets_capture_original(&s, &teams) == MVC_secrets_OK);
    CHECK(mvc_secrets_get_setup(&s, &again) == MVC_secrets_OK);
    CHECK(again.teams.id[0][0] == NONE && again.teams.id[1][1] == 0x24);

    /* The option is latched: editing the caller's config changes nothing. */
    start(&s, &c, MVC_secrets_ALWAYS, MVC_secrets_VERSUS, 1);
    c.qualified[0] = 0;
    c.supported_modes = 0;
    CHECK(seek(&s, 0, MVC_secrets_ROLL));
}

/* Invented evidence. One secret gets a second form to exercise the form rule;
   neither the form list nor any row says anything about the real game. */
#define FULL_ROWS (7u * 8u * MVC_secrets_MODE_COUNT)
#define FAULTS 18u
static const MVC_secrets_build test_build = { 0x1234u, { 1, 1, 1, 1, 3, 1 } };
static MVC_secrets_observation rows[FULL_ROWS + 1u];
static size_t row_count;

static void add_rows(unsigned secret, unsigned mode, unsigned route)
{
    unsigned form, place;
    for (form = 0; form < MVC_secrets_FORM_LIMIT; form++) {
        if (!(test_build.forms[secret] & (1u << form)))
            continue;
        for (place = 0; place < 4; place++) {
            MVC_secrets_observation *row = &rows[row_count++];
            row->build_id = test_build.build_id;
            row->mode = (uint8_t)mode;
            row->side = (uint8_t)(place & 1u);
            row->slot = (uint8_t)(place >> 1);
            row->route = (uint8_t)route;
            row->fighter = row->loaded = secrets[secret];
            row->form = (uint8_t)form;
            row->passed = MVC_secrets_ALL_EVIDENCE;
            row->failed = 0;
        }
    }
}

static void all_rows(void)
{
    unsigned secret, mode;
    row_count = 0;
    for (secret = 0; secret < 6; secret++)
        for (mode = 0; mode < MVC_secrets_MODE_COUNT; mode++) {
            add_rows(secret, mode, MVC_secrets_ORIGINAL);
            add_rows(secret, mode, MVC_secrets_ALWAYS);
        }
    CHECK(row_count == FULL_ROWS);
}

/* Derives from the current rows and compares each mode. */
static int masks_are(const MVC_secrets_build *build, uint32_t versus,
                     uint32_t practice, uint32_t arcade)
{
    uint32_t mask[MVC_secrets_MODE_COUNT];
    memset(mask, 0xff, sizeof mask);
    return mvc_secrets_qualify(build, rows, row_count, mask) == MVC_secrets_OK
        && mask[MVC_secrets_VERSUS] == versus && mask[MVC_secrets_PRACTICE] == practice
        && mask[MVC_secrets_ARCADE] == arcade;
}

static void spoil(MVC_secrets_observation *row, unsigned fault)
{
    if (fault < 5)                              /* One kind of evidence missing. */
        row->passed = (uint8_t)(MVC_secrets_ALL_EVIDENCE & ~(1u << fault));
    else if (fault < 10)                        /* One kind seen to fail. */
        row->failed = (uint8_t)(1u << (fault - 5u));
    else if (fault == 10)
        row->side = (uint8_t)(1u - row->side);
    else if (fault == 11)
        row->slot = (uint8_t)(1u - row->slot);
    else if (fault == 12)
        row->route = (uint8_t)(1u - row->route);
    else if (fault == 13)
        row->form = 7;                          /* Not a listed form. */
    else if (fault == 14)
        row->build_id++;
    else if (fault == 15)
        row->loaded = 0x0c;                     /* The game loaded Venom. */
    else if (fault == 16)
        row->mode = (uint8_t)((row->mode + 1u) % MVC_secrets_MODE_COUNT);
    else
        row->fighter = row->loaded = (uint8_t)(row->fighter == 0x10 ? 0x24 : 0x10);
}

static void test_qualify_rows(void)
{
    const uint32_t all = MVC_secrets_SECRET_MASK;
    const uint32_t roll = UINT32_C(1) << 15;
    MVC_secrets_build build = test_build;
    MVC_secrets_observation saved;
    uint32_t mask[MVC_secrets_MODE_COUNT];
    unsigned fault, i;
    size_t row;

    row_count = 0;
    CHECK(masks_are(&build, 0, 0, 0));          /* No evidence, nothing offered. */
    all_rows();
    CHECK(masks_are(&build, all, all, all));

    /* Any single flaw removes that fighter from that mode, and nothing else. */
    for (row = 0; row < row_count; row++)
        for (fault = 0; fault < FAULTS; fault++) {
            uint32_t want[MVC_secrets_MODE_COUNT] = { 0, 0, 0 };
            saved = rows[row];
            want[0] = want[1] = want[2] = all;
            want[saved.mode] &= ~(UINT32_C(1) << mvc_secrets_index(saved.fighter));
            spoil(&rows[row], fault);
            CHECK(masks_are(&build, want[0], want[1], want[2]));
            rows[row] = saved;
        }

    /* Two partial rows for one path add up. */
    rows[row_count] = rows[0];
    rows[0].passed = MVC_secrets_ALL_RESOURCES;
    rows[row_count++].passed = MVC_secrets_PALETTE | MVC_secrets_MOVEMENT;
    CHECK(masks_are(&build, all, all, all));
    /* A second run that disagrees withdraws the fighter. From an old build
       neither its failure nor its damaged fields matter. */
    all_rows();
    rows[row_count] = rows[0];
    rows[row_count++].failed = MVC_secrets_ART;
    CHECK(masks_are(&build, all & ~roll, all, all));
    rows[FULL_ROWS].build_id--;
    rows[FULL_ROWS].mode = 99;
    CHECK(masks_are(&build, all, all, all));

    all_rows();
    build.forms[0] = 0;                         /* Forms unknown. */
    CHECK(masks_are(&build, all & ~roll, all & ~roll, all & ~roll));
    build.forms[0] = 3;                         /* A form nobody observed. */
    CHECK(masks_are(&build, all & ~roll, all & ~roll, all & ~roll));
    build = test_build;
    build.build_id++;                           /* Every row is now stale. */
    CHECK(masks_are(&build, 0, 0, 0));

    /* Errors clear the old masks. */
    build = test_build;
    for (i = 0; i < 12; i++) {
        const MVC_secrets_build *use = &build;
        const MVC_secrets_observation *list = rows;
        MVC_secrets_observation *last = &rows[row_count - 1u];
        saved = *last;
        build.build_id = test_build.build_id;
        if (i == 0) last->mode = MVC_secrets_MODE_COUNT;
        if (i == 1) last->side = 2;
        if (i == 2) last->slot = 2;
        if (i == 3) last->route = 2;
        if (i == 4) last->form = MVC_secrets_FORM_LIMIT;
        if (i == 5) last->passed = 32;
        if (i == 6) last->failed = 32;
        if (i == 7) last->fighter = last->loaded = 0x0c;    /* A regular. */
        if (i == 8) last->fighter = last->loaded = 0x22;
        if (i == 9) build.build_id = 0;
        if (i == 10) use = NULL;
        if (i == 11) list = NULL;
        memset(mask, 0xff, sizeof mask);
        CHECK(mvc_secrets_qualify(use, list, row_count, mask) == MVC_secrets_ERR_ARGUMENT);
        CHECK(!mask[0] && !mask[1] && !mask[2]);
        *last = saved;
    }
    build = test_build;
    CHECK(mvc_secrets_qualify(&build, rows, row_count, NULL) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_qualify(&build, NULL, 0, mask) == MVC_secrets_OK && !mask[0]);
}

/* Each secret alone in each mode, from rows to a pick on either side. */
static void test_qualify_selection(void)
{
    MVC_secrets_config c;
    MVC_secrets_session s;
    MVC_secrets_setup setup;
    MVC_secrets_loaded loaded;
    MVC_secrets_build changed = test_build;
    unsigned i, other, mode, m, side;
    changed.build_id++;
    for (i = 0; i < 6; i++)
        for (mode = 0; mode < MVC_secrets_MODE_COUNT; mode++) {
            mvc_secrets_default_config(&c);
            c.supported_modes = 7;

            /* One route alone leaves the cursor codes in charge. */
            for (m = 0; m < 2; m++) {
                row_count = 0;
                add_rows(i, mode, m);
                CHECK(mvc_secrets_qualify(&test_build, rows, row_count, c.qualified) == MVC_secrets_OK);
                start(&s, &c, MVC_secrets_ALWAYS, (uint8_t)mode, 3);
                CHECK(s.phase == MVC_secrets_ARCADE_SELECT && out.pass_mask == 3);
            }

            row_count = 0;
            add_rows(i, mode, MVC_secrets_ORIGINAL);
            add_rows(i, mode, MVC_secrets_ALWAYS);
            CHECK(mvc_secrets_qualify(&test_build, rows, row_count, c.qualified) == MVC_secrets_OK);
            CHECK(mvc_secrets_check_config(&c) == MVC_secrets_OK);
            for (m = 0; m < MVC_secrets_MODE_COUNT; m++)
                CHECK(c.qualified[m] == (m == mode
                      ? UINT32_C(1) << (MVC_secrets_REGULAR_COUNT + i) : 0u));
            start(&s, &c, MVC_secrets_ORIGINAL, (uint8_t)mode, 3);
            CHECK(s.phase == MVC_secrets_ARCADE_SELECT && s.eligible == MVC_secrets_REGULAR_MASK);

            for (side = 0; side < 2; side++) {
                start(&s, &c, MVC_secrets_ALWAYS, (uint8_t)mode, (uint8_t)(1u << side));
                for (other = 0; other < 6; other++)
                    if (other != i)
                        CHECK(!seek(&s, side, secrets[other]));
                choose(&s, side, secrets[i]);
                choose(&s, side, 0x14);
                CHECK(out.load_request);
                loaded = complete(&out);
                CHECK(mvc_secrets_loader_result(&s, out.generation, &loaded) == MVC_secrets_OK);
                CHECK(mvc_secrets_get_setup(&s, &setup) == MVC_secrets_OK);
                CHECK(setup.teams.id[side][0] == secrets[i]);
                CHECK(mvc_secrets_check_rematch(&c, &setup) == MVC_secrets_OK);
            }

            /* The same rows do not carry over to a new build. */
            CHECK(mvc_secrets_qualify(&changed, rows, row_count, c.qualified) == MVC_secrets_OK);
            CHECK(mvc_secrets_check_rematch(&c, &setup) == MVC_secrets_ERR_INELIGIBLE);
            start(&s, &c, MVC_secrets_ALWAYS, (uint8_t)mode, 3);
            CHECK(s.phase == MVC_secrets_ARCADE_SELECT && out.pass_mask == 3);
            setup.option = MVC_secrets_ORIGINAL;    /* A code pick still rematches. */
            CHECK(mvc_secrets_check_rematch(&c, &setup) == MVC_secrets_OK);
        }
}

typedef struct Store {
    uint8_t bytes[16];
    size_t length;
    int present, read_status, write_status, damage;
    unsigned writes;
} Store;

static int store_read(void *context, uint8_t *bytes, size_t capacity, size_t *length)
{
    Store *store = (Store *)context;
    if (store->read_status)
        return store->read_status;
    if (!store->present)
        return MVC_secrets_ERR_MISSING;
    *length = store->length;
    memcpy(bytes, store->bytes, store->length < capacity ? store->length : capacity);
    return MVC_secrets_OK;
}

static int store_write(void *context, const uint8_t *bytes, size_t length)
{
    Store *store = (Store *)context;
    store->writes++;
    if (store->write_status)
        return store->write_status;
    memcpy(store->bytes, bytes, length);
    store->length = length;
    store->present = 1;
    if (store->damage)
        store->bytes[4] ^= 1;
    return MVC_secrets_OK;
}

/* Table-free check of the module's CRC by a different formulation. */
static uint16_t reference_crc(const uint8_t *bytes, size_t length)
{
    uint32_t crc = 0xffffu;
    while (length--) {
        uint32_t x = ((crc >> 8) ^ *bytes++) & 0xffu;
        x ^= x >> 4;
        crc = ((crc << 8) ^ (x << 12) ^ (x << 5) ^ x) & 0xffffu;
    }
    return (uint16_t)crc;
}

static void seal(uint8_t *bytes)
{
    uint16_t crc = reference_crc(bytes, 6);
    bytes[6] = (uint8_t)(crc >> 8);
    bytes[7] = (uint8_t)(crc & 0xffu);
}

static void test_storage(void)
{
    static const uint8_t digits[9] = { '1', '2', '3', '4', '5', '6', '7', '8', '9' };
    static const uint8_t header[6] = { 0x4d, 0x53, 0x43, 1, 1, 0 };
    uint8_t record[8], copy[8], option = 9;
    unsigned bit;
    size_t length;
    Store store;
    MVC_secrets_storage io;
    CHECK(reference_crc(digits, 9) == 0x29b1);
    for (option = 0; option < 2; option++) {
        uint8_t decoded = 9;
        CHECK(mvc_secrets_encode(option, record, sizeof record) == MVC_secrets_OK);
        CHECK(mvc_secrets_decode(record, sizeof record, &decoded) == MVC_secrets_OK);
        CHECK(decoded == option);
    }
    CHECK(memcmp(record, header, 6) == 0);
    memcpy(copy, record, 8);
    seal(copy);
    CHECK(memcmp(copy, record, 8) == 0);
    for (bit = 0; bit < 64; bit++) {            /* Every single bit flip is refused. */
        memcpy(copy, record, 8);
        copy[bit / 8] = (uint8_t)(copy[bit / 8] ^ (1u << (bit % 8)));
        option = 9;
        CHECK(mvc_secrets_decode(copy, 8, &option) == MVC_secrets_ERR_CORRUPT);
        CHECK(option == MVC_secrets_ORIGINAL);
    }
    for (bit = 3; bit < 6; bit++) {             /* Valid CRC, unknown contents. */
        memcpy(copy, record, 8);
        copy[bit] = 2;
        seal(copy);
        CHECK(mvc_secrets_decode(copy, 8, &option) == MVC_secrets_ERR_CORRUPT);
    }
    for (length = 0; length < 8; length++)
        CHECK(mvc_secrets_decode(record, length, &option) == MVC_secrets_ERR_CORRUPT);
    CHECK(mvc_secrets_decode(NULL, 8, &option) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_encode(2, copy, 8) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_encode(1, copy, 7) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_option_from_byte(1, &option) == MVC_secrets_OK && option == 1);
    CHECK(mvc_secrets_option_from_byte(0xff, &option) == MVC_secrets_ERR_CORRUPT && option == 0);

    memset(&store, 0, sizeof store);
    io.context = &store;
    io.read = store_read;
    io.write = store_write;
    option = 9;
    CHECK(mvc_secrets_load(&io, &option) == MVC_secrets_ERR_MISSING && option == 0);
    CHECK(store.writes == 0);
    CHECK(mvc_secrets_save(&io, MVC_secrets_ALWAYS) == MVC_secrets_OK);
    CHECK(store.writes == 1 && store.length == 8);
    CHECK(mvc_secrets_load(&io, &option) == MVC_secrets_OK && option == MVC_secrets_ALWAYS);
    store.length = 9;                           /* Too long, with a good prefix. */
    CHECK(mvc_secrets_load(&io, &option) == MVC_secrets_ERR_CORRUPT && option == 0);
    store.length = 8;
    store.write_status = MVC_secrets_ERR_STORAGE;   /* Full: the old record stays. */
    CHECK(mvc_secrets_save(&io, MVC_secrets_ORIGINAL) == MVC_secrets_ERR_STORAGE);
    CHECK(mvc_secrets_load(&io, &option) == MVC_secrets_OK && option == MVC_secrets_ALWAYS);
    store.write_status = 0;
    store.damage = 1;
    CHECK(mvc_secrets_save(&io, MVC_secrets_ORIGINAL) == MVC_secrets_ERR_VERIFY);
    store.damage = 0;
    store.read_status = MVC_secrets_ERR_STORAGE;
    CHECK(mvc_secrets_load(&io, &option) == MVC_secrets_ERR_STORAGE && option == 0);
    store.writes = 0;
    CHECK(mvc_secrets_save(&io, 2) == MVC_secrets_ERR_ARGUMENT && store.writes == 0);
    io.read = NULL;
    CHECK(mvc_secrets_save(&io, 1) == MVC_secrets_ERR_ARGUMENT && store.writes == 0);
    CHECK(mvc_secrets_load(&io, &option) == MVC_secrets_ERR_ARGUMENT);
    CHECK(mvc_secrets_load(NULL, &option) == MVC_secrets_ERR_ARGUMENT);
}

int main(void)
{
    test_roster();
    test_config_and_eligibility();
    test_random();
    test_direct_matrix();
    test_navigation();
    test_picks_and_cancel();
    test_input_ownership();
    test_loader();
    test_original_and_switching();
    test_qualify_rows();
    test_qualify_selection();
    test_storage();
    printf("HOST home_secrets: %u checks, %u failures\n", checks, failures);
    printf("sizes: config %u, session %u, output %u, setup %u, build %u, observation %u\n",
           (unsigned)sizeof(MVC_secrets_config), (unsigned)sizeof(MVC_secrets_session),
           (unsigned)sizeof(MVC_secrets_output), (unsigned)sizeof(MVC_secrets_setup),
           (unsigned)sizeof(MVC_secrets_build), (unsigned)sizeof(MVC_secrets_observation));
    return failures ? 1 : 0;
}
