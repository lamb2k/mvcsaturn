/* HOST tests for HOME-04. Synthetic storage only. */
#include "home_controls.h"

#include <stdio.h>
#include <string.h>

#define PAD(bits) ((uint16_t)(0xffffu & ~(unsigned)(bits)))
#define CHECK(x) check((x) != 0, #x, __LINE__)

static unsigned checks, failures;

static void check(int ok, const char *text, int line)
{
    checks++;
    if (ok) return;
    failures++;
    if (failures <= 40u) printf("FAIL line %d: %s\n", line, text);
}

/* ---- helpers ---- */

static mvc_controls_state st;
static mvc_controls_input in;
static mvc_controls_output out;

static void fresh(void)
{
    (void)mvc_controls_init(&st, NULL); /* defaults */
    memset(&in, 0, sizeof(in));
    in.raw[0] = in.raw[1] = MVC_controls_PAD_NEUTRAL;
    in.connected = 3u;
    in.start_mode = MVC_controls_START_JOIN;
}

static void step(unsigned p0, unsigned p1)
{
    in.raw[0] = PAD(p0);
    in.raw[1] = PAD(p1);
    mvc_controls_step(&st, &in, &out);
}

static void custom(mvc_controls_settings *s)
{
    mvc_controls_defaults(s);
    CHECK(mvc_controls_swap(s, 1u, MVC_controls_BTN_X, MVC_controls_BTN_C, 0u) == MVC_controls_OK);
    CHECK(mvc_controls_assign(s, 1u, MVC_controls_BTN_R, MVC_controls_ACT_TAG, 0u, NULL) == MVC_controls_OK);
    CHECK(mvc_controls_assign(s, 0u, MVC_controls_BTN_R, MVC_controls_ACT_PARTNER, 0u, NULL) == MVC_controls_OK);
}

static int same(const mvc_controls_settings *a, const mvc_controls_settings *b)
{
    return memcmp(a, b, sizeof(*a)) == 0; /* byte members only, no padding */
}

/* ---- routing ---- */

/* Independent copy of the port 0 mapping in saturn/rt/pad.c map_pad. */
static void pad_c_reference(unsigned p, unsigned *in0, unsigned *in1, unsigned *in2)
{
    *in0 = 0xffffu; *in1 = 0xffffu; *in2 = 0xffffu;
    if (!(p & 0x8000u)) *in0 &= ~1u;
    if (!(p & 0x4000u)) *in0 &= ~2u;
    if (!(p & 0x2000u)) *in0 &= ~4u;
    if (!(p & 0x1000u)) *in0 &= ~8u;
    if (!(p & 0x0040u)) *in0 &= ~0x10u;
    if (!(p & 0x0020u)) *in0 &= ~0x20u;
    if (!(p & 0x0010u)) *in0 &= ~0x40u;
    if (!(p & 0x0400u)) *in1 &= ~1u;
    if (!(p & 0x0100u)) *in1 &= ~2u;
    if (!(p & 0x0200u)) *in1 &= ~4u;
    if (!(p & 0x0800u)) *in2 &= ~0x0100u;
    if (!(p & 0x0008u)) *in2 &= ~0x1000u;
}

static void test_classic_parity(void)
{
    unsigned raw, a, b, c, bad = 0u, broken = 0u;
    mvc_controls_cps2_words w;
    mvc_controls_settings s;
    fresh();
    in.credit_play = 1u;
    for (raw = 0u; raw < 0x10000u; raw++) {
        step(~raw & 0xffffu, 0u);
        pad_c_reference(raw, &a, &b, &c);
        if (!mvc_controls_to_cps2(&out, &w) || w.in0 != a || w.in1 != b || w.in2 != c) bad++;
    }
    CHECK(bad == 0u);
    /* Negative control: a swapped map must be caught by the same comparison. */
    fresh();
    in.credit_play = 1u;
    s = st.active;
    CHECK(mvc_controls_swap(&s, 0u, MVC_controls_BTN_X, MVC_controls_BTN_Y, 1u) == MVC_controls_OK);
    CHECK(mvc_controls_activate(&st, &s) == MVC_controls_OK);
    for (raw = 0u; raw < 0x10000u; raw++) {
        step(~raw & 0xffffu, 0u);
        pad_c_reference(raw, &a, &b, &c);
        if (!mvc_controls_to_cps2(&out, &w) || w.in0 != a || w.in1 != b || w.in2 != c) broken++;
    }
    CHECK(broken == 0x8000u); /* exactly the words where X and Y differ */
}

static void test_p2_words(void)
{
    static const struct { unsigned pad; unsigned in0, in1, in2; } rows[] = {
        {MVC_controls_PAD_RIGHT, 0x0100u, 0u, 0u}, {MVC_controls_PAD_LEFT, 0x0200u, 0u, 0u},
        {MVC_controls_PAD_DOWN, 0x0400u, 0u, 0u},  {MVC_controls_PAD_UP, 0x0800u, 0u, 0u},
        {MVC_controls_PAD_X, 0x1000u, 0u, 0u},     {MVC_controls_PAD_Y, 0x2000u, 0u, 0u},
        {MVC_controls_PAD_Z, 0x4000u, 0u, 0u},     {MVC_controls_PAD_A, 0u, 0x10u, 0u},
        {MVC_controls_PAD_B, 0u, 0x20u, 0u},       {MVC_controls_PAD_C, 0u, 0u, 0x4000u},
        {MVC_controls_PAD_START, 0u, 0u, 0x0200u}, {MVC_controls_PAD_L, 0u, 0u, 0x2000u}};
    unsigned i;
    mvc_controls_cps2_words w;
    fresh();
    in.credit_play = 1u;
    for (i = 0u; i < sizeof(rows) / sizeof(rows[0]); i++) {
        step(0u, rows[i].pad);
        CHECK(mvc_controls_to_cps2(&out, &w) == 1);
        CHECK(w.in0 == (0xffffu & ~rows[i].in0));
        CHECK(w.in1 == (0xffffu & ~rows[i].in1));
        CHECK(w.in2 == (0xffffu & ~rows[i].in2));
        CHECK(out.held[0] == 0u);
    }
    /* P2 alone with no pad in port 0. Garbage on the absent port is ignored. */
    in.connected = 2u;
    step(MVC_controls_PAD_ALL, MVC_controls_PAD_X);
    CHECK(out.held[0] == 0u && out.held[1] == MVC_controls_LP);
}

static void test_edges_both_ports(void)
{
    fresh();
    step(MVC_controls_PAD_X, MVC_controls_PAD_C);
    CHECK(out.deliver == 1u && out.routed_sides == 3u);
    CHECK(out.pressed[0] == MVC_controls_LP && out.pressed[1] == MVC_controls_HK);
    step(MVC_controls_PAD_X, MVC_controls_PAD_C);
    CHECK(out.pressed[0] == 0u && out.held[0] == MVC_controls_LP && out.released[0] == 0u);
    step(MVC_controls_PAD_X | MVC_controls_PAD_A, 0u);
    CHECK(out.pressed[0] == MVC_controls_LK && out.released[1] == MVC_controls_HK);
    in.connected = 2u; /* unplugging releases */
    step(MVC_controls_PAD_X | MVC_controls_PAD_A, 0u);
    CHECK(out.held[0] == 0u && out.released[0] == (MVC_controls_LP | MVC_controls_LK));
}

static void test_shortcuts(void)
{
    static const struct { uint8_t action; unsigned manual, mask; } rows[] = {
        {MVC_controls_ACT_TAG, MVC_controls_PAD_Z | MVC_controls_PAD_C, MVC_controls_HP | MVC_controls_HK},
        {MVC_controls_ACT_PARTNER, MVC_controls_PAD_Y | MVC_controls_PAD_B, MVC_controls_MP | MVC_controls_MK},
        {MVC_controls_ACT_TWO_PUNCH, MVC_controls_PAD_X | MVC_controls_PAD_Y, MVC_controls_LP | MVC_controls_MP},
        {MVC_controls_ACT_THREE_PUNCH, MVC_controls_PAD_X | MVC_controls_PAD_Y | MVC_controls_PAD_Z,
         MVC_controls_LP | MVC_controls_MP | MVC_controls_HP}};
    unsigned i, p;
    mvc_controls_settings s;
    for (i = 0u; i < sizeof(rows) / sizeof(rows[0]); i++) {
        for (p = 0u; p < 2u; p++) {
            fresh();
            mvc_controls_defaults(&s);
            CHECK(mvc_controls_assign(&s, (uint8_t)p, MVC_controls_BTN_R, rows[i].action, 0u, NULL) == MVC_controls_OK);
            CHECK(mvc_controls_activate(&st, &s) == MVC_controls_OK);
            step(MVC_controls_PAD_R, MVC_controls_PAD_R);
            CHECK(out.held[p] == rows[i].mask && out.pressed[p] == rows[i].mask);
            CHECK(out.held[1u - p] == 0u); /* R is unassigned on the other port */
            step(0u, 0u);
            CHECK(out.released[p] == rows[i].mask);
            step(rows[i].manual, rows[i].manual); /* same word by hand */
            CHECK(out.held[p] == rows[i].mask && out.held[1u - p] == rows[i].mask);
        }
    }
    /* Overlap: the held button gets no second press and no false release. */
    fresh();
    mvc_controls_defaults(&s);
    CHECK(mvc_controls_assign(&s, 0u, MVC_controls_BTN_R, MVC_controls_ACT_TAG, 0u, NULL) == MVC_controls_OK);
    CHECK(mvc_controls_activate(&st, &s) == MVC_controls_OK);
    step(MVC_controls_PAD_Z, 0u);
    step(MVC_controls_PAD_Z | MVC_controls_PAD_R, 0u);
    CHECK(out.pressed[0] == MVC_controls_HK && out.released[0] == 0u);
    step(MVC_controls_PAD_Z, 0u);
    CHECK(out.held[0] == MVC_controls_HP && out.released[0] == MVC_controls_HK);
}

static void test_menu_ownership(void)
{
    mvc_controls_cps2_words w = {1u, 2u, 3u};
    fresh();
    step(MVC_controls_PAD_X | MVC_controls_PAD_RIGHT, 0u);
    in.menu_active = 1u;
    step(MVC_controls_PAD_X | MVC_controls_PAD_A, MVC_controls_PAD_B);
    CHECK(out.deliver == 0u && out.held[0] == 0u && out.held[1] == 0u);
    CHECK(out.menu_pressed[0] == MVC_controls_PAD_A); /* X was already down */
    CHECK(out.menu_pressed[1] == MVC_controls_PAD_B);
    CHECK(mvc_controls_to_cps2(&out, &w) == 0 && w.in0 == 1u && w.in1 == 2u && w.in2 == 3u);
    step(MVC_controls_PAD_A, 0u);
    CHECK(out.menu_pressed[0] == 0u);
    step(MVC_controls_PAD_B, 0u);
    in.menu_active = 0u;
    step(MVC_controls_PAD_B, MVC_controls_PAD_X); /* cancel still held, fresh X on P2 */
    CHECK(out.deliver == 1u && out.held[0] == 0u && out.pressed[0] == 0u);
    CHECK(out.released[0] == (MVC_controls_LP | MVC_controls_RIGHT)); /* since last delivery */
    CHECK(out.pressed[1] == MVC_controls_LP && out.menu_pressed[1] == 0u);
    step(0u, 0u);
    step(MVC_controls_PAD_B, 0u);
    CHECK(out.pressed[0] == MVC_controls_MK);
}

static void test_start_and_coin(void)
{
    mvc_controls_settings s;
    fresh();
    step(MVC_controls_PAD_START, MVC_controls_PAD_START);
    CHECK(out.start_held == 3u && out.start_pressed == 3u && out.pause_request == 0u);
    step(MVC_controls_PAD_START, 0u);
    CHECK(out.start_held == 1u && out.start_pressed == 0u);
    in.start_mode = MVC_controls_START_PAUSE; /* join press held into the fight */
    step(MVC_controls_PAD_START, 0u);
    CHECK(out.pause_request == 0u && out.start_held == 0u);
    step(0u, 0u);
    step(0u, MVC_controls_PAD_START);
    CHECK(out.pause_request == 2u && out.start_held == 0u);
    step(0u, MVC_controls_PAD_START);
    CHECK(out.pause_request == 0u);
    in.start_mode = MVC_controls_START_JOIN; /* held pause press must not join */
    step(0u, MVC_controls_PAD_START);
    CHECK(out.start_held == 0u);
    in.start_mode = 77u;
    step(0u, 0u);
    step(MVC_controls_PAD_START, 0u);
    CHECK(out.start_held == 0u && out.pause_request == 0u);

    fresh();
    mvc_controls_defaults(&s);
    CHECK(mvc_controls_assign(&s, 0u, MVC_controls_BTN_L, MVC_controls_ACT_TAG, 0u, NULL) == MVC_controls_OK);
    CHECK(mvc_controls_activate(&st, &s) == MVC_controls_OK);
    step(MVC_controls_PAD_L, MVC_controls_PAD_L);
    CHECK(out.held[0] == (MVC_controls_HP | MVC_controls_HK) && out.coin_held == 0u);
    in.credit_play = 1u; /* held shortcut must not become a coin */
    step(MVC_controls_PAD_L, MVC_controls_PAD_L);
    CHECK(out.held[0] == 0u && out.coin_held == 0u);
    step(0u, 0u);
    step(MVC_controls_PAD_L, MVC_controls_PAD_L);
    CHECK(out.held[0] == 0u && out.coin_held == 3u && out.coin_pressed == 3u);
    step(MVC_controls_PAD_L, 0u);
    CHECK(out.coin_held == 1u && out.coin_pressed == 0u);
}

static void test_activation_and_route(void)
{
    mvc_controls_settings s, before;
    mvc_controls_test_view v;
    fresh();
    mvc_controls_defaults(&s);
    CHECK(mvc_controls_swap(&s, 0u, MVC_controls_BTN_X, MVC_controls_BTN_A, 0u) == MVC_controls_OK);
    step(MVC_controls_PAD_X, MVC_controls_PAD_X);
    CHECK(mvc_controls_activate(&st, &s) == MVC_controls_OK);
    /* Negative control: the new map alone would turn held LP into LK. */
    CHECK(mvc_controls_button_test(&s, 0u, PAD(MVC_controls_PAD_X), 0u, &v) == MVC_controls_OK);
    CHECK(v.logical == MVC_controls_LK);
    step(MVC_controls_PAD_X, MVC_controls_PAD_X);
    CHECK(out.held[0] == 0u && out.pressed[0] == 0u);
    CHECK(out.held[1] == MVC_controls_LP && out.released[1] == 0u); /* other port untouched */
    step(0u, 0u);
    step(MVC_controls_PAD_X, 0u);
    CHECK(out.pressed[0] == MVC_controls_LK);
    CHECK(mvc_controls_activate(&st, &s) == MVC_controls_OK); /* no change, no barrier */
    step(MVC_controls_PAD_X, 0u);
    CHECK(out.held[0] == MVC_controls_LK);

    before = st.active;
    s.port[1].action[MVC_controls_BTN_A] = MVC_controls_ACT_NONE;
    CHECK(mvc_controls_activate(&st, &s) == MVC_controls_MISSING_ATTACK);
    CHECK(same(&st.active, &before));

    fresh();
    step(MVC_controls_PAD_X, 0u);
    CHECK(mvc_controls_set_route(&st, 1u, 1u) == MVC_controls_SIDE_TAKEN);
    CHECK(mvc_controls_set_route(&st, 2u, 1u) == MVC_controls_BAD_ARGUMENT);
    step(MVC_controls_PAD_X, 0u);
    CHECK(out.held[0] == MVC_controls_LP); /* refused routes change nothing */
    CHECK(mvc_controls_set_route(&st, 1u, MVC_controls_NO_SIDE) == MVC_controls_OK);
    step(MVC_controls_PAD_X, MVC_controls_PAD_Y);
    CHECK(out.routed_sides == 2u && out.held[0] == 0u && out.held[1] == 0u);
    CHECK(out.released[0] == MVC_controls_LP);
    step(0u, MVC_controls_PAD_Y);
    step(MVC_controls_PAD_X, MVC_controls_PAD_Y);
    CHECK(out.pressed[1] == MVC_controls_LP && out.held[0] == 0u);

    /* Profiles belong to the port and follow it across a side swap. */
    fresh();
    custom(&s);
    CHECK(mvc_controls_activate(&st, &s) == MVC_controls_OK);
    CHECK(mvc_controls_set_route(&st, 1u, 0u) == MVC_controls_OK);
    step(MVC_controls_PAD_R, MVC_controls_PAD_R);
    CHECK(out.held[1] == (MVC_controls_MP | MVC_controls_MK));
    CHECK(out.held[0] == (MVC_controls_HP | MVC_controls_HK));
}

/* A menu edits one port while buttons are down, with sides kept or swapped and
   either pad unplugged and returned before the menu closes. */
static void test_menu_reassignment(void)
{
    static const uint16_t bits[MVC_controls_BTN_COUNT] = {
        MVC_controls_PAD_A, MVC_controls_PAD_B, MVC_controls_PAD_C, MVC_controls_PAD_X,
        MVC_controls_PAD_Y, MVC_controls_PAD_Z, MVC_controls_PAD_L, MVC_controls_PAD_R};
    const unsigned tag = MVC_controls_HP | MVC_controls_HK;
    const unsigned partner = MVC_controls_MP | MVC_controls_MK;
    mvc_controls_settings s;
    mvc_controls_test_view v;
    unsigned i, pads[2];
    for (i = 0u; i < 12u; i++) {
        const uint8_t p = (uint8_t)(i & 1u), q = (uint8_t)(p ^ 1u); /* p is edited */
        const unsigned swapped = (i >> 1) & 1u, gone = i >> 2; /* none, p, q */
        const unsigned ps = p ^ swapped, qs = q ^ swapped;
        uint8_t credit, port, a, b;
        fresh();
        mvc_controls_defaults(&s);
        CHECK(mvc_controls_assign(&s, p, MVC_controls_BTN_R, MVC_controls_ACT_TAG, 0u, NULL) == MVC_controls_OK);
        CHECK(mvc_controls_assign(&s, q, MVC_controls_BTN_R, MVC_controls_ACT_PARTNER, 0u, NULL) == MVC_controls_OK);
        CHECK(mvc_controls_activate(&st, &s) == MVC_controls_OK);
        pads[p] = MVC_controls_PAD_R;
        pads[q] = MVC_controls_PAD_X;
        step(pads[0], pads[1]);
        CHECK(out.held[p] == tag && out.held[q] == MVC_controls_LP);
        in.menu_active = 1u;
        step(pads[0], pads[1]);
        if (gone != 0u) {
            const unsigned lost = gone == 1u ? p : q;
            in.connected = (uint8_t)(3u & ~(1u << lost));
            step(pads[0], pads[1]);
            CHECK(out.menu_held[lost] == 0u && out.menu_held[lost ^ 1u] == pads[lost ^ 1u]);
        }

        CHECK(mvc_controls_assign(&s, p, MVC_controls_BTN_R, MVC_controls_ACT_NONE, 0u, NULL) == MVC_controls_OK);
        CHECK(mvc_controls_assign(&s, p, MVC_controls_BTN_L, MVC_controls_ACT_TAG, 0u, NULL) == MVC_controls_OK);
        CHECK(mvc_controls_swap(&s, p, MVC_controls_BTN_X, MVC_controls_BTN_A, 0u) == MVC_controls_OK);
        CHECK(mvc_controls_activate(&st, &s) == MVC_controls_OK && same(&st.active, &s));
        if (swapped != 0u) CHECK(mvc_controls_set_route(&st, 1u, 0u) == MVC_controls_OK);

        in.connected = 3u;
        pads[p] = MVC_controls_PAD_R | MVC_controls_PAD_L | MVC_controls_PAD_X | MVC_controls_PAD_START;
        pads[q] = MVC_controls_PAD_R | MVC_controls_PAD_X | MVC_controls_PAD_LEFT;
        step(pads[0], pads[1]);
        CHECK(out.deliver == 0u && out.menu_held[p] == pads[p] && out.menu_held[q] == pads[q]);
        /* Negative control: without the barrier these would be attacks. */
        CHECK(mvc_controls_button_test(&s, p, PAD(pads[p]), 0u, &v) == MVC_controls_OK);
        CHECK(v.logical == (MVC_controls_LK | tag));

        in.menu_active = 0u;
        step(pads[0], pads[1]);
        CHECK(out.deliver == 1u && out.held[0] == 0u && out.held[1] == 0u);
        CHECK(out.pressed[0] == 0u && out.pressed[1] == 0u && out.start_held == 0u);
        /* Releases belong to the sides that held the old buttons. */
        CHECK(out.released[p] == tag && out.released[q] == MVC_controls_LP);
        /* One button re-arms alone. The rest stay silent on both ports. */
        pads[q] = MVC_controls_PAD_R | MVC_controls_PAD_LEFT;
        step(pads[0], pads[1]);
        CHECK(out.held[0] == 0u && out.held[1] == 0u && out.released[0] == 0u && out.released[1] == 0u);
        pads[q] |= MVC_controls_PAD_X;
        step(pads[0], pads[1]);
        CHECK(out.held[qs] == MVC_controls_LP && out.pressed[qs] == MVC_controls_LP);
        CHECK(out.held[ps] == 0u && out.start_held == 0u);

        /* Pressing the prompted button gives exactly the prompted action. */
        for (credit = 0u; credit < 2u; credit++) {
            in.credit_play = credit;
            for (a = MVC_controls_ACT_LP; a <= MVC_controls_ACT_PARTNER; a++) {
                for (port = 0u; port < 2u; port++) {
                    const unsigned side = port ^ swapped, mask = mvc_controls_action_mask(a);
                    b = mvc_controls_button_for_action(&st.active, port, a, credit);
                    if (a == MVC_controls_ACT_LP)
                        CHECK(b == (port == p ? MVC_controls_BTN_A : MVC_controls_BTN_X));
                    if (a == MVC_controls_ACT_TAG)
                        CHECK(b == (port == p && credit == 0u ? MVC_controls_BTN_L : MVC_controls_NO_BUTTON));
                    if (a == MVC_controls_ACT_PARTNER)
                        CHECK(b == (port == q ? MVC_controls_BTN_R : MVC_controls_NO_BUTTON));
                    if (b >= MVC_controls_BTN_COUNT) {
                        CHECK(a > MVC_controls_ACT_HK); /* attacks always have a prompt */
                        continue;
                    }
                    step(0u, 0u);
                    pads[port] = bits[b];
                    pads[port ^ 1u] = 0u;
                    step(pads[0], pads[1]);
                    CHECK(out.held[side] == mask && out.pressed[side] == mask);
                    CHECK(out.held[side ^ 1u] == 0u && out.coin_held == 0u);
                }
            }
        }

        /* Credit play: coin beats the shortcut on p. The one on q still works
           and overlaps its own single button without extra edges. */
        step(0u, 0u);
        pads[p] = MVC_controls_PAD_L;
        pads[q] = MVC_controls_PAD_R;
        step(pads[0], pads[1]);
        CHECK(out.coin_pressed == (1u << ps) && out.held[ps] == 0u);
        CHECK(out.held[qs] == partner && out.pressed[qs] == partner);
        pads[q] |= MVC_controls_PAD_Y;
        step(pads[0], pads[1]);
        CHECK(out.held[qs] == partner && out.pressed[qs] == 0u);
        pads[q] = MVC_controls_PAD_R;
        step(pads[0], pads[1]);
        CHECK(out.held[qs] == partner && out.released[qs] == 0u);
    }
}

/* ---- settings ---- */

static void test_editing(void)
{
    mvc_controls_settings s, before;
    uint8_t holder = 0u, b, a;
    mvc_controls_defaults(&s);
    before = s;
    CHECK(mvc_controls_validate(&s) == MVC_controls_OK);
    CHECK(mvc_controls_assign(&s, 0u, MVC_controls_BTN_R, MVC_controls_ACT_LP, 0u, &holder) == MVC_controls_DUPLICATE);
    CHECK(holder == MVC_controls_BTN_X);
    CHECK(mvc_controls_assign(&s, 0u, MVC_controls_BTN_START, MVC_controls_ACT_TAG, 0u, &holder) == MVC_controls_START_FIXED);
    CHECK(holder == MVC_controls_NO_BUTTON);
    CHECK(mvc_controls_assign(&s, 0u, 9u, MVC_controls_ACT_TAG, 0u, NULL) == MVC_controls_BAD_ARGUMENT);
    CHECK(mvc_controls_assign(&s, 2u, MVC_controls_BTN_R, MVC_controls_ACT_TAG, 0u, NULL) == MVC_controls_BAD_ARGUMENT);
    CHECK(mvc_controls_assign(&s, 0u, MVC_controls_BTN_R, MVC_controls_ACT_COIN, 0u, NULL) == MVC_controls_BAD_ACTION);
    CHECK(mvc_controls_assign(&s, 0u, MVC_controls_BTN_R, MVC_controls_ACT_COUNT, 0u, NULL) == MVC_controls_BAD_ACTION);
    CHECK(mvc_controls_assign(&s, 0u, MVC_controls_BTN_L, MVC_controls_ACT_TAG, 1u, NULL) == MVC_controls_COIN_RESERVED);
    CHECK(mvc_controls_swap(&s, 0u, MVC_controls_BTN_L, MVC_controls_BTN_X, 0u) == MVC_controls_COIN_RESERVED);
    CHECK(mvc_controls_swap(&s, 0u, MVC_controls_BTN_START, MVC_controls_BTN_X, 0u) == MVC_controls_START_FIXED);
    CHECK(mvc_controls_set_profile(&s, 1u, MVC_controls_PROFILE_MODERN) == MVC_controls_MODERN_UNAVAILABLE);
    CHECK(mvc_controls_set_profile(&s, 1u, 9u) == MVC_controls_BAD_ARGUMENT);
    CHECK(same(&s, &before)); /* every refusal above left the draft alone */
    CHECK(mvc_controls_set_profile(&s, 1u, MVC_controls_PROFILE_CLASSIC) == MVC_controls_OK);
    CHECK(mvc_controls_assign(NULL, 0u, 0u, 0u, 0u, NULL) == MVC_controls_BAD_ARGUMENT);

    /* Two-step move through an incomplete draft. */
    CHECK(mvc_controls_assign(&s, 0u, MVC_controls_BTN_X, MVC_controls_ACT_TAG, 0u, NULL) == MVC_controls_OK);
    CHECK(mvc_controls_validate(&s) == MVC_controls_MISSING_ATTACK);
    CHECK(mvc_controls_assign(&s, 0u, MVC_controls_BTN_R, MVC_controls_ACT_LP, 0u, NULL) == MVC_controls_OK);
    CHECK(mvc_controls_validate(&s) == MVC_controls_OK);

    custom(&s);
    before = s;
    CHECK(mvc_controls_restore_port(&s, 0u) == MVC_controls_OK);
    CHECK(memcmp(&s.port[1], &before.port[1], sizeof(s.port[1])) == 0);
    CHECK(memcmp(&s.port[0], &before.port[0], sizeof(s.port[0])) != 0);
    CHECK(s.port[0].action[MVC_controls_BTN_R] == MVC_controls_ACT_NONE);
    CHECK(mvc_controls_restore_port(&s, 2u) == MVC_controls_BAD_ARGUMENT);

    /* Every assignable button can carry every attack allowed there. */
    for (b = 0u; b < MVC_controls_BTN_COUNT; b++) {
        for (a = MVC_controls_ACT_LP; a <= MVC_controls_ACT_HK; a++) {
            uint8_t from;
            mvc_controls_reason r;
            mvc_controls_defaults(&s);
            from = mvc_controls_button_for_action(&s, 1u, a, 0u);
            r = mvc_controls_swap(&s, 1u, from, b, 0u);
            if (b == MVC_controls_BTN_L) {
                CHECK(r == MVC_controls_COIN_RESERVED);
            } else {
                CHECK(r == MVC_controls_OK && mvc_controls_validate(&s) == MVC_controls_OK);
                CHECK(mvc_controls_button_for_action(&s, 1u, a, 0u) == b);
            }
        }
    }
}

static void test_prompts_and_button_test(void)
{
    mvc_controls_settings s;
    mvc_controls_test_view v;
    mvc_controls_defaults(&s);
    CHECK(mvc_controls_assign(&s, 0u, MVC_controls_BTN_L, MVC_controls_ACT_TAG, 0u, NULL) == MVC_controls_OK);
    CHECK(mvc_controls_button_for_action(&s, 0u, MVC_controls_ACT_TAG, 0u) == MVC_controls_BTN_L);
    CHECK(mvc_controls_button_for_action(&s, 0u, MVC_controls_ACT_TAG, 1u) == MVC_controls_NO_BUTTON);
    CHECK(mvc_controls_button_for_action(&s, 0u, MVC_controls_ACT_COIN, 1u) == MVC_controls_BTN_L);
    CHECK(mvc_controls_button_for_action(&s, 0u, MVC_controls_ACT_NONE, 0u) == MVC_controls_NO_BUTTON);
    CHECK(mvc_controls_effective_action(&s, 0u, MVC_controls_BTN_L, 1u) == MVC_controls_ACT_COIN);
    CHECK(mvc_controls_effective_action(&s, 0u, MVC_controls_BTN_L, 0u) == MVC_controls_ACT_TAG);
    CHECK(mvc_controls_effective_action(&s, 3u, MVC_controls_BTN_L, 0u) == MVC_controls_ACT_NONE);
    CHECK(mvc_controls_action_mask(MVC_controls_ACT_COIN) == 0u);
    CHECK(mvc_controls_button_test(&s, 0u,
              PAD(MVC_controls_PAD_L | MVC_controls_PAD_R | MVC_controls_PAD_START | MVC_controls_PAD_UP),
              0u, &v) == MVC_controls_OK);
    CHECK(v.buttons == ((1u << MVC_controls_BTN_L) | (1u << MVC_controls_BTN_R)));
    CHECK(v.logical == (MVC_controls_UP | MVC_controls_HP | MVC_controls_HK));
    CHECK(v.start == 1u && v.coin == 0u);
    CHECK(mvc_controls_button_test(&s, 0u, PAD(MVC_controls_PAD_L), 1u, &v) == MVC_controls_OK);
    CHECK(v.logical == 0u && v.coin == 1u);
    CHECK(mvc_controls_button_test(&s, 2u, PAD(0u), 0u, &v) == MVC_controls_BAD_ARGUMENT);
    CHECK(strcmp(mvc_controls_button_text(MVC_controls_BTN_START), "Start") == 0);
    CHECK(strcmp(mvc_controls_button_text(MVC_controls_NO_BUTTON), "Unassigned") == 0);
    CHECK(strcmp(mvc_controls_action_text(MVC_controls_ACT_COIN), "Coin") == 0);
    CHECK(strcmp(mvc_controls_reason_text(MVC_controls_DUPLICATE), "Unknown") != 0);
}

/* ---- storage ---- */

enum { W_OK, W_FULL, W_TORN, W_LIES };

typedef struct {
    uint8_t data[2][80];
    size_t size[2];
    int present[2];
    int read_error[2];
    int write_mode;
    unsigned writes;
} fake;

static mvc_controls_io_result fake_read(void *user, uint8_t slot, uint8_t *data,
                                        size_t capacity, size_t *size)
{
    fake *f = (fake *)user;
    size_t n;
    if (f->read_error[slot]) return MVC_controls_IO_ERROR;
    if (!f->present[slot]) return MVC_controls_IO_MISSING;
    n = f->size[slot] < capacity ? f->size[slot] : capacity;
    memcpy(data, f->data[slot], n);
    *size = f->size[slot];
    return MVC_controls_IO_OK;
}

static mvc_controls_io_result fake_write(void *user, uint8_t slot,
                                         const uint8_t *data, size_t size)
{
    fake *f = (fake *)user;
    f->writes++;
    if (f->write_mode == W_FULL) return MVC_controls_IO_FULL;
    if (f->write_mode == W_TORN || f->write_mode == W_LIES) size /= 2u;
    memcpy(f->data[slot], data, size);
    f->size[slot] = size;
    f->present[slot] = 1;
    return f->write_mode == W_TORN ? MVC_controls_IO_ERROR : MVC_controls_IO_OK;
}

static fake mem;
static mvc_controls_storage io;

static void wipe(void)
{
    memset(&mem, 0, sizeof(mem));
    io.user = &mem;
    io.read = fake_read;
    io.write = fake_write;
}

static void put(uint8_t slot, const mvc_controls_settings *s, uint16_t generation)
{
    mem.size[slot] = mvc_controls_encode(s, generation, mem.data[slot], sizeof(mem.data[slot]));
    mem.present[slot] = 1;
    CHECK(mem.size[slot] == MVC_controls_RECORD_SIZE);
}

static void reseal(uint8_t *d, size_t size)
{
    uint32_t crc = mvc_controls_crc32(d, size - 4u);
    d[size - 4u] = (uint8_t)(crc >> 24);
    d[size - 3u] = (uint8_t)((crc >> 16) & 0xffu);
    d[size - 2u] = (uint8_t)((crc >> 8) & 0xffu);
    d[size - 1u] = (uint8_t)(crc & 0xffu);
}

static void test_codec(void)
{
    static const uint8_t digits[9] = {'1', '2', '3', '4', '5', '6', '7', '8', '9'};
    uint8_t d[64], bad[64];
    mvc_controls_settings s, got, keep;
    uint16_t gen = 0u;
    size_t i, n;
    unsigned bit;
    CHECK(mvc_controls_crc32(digits, sizeof(digits)) == 0xcbf43926u); /* standard check value */
    custom(&s);
    memset(d, 0xa5, sizeof(d));
    n = mvc_controls_encode(&s, 0x1234u, d, sizeof(d));
    CHECK(n == 30u && d[30] == 0xa5u);
    CHECK(d[0] == 'M' && d[1] == 'V' && d[2] == 'C' && d[3] == 'C');
    CHECK(d[4] == 1u && d[5] == 30u && d[6] == 0x12u && d[7] == 0x34u);
    CHECK(d[8] == MVC_controls_PROFILE_CLASSIC && d[9] == MVC_controls_ACT_LK);
    CHECK(d[25] == MVC_controls_ACT_TAG);
    CHECK(mvc_controls_decode(d, n, &got, &gen) == MVC_controls_STORE_OK);
    CHECK(gen == 0x1234u && same(&got, &s));
    CHECK(mvc_controls_encode(&s, 0u, bad, 29u) == 0u);

    mvc_controls_defaults(&keep);
    got = keep;
    gen = 7u;
    for (i = 0u; i < n; i++) {
        for (bit = 0u; bit < 8u; bit++) {
            memcpy(bad, d, n);
            bad[i] = (uint8_t)(bad[i] ^ (1u << bit));
            CHECK(mvc_controls_decode(bad, n, &got, &gen) == MVC_controls_STORE_CORRUPT);
        }
        CHECK(mvc_controls_decode(d, i, &got, &gen) == MVC_controls_STORE_CORRUPT);
    }
    CHECK(mvc_controls_decode(d, n + 1u, &got, &gen) == MVC_controls_STORE_CORRUPT);
    memcpy(bad, d, n);
    bad[4] = 2u;
    reseal(bad, n);
    CHECK(mvc_controls_decode(bad, n, &got, &gen) == MVC_controls_STORE_NEWER);
    memcpy(bad, d, n);
    bad[9] = 200u; /* good checksum, impossible action */
    reseal(bad, n);
    CHECK(mvc_controls_decode(bad, n, &got, &gen) == MVC_controls_STORE_CORRUPT);
    memcpy(bad, d, n);
    bad[8] = MVC_controls_PROFILE_MODERN;
    reseal(bad, n);
    CHECK(mvc_controls_decode(bad, n, &got, &gen) == MVC_controls_STORE_CORRUPT);
    CHECK(same(&got, &keep) && gen == 7u); /* failures never touch the outputs */
    s.port[0].profile = MVC_controls_PROFILE_MODERN;
    CHECK(mvc_controls_encode(&s, 0u, bad, sizeof(bad)) == 0u);
}

static void test_save_and_reload(void)
{
    mvc_controls_settings a, b, got, def;
    wipe();
    mvc_controls_defaults(&def);
    custom(&a);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_MISSING && same(&got, &def));
    CHECK(mvc_controls_save(&io, &a, 0u) == MVC_controls_STORE_SAVED);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &a));
    CHECK(memcmp(&got.port[0], &got.port[1], sizeof(got.port[0])) != 0);
    CHECK(mvc_controls_save(&io, &a, 0u) == MVC_controls_STORE_UNCHANGED && mem.writes == 1u);
    b = a;
    CHECK(mvc_controls_swap(&b, 0u, MVC_controls_BTN_A, MVC_controls_BTN_B, 0u) == MVC_controls_OK);
    CHECK(mvc_controls_save(&io, &b, 0u) == MVC_controls_STORE_SAVED);
    CHECK(mem.present[0] && mem.present[1]);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &b));
    CHECK(mvc_controls_save(&io, &a, 0u) == MVC_controls_STORE_SAVED); /* back to slot 0 */
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &a));

    wipe(); /* generation wrap */
    put(0u, &a, 0xffffu);
    put(1u, &b, 0u);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &b));
    CHECK(mvc_controls_save(&io, &def, 0u) == MVC_controls_STORE_SAVED);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &def));
}

static void test_storage_failures(void)
{
    static const struct { int mode; mvc_controls_store_status save, load; } rows[] = {
        {W_FULL, MVC_controls_STORE_FULL, MVC_controls_STORE_OK},
        {W_TORN, MVC_controls_STORE_WRITE_FAILED, MVC_controls_STORE_RECOVERED},
        {W_LIES, MVC_controls_STORE_VERIFY_FAILED, MVC_controls_STORE_RECOVERED}};
    mvc_controls_settings a, b, got, def, wanted;
    unsigned i;
    mvc_controls_defaults(&def);
    custom(&a);
    b = a;
    CHECK(mvc_controls_restore_port(&b, 0u) == MVC_controls_OK);
    for (i = 0u; i < sizeof(rows) / sizeof(rows[0]); i++) {
        wipe();
        CHECK(mvc_controls_save(&io, &a, 0u) == MVC_controls_STORE_SAVED);
        mem.write_mode = rows[i].mode;
        wanted = b;
        CHECK(mvc_controls_save(&io, &b, 0u) == rows[i].save && same(&b, &wanted));
        CHECK(mvc_controls_load(&io, &got) == rows[i].load && same(&got, &a));
        mem.write_mode = W_OK; /* a retry repairs the damaged slot */
        CHECK(mvc_controls_save(&io, &b, 0u) == MVC_controls_STORE_SAVED);
        CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &b));
    }
    wipe(); /* first ever save interrupted */
    mem.write_mode = W_TORN;
    CHECK(mvc_controls_save(&io, &a, 0u) == MVC_controls_STORE_WRITE_FAILED);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_CORRUPT && same(&got, &def));

    wipe(); /* unreadable slot: load what is good, refuse to write */
    put(0u, &a, 1u);
    mem.read_error[1] = 1;
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_RECOVERED && same(&got, &a));
    CHECK(mvc_controls_save(&io, &b, 0u) == MVC_controls_STORE_READ_FAILED && mem.writes == 0u);
    mem.read_error[0] = 1;
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_READ_FAILED && same(&got, &def));

    wipe(); /* later format is kept until the player agrees */
    put(0u, &a, 1u);
    put(1u, &b, 2u);
    mem.data[1][4] = 2u;
    reseal(mem.data[1], mem.size[1]);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_NEWER && same(&got, &a));
    CHECK(mvc_controls_save(&io, &b, 0u) == MVC_controls_STORE_NEWER && mem.writes == 0u);
    CHECK(mvc_controls_save(&io, &b, 1u) == MVC_controls_STORE_SAVED);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &b));

    wipe(); /* oversized record is not truncated into something valid */
    put(0u, &a, 1u);
    mem.size[0] = 80u;
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_NEWER && same(&got, &def));

    b.port[0].action[MVC_controls_BTN_A] = MVC_controls_ACT_NONE;
    CHECK(mvc_controls_save(&io, &b, 1u) == MVC_controls_STORE_INVALID && mem.writes == 0u);
    CHECK(mvc_controls_load(NULL, &got) == MVC_controls_STORE_INVALID && same(&got, &def));
    io.write = NULL;
    CHECK(mvc_controls_save(&io, &a, 0u) == MVC_controls_STORE_INVALID);
    CHECK(mvc_controls_load(&io, NULL) == MVC_controls_STORE_INVALID);
    CHECK(strcmp(mvc_controls_store_text(MVC_controls_STORE_FULL), "Unknown") != 0);
}

static void damage(uint8_t slot)
{
    mem.data[slot][10] = (uint8_t)(mem.data[slot][10] ^ 1u);
}

/* Two good copies that differ, with no way to tell which is newer. */
static void test_ambiguous_saves(void)
{
    static const uint16_t gens[] = {0u, 1u, 0x7fffu, 0x8000u, 0xffffu};
    mvc_controls_settings a, b, c, got, def;
    unsigned i, p, half;
    mvc_controls_defaults(&def);
    custom(&a);
    c = def;
    CHECK(mvc_controls_swap(&c, 1u, MVC_controls_BTN_Y, MVC_controls_BTN_Z, 0u) == MVC_controls_OK);
    for (i = 0u; i < sizeof(gens) / sizeof(gens[0]); i++) {
        for (half = 0u; half < 2u; half++) {
            uint16_t other = (uint16_t)(gens[i] + half * 0x8000u);
            for (p = 0u; p < 2u; p++) { /* the copies differ on one port only */
                b = a;
                CHECK(mvc_controls_swap(&b, (uint8_t)p, MVC_controls_BTN_A, MVC_controls_BTN_B, 0u) == MVC_controls_OK);
                wipe();
                put(0u, &a, gens[i]);
                put(1u, &b, other);
                CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_AMBIGUOUS && same(&got, &def));
                CHECK(mvc_controls_save(&io, &a, 0u) == MVC_controls_STORE_AMBIGUOUS);
                CHECK(mvc_controls_save(&io, &b, 0u) == MVC_controls_STORE_AMBIGUOUS);
                CHECK(mvc_controls_save(&io, &c, 0u) == MVC_controls_STORE_AMBIGUOUS);
                CHECK(mem.writes == 0u);
                mem.read_error[1] = 1; /* consent never covers a failed read */
                CHECK(mvc_controls_save(&io, &c, 1u) == MVC_controls_STORE_READ_FAILED && mem.writes == 0u);
                mem.read_error[1] = 0;

                mem.write_mode = W_FULL; /* agreed, but nothing stored */
                CHECK(mvc_controls_save(&io, &c, 1u) == MVC_controls_STORE_FULL);
                CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_AMBIGUOUS);
                mem.write_mode = W_TORN; /* agreed, then interrupted */
                CHECK(mvc_controls_save(&io, &c, 1u) == MVC_controls_STORE_WRITE_FAILED);
                CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_RECOVERED && same(&got, &a));
                mem.write_mode = W_OK;
                CHECK(mvc_controls_save(&io, &c, 0u) == MVC_controls_STORE_SAVED);
                CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &c));

                /* Agreeing to either stored copy must write, not report unchanged. */
                put(0u, &a, gens[i]);
                put(1u, &b, other);
                CHECK(mvc_controls_save(&io, &a, 1u) == MVC_controls_STORE_SAVED);
                CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &a));
                put(0u, &a, gens[i]);
                put(1u, &b, other);
                CHECK(mvc_controls_save(&io, &b, 1u) == MVC_controls_STORE_SAVED);
                CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &b));
            }

            wipe(); /* identical copies need no order */
            put(0u, &a, gens[i]);
            put(1u, &a, other);
            CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &a));
            CHECK(mvc_controls_save(&io, &a, 0u) == MVC_controls_STORE_UNCHANGED && mem.writes == 0u);
            CHECK(mvc_controls_save(&io, &c, 0u) == MVC_controls_STORE_SAVED);
            CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &c));
            damage(1u);
            CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_RECOVERED && same(&got, &a));

            /* Negative control: one step either side of half is still ordered, and
               a save keeps the newer copy. */
            b = a;
            CHECK(mvc_controls_swap(&b, 0u, MVC_controls_BTN_A, MVC_controls_BTN_B, 0u) == MVC_controls_OK);
            wipe();
            put(0u, &a, gens[i]);
            put(1u, &b, (uint16_t)(gens[i] + (half != 0u ? 0x8001u : 0x7fffu)));
            CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, half != 0u ? &a : &b));
            CHECK(mvc_controls_save(&io, &c, 0u) == MVC_controls_STORE_SAVED);
            CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &c));
            damage((uint8_t)half); /* the slot just written */
            CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_RECOVERED && same(&got, half != 0u ? &a : &b));
        }
    }

    /* Equal generations do not hide a damaged or later-format copy. */
    b = a;
    CHECK(mvc_controls_restore_port(&b, 1u) == MVC_controls_OK);
    wipe();
    put(0u, &a, 5u);
    put(1u, &b, 5u);
    damage(1u);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_RECOVERED && same(&got, &a));
    put(1u, &b, 5u);
    mem.data[1][4] = 2u;
    reseal(mem.data[1], mem.size[1]);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_NEWER && same(&got, &a));
    CHECK(mvc_controls_save(&io, &c, 0u) == MVC_controls_STORE_NEWER && mem.writes == 0u);

    wipe(); /* a save torn at the wrap, then retried and followed by another */
    put(0u, &a, 0xfffeu);
    put(1u, &b, 0xffffu);
    mem.write_mode = W_TORN;
    CHECK(mvc_controls_save(&io, &c, 0u) == MVC_controls_STORE_WRITE_FAILED);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_RECOVERED && same(&got, &b));
    mem.write_mode = W_OK;
    CHECK(mvc_controls_save(&io, &c, 0u) == MVC_controls_STORE_SAVED);
    CHECK(mem.data[0][6] == 0u && mem.data[0][7] == 0u);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &c));
    CHECK(mvc_controls_save(&io, &a, 0u) == MVC_controls_STORE_SAVED);
    CHECK(mem.data[1][6] == 0u && mem.data[1][7] == 1u);
    CHECK(mvc_controls_load(&io, &got) == MVC_controls_STORE_OK && same(&got, &a));
    CHECK(strcmp(mvc_controls_store_text(MVC_controls_STORE_AMBIGUOUS), "Unknown") != 0);
}

static void test_init_and_null(void)
{
    mvc_controls_settings s, def;
    mvc_controls_defaults(&def);
    s = def;
    s.port[1].action[MVC_controls_BTN_R] = MVC_controls_ACT_LP;
    CHECK(mvc_controls_init(&st, &s) == MVC_controls_DUPLICATE && same(&st.active, &def));
    custom(&s);
    CHECK(mvc_controls_init(&st, &s) == MVC_controls_OK && same(&st.active, &s));
    CHECK(mvc_controls_init(NULL, &s) == MVC_controls_BAD_ARGUMENT);
    memset(&out, 0xff, sizeof(out));
    mvc_controls_step(NULL, &in, &out);
    CHECK(out.deliver == 0u && out.held[0] == 0u);
    mvc_controls_step(&st, &in, NULL);
    CHECK(mvc_controls_to_cps2(NULL, NULL) == 0);
}

int main(void)
{
    test_classic_parity();
    test_p2_words();
    test_edges_both_ports();
    test_shortcuts();
    test_menu_ownership();
    test_start_and_coin();
    test_activation_and_route();
    test_menu_reassignment();
    test_editing();
    test_prompts_and_button_test();
    test_codec();
    test_save_and_reload();
    test_storage_failures();
    test_ambiguous_saves();
    test_init_and_null();
    printf("state bytes %u, record bytes %u\n", (unsigned)sizeof(mvc_controls_state),
           (unsigned)MVC_controls_RECORD_SIZE);
    printf("%u checks, %u failures\n", checks, failures);
    return failures == 0u ? 0 : 1;
}
