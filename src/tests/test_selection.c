/* HOST unit tests for HOME-06 selection logic. Exit 0 means every check passed. */
#include "home_selection.h"

#include <stdio.h>
#include <string.h>

#define B1 MVC_selection_BUTTON1
#define B4 MVC_selection_BUTTON4
#define UP MVC_selection_UP
#define DOWN MVC_selection_DOWN
#define LEFT MVC_selection_LEFT
#define RIGHT MVC_selection_RIGHT

static unsigned checks, failures;

static void check(int ok, const char *text, int line)
{
    checks++;
    if (!ok) {
        failures++;
        printf("FAIL line %d: %s\n", line, text);
    }
}
#define CHECK(x) check((x) != 0, #x, __LINE__)

static MVC_selection_config config(void)
{
    MVC_selection_config c;
    memset(&c, 0, sizeof c);
    c.fighter_mask = MVC_selection_ALL_FIGHTERS;
    c.partner_mask = MVC_selection_NAMED_PARTNERS; /* synthetic: all qualified */
    c.seed = 13885u;
    c.stage_mask = 0x00ffu;
    c.confirm_mask = B1 | MVC_selection_BUTTON2;
    c.cancel_mask = B4;
    c.session = 7u;
    c.pad[1] = 1u;
    return c;
}

static MVC_selection_setup sample_setup(void)
{
    MVC_selection_setup s;
    memset(&s, 0, sizeof s);
    s.fighters[0][0] = 0x20u;
    s.fighters[0][1] = 0x06u;
    s.fighters[1][0] = 0x1eu;
    s.fighters[1][1] = 0x1au;
    s.buttons[0][0] = 0u;
    s.buttons[0][1] = 5u;
    s.buttons[1][0] = 2u;
    s.buttons[1][1] = (uint8_t)MVC_selection_BUTTON_UNKNOWN;
    s.partner[0] = 11u;
    s.partner[1] = 19u;
    s.stage = 3u;
    s.seed = 0x89abcdefu;
    return s;
}

static MVC_selection_intent send(MVC_selection_state *s, unsigned p1, unsigned p2)
{
    MVC_selection_intent intent;
    uint16_t held[2];
    held[0] = (uint16_t)p1;
    held[1] = (uint16_t)p2;
    CHECK(mvc_selection_update(s, held, &intent) == MVC_selection_OK);
    return intent;
}

/* Press then release. Returns the intent of the press. */
static MVC_selection_intent tap2(MVC_selection_state *s, unsigned p1, unsigned p2)
{
    MVC_selection_intent intent = send(s, p1, p2);
    (void)send(s, 0, 0);
    return intent;
}

static MVC_selection_intent tap(MVC_selection_state *s, unsigned pad, unsigned keys)
{
    return pad ? tap2(s, 0, keys) : tap2(s, keys, 0);
}

static void start(MVC_selection_state *s, const MVC_selection_config *c,
                  const MVC_selection_setup *previous)
{
    CHECK(mvc_selection_begin(s, c, previous, NULL) == MVC_selection_OK);
    (void)send(s, 0, 0);
}

static MVC_selection_view view(const MVC_selection_state *s, unsigned player)
{
    MVC_selection_view v;
    memset(&v, 0, sizeof v);
    CHECK(mvc_selection_get_view(s, (uint8_t)player, &v) == MVC_selection_OK);
    return v;
}

static MVC_selection_observed observe(const MVC_selection_intent *commit)
{
    MVC_selection_observed o;
    memset(&o, 0, sizeof o);
    o.token = commit->token;
    o.resident = MVC_selection_ALL_RESOURCES;
    memcpy(o.fighters, commit->setup.fighters, sizeof o.fighters);
    memcpy(o.partner, commit->setup.partner, sizeof o.partner);
    o.stage = commit->setup.stage;
    return o;
}

static MVC_selection_intent confirm_all(MVC_selection_state *s)
{
    MVC_selection_intent intent;
    unsigned i;
    memset(&intent, 0, sizeof intent);
    for (i = 0; i < 4u; i++)
        intent = tap2(s, B1, B1);
    return intent;
}

static void test_identities(void)
{
    static const uint8_t grid[21] = {
        0x16, 0x12, 0x1a, 0x1e, 0x14, 0x20, 0x1c, 0x0e, 0x18, 0x04, 0x0c,
        0x06, 0x0a, 0x02, 0x08, 0x10, 0x24, 0x26, 0x28, 0x2a, 0x2c };
    uint32_t seen = 0;
    unsigned i, known = 0;
    for (i = 0; i < 21u; i++) {
        CHECK(mvc_selection_cell_fighter((uint8_t)i) == grid[i]);
        seen |= MVC_selection_FIGHTER_BIT(grid[i]);
        if (i == 14u)
            CHECK(seen == MVC_selection_NORMAL_FIGHTERS);
    }
    CHECK(seen == MVC_selection_ALL_FIGHTERS);
    CHECK(mvc_selection_cell_fighter(21u) == MVC_selection_RANDOM);
    CHECK(mvc_selection_cell_fighter(24u) == MVC_selection_NO_FIGHTER);
    for (i = 0; i < 256u; i++) {
        uint8_t ok = mvc_selection_fighter_known((uint8_t)i);
        known += ok;
        CHECK((mvc_selection_fighter_name((uint8_t)i) != NULL) == (ok != 0));
    }
    CHECK(known == 21u);
    CHECK(!mvc_selection_fighter_known(0u));
    CHECK(!mvc_selection_fighter_known(0x22u)); /* Onslaught / none */
    CHECK(!mvc_selection_fighter_known(0x13u));
    CHECK(strcmp(mvc_selection_fighter_name(0x12u), "RYU") == 0);
    CHECK(strcmp(mvc_selection_fighter_name(0x2cu), "LILITH") == 0);
    CHECK(strcmp(mvc_selection_partner_name(0u), "LOU") == 0);
    CHECK(strcmp(mvc_selection_partner_name(0x2cu / 4u), "THOR") == 0);
    CHECK(strcmp(mvc_selection_partner_name(19u), "JUBILEE") == 0);
    CHECK(mvc_selection_partner_name(20u) == NULL);
    CHECK(mvc_selection_partner_name(21u) == NULL);
    CHECK(mvc_selection_partner_name(255u) == NULL);
}

/* Synthetic facts only. None describes a real partner. */
static void fill_partners(MVC_selection_partner_info table[MVC_selection_PARTNER_COUNT])
{
    unsigned i;
    for (i = 0; i < MVC_selection_PARTNER_COUNT; i++) {
        table[i].attack = "SYNTHETIC";
        table[i].uses = 1u;
        table[i].attack_verified = 1u;
        table[i].uses_verified = 1u;
        table[i].available = 1u;
    }
}

static void test_partner_catalog(void)
{
    MVC_selection_partner_info table[MVC_selection_PARTNER_COUNT];
    memset(table, 0, sizeof table);
    CHECK(mvc_selection_partner_mask(table, MVC_selection_PARTNER_COUNT) == 0u);
    fill_partners(table);
    CHECK(mvc_selection_partner_mask(table, MVC_selection_PARTNER_COUNT)
          == MVC_selection_NAMED_PARTNERS);
    CHECK(mvc_selection_partner_mask(table, 3u) == 7u);
    table[0].attack_verified = 0u;
    table[1].uses_verified = 0u;
    table[2].attack = NULL;
    table[3].attack = "";
    table[4].uses = 0u;
    table[5].available = 0u;
    CHECK(mvc_selection_partner_mask(table, 8u) == 0xc0u);
    CHECK(mvc_selection_partner_mask(NULL, 8u) == 0u);
}

static void test_bad_config(void)
{
    MVC_selection_config good = config(), c;
    MVC_selection_state s, before;
    MVC_selection_setup bad = sample_setup();
    uint16_t dropped = 0x5555u;

    memset(&s, 0xa5, sizeof s);
    before = s;
#define REJECT(change, want) do { c = good; change; \
        CHECK(mvc_selection_begin(&s, &c, NULL, &dropped) == (want)); } while (0)
    REJECT(c.confirm_mask = 0u, MVC_selection_BAD_CONFIG);
    REJECT(c.cancel_mask = 0u, MVC_selection_BAD_CONFIG);
    REJECT(c.cancel_mask = B1, MVC_selection_BAD_CONFIG);
    REJECT(c.confirm_mask = UP, MVC_selection_BAD_CONFIG);
    REJECT(c.flags = 0x80u, MVC_selection_BAD_CONFIG);
    REJECT(c.pad[0] = 2u, MVC_selection_BAD_CONFIG);
    REJECT(c.reserved = 1u, MVC_selection_BAD_CONFIG);
    REJECT(c.fighter_mask |= MVC_selection_FIGHTER_BIT(0x22u), MVC_selection_BAD_CONFIG);
    REJECT(c.partner_mask |= 1u << 20, MVC_selection_BAD_CONFIG);
    REJECT(c.partner_mask = 0u, MVC_selection_NO_PARTNERS);
    REJECT(c.fighter_mask = MVC_selection_FIGHTER_BIT(0x12u), MVC_selection_NO_FIGHTERS);
    REJECT(c.fighter_mask = MVC_selection_SECRET_FIGHTERS, MVC_selection_NO_FIGHTERS);
    REJECT(c.pad[1] = (uint8_t)MVC_selection_SIDE_KEEP, MVC_selection_BAD_SETUP);
    REJECT((c.pad[1] = (uint8_t)MVC_selection_SIDE_KEEP,
            c.flags = MVC_selection_USE_ARCADE), MVC_selection_BAD_CONFIG);
#undef REJECT
    bad.fighters[0][0] = 0x22u;
    CHECK(mvc_selection_begin(&s, &good, &bad, &dropped) == MVC_selection_BAD_SETUP);
    CHECK(mvc_selection_begin(NULL, &good, NULL, NULL) == MVC_selection_BAD_ARGUMENT);
    CHECK(mvc_selection_begin(&s, NULL, NULL, NULL) == MVC_selection_BAD_ARGUMENT);
    CHECK(memcmp(&s, &before, sizeof s) == 0);
    CHECK(dropped == 0x5555u);
}

static void test_default_flow(void)
{
    MVC_selection_config c = config();
    MVC_selection_state s;
    MVC_selection_intent intent;
    MVC_selection_view v;
    start(&s, &c, NULL);
    CHECK(view(&s, 0).fighter == 0x12u); /* arcade cursor starts */
    CHECK(view(&s, 1).fighter == 0x0eu);
    (void)tap2(&s, B1, MVC_selection_BUTTON2);
    v = view(&s, 0);
    CHECK(v.step == MVC_selection_STEP_SECOND && v.fighter == 0x14u && v.picks[0] == 0x12u);
    CHECK(view(&s, 1).fighter == 0x0cu);
    (void)tap2(&s, B1, B1);
    (void)tap2(&s, DOWN, 0);               /* P1 reverses the order */
    (void)tap2(&s, B1, B1);
    (void)tap2(&s, DOWN, UP);              /* P1 to partner 1, P2 to Random */
    CHECK(view(&s, 0).partner == 1u);
    CHECK(view(&s, 1).partner == MVC_selection_RANDOM);
    (void)tap2(&s, 0, UP);
    CHECK(view(&s, 1).partner == 19u);
    intent = tap(&s, 0, B1);
    CHECK(intent.kind == MVC_selection_INTENT_NONE); /* waits for P2 */
    CHECK(view(&s, 0).step == MVC_selection_STEP_DONE);
    CHECK(mvc_selection_set_stage(&s, 5u) == MVC_selection_OK);
    intent = tap(&s, 1, B1);
    CHECK(intent.kind == MVC_selection_INTENT_COMMIT);
    CHECK(intent.setup.fighters[0][0] == 0x14u && intent.setup.fighters[0][1] == 0x12u);
    CHECK(intent.setup.fighters[1][0] == 0x0eu && intent.setup.fighters[1][1] == 0x0cu);
    CHECK(intent.setup.buttons[1][0] == 1u && intent.setup.buttons[1][1] == 0u);
    CHECK(intent.setup.partner[0] == 1u && intent.setup.partner[1] == 19u);
    CHECK(intent.setup.stage == 5u && intent.setup.seed == c.seed);
    CHECK(intent.missing == MVC_selection_ALL_RESOURCES);
    CHECK(mvc_selection_setup_valid(&intent.setup));
    CHECK(mvc_selection_set_stage(&s, 1u) == MVC_selection_BAD_PHASE);
    CHECK(tap2(&s, B1, B1).kind == MVC_selection_INTENT_NONE); /* one commit only */
}

static void test_input_edges(void)
{
    MVC_selection_config c = config();
    MVC_selection_state s, before;
    MVC_selection_intent intent;
    uint16_t held[2] = { B1, 0 };
    unsigned i;

    /* A button held through begin must be released first. */
    CHECK(mvc_selection_begin(&s, &c, NULL, NULL) == MVC_selection_OK);
    for (i = 0; i < 5u; i++)
        (void)send(&s, B1, B1);
    CHECK(view(&s, 0).step == MVC_selection_STEP_FIRST);
    (void)send(&s, 0, 0);
    for (i = 0; i < 5u; i++)
        (void)send(&s, B1, 0);
    CHECK(view(&s, 0).step == MVC_selection_STEP_SECOND);
    CHECK(view(&s, 1).step == MVC_selection_STEP_FIRST);
    (void)send(&s, 0, 0);

    (void)tap(&s, 0, B1 | B4); /* cancel wins */
    CHECK(view(&s, 0).step == MVC_selection_STEP_FIRST);
    (void)tap(&s, 0, UP | DOWN | LEFT | RIGHT);
    CHECK(view(&s, 0).fighter == 0x12u);
    (void)tap(&s, 0, MVC_selection_BUTTON6); /* unassigned button */
    CHECK(view(&s, 0).step == MVC_selection_STEP_FIRST);

    before = s;
    held[0] = 0x0400u;
    CHECK(mvc_selection_update(&s, held, &intent) == MVC_selection_BAD_INPUT);
    CHECK(memcmp(&s, &before, sizeof s) == 0);
    CHECK(mvc_selection_update(&s, NULL, &intent) == MVC_selection_BAD_ARGUMENT);
    memset(&s, 0, sizeof s);
    held[0] = 0;
    CHECK(mvc_selection_update(&s, held, &intent) == MVC_selection_BAD_PHASE);
}

static void test_cancel_and_exit(void)
{
    MVC_selection_config c = config();
    MVC_selection_state s;
    MVC_selection_intent intent;
    unsigned i;
    start(&s, &c, NULL);
    for (i = 0; i < 4u; i++)
        (void)tap(&s, 0, B1);
    for (i = 4; i > 0; i--) {
        CHECK(view(&s, 0).step == i);
        (void)tap(&s, 0, B4);
    }
    CHECK(view(&s, 0).step == MVC_selection_STEP_FIRST);
    (void)tap(&s, 0, B4);
    CHECK(view(&s, 0).step == MVC_selection_STEP_EXIT_ASK);
    (void)tap(&s, 0, B4);
    CHECK(view(&s, 0).step == MVC_selection_STEP_FIRST);
    (void)tap(&s, 1, B4);
    intent = tap(&s, 1, B1);
    CHECK(intent.kind == MVC_selection_INTENT_EXIT && intent.player == 1u);
    CHECK(tap2(&s, B1, B1).kind == MVC_selection_INTENT_NONE);

    /* A cancel in the same sample as the other side's last confirm holds the commit. */
    start(&s, &c, NULL);
    for (i = 0; i < 4u; i++)
        (void)tap(&s, 0, B1);
    for (i = 0; i < 3u; i++)
        (void)tap(&s, 1, B1);
    CHECK(tap2(&s, B4, B1).kind == MVC_selection_INTENT_NONE);
    CHECK(tap(&s, 0, B1).kind == MVC_selection_INTENT_COMMIT);

    /* Exit outranks a commit. Simultaneous exits name player 0. */
    start(&s, &c, NULL);
    (void)tap2(&s, B4, B4);
    intent = tap2(&s, B1, B1);
    CHECK(intent.kind == MVC_selection_INTENT_EXIT && intent.player == 0u);
}

/* Every open cell is reachable and no locked cell is ever visited. */
static uint32_t reach(uint32_t fighters, uint8_t flags, int second, int *locked)
{
    static const unsigned keys[4] = { UP, DOWN, LEFT, RIGHT };
    MVC_selection_config c = config();
    MVC_selection_state queue[MVC_selection_GRID_CELLS];
    uint32_t seen = 0, found = 0;
    unsigned head = 0, tail = 0, k;
    c.fighter_mask = fighters;
    c.flags = flags;
    start(&queue[0], &c, NULL);
    if (second)
        (void)tap(&queue[0], 0, B1);
    seen |= 1u << view(&queue[0], 0).cell;
    tail = 1u;
    while (head < tail) {
        MVC_selection_view v = view(&queue[head], 0);
        if (v.fighter != MVC_selection_RANDOM) {
            found |= MVC_selection_FIGHTER_BIT(v.fighter);
            if (!mvc_selection_can_pick(&queue[head], 0, v.fighter))
                *locked = 1;
        }
        for (k = 0; k < 4u; k++) {
            MVC_selection_state next = queue[head];
            uint32_t bit;
            (void)tap(&next, 0, keys[k]);
            bit = 1u << view(&next, 0).cell;
            if (!(seen & bit) && tail < MVC_selection_GRID_CELLS) {
                seen |= bit;
                queue[tail++] = next;
            }
        }
        head++;
    }
    CHECK((seen >> 21) == 7u); /* Random is reachable in all columns */
    return found;
}

static void test_grid(void)
{
    static const uint32_t masks[] = {
        MVC_selection_ALL_FIGHTERS, MVC_selection_NORMAL_FIGHTERS,
        0x00000104u, 0x00400002u, 0x00005554u, 0x00140088u };
    unsigned i;
    int locked = 0;
    for (i = 0; i < sizeof masks / sizeof masks[0]; i++)
        CHECK(reach(masks[i], MVC_selection_SECRETS_ALWAYS, 0, &locked) == masks[i]);
    CHECK(reach(MVC_selection_ALL_FIGHTERS, 0, 0, &locked) == MVC_selection_NORMAL_FIGHTERS);
    /* Ryu is taken on the second step unless duplicates are allowed. */
    CHECK(reach(MVC_selection_NORMAL_FIGHTERS, 0, 1, &locked)
          == (MVC_selection_NORMAL_FIGHTERS & ~MVC_selection_FIGHTER_BIT(0x12u)));
    CHECK(reach(MVC_selection_NORMAL_FIGHTERS, MVC_selection_ALLOW_SAME_FIGHTER, 1, &locked)
          == MVC_selection_NORMAL_FIGHTERS);
    CHECK(!locked);
}

static void test_same_fighter(void)
{
    MVC_selection_config c = config();
    MVC_selection_state s;
    MVC_selection_intent intent;
    unsigned i;
    start(&s, &c, NULL);
    (void)tap(&s, 0, DOWN); /* first pick takes the second cursor's fighter */
    CHECK(view(&s, 0).fighter == 0x14u);
    CHECK(mvc_selection_can_pick(&s, 0, 0x14u));
    (void)tap(&s, 0, B1);
    CHECK(!mvc_selection_can_pick(&s, 0, 0x14u));
    CHECK(view(&s, 0).fighter == 0x20u);
    CHECK(mvc_selection_can_pick(&s, 1, 0x14u)); /* mirror across teams is legal */
    CHECK(!mvc_selection_can_pick(&s, 0, 0x10u));
    CHECK(!mvc_selection_can_pick(&s, 2, 0x12u));

    c.flags = MVC_selection_ALLOW_SAME_FIGHTER;
    c.fighter_mask = MVC_selection_FIGHTER_BIT(0x12u);
    start(&s, &c, NULL);
    for (i = 0; i < 3u; i++)
        (void)tap2(&s, B1, B1);
    intent = tap2(&s, B1, B1);
    CHECK(intent.kind == MVC_selection_INTENT_COMMIT);
    CHECK(intent.setup.fighters[0][0] == 0x12u && intent.setup.fighters[0][1] == 0x12u);
}

/* Both sides choose Random on every step. */
static MVC_selection_setup random_run(const MVC_selection_config *c, int interleave)
{
    static const unsigned to_random[4] = { UP, UP, UP, UP };
    MVC_selection_state s;
    MVC_selection_intent intent;
    unsigned step, p, guard;
    memset(&intent, 0, sizeof intent);
    start(&s, c, NULL);
    for (step = 0; step < 4u; step++) {
        for (p = 0; p < 2u; p++) {
            unsigned side = interleave ? 1u - p : p;
            for (guard = 0; guard < 30u; guard++) {
                MVC_selection_view v = view(&s, side);
                if ((step < 2u && v.fighter == MVC_selection_RANDOM)
                    || (step == 2u && v.order == MVC_selection_ORDER_RANDOM)
                    || (step == 3u && v.partner == MVC_selection_RANDOM))
                    break;
                (void)tap(&s, side, to_random[step]);
            }
            CHECK(guard < 30u);
            intent = tap(&s, side, B1);
        }
    }
    CHECK(intent.kind == MVC_selection_INTENT_COMMIT);
    return intent.setup;
}

static void test_random(void)
{
    MVC_selection_config c = config();
    MVC_selection_setup a, b;
    uint32_t points = 0, partners = 0, differs = 0;
    unsigned seed, reversed = 0, lowest = 0;
    c.fighter_mask = 0x00100306u; /* 02 04 10 12 28; secrets are 10 and 28 */
    c.partner_mask = 0x00080011u;
    for (seed = 0; seed < 300u; seed++) {
        c.seed = seed;
        a = random_run(&c, 0);
        b = random_run(&c, 1);
        CHECK(memcmp(&a, &b, sizeof a) == 0); /* other side's timing is irrelevant */
        CHECK(a.fighters[0][0] != a.fighters[0][1] && a.fighters[1][0] != a.fighters[1][1]);
        points |= MVC_selection_FIGHTER_BIT(a.fighters[0][0])
                | MVC_selection_FIGHTER_BIT(a.fighters[0][1])
                | MVC_selection_FIGHTER_BIT(a.fighters[1][0])
                | MVC_selection_FIGHTER_BIT(a.fighters[1][1]);
        partners |= (1u << a.partner[0]) | (1u << a.partner[1]);
        differs |= (uint32_t)(memcmp(a.fighters[0], a.fighters[1], 2) != 0);
        lowest += a.partner[0] == 0u;
    }
    CHECK(points == 0x00000206u); /* locked secrets never appear */
    CHECK(partners == 0x00080011u);
    CHECK(differs);
    CHECK(lowest > 60u && lowest < 140u); /* one of three, 300 draws */

    c.flags = MVC_selection_SECRETS_ALWAYS;
    points = 0;
    for (seed = 0; seed < 200u; seed++) {
        c.seed = seed;
        a = random_run(&c, 0);
        points |= MVC_selection_FIGHTER_BIT(a.fighters[0][0])
                | MVC_selection_FIGHTER_BIT(a.fighters[1][1]);
    }
    CHECK(points == c.fighter_mask);

    /* With two fighters, Random order must produce both orders. */
    c = config();
    for (seed = 0; seed < 200u; seed++) {
        MVC_selection_state s;
        MVC_selection_intent intent;
        c.seed = seed;
        start(&s, &c, NULL);
        (void)tap2(&s, B1, B1);
        (void)tap2(&s, B1, B1);
        (void)tap2(&s, UP, UP);
        (void)tap2(&s, B1, B1);
        intent = tap2(&s, B1, B1);
        CHECK(intent.kind == MVC_selection_INTENT_COMMIT);
        reversed += intent.setup.fighters[0][0] == 0x14u;
    }
    CHECK(reversed > 60u && reversed < 140u);
}

/* Refusals must leave the whole output alone. */
static void refuse_text(const MVC_selection_state *s, unsigned player,
                        const MVC_selection_view *v, const MVC_selection_partner_info *table,
                        size_t count, MVC_selection_status want)
{
    MVC_selection_partner_text text, untouched;
    memset(&untouched, 0x5a, sizeof untouched);
    text = untouched;
    CHECK(mvc_selection_partner_text(s, (uint8_t)player, v, table, count, &text) == want);
    CHECK(memcmp(&text, &untouched, sizeof text) == 0);
}

static MVC_selection_partner_text show_text(const MVC_selection_state *s, unsigned player,
                                            const MVC_selection_partner_info *table,
                                            size_t count)
{
    MVC_selection_partner_text text;
    MVC_selection_view v = view(s, player);
    memset(&text, 0, sizeof text);
    CHECK(mvc_selection_partner_text(s, (uint8_t)player, &v, table, count, &text)
          == MVC_selection_OK);
    return text;
}

static void to_partner(MVC_selection_state *s, const MVC_selection_config *c)
{
    unsigned i;
    start(s, c, NULL);
    for (i = 0; i < 3u; i++)
        (void)tap2(s, B1, B1);
}

static void test_partner_text(void)
{
    static const uint8_t uses[6] = { 255u, 1u, 9u, 10u, 99u, 100u };
    const size_t all = MVC_selection_PARTNER_COUNT;
    MVC_selection_partner_info table[MVC_selection_PARTNER_COUNT];
    MVC_selection_config c = config();
    MVC_selection_state s, other;
    MVC_selection_view v, old;
    MVC_selection_partner_text text;
    char wide[MVC_selection_TEXT_COLUMNS + 1u], expected[32];
    unsigned side, i;

    memset(wide, 'W', sizeof wide);
    wide[MVC_selection_TEXT_COLUMNS] = '\0';
    fill_partners(table);
    for (i = 0; i < all; i++)
        table[i].uses = uses[i % 6u];
    table[0].attack = wide; /* exact width on slot zero */

    for (side = 0; side < 2u; side++) {
        start(&s, &c, NULL);
        v = view(&s, side);
        refuse_text(&s, side, &v, table, all, MVC_selection_BAD_PHASE);

        /* Every named partner, then Random, then back to Lou. */
        to_partner(&s, &c);
        for (i = 0; i < 21u; i++) {
            old = view(&s, side);
            text = show_text(&s, side, table, all);
            if (i < 20u) {
                CHECK(old.partner == i);
                CHECK(strcmp(text.row[0], mvc_selection_partner_name((uint8_t)i)) == 0);
                CHECK(strcmp(text.row[1], table[i].attack) == 0);
                (void)snprintf(expected, sizeof expected, "ORIGINAL USES %u",
                               (unsigned)table[i].uses);
                CHECK(strcmp(text.row[2], expected) == 0);
            } else {
                CHECK(old.partner == MVC_selection_RANDOM);
                CHECK(strcmp(text.row[0], "RANDOM") == 0);
                CHECK(strcmp(text.row[1], "ANY LISTED PARTNER") == 0);
                CHECK(strcmp(text.row[2], "USES DEPEND ON PARTNER") == 0);
            }
            (void)tap(&s, side, DOWN);
            refuse_text(&s, side, &old, table, all, MVC_selection_STALE);
        }
        text = show_text(&s, side, table, all);
        CHECK(strcmp(text.row[0], "LOU") == 0);
        CHECK(strlen(text.row[1]) == MVC_selection_TEXT_COLUMNS);
        CHECK(strcmp(text.row[2], "ORIGINAL USES 255") == 0);

        /* The state and the table must both allow the partner. */
        v = view(&s, side);
        refuse_text(&s, side, &v, table, 0u, MVC_selection_INELIGIBLE);
        other = s;
        other.config.partner_mask &= ~1u;
        refuse_text(&other, side, &v, table, all, MVC_selection_INELIGIBLE);
        other = s; /* an unnamed roulette position */
        other.side[side].cursor[MVC_selection_STEP_PARTNER] = 20u;
        old = view(&other, side);
        refuse_text(&other, side, &old, table, all, MVC_selection_INELIGIBLE);

        refuse_text(NULL, side, &v, table, all, MVC_selection_BAD_ARGUMENT);
        refuse_text(&s, 2u, &v, table, all, MVC_selection_BAD_ARGUMENT);
        refuse_text(&s, side, NULL, table, all, MVC_selection_BAD_ARGUMENT);
        refuse_text(&s, side, &v, NULL, all, MVC_selection_BAD_ARGUMENT);
        CHECK(mvc_selection_partner_text(&s, (uint8_t)side, &v, table, all, NULL)
              == MVC_selection_BAD_ARGUMENT);

        /* Confirmed, then committed. */
        (void)tap(&s, side, B1);
        refuse_text(&s, side, &v, table, all, MVC_selection_STALE);
        old = view(&s, side);
        refuse_text(&s, side, &old, table, all, MVC_selection_BAD_PHASE);
        CHECK(tap(&s, 1u - side, B1).kind == MVC_selection_INTENT_COMMIT);
        refuse_text(&s, side, &v, table, all, MVC_selection_BAD_PHASE);
    }

    /* One pad: the waiting side has no presenter, even on the partner step. */
    c.pad[1] = 0u;
    to_partner(&s, &c);
    (void)show_text(&s, 0, table, all);
    s.side[1].step = MVC_selection_STEP_PARTNER;
    v = view(&s, 1);
    CHECK(!v.active);
    refuse_text(&s, 1, &v, table, all, MVC_selection_BAD_PHASE);
    v.active = 1u; /* a view from when it was active */
    refuse_text(&s, 1, &v, table, all, MVC_selection_STALE);

    c = config();
    c.flags = MVC_selection_USE_ARCADE;
    CHECK(mvc_selection_begin(&s, &c, NULL, NULL) == MVC_selection_OK);
    refuse_text(&s, 0, &v, table, all, MVC_selection_BAD_PHASE);
}

/* The mask and the presenter must agree on every entry. */
static void check_partner_rule(const MVC_selection_partner_info *table, int ready)
{
    const size_t all = MVC_selection_PARTNER_COUNT;
    MVC_selection_config c = config();
    MVC_selection_state s;
    MVC_selection_view v;
    unsigned side;
    CHECK((mvc_selection_partner_mask(table, all) & 1u) == (ready ? 1u : 0u));
    to_partner(&s, &c); /* the state still believes everything is qualified */
    for (side = 0; side < 2u; side++) {
        v = view(&s, side);
        CHECK(v.partner == 0u);
        if (ready)
            (void)show_text(&s, side, table, all);
        else
            refuse_text(&s, side, &v, table, all, MVC_selection_INELIGIBLE);
        (void)tap(&s, side, UP);
        v = view(&s, side);
        CHECK(v.partner == MVC_selection_RANDOM);
        if (ready)
            (void)show_text(&s, side, table, all);
        else
            refuse_text(&s, side, &v, table, all, MVC_selection_INELIGIBLE);
    }
}

static void test_partner_rule(void)
{
    MVC_selection_partner_info table[MVC_selection_PARTNER_COUNT];
    MVC_selection_config c = config();
    MVC_selection_state s;
    MVC_selection_view v;
    char attack[MVC_selection_TEXT_COLUMNS + 1u];
    uint32_t seen = 0;
    unsigned i;

#define RULE(change, ready) do { fill_partners(table); change; \
        check_partner_rule(table, (ready)); } while (0)
    RULE((void)0, 1);
    RULE(table[0].uses = 255u, 1);
    RULE(table[0].uses = 0u, 0);
    RULE(table[0].uses_verified = 0u, 0);
    RULE(table[0].attack_verified = 0u, 0);
    RULE(table[0].available = 0u, 0);
    RULE(table[0].attack = NULL, 0);
    RULE(table[0].attack = "", 0);
    RULE(table[0].attack = "   ", 0);
    memset(attack, 'A', sizeof attack); /* too long and not terminated */
    RULE(table[0].attack = attack, 0);
    attack[MVC_selection_TEXT_COLUMNS] = '\0';
    RULE(table[0].attack = attack, 1);
    for (i = 1; i < 256u; i++) {
        attack[MVC_selection_TEXT_COLUMNS - 1u] = (char)i;
        RULE(table[0].attack = attack, i >= 0x20u && i <= 0x5fu);
    }
#undef RULE

    /* A mask from this table never offers the two bad entries. */
    fill_partners(table);
    table[0].attack = "lower case";
    table[3].uses = 0u;
    c.partner_mask = mvc_selection_partner_mask(table, 5u);
    CHECK(c.partner_mask == 0x16u);
    to_partner(&s, &c);
    for (i = 0; i < 8u; i++) {
        v = view(&s, 0);
        (void)show_text(&s, 0, table, 5u);
        if (v.partner == MVC_selection_RANDOM)
            refuse_text(&s, 0, &v, table, 4u, MVC_selection_INELIGIBLE);
        else
            seen |= 1u << v.partner;
        (void)tap(&s, 0, DOWN);
    }
    CHECK(seen == 0x16u);
    seen = 0;
    for (i = 0; i < 100u; i++) {
        MVC_selection_setup setup;
        c.seed = i;
        setup = random_run(&c, 0);
        seen |= (1u << setup.partner[0]) | (1u << setup.partner[1]);
    }
    CHECK(seen == 0x16u);
}

static void test_restore(void)
{
    MVC_selection_config c = config();
    MVC_selection_setup old = sample_setup();
    MVC_selection_state s;
    MVC_selection_intent intent;
    uint16_t dropped = 99u;
    unsigned p;

    CHECK(mvc_selection_begin(&s, &c, &old, &dropped) == MVC_selection_OK);
    CHECK(dropped == 0u);
    (void)send(&s, 0, 0);
    intent = confirm_all(&s);
    CHECK(intent.kind == MVC_selection_INTENT_COMMIT);
    CHECK(memcmp(intent.setup.fighters, old.fighters, 4) == 0);
    CHECK(memcmp(intent.setup.partner, old.partner, 2) == 0);
    CHECK(intent.setup.stage == old.stage);

    /* Every choice of P2 and the stage became unavailable. P1 survives. */
    old.fighters[1][0] = 0x2au;
    old.fighters[1][1] = 0x24u;
    old.partner[1] = 20u;
    old.stage = 9u;
    CHECK(mvc_selection_begin(&s, &c, &old, &dropped) == MVC_selection_OK);
    CHECK(dropped == (((MVC_selection_DROPPED_POINT | MVC_selection_DROPPED_RESERVE
                        | MVC_selection_DROPPED_PARTNER) << 4) | MVC_selection_DROPPED_STAGE));
    (void)send(&s, 0, 0);
    intent = confirm_all(&s);
    CHECK(intent.kind == MVC_selection_INTENT_COMMIT);
    CHECK(intent.setup.fighters[0][0] == old.fighters[0][0]);
    CHECK(intent.setup.fighters[1][0] == 0x0eu && intent.setup.fighters[1][1] == 0x0cu);
    CHECK(intent.setup.partner[1] < 20u);
    CHECK(intent.setup.stage == MVC_selection_STAGE_AUTO);

    /* Always Available restores the same secret fighters on either side. */
    c.flags = MVC_selection_SECRETS_ALWAYS;
    for (p = 0; p < 2u; p++) {
        old = sample_setup();
        old.fighters[p][0] = 0x10u;
        old.fighters[p][1] = 0x2cu;
        CHECK(mvc_selection_begin(&s, &c, &old, &dropped) == MVC_selection_OK);
        CHECK(dropped == 0u);
        (void)send(&s, 0, 0);
        intent = confirm_all(&s);
        CHECK(memcmp(intent.setup.fighters, old.fighters, 4) == 0);
    }

    /* A duplicate team restores only its point fighter when duplicates are off. */
    old = sample_setup();
    old.fighters[0][1] = old.fighters[0][0];
    CHECK(mvc_selection_begin(&s, &c, &old, &dropped) == MVC_selection_OK);
    CHECK(dropped == MVC_selection_DROPPED_RESERVE);
}

static void test_kept_sides(void)
{
    MVC_selection_config c = config();
    MVC_selection_setup old = sample_setup();
    MVC_selection_state s;
    MVC_selection_intent intent;
    unsigned i;
    old.fighters[1][1] = 0x2cu; /* code-picked secret stays legal when kept */
    c.pad[1] = (uint8_t)MVC_selection_SIDE_KEEP;
    start(&s, &c, &old);
    (void)tap(&s, 1, B4); /* the idle pad has no effect */
    CHECK(view(&s, 1).step == MVC_selection_STEP_DONE && !view(&s, 1).active);
    memset(&intent, 0, sizeof intent);
    for (i = 0; i < 4u; i++)
        intent = tap(&s, 0, B1);
    CHECK(intent.kind == MVC_selection_INTENT_COMMIT);
    CHECK(memcmp(intent.setup.fighters[1], old.fighters[1], 2) == 0);
    CHECK(memcmp(intent.setup.buttons[1], old.buttons[1], 2) == 0);
    CHECK(intent.setup.partner[1] == old.partner[1]);

    c.fighter_mask &= ~MVC_selection_FIGHTER_BIT(0x2cu); /* build lost support */
    CHECK(mvc_selection_begin(&s, &c, &old, NULL) == MVC_selection_INELIGIBLE);

    /* Change Stage: keep both teams and commit on the next sample. */
    c = config();
    c.pad[0] = c.pad[1] = (uint8_t)MVC_selection_SIDE_KEEP;
    CHECK(mvc_selection_begin(&s, &c, &old, NULL) == MVC_selection_OK);
    CHECK(mvc_selection_set_stage(&s, 6u) == MVC_selection_OK);
    intent = send(&s, 0, 0);
    CHECK(intent.kind == MVC_selection_INTENT_COMMIT && intent.setup.stage == 6u);
    CHECK(memcmp(intent.setup.fighters, old.fighters, 4) == 0);
    CHECK(mvc_selection_reselect(&s, intent.token, &intent) == MVC_selection_OK);
    CHECK(intent.kind == MVC_selection_INTENT_EXIT);
}

static void test_shared_pad(void)
{
    unsigned pad, i;
    for (pad = 0; pad < 2u; pad++) {
        MVC_selection_config c = config();
        MVC_selection_state s;
        MVC_selection_intent intent;
        memset(&intent, 0, sizeof intent);
        c.pad[0] = c.pad[1] = (uint8_t)pad;
        start(&s, &c, NULL);
        CHECK(view(&s, 0).active && !view(&s, 1).active);
        (void)tap(&s, 1u - pad, B1); /* the other pad is ignored */
        CHECK(view(&s, 0).step == MVC_selection_STEP_FIRST);
        for (i = 0; i < 4u; i++)
            (void)tap(&s, pad, B1);
        CHECK(view(&s, 0).step == MVC_selection_STEP_DONE);
        CHECK(view(&s, 1).step == MVC_selection_STEP_FIRST && view(&s, 1).active);
        (void)tap(&s, pad, B4); /* returns to side one instead of exiting */
        CHECK(view(&s, 0).step == MVC_selection_STEP_PARTNER);
        CHECK(view(&s, 1).step == MVC_selection_STEP_FIRST);
        for (i = 0; i < 5u; i++)
            intent = tap(&s, pad, B1);
        CHECK(intent.kind == MVC_selection_INTENT_COMMIT);
        CHECK(intent.setup.fighters[1][0] == 0x0eu);
    }
}

static void test_stage(void)
{
    MVC_selection_config c = config();
    MVC_selection_state s;
    uint32_t seen = 0;
    unsigned i;
    c.stage_mask = 0x8005u;
    start(&s, &c, NULL);
    CHECK(mvc_selection_set_stage(&s, 1u) == MVC_selection_INELIGIBLE);
    CHECK(mvc_selection_set_stage(&s, 16u) == MVC_selection_INELIGIBLE);
    CHECK(mvc_selection_set_stage(&s, 15u) == MVC_selection_OK);
    CHECK(mvc_selection_set_stage(&s, (uint8_t)MVC_selection_STAGE_AUTO) == MVC_selection_OK);
    for (i = 0; i < 100u; i++) {
        CHECK(mvc_selection_random_stage(&s) == MVC_selection_OK);
        seen |= 1u << s.stage;
    }
    CHECK(seen == 0x8005u);
    c.stage_mask = 0u;
    start(&s, &c, NULL);
    CHECK(mvc_selection_random_stage(&s) == MVC_selection_INELIGIBLE);
    CHECK(confirm_all(&s).setup.stage == MVC_selection_STAGE_AUTO);
}

static void test_load(void)
{
    MVC_selection_config c = config();
    MVC_selection_state s, before;
    MVC_selection_intent commit, intent;
    MVC_selection_observed good, o;
    uint32_t old_token;
    unsigned bit;

    start(&s, &c, NULL);
    CHECK(mvc_selection_set_stage(&s, 2u) == MVC_selection_OK);
    commit = confirm_all(&s);
    good = observe(&commit);
    before = s;
#define REFUSE(change, want) do { o = good; change; \
        CHECK(mvc_selection_report_load(&s, &o, &intent) == (want)); \
        CHECK(intent.kind == MVC_selection_INTENT_NONE); \
        CHECK(memcmp(&s, &before, sizeof s) == 0); } while (0)
    REFUSE(o.token++, MVC_selection_STALE);
    REFUSE(o.resident |= 1u << 21, MVC_selection_BAD_INPUT);
    REFUSE(o.stage = 16u, MVC_selection_BAD_INPUT);
    REFUSE(o.reserved = 1u, MVC_selection_BAD_INPUT);
    REFUSE(o.stage = 3u, MVC_selection_MISMATCH);
    REFUSE(o.partner[1]++, MVC_selection_MISMATCH);
    REFUSE(o.fighters[1][1] = 0x06u, MVC_selection_MISMATCH);
    /* The order swap is refused unless enabled. */
    REFUSE((o.fighters[0][0] = 0x14u, o.fighters[0][1] = 0x12u), MVC_selection_MISMATCH);
    for (bit = 0; bit < 21u; bit++) { /* each single missing resource blocks play */
        REFUSE(o.resident &= ~(1u << bit), MVC_selection_OK);
        CHECK(intent.missing == 1u << bit);
    }
#undef REFUSE
    CHECK(mvc_selection_report_load(&s, &good, &intent) == MVC_selection_OK);
    CHECK(intent.kind == MVC_selection_INTENT_START && intent.missing == 0u);
    CHECK(memcmp(&intent.setup, &commit.setup, sizeof intent.setup) == 0);
    CHECK(mvc_selection_report_load(&s, &good, &intent) == MVC_selection_BAD_PHASE);

    /* A failed load reopens the menu and makes the old token stale. */
    start(&s, &c, NULL);
    commit = confirm_all(&s);
    old_token = commit.token;
    CHECK(mvc_selection_reselect(&s, old_token + 1u, &intent) == MVC_selection_STALE);
    CHECK(mvc_selection_reselect(&s, old_token, &intent) == MVC_selection_OK);
    CHECK(view(&s, 0).step == MVC_selection_STEP_PARTNER);
    (void)send(&s, B1, B1); /* still held from before: no edge */
    CHECK(view(&s, 0).step == MVC_selection_STEP_PARTNER);
    (void)send(&s, 0, 0);
    commit = tap2(&s, B1, B1);
    CHECK(commit.kind == MVC_selection_INTENT_COMMIT && commit.token != old_token);
    o = observe(&commit);
    o.token = old_token;
    CHECK(mvc_selection_report_load(&s, &o, &intent) == MVC_selection_STALE);
    CHECK(mvc_selection_get_view(&s, 0, NULL) == MVC_selection_BAD_ARGUMENT);
}

static void test_vs_swap_and_auto_stage(void)
{
    MVC_selection_config c = config();
    MVC_selection_state s;
    MVC_selection_intent commit, intent;
    MVC_selection_observed o;
    c.flags = MVC_selection_ALLOW_VS_SWAP;
    start(&s, &c, NULL);
    (void)tap2(&s, MVC_selection_BUTTON2, B1); /* distinct button on Ryu */
    (void)tap2(&s, B1, B1);
    (void)tap2(&s, B1, B1);
    commit = tap2(&s, B1, B1);
    o = observe(&commit);
    CHECK(o.stage == MVC_selection_STAGE_AUTO);
    o.fighters[0][0] = 0x14u;
    o.fighters[0][1] = 0x12u;
    CHECK(mvc_selection_report_load(&s, &o, &intent) == MVC_selection_OK);
    CHECK(intent.kind == MVC_selection_INTENT_NONE && intent.changed == 1u);
    CHECK(intent.missing == MVC_selection_STAGE_RESOURCES); /* stage still unresolved */
    o.stage = 8u;
    CHECK(mvc_selection_report_load(&s, &o, &intent) == MVC_selection_OK);
    CHECK(intent.kind == MVC_selection_INTENT_START && intent.changed == 0u);
    CHECK(intent.setup.fighters[0][0] == 0x14u && intent.setup.fighters[0][1] == 0x12u);
    CHECK(intent.setup.buttons[0][0] == 0u && intent.setup.buttons[0][1] == 1u);
    CHECK(intent.setup.fighters[1][0] == 0x0eu);
    CHECK(intent.setup.stage == 8u);
}

/* A refused report leaves the state alone and clears a previously used intent. */
static void refuse_load(MVC_selection_state *s, const MVC_selection_observed *o,
                        uint32_t before, uint32_t after, uint32_t owner,
                        MVC_selection_status want)
{
    MVC_selection_state saved = *s;
    MVC_selection_intent intent;
    memset(&intent, 0x5a, sizeof intent);
    CHECK(mvc_selection_report_load_verified(s, o, before, after, owner, &intent) == want);
    CHECK(intent.kind == MVC_selection_INTENT_NONE && !intent.token);
    CHECK(!intent.changed && !intent.missing);
    CHECK(memcmp(s, &saved, sizeof saved) == 0);
}

static void test_load_verified(void)
{
    static const uint32_t bad[][3] = { /* before, after, mask owner */
        { 0, 0, 0 }, { 0, 9, 9 }, { 9, 0, 9 }, { 9, 9, 0 }, { 0, 0, 9 },
        { 8, 9, 9 }, { 9, 8, 9 }, { 8, 9, 8 }, { 9, 9, 8 }, { 8, 8, 9 }, { 7, 8, 9 } };
    MVC_selection_config c = config();
    MVC_selection_state s, before;
    MVC_selection_intent commit, intent;
    MVC_selection_observed full, o, old;
    unsigned swap, side, i, starts;

    c.flags = MVC_selection_ALLOW_VS_SWAP;
    for (swap = 0; swap < 4u; swap++) { /* neither, P1, P2, both */
        start(&s, &c, NULL);
        (void)tap2(&s, MVC_selection_BUTTON2, B1); /* distinct buttons per side */
        (void)tap2(&s, B1, MVC_selection_BUTTON2);
        (void)tap2(&s, B1, B1);
        commit = tap2(&s, B1, B1);
        CHECK(commit.kind == MVC_selection_INTENT_COMMIT);
        CHECK(commit.setup.stage == MVC_selection_STAGE_AUTO);
        full = observe(&commit);
        full.stage = 8u;
        for (side = 0; side < 2u; side++)
            if ((swap >> side) & 1u)
                for (i = 0; i < 2u; i++)
                    full.fighters[side][i] = commit.setup.fighters[side][i ^ 1u];

        /* Bad generations refuse a report that would otherwise start or swap. */
        o = full;
        o.stage = (uint8_t)MVC_selection_STAGE_AUTO;
        for (i = 0; i < sizeof bad / sizeof bad[0]; i++) {
            refuse_load(&s, &full, bad[i][0], bad[i][1], bad[i][2], MVC_selection_STALE);
            refuse_load(&s, &o, bad[i][0], bad[i][1], bad[i][2], MVC_selection_STALE);
        }
        /* Good generations do not bypass the existing checks. */
        o = full;
        o.token--;
        refuse_load(&s, &o, 9u, 9u, 9u, MVC_selection_STALE);
        for (side = 0; side < 2u; side++) {
            o = full;
            o.partner[side]++;
            refuse_load(&s, &o, 9u, 9u, 9u, MVC_selection_MISMATCH);
        }

        /* An unresolved AUTO stage waits. The order swap applies once. */
        o = full;
        o.stage = (uint8_t)MVC_selection_STAGE_AUTO;
        CHECK(mvc_selection_report_load_verified(&s, &o, 9u, 9u, 9u, &intent)
              == MVC_selection_OK);
        CHECK(intent.kind == MVC_selection_INTENT_NONE && intent.changed == swap);
        CHECK(intent.missing == MVC_selection_STAGE_RESOURCES);
        CHECK(s.setup.stage == MVC_selection_STAGE_AUTO);

        /* Each partner's art appears in turn. Separate masks never add up. */
        before = s;
        for (i = 0; i < 6u; i++) {
            uint32_t art = MVC_selection_RESOURCE(4u + (i & 1u), 1u);
            o = full;
            o.resident &= ~art;
            CHECK(mvc_selection_report_load_verified(&s, &o, 9u + i, 9u + i, 9u + i, &intent)
                  == MVC_selection_OK);
            CHECK(intent.kind == MVC_selection_INTENT_NONE && !intent.changed);
            CHECK(intent.missing == art);
            CHECK(memcmp(&s, &before, sizeof s) == 0);
        }

        /* Control: the unchecked call starts on the old full mask. */
        refuse_load(&s, &full, 15u, 15u, 14u, MVC_selection_STALE);
        before = s;
        CHECK(mvc_selection_report_load(&before, &full, &intent) == MVC_selection_OK);
        CHECK(intent.kind == MVC_selection_INTENT_START);

        /* Both present in one current sample: exactly one START. */
        starts = 0;
        for (i = 0; i < 3u; i++) {
            MVC_selection_status status = mvc_selection_report_load_verified(
                &s, &full, UINT32_MAX, UINT32_MAX, UINT32_MAX, &intent);
            CHECK(status == (i ? MVC_selection_BAD_PHASE : MVC_selection_OK));
            if (intent.kind != MVC_selection_INTENT_START)
                continue;
            starts++;
            CHECK(!intent.missing && !intent.changed && intent.token == commit.token);
            CHECK(intent.setup.stage == 8u);
            CHECK(memcmp(intent.setup.fighters, full.fighters, sizeof full.fighters) == 0);
            for (side = 0; side < 2u; side++) {
                unsigned moved = (swap >> side) & 1u;
                CHECK(intent.setup.buttons[side][0] == commit.setup.buttons[side][moved]);
                CHECK(intent.setup.buttons[side][1] == commit.setup.buttons[side][moved ^ 1u]);
            }
        }
        CHECK(starts == 1u);
        CHECK(mvc_selection_started(&s, commit.token) != NULL);
        refuse_load(&s, &full, 8u, 9u, 9u, MVC_selection_STALE);
    }

    /* A pick change on either side retires both the token and the old mask. */
    for (side = 0; side < 2u; side++) {
        start(&s, &c, NULL);
        commit = confirm_all(&s);
        old = observe(&commit);
        old.stage = 8u;
        CHECK(mvc_selection_reselect(&s, commit.token, &intent) == MVC_selection_OK);
        (void)send(&s, 0, 0);
        (void)tap(&s, side, DOWN);
        commit = tap2(&s, B1, B1);
        CHECK(commit.kind == MVC_selection_INTENT_COMMIT && commit.token != old.token);
        full = observe(&commit);
        full.stage = 8u;
        CHECK(full.partner[side] != old.partner[side]);
        refuse_load(&s, &old, 9u, 9u, 9u, MVC_selection_STALE);
        refuse_load(&s, &old, 10u, 10u, 10u, MVC_selection_STALE);
        refuse_load(&s, &full, 10u, 10u, 9u, MVC_selection_STALE);
        before = s;
        CHECK(mvc_selection_report_load_verified(NULL, &full, 10u, 10u, 10u, &intent)
              == MVC_selection_BAD_ARGUMENT);
        CHECK(mvc_selection_report_load_verified(&s, NULL, 10u, 10u, 10u, &intent)
              == MVC_selection_BAD_ARGUMENT);
        CHECK(mvc_selection_report_load_verified(&s, &full, 0u, 10u, 10u, NULL)
              == MVC_selection_BAD_ARGUMENT);
        CHECK(memcmp(&s, &before, sizeof s) == 0);
        CHECK(mvc_selection_report_load_verified(&s, &full, 10u, 10u, 10u, &intent)
              == MVC_selection_OK);
        CHECK(intent.kind == MVC_selection_INTENT_START && intent.token == commit.token);
    }
}

static void test_arcade(void)
{
    MVC_selection_config c = config();
    MVC_selection_state s, before;
    MVC_selection_intent intent;
    MVC_selection_observed o;
    uint16_t picks[4] = { 0x2au, 0x14u, 0x18u, 0x18u };
    uint16_t partners[2] = { 0x54u, 0x2cu };
    c.flags = MVC_selection_USE_ARCADE;
    c.partner_mask = 0u; /* the original roulette does not need menu facts */
    CHECK(mvc_selection_begin(&s, &c, NULL, NULL) == MVC_selection_OK);
    CHECK(mvc_selection_import_arcade(&s, picks, partners, &intent) == MVC_selection_BAD_PHASE);
    CHECK(send(&s, 0, 0).kind == MVC_selection_INTENT_RUN_ARCADE);
    CHECK(send(&s, B1, B1).kind == MVC_selection_INTENT_NONE);
    before = s;
#define REFUSE(slot, value) do { uint16_t kept = (slot); (slot) = (value); \
        CHECK(mvc_selection_import_arcade(&s, picks, partners, &intent) \
              == MVC_selection_INELIGIBLE); \
        CHECK(memcmp(&s, &before, sizeof s) == 0); (slot) = kept; } while (0)
    REFUSE(picks[2], 0x22u);
    REFUSE(picks[0], 0x13u);
    REFUSE(picks[3], 0x112u);
    REFUSE(partners[0], 0x58u);
    REFUSE(partners[1], 0x2du);
#undef REFUSE
    CHECK(mvc_selection_import_arcade(&s, picks, partners, &intent) == MVC_selection_OK);
    CHECK(intent.kind == MVC_selection_INTENT_COMMIT);
    CHECK(intent.setup.fighters[0][0] == 0x2au && intent.setup.fighters[1][1] == 0x18u);
    CHECK(intent.setup.partner[0] == 21u && intent.setup.partner[1] == 11u);
    CHECK(intent.setup.buttons[0][0] == MVC_selection_BUTTON_UNKNOWN);
    o = observe(&intent);
    o.resident = 0u;
    CHECK(mvc_selection_report_load(&s, &o, &intent) == MVC_selection_OK);
    CHECK(intent.kind == MVC_selection_INTENT_NONE);
    CHECK(mvc_selection_reselect(&s, o.token, &intent) == MVC_selection_OK);
    intent = send(&s, 0, 0);
    CHECK(intent.kind == MVC_selection_INTENT_RUN_ARCADE && intent.token != o.token);
    uint32_t request = intent.token;
    uint8_t buttons[] = {0, 5, 2, 3};
    before = s;
    CHECK(mvc_selection_import_confirmed(&s, o.token, picks, partners, buttons, &intent)
          == MVC_selection_STALE);
    CHECK(mvc_selection_import_confirmed(&s, request ^ 0x10000u, picks, partners, buttons, &intent)
          == MVC_selection_STALE);
    CHECK(mvc_selection_import_confirmed(&s, request, picks, partners, NULL, &intent)
          == MVC_selection_BAD_ARGUMENT);
    CHECK(!memcmp(&s, &before, sizeof s));
    for (unsigned i = 0; i < 4u; ++i) {
        uint8_t saved = buttons[i];
        buttons[i] = (i & 1u) ? 6u : MVC_selection_BUTTON_UNKNOWN;
        CHECK(mvc_selection_import_confirmed(&s, request, picks, partners, buttons, &intent)
              == MVC_selection_BAD_INPUT);
        CHECK(!memcmp(&s, &before, sizeof s) && intent.kind == MVC_selection_INTENT_NONE);
        buttons[i] = saved;
    }
    CHECK(mvc_selection_import_confirmed(&s, request, picks, partners, buttons, &intent)
          == MVC_selection_OK);
    CHECK(intent.kind == MVC_selection_INTENT_COMMIT && intent.token == request);
    CHECK(!memcmp(intent.setup.buttons, buttons, sizeof buttons));
    CHECK(mvc_selection_import_confirmed(&s, request, picks, partners, buttons, &intent)
          == MVC_selection_BAD_PHASE);

    /* Both teams change order during loading. Keep buttons paired with picks. */
    c.flags |= MVC_selection_ALLOW_VS_SWAP;
    ++c.session;
    picks[3] = 0x12u;
    CHECK(mvc_selection_begin(&s, &c, NULL, NULL) == MVC_selection_OK);
    request = send(&s, 0, 0).token;
    CHECK(mvc_selection_import_confirmed(&s, request, picks, partners, buttons, &intent)
          == MVC_selection_OK);
    o = observe(&intent);
    o.stage = 3;
    for (unsigned side = 0; side < 2u; ++side) {
        o.fighters[side][0] = intent.setup.fighters[side][1];
        o.fighters[side][1] = intent.setup.fighters[side][0];
    }
    o.resident = 0;
    CHECK(mvc_selection_report_load(&s, &o, &intent) == MVC_selection_OK);
    CHECK(intent.changed == 3u && intent.kind == MVC_selection_INTENT_NONE);
    o.resident = MVC_selection_ALL_RESOURCES;
    CHECK(mvc_selection_report_load(&s, &o, &intent) == MVC_selection_OK);
    CHECK(!intent.changed && intent.kind == MVC_selection_INTENT_START);
    for (unsigned i = 0; i < 4u; ++i)
        CHECK(intent.setup.buttons[i / 2u][i % 2u] == buttons[i ^ 1u]);

    c.fighter_mask &= ~MVC_selection_FIGHTER_BIT(0x2au);
    CHECK(mvc_selection_begin(&s, &c, NULL, NULL) == MVC_selection_OK);
    (void)send(&s, 0, 0);
    CHECK(mvc_selection_import_arcade(&s, picks, partners, &intent) == MVC_selection_INELIGIBLE);
}

static const uint16_t capture_picks[4] = { 0x2au, 0x14u, 0x18u, 0x18u };
static const uint16_t capture_partners[2] = { 0x54u, 0x2cu };
static const uint8_t capture_buttons[4] = { 0u, 5u, 2u, 3u };

/* slot: P1 first, P1 second, P2 first, P2 second. */
static MVC_selection_confirmation confirmation(uint32_t token, uint32_t update, unsigned slot)
{
    MVC_selection_confirmation e;
    memset(&e, 0, sizeof e);
    e.token = token;
    e.before = e.after = update;
    e.fighter = capture_picks[slot];
    e.attacks = (uint16_t)(B1 << capture_buttons[slot]);
    e.player = (uint8_t)(slot >> 1);
    e.pick = (uint8_t)(slot & 1u);
    return e;
}

static MVC_selection_status see(MVC_selection_state *s, uint32_t token, uint32_t update,
                                unsigned slot)
{
    MVC_selection_confirmation e = confirmation(token, update, slot);
    return mvc_selection_capture_observe(s, &e);
}

static uint32_t capture_open(MVC_selection_state *s, const MVC_selection_config *c,
                             uint32_t update)
{
    uint32_t token;
    CHECK(mvc_selection_begin(s, c, NULL, NULL) == MVC_selection_OK);
    token = send(s, 0, 0).token;
    CHECK(mvc_selection_capture_begin(s, token, update) == MVC_selection_OK);
    return token;
}

static uint32_t capture_start(MVC_selection_state *s, uint32_t update)
{
    MVC_selection_config c = config();
    c.flags = MVC_selection_USE_ARCADE;
    return capture_open(s, &c, update);
}

/* The legacy route still works but never gains buttons from a capture. */
static void check_legacy_unknown(MVC_selection_state s)
{
    MVC_selection_intent intent;
    unsigned i;
    CHECK(mvc_selection_import_arcade(&s, capture_picks, capture_partners, &intent)
          == MVC_selection_OK);
    CHECK(intent.kind == MVC_selection_INTENT_COMMIT);
    for (i = 0; i < 4u; i++)
        CHECK(intent.setup.buttons[i >> 1][i & 1u] == MVC_selection_BUTTON_UNKNOWN);
}

static void test_capture_accept(void)
{
    static const uint8_t orders[6][4] = {
        { 0, 1, 2, 3 }, { 2, 3, 0, 1 }, { 0, 2, 1, 3 },
        { 2, 0, 3, 1 }, { 0, 2, 3, 1 }, { 2, 0, 1, 3 } };
    MVC_selection_state s;
    MVC_selection_intent intent;
    MVC_selection_observed o;
    const MVC_selection_setup *started;
    uint32_t token = 0, old;
    unsigned i, n;
    memset(&intent, 0, sizeof intent);

    /* Every interleaving, with the update number wrapping on the way. */
    for (n = 0; n < 6u; n++) {
        token = capture_start(&s, 0xfffffffdu);
        for (i = 0; i < 4u; i++) {
            CHECK(mvc_selection_import_captured(&s, token, capture_picks, capture_partners,
                                                &intent) == MVC_selection_BAD_INPUT);
            CHECK(intent.kind == MVC_selection_INTENT_NONE);
            CHECK(see(&s, token, 0xfffffffeu + i, orders[n][i]) == MVC_selection_OK);
        }
        CHECK(mvc_selection_import_captured(&s, token, capture_picks, capture_partners,
                                            &intent) == MVC_selection_OK);
        CHECK(intent.kind == MVC_selection_INTENT_COMMIT && intent.token == token);
        CHECK(!memcmp(intent.setup.buttons, capture_buttons, sizeof capture_buttons));
        CHECK(intent.setup.fighters[0][0] == 0x2au && intent.setup.fighters[0][1] == 0x14u);
    }

    o = observe(&intent);
    o.stage = 3u;
    CHECK(mvc_selection_report_load(&s, &o, &intent) == MVC_selection_OK);
    started = mvc_selection_started(&s, token);
    CHECK(started != NULL);
    if (started)
        CHECK(!memcmp(started->buttons, capture_buttons, sizeof capture_buttons));

    /* Both sides may confirm in one update. Every attack maps to its index. */
    for (n = 0; n < 6u; n++) {
        MVC_selection_confirmation e;
        token = capture_start(&s, 10u);
        e = confirmation(token, 11u, 0);
        e.attacks = (uint16_t)(B1 << n);
        CHECK(mvc_selection_capture_observe(&s, &e) == MVC_selection_OK);
        CHECK(see(&s, token, 11u, 2) == MVC_selection_OK);
        CHECK(see(&s, token, 12u, 1) == MVC_selection_OK);
        CHECK(see(&s, token, 12u, 3) == MVC_selection_OK);
        CHECK(mvc_selection_import_captured(&s, token, capture_picks, capture_partners,
                                            &intent) == MVC_selection_OK);
        CHECK(intent.setup.buttons[0][0] == n);
    }

    /* A used capture cannot supply the next request. */
    old = token;
    CHECK(mvc_selection_import_captured(&s, old, capture_picks, capture_partners, &intent)
          == MVC_selection_BAD_PHASE);
    CHECK(see(&s, old, 13u, 0) == MVC_selection_BAD_PHASE);
    CHECK(mvc_selection_reselect(&s, old, &intent) == MVC_selection_OK);
    CHECK(mvc_selection_capture_begin(&s, old + 1u, 20u) == MVC_selection_BAD_PHASE);
    token = send(&s, 0, 0).token;
    CHECK(token != old);
    CHECK(mvc_selection_import_captured(&s, token, capture_picks, capture_partners, &intent)
          == MVC_selection_BAD_PHASE);
    CHECK(intent.kind == MVC_selection_INTENT_NONE);
    CHECK(mvc_selection_capture_begin(&s, old, 20u) == MVC_selection_STALE);
    CHECK(mvc_selection_capture_begin(&s, token, 20u) == MVC_selection_OK);
    CHECK(mvc_selection_import_captured(&s, token, capture_picks, capture_partners, &intent)
          == MVC_selection_BAD_INPUT);
    CHECK(see(&s, old, 21u, 0) == MVC_selection_STALE);
    for (i = 0; i < 4u; i++)
        CHECK(see(&s, token, 21u + i, i) == MVC_selection_OK);
    CHECK(mvc_selection_import_captured(&s, old, capture_picks, capture_partners, &intent)
          == MVC_selection_STALE);
    CHECK(mvc_selection_import_captured(&s, token, capture_picks, capture_partners, &intent)
          == MVC_selection_OK);
}

static void test_capture_refuse(void)
{
    MVC_selection_config c = config();
    MVC_selection_state s, open, before;
    MVC_selection_confirmation good, e;
    MVC_selection_intent intent;
    uint16_t picks[4], partners[2] = { 0x58u, 0x2cu };
    uint8_t buttons[4];
    uint32_t token;
    unsigned i;

    /* The direct route and a request not yet handed over have no capture. */
    start(&s, &c, NULL);
    CHECK(mvc_selection_capture_begin(&s, 0u, 0u) == MVC_selection_BAD_PHASE);
    c.flags = MVC_selection_USE_ARCADE;
    CHECK(mvc_selection_begin(&s, &c, NULL, NULL) == MVC_selection_OK);
    CHECK(mvc_selection_capture_begin(&s, 0x70001u, 0u) == MVC_selection_BAD_PHASE);
    token = send(&s, 0, 0).token;
    CHECK(see(&s, token, 1u, 0) == MVC_selection_BAD_PHASE); /* not begun */

    token = capture_start(&s, 100u);
    good = confirmation(token, 120u, 1);
    CHECK(mvc_selection_capture_begin(&s, token, 100u) == MVC_selection_BAD_PHASE);
    CHECK(mvc_selection_capture_begin(NULL, token, 100u) == MVC_selection_BAD_ARGUMENT);
    CHECK(mvc_selection_capture_observe(&s, NULL) == MVC_selection_BAD_ARGUMENT);
    CHECK(mvc_selection_capture_observe(NULL, &good) == MVC_selection_BAD_ARGUMENT);
    CHECK(mvc_selection_import_captured(&s, token, capture_picks, capture_partners, NULL)
          == MVC_selection_BAD_ARGUMENT);
    CHECK(mvc_selection_import_captured(&s, token, NULL, capture_partners, &intent)
          == MVC_selection_BAD_ARGUMENT);
    CHECK(see(&s, token, 110u, 0) == MVC_selection_OK);
    open = s;

    /* Stale and torn samples change nothing. A clean reread still counts. */
#define IGNORE(change) do { s = open; e = good; change; \
        CHECK(mvc_selection_capture_observe(&s, &e) == MVC_selection_STALE); \
        CHECK(!memcmp(&s, &open, sizeof s)); \
        CHECK(mvc_selection_capture_observe(&s, &good) == MVC_selection_OK); } while (0)
    IGNORE(e.token--);
    IGNORE(e.token ^= 0x10000u);
    IGNORE(e.before--);
    IGNORE(e.after++);
    IGNORE(e.before = e.after = 109u);
    IGNORE((e.player = 1u, e.pick = 0u, e.before = e.after = 99u)); /* before begin */
#undef IGNORE

    /* A doubtful event closes the capture. Later good events cannot repair it. */
#define CLOSE(change) do { s = open; e = good; change; \
        CHECK(mvc_selection_capture_observe(&s, &e) == MVC_selection_BAD_INPUT); \
        CHECK(mvc_selection_capture_observe(&s, &good) == MVC_selection_BAD_PHASE); \
        CHECK(mvc_selection_capture_begin(&s, token, 130u) == MVC_selection_BAD_PHASE); \
        CHECK(mvc_selection_import_captured(&s, token, capture_picks, capture_partners, \
                                            &intent) == MVC_selection_BAD_INPUT); \
        CHECK(mvc_selection_import_confirmed(&s, token, capture_picks, capture_partners, \
                                             capture_buttons, &intent) \
              == MVC_selection_BAD_INPUT); \
        check_legacy_unknown(s); } while (0)
    CLOSE(e.attacks = 0u);
    CLOSE(e.attacks = B1 | B4);
    CLOSE(e.attacks = MVC_selection_ATTACKS);
    CLOSE(e.attacks = B1 | UP);
    CLOSE(e.attacks = UP);
    CLOSE(e.attacks = 0x0400u);
    CLOSE(e.fighter = 0u);
    CLOSE(e.fighter = 0x22u);
    CLOSE(e.fighter = 0x13u);
    CLOSE(e.fighter = 0x114u);
    CLOSE(e.pick = 0u);                      /* confirmed again without a cancel */
    CLOSE(e.pick = 2u);
    CLOSE(e.pick = 255u);
    CLOSE(e.player = 1u);                    /* P2 has no first pick */
    CLOSE(e.player = 2u);
    CLOSE(e.reserved = 1u);
    CLOSE(e.cancelled = 2u);
    CLOSE(e.cancelled = 1u);                 /* pick 1 was never confirmed */
    CLOSE((e.cancelled = 1u, e.pick = 255u));
    CLOSE(e.before = e.after = 110u);        /* second event in one update */
#undef CLOSE

    /* Cancel withdraws a button. Old copies of it stay out. */
    s = open;
    CHECK(mvc_selection_capture_observe(&s, &good) == MVC_selection_OK);
    CHECK(see(&s, token, 111u, 2) == MVC_selection_OK);
    CHECK(see(&s, token, 112u, 3) == MVC_selection_OK);
    before = s;
    e = good;
    e.before = e.after = 125u;
    e.cancelled = 1u;
    CHECK(mvc_selection_capture_observe(&s, &e) == MVC_selection_OK);
    CHECK(mvc_selection_import_captured(&s, token, capture_picks, capture_partners, &intent)
          == MVC_selection_BAD_INPUT);
    check_legacy_unknown(s);
    CHECK(mvc_selection_capture_observe(&s, &good) == MVC_selection_STALE);
    e.before = e.after = 126u; /* walk back to the first pick as well */
    e.pick = 0u;
    CHECK(mvc_selection_capture_observe(&s, &e) == MVC_selection_OK);
    e = confirmation(token, 127u, 0);
    e.fighter = 0x12u;
    e.attacks = B4;
    CHECK(mvc_selection_capture_observe(&s, &e) == MVC_selection_OK);
    CHECK(see(&s, token, 128u, 1) == MVC_selection_OK);
    memcpy(picks, capture_picks, sizeof picks);
    picks[0] = 0x12u;
    CHECK(mvc_selection_import_captured(&s, token, picks, capture_partners, &intent)
          == MVC_selection_OK);
    CHECK(intent.setup.fighters[0][0] == 0x12u && intent.setup.buttons[0][0] == 3u);
    CHECK(intent.setup.buttons[0][1] == 5u && intent.setup.buttons[1][0] == 2u);

    /* The final words must match. A change means an event was missed. */
    for (i = 0; i < 4u; i++) {
        s = before;
        memcpy(picks, capture_picks, sizeof picks);
        picks[i] = 0x12u;
        CHECK(mvc_selection_import_captured(&s, token, picks, capture_partners, &intent)
              == MVC_selection_MISMATCH);
        CHECK(intent.kind == MVC_selection_INTENT_NONE);
        CHECK(mvc_selection_import_captured(&s, token, capture_picks, capture_partners, &intent)
              == MVC_selection_BAD_INPUT);
        check_legacy_unknown(s);

        /* Supplied buttons cannot override the capture. */
        s = before;
        memcpy(buttons, capture_buttons, sizeof buttons);
        buttons[i] = 1u;
        CHECK(mvc_selection_import_confirmed(&s, token, capture_picks, capture_partners,
                                             buttons, &intent) == MVC_selection_BAD_INPUT);
        CHECK(!memcmp(&s, &before, sizeof s));
    }
    CHECK(mvc_selection_import_captured(&s, token, capture_picks, partners, &intent)
          == MVC_selection_INELIGIBLE);
    CHECK(!memcmp(&s, &before, sizeof s));
    CHECK(mvc_selection_import_captured(&s, token, capture_picks, capture_partners, &intent)
          == MVC_selection_OK);

    /* A fighter this build does not support closes the capture too. */
    c.fighter_mask &= ~MVC_selection_FIGHTER_BIT(0x2au);
    CHECK(mvc_selection_begin(&s, &c, NULL, NULL) == MVC_selection_OK);
    token = send(&s, 0, 0).token;
    CHECK(mvc_selection_capture_begin(&s, token, 0u) == MVC_selection_OK);
    CHECK(see(&s, token, 1u, 0) == MVC_selection_BAD_INPUT);
    CHECK(see(&s, token, 2u, 2) == MVC_selection_BAD_PHASE);
}

/* Expected secrets, written out by hand in grid order: row 5, then row 6. base is
 * the regular fighter each one could be confused with. */
static const struct { uint8_t id, base; uint32_t bit; } secrets[6] = {
    { 0x10u, 0x20u, 0x00000100u },   /* Roll, Rockman */
    { 0x24u, 0x0cu, 0x00040000u },   /* Venom2, Venom */
    { 0x26u, 0x06u, 0x00080000u },   /* Orange Hulk, Hulk */
    { 0x28u, 0x02u, 0x00100000u },   /* Gold War Machine, War Machine */
    { 0x2au, 0x16u, 0x00200000u },   /* Shadow Lady, Chun-Li */
    { 0x2cu, 0x1eu, 0x00400000u } }; /* Lilith, Morrigan */
/* The fighters under the four starting cursors. Both routes use these teams with
 * one secret in one slot: P1 first, P1 second, P2 first, P2 second. */
static const uint16_t regular_picks[4] = { 0x12u, 0x14u, 0x0eu, 0x0cu };

static void secret_team(uint16_t picks[4], unsigned slot, uint8_t id)
{
    memcpy(picks, regular_picks, sizeof regular_picks);
    picks[slot] = id;
}

static void flip_side(uint16_t picks[4], uint8_t buttons[4], unsigned side)
{
    unsigned a = side * 2u;
    uint16_t pick = picks[a];
    uint8_t button = buttons[a];
    picks[a] = picks[a + 1u];
    picks[a + 1u] = pick;
    buttons[a] = buttons[a + 1u];
    buttons[a + 1u] = button;
}

static void check_team(const MVC_selection_setup *setup, const uint16_t picks[4],
                       const uint8_t buttons[4])
{
    unsigned i;
    for (i = 0; i < 4u; i++) {
        CHECK(setup->fighters[i >> 1][i & 1u] == picks[i]);
        CHECK(setup->buttons[i >> 1][i & 1u] == buttons[i]);
    }
}

static void see_picks(MVC_selection_state *s, uint32_t token, uint32_t update,
                      const uint16_t picks[4])
{
    unsigned i;
    for (i = 0; i < 4u; i++) {
        MVC_selection_confirmation e = confirmation(token, update + i, i);
        e.fighter = picks[i];
        CHECK(mvc_selection_capture_observe(s, &e) == MVC_selection_OK);
    }
}

/* Load a committed team to START. slot holds the secret, base is the wrong
 * variant, and swap must match ALLOW_VS_SWAP in the state's config. */
static void check_secret_load(MVC_selection_state *s, const MVC_selection_intent *commit,
                              const uint16_t picks[4], const uint8_t buttons[4],
                              unsigned slot, uint8_t base, unsigned swap)
{
    const unsigned side = slot >> 1;
    MVC_selection_state before = *s;
    MVC_selection_intent intent;
    MVC_selection_observed full = observe(commit), turned, o;
    const MVC_selection_setup *started;
    uint16_t want[4];
    uint8_t attacks[4];
    uint32_t bit;
    unsigned kind;

    memcpy(want, picks, sizeof want);
    memcpy(attacks, buttons, sizeof attacks);
    CHECK(commit->kind == MVC_selection_INTENT_COMMIT);
    check_team(&commit->setup, want, attacks);
    full.stage = 3u;
    turned = full;
    turned.fighters[side][0] = full.fighters[side][1];
    turned.fighters[side][1] = full.fighters[side][0];

    o = full;
    o.fighters[side][slot & 1u] = base;
    refuse_load(s, &o, 9u, 9u, 9u, MVC_selection_MISMATCH);
    o = full;
    o.token--;
    refuse_load(s, &o, 9u, 9u, 9u, MVC_selection_STALE);
    if (!swap)
        refuse_load(s, &turned, 9u, 9u, 9u, MVC_selection_MISMATCH);

    /* The secret's own logic, art and sound each hold the start. */
    for (kind = 0; kind < 3u; kind++) {
        bit = 1u << (slot * 3u + kind);
        o = full;
        o.resident &= ~bit;
        CHECK(mvc_selection_report_load_verified(s, &o, 9u, 9u, 9u, &intent)
              == MVC_selection_OK);
        CHECK(intent.kind == MVC_selection_INTENT_NONE && intent.missing == bit);
        CHECK(!intent.changed && !memcmp(s, &before, sizeof before));
    }
    if (swap) { /* the order changes while the secret's art is still missing */
        full = turned;
        flip_side(want, attacks, side);
        bit = 1u << ((slot ^ 1u) * 3u + 1u);
        o = full;
        o.resident &= ~bit;
        CHECK(mvc_selection_report_load_verified(s, &o, 9u, 9u, 9u, &intent)
              == MVC_selection_OK);
        CHECK(intent.kind == MVC_selection_INTENT_NONE && intent.missing == bit);
        CHECK(intent.changed == 1u << side);
    }
    CHECK(mvc_selection_started(s, commit->token) == NULL);
    CHECK(mvc_selection_report_load_verified(s, &full, 9u, 9u, 9u, &intent)
          == MVC_selection_OK);
    CHECK(intent.kind == MVC_selection_INTENT_START && intent.token == commit->token);
    CHECK(!intent.changed && !intent.missing);
    check_team(&intent.setup, want, attacks);
    started = mvc_selection_started(s, commit->token);
    CHECK(started != NULL);
    if (started)
        check_team(started, want, attacks);
}

/* Original: the game's cursor codes supply the secret, the option stays off. */
static void test_secret_original(void)
{
    MVC_selection_state s, other, before;
    MVC_selection_intent intent;
    MVC_selection_confirmation late;
    uint16_t picks[4], wrong[4];
    uint32_t token, old;
    unsigned n, slot, i;

    for (n = 0; n < 6u; n++) {
        for (slot = 0; slot < 4u; slot++) {
            MVC_selection_config c = config();
            c.flags = MVC_selection_USE_ARCADE | MVC_selection_ALLOW_VS_SWAP;
            secret_team(picks, slot, secrets[n].id);
            secret_team(wrong, slot, secrets[n].base);

            old = capture_open(&s, &c, 10u);
            see_picks(&s, old, 11u, picks);
            before = s;
            CHECK(mvc_selection_import_captured(&s, old - 1u, picks, capture_partners, &intent)
                  == MVC_selection_STALE);
            CHECK(!memcmp(&s, &before, sizeof s));
            /* The regular variant in the final words closes the capture. */
            other = s;
            CHECK(mvc_selection_import_captured(&other, old, wrong, capture_partners, &intent)
                  == MVC_selection_MISMATCH);
            CHECK(intent.kind == MVC_selection_INTENT_NONE);
            CHECK(mvc_selection_import_captured(&other, old, picks, capture_partners, &intent)
                  == MVC_selection_BAD_INPUT);

            CHECK(mvc_selection_import_captured(&s, old, picks, capture_partners, &intent)
                  == MVC_selection_OK);
            CHECK(intent.token == old);
            CHECK(intent.setup.partner[0] == 21u && intent.setup.partner[1] == 11u);
            late = confirmation(old, 15u, slot);
            late.fighter = secrets[n].base;
            before = s;
            CHECK(mvc_selection_capture_observe(&s, &late) == MVC_selection_BAD_PHASE);
            CHECK(!memcmp(&s, &before, sizeof s));
            other = s;
            check_secret_load(&other, &intent, picks, capture_buttons, slot, secrets[n].base, 1u);

            /* Reselect: late confirmations of the old request stay out. */
            CHECK(mvc_selection_reselect(&s, old, &intent) == MVC_selection_OK);
            token = send(&s, 0, 0).token;
            CHECK(token != old);
            CHECK(mvc_selection_capture_begin(&s, token, 20u) == MVC_selection_OK);
            late.before = late.after = 21u;
            before = s;
            CHECK(mvc_selection_capture_observe(&s, &late) == MVC_selection_STALE);
            CHECK(!memcmp(&s, &before, sizeof s));
            /* The regular variant was confirmed, but the words name the secret. */
            other = s;
            see_picks(&other, token, 21u, wrong);
            CHECK(mvc_selection_import_captured(&other, token, picks, capture_partners, &intent)
                  == MVC_selection_MISMATCH);
            CHECK(mvc_selection_import_captured(&other, token, wrong, capture_partners, &intent)
                  == MVC_selection_BAD_INPUT);
            see_picks(&s, token, 21u, picks);
            CHECK(mvc_selection_import_captured(&s, token, picks, capture_partners, &intent)
                  == MVC_selection_OK);
            CHECK(intent.token == token);
            check_secret_load(&s, &intent, picks, capture_buttons, slot, secrets[n].base, 1u);

            /* Without build support every import refuses the code pick. */
            c.fighter_mask &= ~secrets[n].bit;
            CHECK(mvc_selection_begin(&s, &c, NULL, NULL) == MVC_selection_OK);
            token = send(&s, 0, 0).token;
            before = s;
            CHECK(mvc_selection_import_arcade(&s, picks, capture_partners, &intent)
                  == MVC_selection_INELIGIBLE);
            CHECK(mvc_selection_import_confirmed(&s, token, picks, capture_partners,
                                                 capture_buttons, &intent)
                  == MVC_selection_INELIGIBLE);
            CHECK(!memcmp(&s, &before, sizeof s));
            CHECK(mvc_selection_capture_begin(&s, token, 10u) == MVC_selection_OK);
            for (i = 0; i <= slot; i++) {
                late = confirmation(token, 11u + i, i);
                late.fighter = picks[i];
                CHECK(mvc_selection_capture_observe(&s, &late)
                      == (i == slot ? MVC_selection_BAD_INPUT : MVC_selection_OK));
            }
            CHECK(mvc_selection_import_captured(&s, token, picks, capture_partners, &intent)
                  == MVC_selection_BAD_INPUT);
        }
    }
}

/* Cancel moves to button 5 so that every attack in capture_buttons confirms. */
static MVC_selection_config secret_config(void)
{
    MVC_selection_config c = config();
    c.flags = MVC_selection_SECRETS_ALWAYS;
    c.cancel_mask = MVC_selection_BUTTON5;
    c.confirm_mask = MVC_selection_ATTACKS & ~MVC_selection_BUTTON5;
    return c;
}

static MVC_selection_intent confirm_pick(MVC_selection_state *s, unsigned pick)
{
    return tap2(s, B1 << capture_buttons[pick], B1 << capture_buttons[2u + pick]);
}

/* Walk to the secret in one slot and take the starting fighters elsewhere. The
 * four cursors start in the middle column of rows 0 to 3, in slot order. */
static MVC_selection_intent pick_secret(MVC_selection_state *s, const MVC_selection_config *c,
                                        unsigned n, unsigned slot, unsigned reversed)
{
    static const unsigned column[3] = { LEFT, 0u, RIGHT };
    const unsigned side = slot >> 1;
    unsigned pick, i;
    start(s, c, NULL);
    for (pick = 0; pick < 2u; pick++) {
        if (pick == (slot & 1u)) {
            CHECK(mvc_selection_can_pick(s, (uint8_t)side, secrets[n].id));
            for (i = slot; i < 5u + n / 3u; i++)
                (void)tap(s, side, DOWN);
            (void)tap(s, side, column[n % 3u]);
            CHECK(view(s, side).fighter == secrets[n].id);
        } else if (pick) {
            /* The same secret twice on one team is refused. A mirror is legal. */
            CHECK(!mvc_selection_can_pick(s, (uint8_t)side, secrets[n].id));
            CHECK(mvc_selection_can_pick(s, (uint8_t)(side ^ 1u), secrets[n].id));
        }
        (void)confirm_pick(s, pick);
    }
    if (reversed)
        (void)tap(s, side, DOWN);
    (void)tap2(s, B1, B1);
    return tap2(s, B1, B1);
}

static void test_secret_direct(void)
{
    MVC_selection_config c;
    MVC_selection_state s;
    MVC_selection_intent commit;
    uint16_t picks[4];
    uint8_t buttons[4];
    unsigned n, slot, reversed, side, pick;

    for (n = 0; n < 6u; n++) {
        /* Original never offers the secret on the direct grid. */
        c = secret_config();
        c.flags = 0u;
        CHECK(mvc_selection_direct_fighters(&c) == 0x0001fefeu);
        start(&s, &c, NULL);
        for (pick = 0; pick < 2u; pick++) {
            for (side = 0; side < 2u; side++)
                CHECK(!mvc_selection_can_pick(&s, (uint8_t)side, secrets[n].id));
            (void)confirm_pick(&s, pick);
        }
        for (slot = 0; slot < 4u; slot++) {
            for (reversed = 0; reversed < 2u; reversed++) {
                c = secret_config();
                if (reversed)
                    c.flags |= MVC_selection_ALLOW_VS_SWAP;
                commit = pick_secret(&s, &c, n, slot, reversed);
                secret_team(picks, slot, secrets[n].id);
                memcpy(buttons, capture_buttons, sizeof buttons);
                if (reversed)
                    flip_side(picks, buttons, slot >> 1);
                check_secret_load(&s, &commit, picks, buttons, slot ^ reversed,
                                  secrets[n].base, reversed);
            }
        }
    }
}

/* Reselect keeps the option it began with. Turning secrets off, or losing the
 * fighter, takes effect at the next begin. */
static void test_secret_reselect(void)
{
    MVC_selection_config c;
    MVC_selection_state s, before;
    MVC_selection_intent commit, intent;
    MVC_selection_setup saved;
    MVC_selection_observed old;
    uint8_t bytes[MVC_selection_ENCODED_SIZE];
    uint16_t picks[4], dropped;
    size_t written;
    unsigned n, slot, lost, i;

    for (n = 0; n < 6u; n++) {
        for (slot = 0; slot < 4u; slot++) {
            const uint8_t side = (uint8_t)(slot >> 1);
            const unsigned want_dropped = ((slot & 1u) ? 2u : 1u) << (side ? 4u : 0u);
            secret_team(picks, slot, secrets[n].id);
            c = secret_config();
            commit = pick_secret(&s, &c, n, slot, 0u);
            CHECK(commit.kind == MVC_selection_INTENT_COMMIT);
            old = observe(&commit);
            old.stage = 3u;
            written = 0;
            memset(&saved, 0, sizeof saved);
            CHECK(mvc_selection_encode(&commit.setup, bytes, sizeof bytes, &written)
                  == MVC_selection_OK);
            CHECK(mvc_selection_decode(bytes, written, &saved) == MVC_selection_OK);
            check_team(&saved, picks, capture_buttons);

            /* Same option: the secret and all four buttons survive a reselect. */
            CHECK(mvc_selection_reselect(&s, commit.token, &intent) == MVC_selection_OK);
            (void)send(&s, 0, 0);
            before = s;
            commit = tap2(&s, B1, B1);
            CHECK(commit.token != old.token);
            refuse_load(&s, &old, 9u, 9u, 9u, MVC_selection_STALE);
            check_secret_load(&s, &commit, picks, capture_buttons, slot, secrets[n].base, 0u);

            /* Always Available also restores the saved team on a new begin. */
            c.session++;
            dropped = 99u;
            CHECK(mvc_selection_begin(&s, &c, &saved, &dropped) == MVC_selection_OK);
            CHECK(dropped == 0u);
            (void)send(&s, 0, 0);
            commit = confirm_all(&s);
            CHECK(commit.kind == MVC_selection_INTENT_COMMIT);
            for (i = 0; i < 4u; i++)
                CHECK(commit.setup.fighters[i >> 1][i & 1u] == picks[i]);

            /* Begin over the reopened menu with the option off, then with the
             * fighter unsupported. Only the secret is dropped. */
            for (lost = 0; lost < 2u; lost++) {
                c = secret_config();
                c.session++;
                if (lost)
                    c.fighter_mask &= ~secrets[n].bit;
                else
                    c.flags = 0u;
                s = before;
                dropped = 99u;
                CHECK(mvc_selection_begin(&s, &c, &saved, &dropped) == MVC_selection_OK);
                CHECK(dropped == want_dropped);
                CHECK(!mvc_selection_can_pick(&s, side, secrets[n].id));
                (void)send(&s, 0, 0);
                commit = confirm_all(&s);
                CHECK(commit.kind == MVC_selection_INTENT_COMMIT);
                for (i = 0; i < 4u; i++)
                    CHECK(commit.setup.fighters[i >> 1][i & 1u] == regular_picks[i]);
                refuse_load(&s, &old, 9u, 9u, 9u, MVC_selection_STALE);

                /* Kept teams need only build support, as for a code pick. */
                c.pad[0] = c.pad[1] = (uint8_t)MVC_selection_SIDE_KEEP;
                s = before;
                dropped = 99u;
                if (lost) {
                    CHECK(mvc_selection_begin(&s, &c, &saved, &dropped)
                          == MVC_selection_INELIGIBLE);
                    CHECK(dropped == 99u && !memcmp(&s, &before, sizeof s));
                } else {
                    CHECK(mvc_selection_begin(&s, &c, &saved, &dropped) == MVC_selection_OK);
                    CHECK(dropped == 0u);
                    commit = send(&s, 0, 0);
                    check_secret_load(&s, &commit, picks, capture_buttons, slot,
                                      secrets[n].base, 0u);
                }
            }
        }
    }
}

/* The roulette words are the observed pairs. The teams, stage numbers, masks and
 * generations are synthetic: this proves neither art contents nor a real loader. */
static void test_arcade_partner_art(void)
{
    static const uint16_t words[2][2] = { { 0x34u, 0x20u }, { 0x20u, 0x14u } };
    static const uint8_t indices[2][2] = { { 13u, 8u }, { 8u, 5u } };
    const uint32_t helper_bit = 1u << (0x20u / 4u);
    MVC_selection_partner_info table[MVC_selection_PARTNER_COUNT];
    MVC_selection_config c = config();
    MVC_selection_state s, before;
    MVC_selection_intent intent;
    MVC_selection_observed full, o;
    const MVC_selection_setup *started;
    uint32_t seen[2] = { 0u, 0u }, token;
    unsigned n, side, i;

    /* The direct list and its Random leave out the unavailable helper only. */
    fill_partners(table);
    table[0x20u / 4u].available = 0u;
    c.partner_mask = mvc_selection_partner_mask(table, MVC_selection_PARTNER_COUNT);
    CHECK(c.partner_mask == (MVC_selection_NAMED_PARTNERS & ~helper_bit));
    to_partner(&s, &c);
    for (i = 0; i <= MVC_selection_PARTNER_COUNT; i++) {
        for (side = 0; side < 2u; side++) {
            MVC_selection_view v = view(&s, side);
            if (v.partner != MVC_selection_RANDOM)
                seen[side] |= 1u << v.partner;
        }
        (void)tap2(&s, DOWN, DOWN);
    }
    CHECK(seen[0] == c.partner_mask && seen[1] == c.partner_mask);
    for (i = 0; i < 100u; i++) {
        MVC_selection_setup setup;
        c.seed = i;
        setup = random_run(&c, 0);
        CHECK(setup.partner[0] != 0x20u / 4u && setup.partner[1] != 0x20u / 4u);
    }

    /* The original roulette keeps both identities under that same mask. */
    c.flags = MVC_selection_USE_ARCADE;
    for (n = 0; n < 2u; n++) {
        const unsigned helper = words[n][0] == 0x20u ? 0u : 1u;
        const uint32_t helper_art = MVC_selection_RESOURCE(4u + helper, 1u);
        const uint32_t other_art = MVC_selection_RESOURCE(4u + (helper ^ 1u), 1u);
        /* Generations 1..5: helper art absent, still absent, its pack replaces
         * the other side's, the swap is undone, then neither is resident. */
        uint32_t absent[5];
        absent[0] = absent[1] = absent[3] = helper_art;
        absent[2] = other_art;
        absent[4] = helper_art | other_art;

        c.session++;
        CHECK(mvc_selection_begin(&s, &c, NULL, NULL) == MVC_selection_OK);
        token = send(&s, 0, 0).token;
        CHECK(mvc_selection_import_arcade(&s, capture_picks, words[n], &intent)
              == MVC_selection_OK);
        CHECK(intent.kind == MVC_selection_INTENT_COMMIT && intent.token == token);
        CHECK(!memcmp(intent.setup.partner, indices[n], sizeof indices[n]));
        full = observe(&intent);
        full.stage = (uint8_t)(n + 1u);

        /* Raw words are not indices, and the sides are not interchangeable. */
        for (side = 0; side < 2u; side++) {
            o = full;
            o.partner[side] = (uint8_t)words[n][side];
            refuse_load(&s, &o, 1u, 1u, 1u, MVC_selection_MISMATCH);
        }
        o = full;
        o.partner[0] = full.partner[1];
        o.partner[1] = full.partner[0];
        refuse_load(&s, &o, 1u, 1u, 1u, MVC_selection_MISMATCH);

        /* Logic, sound and everything else are present. Only art is missing. */
        before = s;
        for (i = 0; i < 5u; i++) {
            o = full;
            o.resident &= ~absent[i];
            CHECK(mvc_selection_report_load_verified(&s, &o, i + 1u, i + 1u, i + 1u, &intent)
                  == MVC_selection_OK);
            CHECK(intent.kind == MVC_selection_INTENT_NONE && !intent.token);
            CHECK(intent.missing == absent[i] && !intent.changed);
            CHECK(memcmp(&s, &before, sizeof s) == 0);
            CHECK(mvc_selection_started(&s, token) == NULL);
        }
        /* A full mask cannot be joined across a replacement. */
        refuse_load(&s, &full, 5u, 6u, 6u, MVC_selection_STALE);
        refuse_load(&s, &full, 6u, 6u, 5u, MVC_selection_STALE);

        /* Both resident in one new generation: one START, then no more. */
        CHECK(mvc_selection_report_load_verified(&s, &full, 6u, 6u, 6u, &intent)
              == MVC_selection_OK);
        CHECK(intent.kind == MVC_selection_INTENT_START && intent.token == token);
        CHECK(!intent.missing && intent.setup.stage == n + 1u);
        CHECK(!memcmp(intent.setup.partner, indices[n], sizeof indices[n]));
        refuse_load(&s, &full, 6u, 6u, 6u, MVC_selection_BAD_PHASE);
        refuse_load(&s, &full, 7u, 7u, 7u, MVC_selection_BAD_PHASE);
        started = mvc_selection_started(&s, token);
        CHECK(started != NULL);
        if (started)
            CHECK(!memcmp(started->partner, indices[n], sizeof indices[n]));
    }
}

/* One coherent sample whose masks both belong to the given generation. */
static MVC_selection_status report_failed(MVC_selection_state *s,
    const MVC_selection_observed *o, uint32_t failed, uint32_t generation,
    MVC_selection_intent *intent)
{
    return mvc_selection_report_load_or_reselect(s, o, failed, generation, generation,
                                                 generation, generation, intent);
}

/* generations: before, after, resident owner, failure owner. */
static void refuse_failed(MVC_selection_state *s, const MVC_selection_observed *o,
                          uint32_t failed, const uint32_t generations[4],
                          MVC_selection_status want)
{
    MVC_selection_state saved = *s;
    MVC_selection_intent intent;
    memset(&intent, 0x5a, sizeof intent);
    CHECK(mvc_selection_report_load_or_reselect(s, o, failed, generations[0], generations[1],
                                                generations[2], generations[3], &intent)
          == want);
    CHECK(intent.kind == MVC_selection_INTENT_NONE && !intent.token);
    CHECK(!intent.changed && !intent.missing);
    CHECK(memcmp(s, &saved, sizeof saved) == 0);
}

/* Synthetic failures only. No real pack is known to be unavailable. */
static void test_load_failure(void)
{
    static const uint32_t bad[][4] = {
        { 0, 0, 0, 0 }, { 8, 9, 9, 9 }, { 9, 8, 9, 9 }, { 9, 9, 8, 9 }, { 9, 9, 9, 8 },
        { 9, 9, 9, 0 }, { 9, 9, 0, 9 }, { 0, 0, 9, 9 }, { 8, 8, 9, 9 } };
    static const uint32_t now[4] = { 9, 9, 9, 9 }, later[4] = { 10, 10, 10, 10 };
    const uint32_t unknown = 1u << 21;
    MVC_selection_config c;
    MVC_selection_setup old = sample_setup();
    MVC_selection_state s, other;
    MVC_selection_intent commit, intent;
    MVC_selection_observed full, gone, o;
    unsigned arcade, side, i;

    for (arcade = 0; arcade < 2u; arcade++) {
        for (side = 0; side < 2u; side++) {
            const uint32_t art = MVC_selection_RESOURCE(4u + side, 1u);
            const uint32_t other_art = MVC_selection_RESOURCE(4u + (side ^ 1u), 1u);
            c = config();
            c.flags = MVC_selection_ALLOW_VS_SWAP;
            if (arcade)
                c.flags |= MVC_selection_USE_ARCADE;
            CHECK(mvc_selection_begin(&s, &c, NULL, NULL) == MVC_selection_OK);
            commit = send(&s, 0, 0);
            if (arcade)
                CHECK(mvc_selection_import_arcade(&s, capture_picks, capture_partners, &commit)
                      == MVC_selection_OK);
            else
                commit = confirm_all(&s);
            CHECK(commit.kind == MVC_selection_INTENT_COMMIT);
            full = observe(&commit);
            full.stage = 3u;
            gone = full;
            gone.resident &= ~art;

            /* Without an explicit failure the missing pack just waits. */
            other = s;
            for (i = 0; i < 3u; i++) {
                CHECK(mvc_selection_report_load_or_reselect(&s, &gone, 0u, 9u, 9u, 9u, 0u,
                                                            &intent) == MVC_selection_OK);
                CHECK(intent.kind == MVC_selection_INTENT_NONE && intent.missing == art);
                CHECK(memcmp(&s, &other, sizeof s) == 0);
            }

            for (i = 0; i < sizeof bad / sizeof bad[0]; i++)
                refuse_failed(&s, &gone, art, bad[i], MVC_selection_STALE);
            refuse_failed(&s, &full, 0u, bad[1], MVC_selection_STALE);
            refuse_failed(&s, &gone, unknown, now, MVC_selection_BAD_INPUT);
            refuse_failed(&s, &gone, art | unknown, now, MVC_selection_BAD_INPUT);
            refuse_failed(&s, &gone, other_art, now, MVC_selection_BAD_INPUT); /* resident */
            refuse_failed(&s, &gone, art | other_art, now, MVC_selection_BAD_INPUT);
            refuse_failed(&s, &full, art, now, MVC_selection_BAD_INPUT);
#define REFUSE(change, mask, want) do { o = gone; change; \
            refuse_failed(&s, &o, (mask), now, (want)); } while (0)
            REFUSE(o.token--, art, MVC_selection_STALE);
            REFUSE(o.token ^= 0x10000u, art, MVC_selection_STALE);
            REFUSE(o.resident |= unknown, art, MVC_selection_BAD_INPUT);
            REFUSE(o.reserved = 1u, art, MVC_selection_BAD_INPUT);
            REFUSE(o.partner[side]++, art, MVC_selection_MISMATCH);
            REFUSE(o.partner[side ^ 1u]++, art, MVC_selection_MISMATCH);
            REFUSE(o.fighters[side][0] = 0x02u, art, MVC_selection_MISMATCH);
            /* No stage is chosen yet, so none can have failed. */
            REFUSE((o.stage = (uint8_t)MVC_selection_STAGE_AUTO,
                    o.resident &= ~MVC_selection_STAGE_RESOURCES),
                   MVC_selection_STAGE_RESOURCES, MVC_selection_BAD_INPUT);
            /* A refused failure must not apply an order swap either. */
            REFUSE((o.fighters[0][0] = full.fighters[0][1],
                    o.fighters[0][1] = full.fighters[0][0]),
                   art | unknown, MVC_selection_BAD_INPUT);
#undef REFUSE

            /* Any single resource can fail. */
            for (i = 0; i < 21u; i++) {
                other = s;
                o = full;
                o.resident &= ~(1u << i);
                CHECK(report_failed(&other, &o, 1u << i, 9u, &intent) == MVC_selection_OK);
                CHECK(intent.kind == MVC_selection_INTENT_NONE);
                CHECK(other.phase == (arcade ? MVC_selection_PHASE_ARCADE
                                             : MVC_selection_PHASE_DIRECT));
            }
            /* Control: the same commit starts when everything arrives. */
            other = s;
            CHECK(report_failed(&other, &full, 0u, 9u, &intent) == MVC_selection_OK);
            CHECK(intent.kind == MVC_selection_INTENT_START && intent.token == commit.token);
            refuse_failed(&other, &gone, art, now, MVC_selection_BAD_PHASE);

            /* Abandon. A legal VS swap in the sample is no obstacle. */
            if (side) {
                gone.fighters[0][0] = full.fighters[0][1];
                gone.fighters[0][1] = full.fighters[0][0];
            }
            CHECK(report_failed(&s, &gone, art, 9u, &intent) == MVC_selection_OK);
            CHECK(intent.kind == MVC_selection_INTENT_NONE && !intent.token && !intent.missing);
            CHECK(intent.changed == (arcade ? 0u : 3u));
            CHECK(mvc_selection_started(&s, commit.token) == NULL);

            /* Late success and repeated failure do nothing while selecting. */
            refuse_failed(&s, &full, 0u, now, MVC_selection_BAD_PHASE);
            refuse_failed(&s, &full, 0u, later, MVC_selection_BAD_PHASE);
            refuse_failed(&s, &gone, art, now, MVC_selection_BAD_PHASE);

            if (arcade) {
                intent = send(&s, 0, 0);
                CHECK(intent.kind == MVC_selection_INTENT_RUN_ARCADE);
                CHECK(intent.token != full.token);
                refuse_failed(&s, &full, 0u, later, MVC_selection_BAD_PHASE);
                CHECK(mvc_selection_import_arcade(&s, capture_picks, capture_partners, &commit)
                      == MVC_selection_OK);
                CHECK(!memcmp(commit.setup.partner, full.partner, sizeof full.partner));
            } else {
                CHECK(view(&s, 0).step == MVC_selection_STEP_PARTNER);
                CHECK(view(&s, 1).step == MVC_selection_STEP_PARTNER);
                CHECK(send(&s, B1, B1).kind == MVC_selection_INTENT_NONE); /* still held */
                CHECK(view(&s, side).partner == full.partner[side]); /* no automatic change */
                (void)send(&s, 0, 0);
                (void)tap(&s, side, DOWN);
                commit = tap2(&s, B1, B1);
                CHECK(commit.setup.partner[side] != full.partner[side]);
                CHECK(commit.setup.partner[side ^ 1u] == full.partner[side ^ 1u]);
            }
            CHECK(commit.kind == MVC_selection_INTENT_COMMIT && commit.token != full.token);
            CHECK(!memcmp(commit.setup.fighters, full.fighters, sizeof full.fighters));

            /* The old load cannot start or abandon the new commit. */
            refuse_failed(&s, &full, 0u, now, MVC_selection_STALE);
            refuse_failed(&s, &full, 0u, later, MVC_selection_STALE);
            refuse_failed(&s, &gone, art, later, MVC_selection_STALE);
            o = observe(&commit);
            o.stage = 3u;
            CHECK(report_failed(&s, &o, 0u, 10u, &intent) == MVC_selection_OK);
            CHECK(intent.kind == MVC_selection_INTENT_START && intent.token == commit.token);
            refuse_failed(&s, &o, 0u, later, MVC_selection_BAD_PHASE);
        }
    }

    /* Both sides kept: there is nothing to reopen, so leave. */
    c = config();
    c.pad[0] = c.pad[1] = (uint8_t)MVC_selection_SIDE_KEEP;
    CHECK(mvc_selection_begin(&s, &c, &old, NULL) == MVC_selection_OK);
    commit = send(&s, 0, 0);
    CHECK(commit.kind == MVC_selection_INTENT_COMMIT);
    full = observe(&commit);
    gone = full;
    gone.resident &= ~(MVC_selection_RESOURCE(4u, 1u) | MVC_selection_RESOURCE(5u, 0u));
    other = s;
    CHECK(report_failed(NULL, &gone, 1u, 9u, &intent) == MVC_selection_BAD_ARGUMENT);
    CHECK(report_failed(&s, NULL, 1u, 9u, &intent) == MVC_selection_BAD_ARGUMENT);
    CHECK(report_failed(&s, &gone, 1u, 9u, NULL) == MVC_selection_BAD_ARGUMENT);
    CHECK(memcmp(&s, &other, sizeof s) == 0);
    /* One of the two missing packs failed. The other could still arrive. */
    CHECK(report_failed(&s, &gone, MVC_selection_RESOURCE(5u, 0u), 9u, &intent)
          == MVC_selection_OK);
    CHECK(intent.kind == MVC_selection_INTENT_EXIT);
    CHECK(intent.player == MVC_selection_NO_PLAYER);
    refuse_failed(&s, &full, 0u, later, MVC_selection_BAD_PHASE);
    CHECK(send(&s, 0, 0).kind == MVC_selection_INTENT_NONE);
}

static void test_codec(void)
{
    MVC_selection_setup setup = sample_setup(), out, untouched;
    uint8_t bytes[MVC_selection_ENCODED_SIZE + 2u], bad[MVC_selection_ENCODED_SIZE];
    size_t written = 77u;
    unsigned i, bit;
    memset(bytes, 0xeeu, sizeof bytes);
    CHECK(mvc_selection_encode(&setup, bytes, MVC_selection_ENCODED_SIZE - 1u, &written)
          == MVC_selection_BUFFER_SIZE);
    CHECK(written == 77u && bytes[0] == 0xeeu);
    CHECK(mvc_selection_encode(&setup, bytes, sizeof bytes, &written) == MVC_selection_OK);
    CHECK(written == MVC_selection_ENCODED_SIZE && bytes[22] == 0xeeu && bytes[23] == 0xeeu);
    CHECK(bytes[4] == 0x20u && bytes[16] == 0xefu && bytes[19] == 0x89u); /* fixed layout */
    CHECK(mvc_selection_decode(bytes, written, &out) == MVC_selection_OK);
    CHECK(memcmp(&out, &setup, sizeof out) == 0);

    memset(&untouched, 0x5a, sizeof untouched);
    out = untouched;
    for (i = 0; i < MVC_selection_ENCODED_SIZE; i++) {
        CHECK(mvc_selection_decode(bytes, i, &out) == MVC_selection_BUFFER_SIZE);
        for (bit = 0; bit < 8u; bit++) {
            memcpy(bad, bytes, sizeof bad);
            bad[i] = (uint8_t)(bad[i] ^ (1u << bit));
            CHECK(mvc_selection_decode(bad, sizeof bad, &out) == MVC_selection_CORRUPT);
        }
    }
    CHECK(mvc_selection_decode(bytes, MVC_selection_ENCODED_SIZE + 1u, &out)
          == MVC_selection_BUFFER_SIZE);
    CHECK(memcmp(&out, &untouched, sizeof out) == 0);

#define INVALID(change) do { setup = sample_setup(); change; \
        CHECK(!mvc_selection_setup_valid(&setup)); \
        CHECK(mvc_selection_encode(&setup, bytes, sizeof bytes, &written) \
              == MVC_selection_BAD_SETUP); } while (0)
    INVALID(setup.fighters[1][0] = 0u);
    INVALID(setup.fighters[0][1] = 0x22u);
    INVALID(setup.buttons[0][0] = 6u);
    INVALID(setup.partner[1] = 22u);
    INVALID(setup.stage = 16u);
    INVALID(setup.reserved = 1u);
#undef INVALID
}

int main(void)
{
    test_identities();
    test_partner_catalog();
    test_bad_config();
    test_default_flow();
    test_input_edges();
    test_cancel_and_exit();
    test_grid();
    test_same_fighter();
    test_random();
    test_partner_text();
    test_partner_rule();
    test_restore();
    test_kept_sides();
    test_shared_pad();
    test_stage();
    test_load();
    test_vs_swap_and_auto_stage();
    test_load_verified();
    test_arcade();
    test_capture_accept();
    test_capture_refuse();
    test_secret_original();
    test_secret_direct();
    test_secret_reselect();
    test_arcade_partner_art();
    test_load_failure();
    test_codec();
    printf("state %u bytes, setup %u bytes\n", (unsigned)sizeof(MVC_selection_state),
           (unsigned)sizeof(MVC_selection_setup));
    printf("%u checks, %u failures\n", checks, failures);
    return failures ? 1 : 0;
}
