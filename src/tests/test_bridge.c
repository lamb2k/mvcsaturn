#include "home_bridge.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void smpc_reports(void)
{
    static const uint8_t pair[] = {0xf1,2,0xf7,0xbf, 0xf1,2,0xfb,0xef};
    static const uint8_t none[] = {0xf0,0xf0};
    static const uint8_t first[] = {0xf1,2,0xff,0xff, 0xf0};
    static const uint8_t second[] = {0xf0, 0xf1,2,0xff,0xff};
    static const uint8_t bad[][8] = {
        {0x16,2,0xff,0xff, 0xf1,2,0xff,0xff}, /* unsupported tap */
        {0xf1,3,0xff,0xff, 0xf1,2,0xff,0xff},
        {0xf1,2,0,0, 0xf1,1,0xff,0xff}, /* no partial P1 publication */
        {0xf1,2,0,0, 0xff,2,0xff,0xff},
        {0xf0,0xf0,0,0,0,0,0,0} /* stale trailing bytes */
    };
    uint32_t raw = 0;
    uint8_t mask = 0;
    assert(mvc_home_smpc_decode(0,0,none,sizeof none,&raw,&mask));
    assert(raw == UINT32_MAX && !mask);
    assert(mvc_home_smpc_decode(0,0,first,sizeof first,&raw,&mask));
    assert(raw == UINT32_MAX && mask == 1);
    assert(mvc_home_smpc_decode(0,0,second,sizeof second,&raw,&mask));
    assert(raw == UINT32_MAX && mask == 2);
    assert(mvc_home_smpc_decode(0,0,pair,sizeof pair,&raw,&mask));
    assert(raw == UINT32_C(0xfbeff7bf) && mask == 3);
    raw = 42;
    mask = 1;
    for (size_t n = 0; n < sizeof pair; ++n)
        assert(!mvc_home_smpc_decode(0,0,pair,n,&raw,&mask));
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; ++i)
        assert(!mvc_home_smpc_decode(0,0,bad[i],sizeof bad[i],&raw,&mask));
    assert(!mvc_home_smpc_decode(1,0,pair,sizeof pair,&raw,&mask));
    assert(!mvc_home_smpc_decode(0,0x20,pair,sizeof pair,&raw,&mask));
    assert(!mvc_home_smpc_decode(0,0,NULL,sizeof pair,&raw,&mask));
    assert(!mvc_home_smpc_decode(0,0,pair,sizeof pair,NULL,&mask));
    assert(!mvc_home_smpc_decode(0,0,pair,sizeof pair,&raw,NULL));
    assert(raw == 42 && mask == 1);
}

/* Ownership, status and payload rejection. Every refusal must leave both
 * outputs alone. Only a refusal of the owned reply may end the poll. */
static void smpc_ownership(void)
{
    static const uint8_t idle[] = {0xf1,2,0xff,0xff, 0xf1,2,0xff,0xff};
    static const uint8_t start[] = {0xf1,2,0xf7,0xff, 0xf1,2,0xff,0xbf};
    static const uint8_t partial[] = {0xf1,2,0xf7,0xff, 0xf1,3,0xff,0xff};
    MVC_home_poll poll = {0};
    uint32_t raw = 42, token, old;
    uint8_t mask = 4;
    assert(!mvc_home_poll_begin(NULL, 1, 0));
    assert(!mvc_home_poll_begin(&poll, 0, 0));
    assert(!mvc_home_poll_begin(&poll, 1, 1));
    /* A good reply without a request, including the zero token. */
    assert(mvc_home_poll_finish(&poll, 0, 0, 0, 0xc0, start, sizeof start, &raw, &mask)
           == MVC_HOME_POLL_STALE);
    token = mvc_home_poll_begin(&poll, 1, 0);
    assert(token && !mvc_home_poll_begin(&poll, 1, 0) && !mvc_home_poll_begin(&poll, 2, 0));
    assert(mvc_home_poll_finish(NULL, 1, token, 0, 0xc0, start, sizeof start, &raw, &mask)
           == MVC_HOME_POLL_ARGUMENT);
    assert(mvc_home_poll_finish(&poll, 1, token, 0, 0xc0, NULL, sizeof start, &raw, &mask)
           == MVC_HOME_POLL_ARGUMENT);
    assert(mvc_home_poll_finish(&poll, 1, token, 0, 0xc0, start, sizeof start, NULL, &mask)
           == MVC_HOME_POLL_ARGUMENT);
    assert(mvc_home_poll_finish(&poll, 1, token, 0, 0xc0, start, sizeof start, &raw, NULL)
           == MVC_HOME_POLL_ARGUMENT);
    assert(mvc_home_poll_finish(&poll, 2, token, 0, 0xc0, start, sizeof start, &raw, &mask)
           == MVC_HOME_POLL_STALE);
    assert(mvc_home_poll_finish(&poll, 1, token + 1u, 0, 0xc0, start, sizeof start, &raw, &mask)
           == MVC_HOME_POLL_STALE);
    assert(!mvc_home_poll_cancel(NULL, 1, token) && !mvc_home_poll_cancel(&poll, 2, token) &&
           !mvc_home_poll_cancel(&poll, 1, token + 1u));
    assert(mvc_home_poll_finish(&poll, 1, token, 1, 0xc0, start, sizeof start, &raw, &mask)
           == MVC_HOME_POLL_BUSY);
    assert(raw == 42 && mask == 4);
    /* None of the above ended the poll. It delivers exactly once. */
    assert(mvc_home_poll_finish(&poll, 1, token, 0, 0xc0, idle, sizeof idle, &raw, &mask)
           == MVC_HOME_POLL_OK);
    assert(raw == UINT32_MAX && mask == 3);
    raw = 42;
    mask = 4;
    assert(mvc_home_poll_finish(&poll, 1, token, 0, 0xc0, start, sizeof start, &raw, &mask)
           == MVC_HOME_POLL_STALE);
    assert(!mvc_home_poll_cancel(&poll, 1, token));

    /* A cancelled reply stays stale before and after the next request. */
    old = mvc_home_poll_begin(&poll, 1, 0);
    assert(old && old != token && mvc_home_poll_cancel(&poll, 1, old));
    assert(!mvc_home_poll_cancel(&poll, 1, old));
    assert(mvc_home_poll_finish(&poll, 1, old, 0, 0xc0, start, sizeof start, &raw, &mask)
           == MVC_HOME_POLL_STALE);
    assert(!mvc_home_poll_begin(&poll, 1, 1)); /* cancelled command still running */
    token = mvc_home_poll_begin(&poll, 1, 0);
    assert(token && token != old);
    assert(mvc_home_poll_finish(&poll, 1, old, 0, 0xc0, start, sizeof start, &raw, &mask)
           == MVC_HOME_POLL_STALE);
    assert(!mvc_home_poll_cancel(&poll, 1, old) && mvc_home_poll_cancel(&poll, 1, token));

    for (size_t n = 0; n <= sizeof partial; ++n) {
        /* Every short good reply, then a bad second port at full length. */
        const uint8_t *reply = n < sizeof partial ? start : partial;
        token = mvc_home_poll_begin(&poll, 1, 0);
        assert(token);
        assert(mvc_home_poll_finish(&poll, 1, token, 0, 0xc0, reply, n, &raw, &mask)
               == MVC_HOME_POLL_REJECTED);
        assert(mvc_home_poll_finish(&poll, 1, token, 0, 0xc0, start, sizeof start, &raw, &mask)
               == MVC_HOME_POLL_STALE);
    }
    assert(raw == 42 && mask == 4);
    /* Only the top three status bits qualify. Rejections between good polls
     * must not disconnect a ready pad or ask it for another neutral. */
    for (unsigned sr = 0; sr < 256u; ++sr) {
        int good = sr >= 0xc0u && sr < 0xe0u;
        raw = 42;
        mask = 4;
        token = mvc_home_poll_begin(&poll, 1, 0);
        assert(token);
        assert(mvc_home_poll_finish(&poll, 1, token, 0, (uint8_t)sr, start, sizeof start,
               &raw, &mask) == (good ? MVC_HOME_POLL_OK : MVC_HOME_POLL_REJECTED));
        assert(raw == (good ? UINT32_C(0xffbff7ff) : 42u) && mask == (good ? 3u : 4u));
        assert(mvc_home_poll_finish(&poll, 1, token, 0, 0xc0, start, sizeof start, &raw, &mask)
               == MVC_HOME_POLL_STALE);
    }
    poll.token = UINT32_MAX;
    assert(mvc_home_poll_begin(&poll, 1, 0) == 1);
}

/* Carry synthetic replies through the poll owner, HOME-04 and HOME-05.
 * The selected port is unplugged while its peer holds X throughout. */
typedef struct {
    MVC_home_poll poll;
    mvc_controls_state controls;
    MVC_pause_state pause;
    MVC_pause_decision d;
    mvc_controls_output game;
    uint32_t raw;
    uint8_t connected, port;
} PollFixture;

static size_t poll_reply(uint8_t oreg[8], uint8_t port, uint8_t connected,
                         uint16_t first, uint16_t peer)
{
    size_t n = 0;
    for (unsigned p = 0; p < 2; ++p) {
        unsigned word = MVC_controls_PAD_NEUTRAL ^ (p == port ? first : peer);
        if (!(connected & (1u << p))) {
            oreg[n++] = 0xf0;
            continue;
        }
        oreg[n++] = 0xf1;
        oreg[n++] = 2;
        oreg[n++] = (uint8_t)(word >> 8);
        oreg[n++] = (uint8_t)word;
    }
    return n;
}

static void poll_route(PollFixture *f, uint8_t openers)
{
    mvc_controls_input in = {0};
    in.raw[0] = (uint16_t)f->raw;
    in.raw[1] = (uint16_t)(f->raw >> 16);
    in.connected = f->connected;
    in.start_mode = MVC_controls_START_PAUSE;
    assert(mvc_home_pause_step(&f->pause, &f->controls, &in, 1, openers, &f->d, &f->game)
           == MVC_PAUSE_OK);
}

static void poll_play(PollFixture *f, uint8_t connected, uint16_t first,
                      uint16_t peer, uint8_t openers)
{
    uint8_t oreg[8];
    size_t n = poll_reply(oreg, f->port, connected, first, peer);
    uint32_t token = mvc_home_poll_begin(&f->poll, 1, 0);
    assert(token);
    assert(mvc_home_poll_finish(&f->poll, 1, token, 0, 0xc0, oreg, n, &f->raw, &f->connected)
           == MVC_HOME_POLL_OK);
    poll_route(f, openers);
}

/* Swapped routes put the peer on the side numbered like the tested port. */
static void poll_peer_held(const PollFixture *f, uint8_t connected, uint8_t claim)
{
    assert(f->connected == connected && f->d.unclaimed_start == claim);
    assert(f->game.deliver && f->game.held[f->port] == MVC_controls_LP);
    assert(!f->game.pressed[f->port] && !f->game.released[f->port]);
}

static void poll_routing(uint8_t port)
{
    const uint16_t start = MVC_controls_PAD_START, x = MVC_controls_PAD_X;
    const uint8_t bit = (uint8_t)(1u << port), other = (uint8_t)(1u << (port ^ 1u));
    mvc_controls_settings profile;
    PollFixture f = {0}, wrong;
    uint8_t oreg[8];
    uint32_t token;
    size_t n;
    f.port = port;
    mvc_controls_defaults(&profile);
    assert(mvc_controls_init(&f.controls, &profile) == MVC_controls_OK);
    assert(mvc_controls_set_route(&f.controls, 1, 0) == MVC_controls_OK);
    assert(mvc_pause_init(&f.pause, 0, NULL) == MVC_PAUSE_OK);
    poll_play(&f, 3, start, 0, 0); /* held since boot */
    assert(f.connected == other && !f.d.unclaimed_start);
    poll_play(&f, 3, 0, 0, 0);
    assert(f.connected == 3 && !f.d.unclaimed_start);
    poll_play(&f, 3, 0, x, 0);
    assert(f.game.pressed[port] == MVC_controls_LP);

    /* Old Start bytes after an interrupted poll. The payload alone is valid
     * and would reach the game as a press and release the peer's X. */
    n = poll_reply(oreg, port, 3, start, 0);
    wrong = f;
    assert(mvc_home_smpc_decode(0, 0x80, oreg, n, &wrong.raw, &wrong.connected));
    poll_route(&wrong, 0);
    assert(wrong.d.unclaimed_start == bit && wrong.game.released[port] == MVC_controls_LP);
    wrong = f;
    token = mvc_home_poll_begin(&f.poll, 1, 0);
    assert(token && mvc_home_poll_cancel(&f.poll, 1, token));
    assert(mvc_home_poll_finish(&f.poll, 1, token, 0, 0xc0, oreg, n, &f.raw, &f.connected)
           == MVC_HOME_POLL_STALE);
    token = mvc_home_poll_begin(&f.poll, 1, 0);
    assert(token);
    assert(mvc_home_poll_finish(&f.poll, 1, token, 0, 0x80, oreg, n, &f.raw, &f.connected)
           == MVC_HOME_POLL_REJECTED);
    assert(f.raw == wrong.raw && f.connected == wrong.connected);
    poll_play(&f, 3, 0, x, 0);
    poll_peer_held(&f, 3, 0);

    poll_play(&f, other, 0, x, 0); /* unplugged */
    poll_peer_held(&f, other, 0);
    /* Reconnect held. The bare decoder reports a press here. */
    n = poll_reply(oreg, port, 3, start, x);
    wrong = f;
    assert(mvc_home_smpc_decode(0, 0xc0, oreg, n, &wrong.raw, &wrong.connected));
    poll_route(&wrong, 0);
    assert(wrong.d.unclaimed_start == bit);
    for (unsigned i = 0; i < 2; ++i) {
        poll_play(&f, 3, start, x, 0);
        poll_peer_held(&f, other, 0);
        assert((uint16_t)(f.raw >> (16u * port)) == MVC_controls_PAD_NEUTRAL);
    }
    poll_play(&f, 3, 0, x, 0);
    poll_peer_held(&f, 3, 0);
    poll_play(&f, 3, start, x, 0);
    poll_peer_held(&f, 3, bit);
    poll_play(&f, 3, start, x, 0);
    poll_peer_held(&f, 3, 0);
    /* The same fresh press opens pause for the physical port allowed to. */
    poll_play(&f, 3, 0, x, bit);
    poll_peer_held(&f, 3, 0);
    poll_play(&f, 3, start, x, bit);
    assert(f.d.intent == MVC_PAUSE_INTENT_FREEZE && f.d.owner == port);
    assert(!f.d.deliver && !f.game.deliver);
}

static void restore(mvc_training *t, const mvc_reset_setup *s)
{
    mvc_training_intent intent;
    mvc_reset_start_state observed;
    uint32_t mismatch;
    assert(mvc_training_get_intent(t, &intent) == MVC_TRAINING_OK);
    assert(mvc_reset_restore(s, &observed) == MVC_reset_OK);
    assert(mvc_reset_compare_start(s, &observed, &mismatch) == MVC_reset_OK);
    assert(!mismatch);
    assert(mvc_training_restore_complete(t, intent.token, 1) == MVC_TRAINING_OK);
}

static void practice(uint8_t player, uint8_t id)
{
    mvc_training t;
    mvc_reset_setup s = {0};
    mvc_training_setup setup;
    mvc_training_output out;
    mvc_training_sample hit = {MVC_controls_HP, MVC_controls_HP}, idle = {0,0};
    const uint16_t versions[2] = {1,2};
    unsigned other = 1u-player;
    s.timer = 99;
    s.speed = 1;
    s.profiles[0] = 1;
    s.profiles[1] = 2;
    for (unsigned i=0; i<4; ++i) {
        s.teams[i/2][i%2] = mvc_selection_cell_fighter((uint8_t)i);
        s.facing[i] = (int8_t)(i<2 ? 1 : -1);
        s.health[i] = 144;
    }
    s.teams[other][0] = id;
    assert(mvc_home_practice(&s, 1, 2, versions, &setup));
    assert(setup.fighter[other][0] == id);
    assert(mvc_training_init(&t) == MVC_TRAINING_OK);
    assert(mvc_training_configure(&t, &setup, player) == MVC_TRAINING_OK);
    restore(&t, &s);
    assert(mvc_training_control_opponent(&t) == MVC_TRAINING_OK);
    assert(mvc_training_record(&t) == MVC_TRAINING_OK);
    restore(&t, &s);
    assert(mvc_training_consume(&t, hit, 0, &out) == MVC_TRAINING_OK);
    assert(!out.deliver && !mvc_training_count(&t));
    assert(mvc_training_consume(&t, hit, 1, &out) == MVC_TRAINING_OK);
    assert(out.deliver && out.player[other].held == MVC_PAUSE_GAME_HP);
    assert(mvc_training_stop(&t) == MVC_TRAINING_OK);
    restore(&t, &s);
    assert(mvc_training_play(&t, 1) == MVC_TRAINING_OK);
    restore(&t, &s);
    assert(mvc_training_consume(&t, idle, 1, &out) == MVC_TRAINING_OK);
    assert(out.player[other].edge == hit.edge && !out.player[player].held);
    assert(mvc_training_consume(&t, idle, 1, &out) == MVC_TRAINING_WAIT);
    restore(&t, &s);
    s.profiles[player]++;
    assert(mvc_home_practice(&s, 1, 2, versions, &setup));
    assert(mvc_training_configure(&t, &setup, player) == MVC_TRAINING_OK);
    assert(mvc_training_count(&t) == 0);
}

static void secret_selection(void)
{
    MVC_selection_state s;
    MVC_selection_config b = {0};
    MVC_secrets_config policy;
    MVC_selection_intent intent;
    MVC_selection_observed obs = {0};
    uint8_t record[MVC_secrets_RECORD_BYTES], option;
    const uint16_t release[2] = {0, 0};
    const uint16_t picks[4] = {0x10, 0x14, 0x18, 0x2a};
    const uint16_t helpers[2] = {4, 8};
    mvc_secrets_default_config(&policy);
    b.fighter_mask = MVC_selection_ALL_FIGHTERS;
    b.partner_mask = MVC_selection_NAMED_PARTNERS;
    b.confirm_mask = MVC_selection_BUTTON1;
    b.cancel_mask = MVC_selection_BUTTON4;
    b.pad[1] = 1;
    b.seed = 1;
    b.flags = MVC_selection_SECRETS_ALWAYS | MVC_selection_USE_ARCADE;
    assert(mvc_secrets_encode(MVC_secrets_ALWAYS, record, sizeof record) == MVC_secrets_OK);
    assert(mvc_secrets_decode(record, sizeof record, &option) == MVC_secrets_OK);
    for (uint8_t mode=0; mode<MVC_secrets_MODE_COUNT; ++mode) {
        policy.supported_modes = (uint8_t)(1u << mode);
        for (unsigned subset=0; subset<64; ++subset) {
            policy.qualified[mode] = subset << MVC_secrets_REGULAR_COUNT;
            ++b.session;
            assert(mvc_home_select_begin(&s, &b, &policy, option, mode, NULL, NULL)
                   == MVC_selection_OK);
            assert(!!(s.config.flags & MVC_selection_USE_ARCADE) == !subset);
            for (uint8_t i=0; i<6; ++i) {
                uint8_t id = mvc_secrets_fighter((uint8_t)(MVC_secrets_REGULAR_COUNT+i));
                int offered = (subset >> i) & 1u;
                assert(!!(mvc_selection_direct_fighters(&s.config) &
                          MVC_selection_FIGHTER_BIT(id)) == offered);
                if (subset) for (uint8_t side=0; side<2; ++side)
                    assert(mvc_selection_can_pick(&s, side, id) == offered);
            }
        }
        /* Another mode can have a full roster but no support on this build. */
        ++b.session;
        assert(mvc_home_select_begin(&s, &b, &policy, option,
               (uint8_t)((mode+1)%MVC_secrets_MODE_COUNT), NULL, NULL) == MVC_selection_OK);
        assert(s.config.flags & MVC_selection_USE_ARCADE);
    }
    b.fighter_mask &= ~MVC_selection_FIGHTER_BIT(MVC_secrets_ROLL);
    ++b.session;
    assert(mvc_home_select_begin(&s, &b, &policy, option, MVC_secrets_ARCADE,
                                 NULL, NULL) == MVC_selection_OK);
    assert(!mvc_selection_can_pick(&s, 0, MVC_secrets_ROLL));
    assert(mvc_selection_can_pick(&s, 1, MVC_secrets_LILITH));
    b.fighter_mask = MVC_selection_ALL_FIGHTERS;
    record[4] ^= 1;
    assert(mvc_secrets_decode(record, sizeof record, &option) == MVC_secrets_ERR_CORRUPT);
    assert(option == MVC_secrets_ORIGINAL);
    ++b.session;
    assert(mvc_home_select_begin(&s, &b, &policy, option, MVC_secrets_ARCADE,
                                 NULL, NULL) == MVC_selection_OK);
    assert(mvc_selection_update(&s, release, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_RUN_ARCADE);
    assert(mvc_selection_import_arcade(&s, picks, helpers, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_COMMIT);
    obs.token = intent.token;
    memcpy(obs.fighters, intent.setup.fighters, sizeof obs.fighters);
    memcpy(obs.partner, intent.setup.partner, sizeof obs.partner);
    obs.stage = 8;
    obs.resident = MVC_selection_ALL_RESOURCES ^ MVC_selection_RESOURCE(3,1);
    assert(mvc_selection_report_load(&s, &obs, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_NONE && intent.missing == MVC_selection_RESOURCE(3,1));
    obs.resident = MVC_selection_ALL_RESOURCES;
    obs.fighters[1][1] = 0x12;
    assert(mvc_selection_report_load(&s, &obs, &intent) == MVC_selection_MISMATCH);
    obs.fighters[1][1] = 0x2a;
    assert(mvc_selection_report_load(&s, &obs, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_START && intent.setup.stage == 8);
    assert(mvc_selection_report_load(&s, &obs, &intent) == MVC_selection_BAD_PHASE);
    b.flags = MVC_selection_SECRETS_ALWAYS;
    ++b.session;
    assert(mvc_home_select_begin(&s, &b, &policy, option, MVC_secrets_ARCADE,
                                 NULL, NULL) == MVC_selection_OK);
    assert(mvc_selection_direct_fighters(&s.config) == MVC_selection_NORMAL_FIGHTERS);
    b.fighter_mask |= 1u;
    assert(mvc_home_select_begin(&s, &b, &policy, option, MVC_secrets_ARCADE,
                                 NULL, NULL) == MVC_selection_BAD_CONFIG);
    puts("HOME selection and secret policy passed");
}

/* Mirror the opener independently of the port holding Resume open.
 * The negative control deliberately commits one suppressed sample. */
static void pause_history(uint8_t owner, uint8_t holder, int early)
{
    mvc_controls_settings profile;
    mvc_controls_state controls;
    MVC_pause_state pause;
    MVC_pause_decision d;
    mvc_controls_input in = {0};
    mvc_controls_output game;
    mvc_controls_cps2_words words;
    unsigned side = owner ^ 1u; /* gameplay sides are reversed */
    unsigned deliveries = 0;
    const uint8_t openers = (uint8_t)(1u << owner);
    mvc_controls_defaults(&profile);
    assert(mvc_controls_swap(&profile, owner, MVC_controls_BTN_X,
                             MVC_controls_BTN_A, 0) == MVC_controls_OK);
    assert(mvc_controls_init(&controls, &profile) == MVC_controls_OK);
    assert(mvc_controls_set_route(&controls, 1, 0) == MVC_controls_OK);
    assert(mvc_pause_init(&pause, 0, NULL) == MVC_PAUSE_OK);
    in.connected = 3;
    in.start_mode = MVC_controls_START_PAUSE;

    for (unsigned i = 0; i < 10; ++i) {
        uint8_t safe = (uint8_t)(i != 1 && i != 2 && i != 6);
        in.raw[0] = in.raw[1] = MVC_controls_PAD_NEUTRAL;
        switch (i) {
        case 0: in.raw[owner] ^= MVC_controls_PAD_X; break;
        case 1: in.raw[owner] ^= MVC_controls_PAD_START | MVC_controls_PAD_Z; break;
        case 2: in.raw[owner] ^= MVC_controls_PAD_Y; break;
        case 3: break; /* verified safe boundary */
        case 4: in.raw[owner] ^= MVC_controls_PAD_A; /* Resume */
                in.raw[holder] ^= MVC_controls_PAD_Z; break;
        case 5: in.raw[holder] ^= MVC_controls_PAD_Z; break;
        case 6: /* neutral, still unsafe */
        case 7: break; /* neutral and safe */
        default: in.raw[owner] ^= MVC_controls_PAD_Z; break;
        }
        if (i == 1 && early) {
            mvc_controls_step(&controls, &in, &game);
            assert(game.pressed[side] == MVC_controls_HP);
            assert(game.released[side] == MVC_controls_LK);
        }
        assert(mvc_home_pause_step(&pause, &controls, &in, safe, openers, &d, &game)
               == MVC_PAUSE_OK);
        assert(d.service && !d.unclaimed_start && !game.pause_request);
        assert(!game.start_held && !game.coin_held && !game.held[owner]);
        assert(game.deliver == d.deliver && game.held[side] == d.game[side]);
        assert(mvc_controls_to_cps2(&game, &words) == d.deliver);
        deliveries += game.deliver;
        if (i >= 1 && i <= 6) assert(d.owner == owner);
        if (i == 0) {
            assert(game.deliver && game.pressed[side] == MVC_controls_LK);
        } else if (i <= 2) {
            assert(d.screen == MVC_PAUSE_SCREEN_PENDING && game.deliver);
            assert(game.held[side] == MVC_controls_LK);
            assert(!game.pressed[side] && !game.released[side]);
        } else if (i == 3) {
            assert(d.intent == MVC_PAUSE_INTENT_FREEZE && !game.deliver);
            assert(d.screen == MVC_PAUSE_SCREEN_MENU);
        } else if (i <= 6) {
            assert(d.screen == MVC_PAUSE_SCREEN_RELEASE && !game.deliver);
        } else if (i == 7) {
            assert(d.intent == MVC_PAUSE_INTENT_RESUME && game.deliver);
            assert(!game.held[side] && !game.pressed[side] && !game.released[owner]);
            /* Early commit is detectable only at release. It incorrectly
             * releases Z even though every approved sample held X. */
            assert(game.released[side] == (early ? MVC_controls_HP : MVC_controls_LK));
        } else {
            assert(d.screen == MVC_PAUSE_SCREEN_GAME && game.deliver);
            assert(d.intent == MVC_PAUSE_INTENT_NONE && game.held[side] == MVC_controls_HP);
            assert(game.pressed[side] == (i == 8 ? MVC_controls_HP : 0u));
        }
    }
    assert(deliveries == 6);
    /* A refused poll cannot leave a publishable result or advance history. */
    in.raw[owner] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 4, &d, &game)
           == MVC_PAUSE_ERR_ARGUMENT);
    assert(d.service && !d.deliver && !game.deliver);
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, openers, &d, &game)
           == MVC_PAUSE_OK);
    assert(game.deliver && game.released[side] == MVC_controls_HP);
}

/* Verify the active-low IN2 line, including consumption of a refused
 * claim. Reapplying the adapter cannot change an already approved word. */
static void join_words(const mvc_controls_state *controls, uint8_t eligible,
                       MVC_pause_decision *d, mvc_controls_output *game, uint8_t expected)
{
    mvc_controls_cps2_words before = {0}, after = {0};
    mvc_controls_output once;
    assert(mvc_controls_to_cps2(game, &before) == game->deliver);
    assert(mvc_home_join(controls, eligible, d, game) == expected);
    assert(!d->unclaimed_start && game->start_held == expected && game->start_pressed == expected);
    memcpy(&once, game, sizeof once);
    assert(!mvc_home_join(controls, 3, d, game));
    assert(!memcmp(&once, game, sizeof once));
    assert(mvc_controls_to_cps2(game, &after) == game->deliver);
    if (game->deliver) {
        assert((before.in2 & 0x0300u) == 0x0300u);
        assert(before.in0 == after.in0 && before.in1 == after.in1);
        assert(after.in2 == (before.in2 ^ ((unsigned)expected << 8)));
    }
}

static void join_routing(uint8_t port)
{
    unsigned other = port ^ 1u;
    uint8_t claim = (uint8_t)(1u << port), target = (uint8_t)(1u << other);
    mvc_controls_settings profile;
    mvc_controls_state controls;
    mvc_controls_input in = {0};
    mvc_controls_output game, wrong;
    MVC_pause_state pause;
    MVC_pause_decision d;
    mvc_controls_cps2_words words;
    mvc_controls_defaults(&profile);
    assert(mvc_controls_init(&controls, &profile) == MVC_controls_OK);
    assert(mvc_controls_set_route(&controls, 1, 0) == MVC_controls_OK);
    assert(mvc_controls_set_route(&controls, port, port) == MVC_controls_SIDE_TAKEN);
    assert(mvc_pause_init(&pause, 0, NULL) == MVC_PAUSE_OK);
    in.connected = 3;
    in.credit_play = 1;
    in.raw[other] = MVC_controls_PAD_NEUTRAL;
    in.raw[port] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_START ^
                   MVC_controls_PAD_Z ^ MVC_controls_PAD_C ^ MVC_controls_PAD_L;
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
    assert(d.unclaimed_start == claim && !game.start_held && !game.start_pressed);
    assert(game.pressed[other] == (MVC_controls_HP | MVC_controls_HK));
    assert(game.coin_pressed == target);
    /* Negative control. Treating physical port bits as logical sides
     * asserts the wrong active-low Start line under swapped routing. */
    wrong = game;
    wrong.start_held = d.unclaimed_start;
    assert(mvc_controls_to_cps2(&wrong, &words));
    assert((words.in2 & ((unsigned)claim << 8)) == 0);
    assert((words.in2 & ((unsigned)target << 8)) != 0);
    join_words(&controls, target, &d, &game, target);
    assert(mvc_controls_to_cps2(&game, &words));
    assert((words.in2 & ((unsigned)target << 8)) == 0);
    assert((words.in2 & ((unsigned)claim << 8)) != 0);
    assert((words.in2 & ((unsigned)target << 12)) == 0);
    assert(words.in0 == (other ? 0xbfffu : 0xffbfu));
    assert(words.in1 == (other ? 0xffffu : 0xfffbu));
    assert((words.in2 & 0x4000u) == (other ? 0u : 0x4000u));
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
    assert(!game.pressed[other] && !game.coin_pressed && !d.unclaimed_start);
    join_words(&controls, 3, &d, &game, 0);

    /* A held button cannot become a join when the eligibility mask changes. */
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t reject = (uint8_t)(i == 0 ? 0u : i == 1 ? claim : 4u);
        in.raw[port] = MVC_controls_PAD_NEUTRAL;
        assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
        if (!i) assert(game.released[other] == (MVC_controls_HP | MVC_controls_HK));
        in.raw[port] ^= MVC_controls_PAD_START;
        assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
        assert(d.unclaimed_start == claim);
        join_words(&controls, reject, &d, &game, 0);
        assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
        join_words(&controls, target, &d, &game, 0);
    }

    /* Even with fresh pause edge history, HOME-04 blocks Start carried
     * from JOIN into PAUSE and across a route change until release. */
    in.start_mode = MVC_controls_START_JOIN;
    mvc_controls_step(&controls, &in, &game);
    assert(mvc_controls_set_route(&controls, 0, 1) == MVC_controls_OK);
    assert(mvc_pause_init(&pause, 0, NULL) == MVC_PAUSE_OK);
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
    assert(d.unclaimed_start == claim && (controls.blocked[port] & MVC_controls_PAD_START));
    join_words(&controls, 3, &d, &game, 0);
    in.raw[port] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
    in.raw[port] ^= MVC_controls_PAD_START;
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
    join_words(&controls, claim, &d, &game, claim);

    in.connected = target; /* stale raw Start on missing port */
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
    assert(!d.unclaimed_start);
    join_words(&controls, 3, &d, &game, 0);
    in.connected = 3;
    in.raw[port] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_controls_set_route(&controls, MVC_controls_NO_SIDE, MVC_controls_NO_SIDE)
           == MVC_controls_OK);
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
    in.raw[port] ^= MVC_controls_PAD_START;
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
    assert(d.unclaimed_start == claim);
    join_words(&controls, 3, &d, &game, 0);

    assert(mvc_controls_set_route(&controls, 1, 0) == MVC_controls_OK);
    in.raw[port] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
    in.raw[0] = in.raw[1] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_START;
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
    assert(d.unclaimed_start == 3);
    join_words(&controls, 3, &d, &game, 3);
    in.raw[0] = in.raw[1] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 0, &d, &game) == MVC_PAUSE_OK);
    in.raw[0] = in.raw[1] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_START;
    assert(mvc_home_pause_step(&pause, &controls, &in, 0, claim, &d, &game) == MVC_PAUSE_OK);
    assert(d.owner == port && d.screen == MVC_PAUSE_SCREEN_PENDING && !d.unclaimed_start);
    join_words(&controls, 3, &d, &game, 0);
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, claim, &d, &game) == MVC_PAUSE_OK);
    assert(d.intent == MVC_PAUSE_INTENT_FREEZE && !game.deliver);
    join_words(&controls, 3, &d, &game, 0);
    in.raw[other] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, claim, &d, &game) == MVC_PAUSE_OK);
    in.raw[other] ^= MVC_controls_PAD_START;
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, claim, &d, &game) == MVC_PAUSE_OK);
    assert(d.screen == MVC_PAUSE_SCREEN_MENU && !game.deliver);
    join_words(&controls, 3, &d, &game, 0);
}

static uint8_t move_press(MVC_pause_state *pause, mvc_controls_state *controls,
                          uint8_t port, uint16_t buttons)
{
    mvc_controls_input in = {0};
    mvc_controls_output game;
    MVC_pause_decision d;
    in.connected = 3;
    in.raw[0] = in.raw[1] = MVC_controls_PAD_NEUTRAL;
    in.raw[port] ^= buttons;
    assert(mvc_home_pause_step(pause, controls, &in, 1, 3, &d, &game) == MVC_PAUSE_OK);
    assert(d.service && game.deliver == (d.intent == MVC_PAUSE_INTENT_RESUME));
    return d.intent;
}

static void routed_moves(uint8_t owner)
{
    /* Synthetic contexts only. Give the two sides opposite facing and
     * distinct names, and remap only the port operating this menu. */
    static const uint8_t tokens[] = {
        MVC_PAUSE_TOKEN_FORWARD, MVC_PAUSE_TOKEN_PLUS, MVC_PAUSE_TOKEN_LP
    };
    static const MVC_pause_move rows[] = {
        {"OTHER", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"POINT", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"TAGGED", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"VARIANT", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"FORM", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0}
    };
    static const MVC_pause_move_set sets[] = {
        {{0x10, 0, 0}, MVC_PAUSE_PROFILE_CLASSIC, 1, &rows[0]},
        {{0x12, 0, 0}, MVC_PAUSE_PROFILE_CLASSIC, 1, &rows[1]},
        {{0x14, 0, 0}, MVC_PAUSE_PROFILE_CLASSIC, 1, &rows[2]},
        {{0x14, 1, 0}, MVC_PAUSE_PROFILE_CLASSIC, 1, &rows[3]},
        {{0x14, 1, 1}, MVC_PAUSE_PROFILE_CLASSIC, 1, &rows[4]}
    };
    MVC_pause_moves_request snapshot = {0};
    MVC_pause_moves_view view = {0};
    MVC_pause_text text;
    MVC_pause_state pause;
    mvc_controls_settings profile;
    mvc_controls_state controls;
    unsigned side = owner ^ 1u;
    mvc_controls_defaults(&profile);
    assert(mvc_controls_swap(&profile, owner, MVC_controls_BTN_X, MVC_controls_BTN_A, 0)
           == MVC_controls_OK);
    assert(mvc_controls_init(&controls, &profile) == MVC_controls_OK);
    assert(mvc_controls_set_route(&controls, 1, 0) == MVC_controls_OK);
    assert(mvc_pause_init(&pause, 0, NULL) == MVC_PAUSE_OK);
    snapshot.point[owner] = sets[0].context;
    snapshot.facing[owner] = MVC_PAUSE_FACING_RIGHT;
    snapshot.facing[side] = MVC_PAUSE_FACING_LEFT;
    snapshot.sets = sets;
    snapshot.set_count = sizeof sets / sizeof sets[0];
    snapshot.shared = mvc_pause_classic_shared;
    snapshot.shared_count = MVC_PAUSE_CLASSIC_SHARED_COUNT;
    assert(mvc_pause_bindings_default(&snapshot.bindings[owner]) == MVC_PAUSE_OK);

    for (unsigned i = 1; i <= 5; ++i) {
        MVC_pause_moves_view old = view;
        if (i < 5) snapshot.point[side] = sets[i].context;
        else snapshot.point[side].form = 2; /* deliberately absent */
        assert(move_press(&pause, &controls, owner, MVC_controls_PAD_START)
               == MVC_PAUSE_INTENT_FREEZE);
        move_press(&pause, &controls, owner, MVC_controls_PAD_DOWN);
        assert(move_press(&pause, &controls, owner, MVC_controls_PAD_A)
               == MVC_PAUSE_INTENT_LOAD_MOVES);
        if (i == 1) {
            /* Negative control. Direct owner indexing picks the opponent
             * and the stale default prompt when physical routing is swapped. */
            assert(mvc_pause_moves_open(&pause, &snapshot, &view) == MVC_PAUSE_OK);
            assert(mvc_pause_render(&pause, &view, NULL, &text) == MVC_PAUSE_OK);
            assert(!strcmp(text.row[1], "OTHER") && !strcmp(text.row[2], "RT+X"));
        }
        if (i == 5) {
            assert(mvc_home_moves_open(&pause, &controls, &snapshot, &view)
                   == MVC_PAUSE_ERR_MISSING);
            assert(!view.count && !view.moves && !pause.pages);
            assert(mvc_pause_render(&pause, &view, NULL, &text) == MVC_PAUSE_OK);
            assert(!strcmp(text.row[2], "NOT AVAILABLE"));
            break;
        }
        assert(mvc_home_moves_open(&pause, &controls, &snapshot, &view) == MVC_PAUSE_OK);
        assert(view.side == side);
        assert(mvc_home_moves_render(&pause, &controls, &view, &snapshot, &text) == MVC_PAUSE_OK);
        assert(!strcmp(text.row[1], rows[i].name) && !strcmp(text.row[2], "LF+A"));
        assert(mvc_home_moves_render(&pause, &controls, &view, NULL, &text) == MVC_PAUSE_OK);
        assert(!strcmp(text.row[2], "NOT AVAILABLE"));
        {
            mvc_controls_state changed = controls;
            MVC_pause_moves_request latest = snapshot;
            latest.point[owner] = latest.point[side];
            latest.facing[owner] = latest.facing[side];
            assert(mvc_controls_set_route(&changed, 0, 1) == MVC_controls_OK);
            assert(mvc_home_moves_render(&pause, &changed, &view, &latest, &text) == MVC_PAUSE_OK);
            assert(!strcmp(text.row[2], "NOT AVAILABLE"));
            latest.point[side].form++;
            assert(mvc_home_moves_render(&pause, &controls, &view, &latest, &text) == MVC_PAUSE_OK);
            assert(!strcmp(text.row[2], "NOT AVAILABLE"));
            changed = controls;
            mvc_controls_defaults(&changed.active);
            assert(mvc_home_moves_render(&pause, &changed, &view, &snapshot, &text) == MVC_PAUSE_OK);
            assert(!strcmp(text.row[2], "NOT AVAILABLE"));
        }
        assert(view.owner == owner && view.serial == pause.serial && pause.pages == 2);
        if (i > 1) {
            /* A previous owner-matched view must fail even with live pages. */
            assert(old.owner == owner && old.serial != view.serial);
            assert(mvc_pause_render(&pause, &old, NULL, &text) == MVC_PAUSE_OK);
            assert(!strcmp(text.row[2], "NOT AVAILABLE"));
        }
        assert(mvc_pause_render(&pause, &view, NULL, &text) == MVC_PAUSE_OK);
        assert(!strcmp(text.row[1], rows[i].name) && !strcmp(text.row[2], "LF+A"));
        assert(!strcmp(text.row[3], "TAG OUT TEAM") && !strcmp(text.row[4], "HOLD Z+C"));
        {
            mvc_controls_state mapped = controls;
            MVC_pause_moves_view fresh;
            MVC_pause_state page = pause;
            MVC_pause_text panel;
            MVC_pause_bindings other;
            assert(mvc_controls_assign(&mapped.active, owner, MVC_controls_BTN_L,
                   MVC_controls_ACT_TAG, 0, NULL) == MVC_controls_OK);
            assert(mvc_controls_assign(&mapped.active, owner, MVC_controls_BTN_R,
                   MVC_controls_ACT_PARTNER, 0, NULL) == MVC_controls_OK);
            assert(mvc_home_prompts(&mapped.active, (uint8_t)side, 0, &other));
            assert(!other.tag && !other.partner);
            assert(mvc_home_moves_render(&page, &mapped, &view, &snapshot, &panel) == MVC_PAUSE_OK);
            assert(!strcmp(panel.row[2], "NOT AVAILABLE"));
            assert(mvc_home_moves_open(&page, &mapped, &snapshot, &fresh) == MVC_PAUSE_OK);
            assert(fresh.side == side && fresh.bindings.tag == MVC_PAUSE_BUTTON_L &&
                   fresh.bindings.partner == MVC_PAUSE_BUTTON_R);
            assert(mvc_home_moves_render(&page, &mapped, &fresh, &snapshot, &panel) == MVC_PAUSE_OK);
            assert(!strcmp(panel.row[2], "LF+A") && !strcmp(panel.row[4], "HOLD Z+C OR HOLD L"));
            page.page = 1;
            assert(mvc_home_moves_render(&page, &mapped, &fresh, &snapshot, &panel) == MVC_PAUSE_OK);
            assert(!strcmp(panel.row[2], "Y+B OR R"));
            mapped.credit_play = 1;
            assert(mvc_home_moves_render(&page, &mapped, &fresh, &snapshot, &panel) == MVC_PAUSE_OK);
            assert(!strcmp(panel.row[2], "NOT AVAILABLE"));
            assert(mvc_home_moves_open(&page, &mapped, &snapshot, &fresh) == MVC_PAUSE_OK);
            assert(!fresh.bindings.tag && fresh.bindings.partner == MVC_PAUSE_BUTTON_R);
            assert(mvc_home_moves_render(&page, &mapped, &fresh, &snapshot, &panel) == MVC_PAUSE_OK);
            assert(!strcmp(panel.row[4], "HOLD Z+C"));
        }
        assert(mvc_pause_text_commands(&text) == 6);
        move_press(&pause, &controls, owner, MVC_controls_PAD_B);
        move_press(&pause, &controls, owner, MVC_controls_PAD_START);
        assert(move_press(&pause, &controls, owner, 0) == MVC_PAUSE_INTENT_RESUME);
        assert(mvc_pause_render(&pause, &view, NULL, &text) == MVC_PAUSE_OK);
        assert(!mvc_pause_text_commands(&text));
    }
    snapshot.point[side] = sets[1].context;
    assert(mvc_home_moves_open(&pause, &controls, &snapshot, &view) == MVC_PAUSE_OK);
    assert(mvc_controls_set_route(&controls, MVC_controls_NO_SIDE, MVC_controls_NO_SIDE)
           == MVC_controls_OK);
    assert(mvc_home_moves_open(&pause, &controls, &snapshot, &view) == MVC_PAUSE_ERR_CONTEXT);
    assert(!view.count && !pause.pages);
    assert(mvc_pause_render(&pause, &view, NULL, &text) == MVC_PAUSE_OK);
    assert(!strcmp(text.row[2], "NOT AVAILABLE"));
}

/* A NULL command expects the whole panel to be the owner-only fallback. */
static void move_panel(const MVC_pause_state *pause, const mvc_controls_state *controls,
    const MVC_pause_moves_view *view, const MVC_pause_moves_request *live,
    const char *heading, const char *command)
{
    MVC_pause_text text, refused;
    assert(mvc_home_moves_render(pause, controls, view, live, &text) == MVC_PAUSE_OK);
    if (!command) {
        assert(mvc_pause_render(pause, NULL, NULL, &refused) == MVC_PAUSE_OK);
        assert(!memcmp(&text, &refused, sizeof text));
        heading = pause->owner ? "MOVES P2" : "MOVES P1";
        command = "NOT AVAILABLE";
    }
    assert(!strcmp(text.row[0], heading) && !strcmp(text.row[2], command));
}

/* Every legal pair of routes for this owner, each against every kind of
 * malformed pair. The swapped headings need the matching HOME-05 change. */
static void move_routes(uint8_t owner)
{
    static const char *const headings[2][2][3] = {
        {{"MOVES P1 1/2", "MOVES P1 2/2", "MOVES P1 10/10"},
         {"MOVES PAD1 TEAM2 1/2", "MOVES PAD1 TEAM2 2/2", "MOVES PAD1 TEAM2 10/10"}},
        {{"MOVES P2 1/2", "MOVES P2 2/2", "MOVES P2 10/10"},
         {"MOVES PAD2 TEAM1 1/2", "MOVES PAD2 TEAM1 2/2", "MOVES PAD2 TEAM1 10/10"}}
    };
    static const uint8_t tokens[] = {
        MVC_PAUSE_TOKEN_FORWARD, MVC_PAUSE_TOKEN_PLUS, MVC_PAUSE_TOKEN_LP
    };
    static const MVC_pause_move row = {"POINT", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0};
    const unsigned peer = owner ^ 1u;
    MVC_pause_move many[18];
    MVC_pause_move_set sets[2] = {{{0x10, 0, 0}, 0, 1, NULL}, {{0x12, 0, 0}, 0, 1, NULL}};
    MVC_pause_moves_request snapshot = {0};
    MVC_pause_state pause;
    mvc_controls_settings profile;
    mvc_controls_state controls;
    for (unsigned i = 0; i < sizeof many / sizeof many[0]; ++i) many[i] = row;
    mvc_controls_defaults(&profile);
    assert(mvc_controls_swap(&profile, owner, MVC_controls_BTN_X, MVC_controls_BTN_A, 0)
           == MVC_controls_OK);
    assert(mvc_controls_init(&controls, &profile) == MVC_controls_OK);
    assert(mvc_pause_init(&pause, 0, NULL) == MVC_PAUSE_OK);
    for (unsigned i = 0; i < 2; ++i) {
        sets[i].moves = many;
        snapshot.point[i] = sets[i].context;
        snapshot.facing[i] = (uint8_t)(i ? MVC_PAUSE_FACING_LEFT : MVC_PAUSE_FACING_RIGHT);
    }
    snapshot.sets = sets;
    snapshot.set_count = 2;
    snapshot.shared = mvc_pause_classic_shared;
    snapshot.shared_count = MVC_PAUSE_CLASSIC_SHARED_COUNT;
    move_press(&pause, &controls, owner, MVC_controls_PAD_START);
    move_press(&pause, &controls, owner, MVC_controls_PAD_DOWN);
    assert(move_press(&pause, &controls, owner, MVC_controls_PAD_A) == MVC_PAUSE_INTENT_LOAD_MOVES);

    for (unsigned n = 0; n < 4; ++n) {
        const uint8_t side = (uint8_t)(n & 1u), away = (uint8_t)(side ^ 1u);
        const uint8_t other = (uint8_t)(n < 2 ? away : MVC_controls_NO_SIDE);
        const uint8_t bad[][2] = { /* owner's route, other port's route */
            {side, side}, {side, 2}, {side, 254}, {2, away}, {254, away},
            {2, MVC_controls_NO_SIDE}, {MVC_controls_NO_SIDE, away},
            {MVC_controls_NO_SIDE, MVC_controls_NO_SIDE}, {2, 2}, {254, 254}
        };
        const char *const *heading = headings[owner][side != owner];
        const char *command = side ? "LF+A" : "RT+A";
        MVC_pause_moves_request live = snapshot;
        MVC_pause_moves_view view;
        MVC_pause_state page;
        mvc_controls_state good, changed;
        assert(mvc_controls_set_route(&controls, owner ? other : side, owner ? side : other)
               == MVC_controls_OK);
        good = controls;
        assert(mvc_home_moves_open(&pause, &controls, &snapshot, &view) == MVC_PAUSE_OK);
        assert(view.owner == owner && view.side == side && pause.pages == 2);
        move_panel(&pause, &controls, &view, &live, heading[0], command);
        page = pause;
        page.page = 1;
        move_panel(&page, &controls, &view, &live, heading[1], "Y+B");

        for (unsigned i = 0; i < sizeof bad / sizeof bad[0]; ++i) {
            MVC_pause_moves_view gone = view;
            MVC_pause_state closed = page;
            controls.route[owner] = bad[i][0];
            controls.route[peer] = bad[i][1];
            changed = controls;
            move_panel(&pause, &controls, &view, &live, NULL, NULL);
            move_panel(&page, &controls, &view, &live, NULL, NULL);
            assert(mvc_home_moves_open(&closed, &controls, &snapshot, &gone)
                   == MVC_PAUSE_ERR_CONTEXT);
            assert(!gone.count && !gone.moves && gone.side == MVC_PAUSE_NO_OWNER);
            assert(!closed.page && !closed.pages);
            move_panel(&closed, &controls, &gone, &live, NULL, NULL);
            assert(!memcmp(&changed, &controls, sizeof changed));
            /* Good routes restore an intact view. A refused one must reopen. */
            controls = good;
            move_panel(&pause, &controls, &view, &live, heading[0], command);
            move_panel(&closed, &controls, &gone, &live, NULL, NULL);
            assert(mvc_home_moves_open(&closed, &controls, &snapshot, &gone) == MVC_PAUSE_OK);
            move_panel(&closed, &controls, &gone, &live, heading[0], command);
        }
        /* Only the owner's side and current bindings decide staleness. */
        live.point[away].form = 1;
        move_panel(&pause, &controls, &view, &live, heading[0], command);
        live.point[side].form = 1;
        move_panel(&pause, &controls, &view, &live, NULL, NULL);
        live = snapshot;
        live.facing[side] = snapshot.facing[away];
        move_panel(&pause, &controls, &view, &live, NULL, NULL);
        live = snapshot;
        changed = controls;
        mvc_controls_defaults(&changed.active);
        move_panel(&pause, &changed, &view, &live, NULL, NULL);
        assert(mvc_home_moves_open(&pause, &changed, &snapshot, &view) == MVC_PAUSE_OK);
        move_panel(&pause, &changed, &view, &live, heading[0], side ? "LF+X" : "RT+X");

        /* Two-digit page and total, with the last page in view. */
        sets[side].count = (uint8_t)(sizeof many / sizeof many[0]);
        assert(mvc_home_moves_open(&pause, &controls, &snapshot, &view) == MVC_PAUSE_OK);
        page = pause;
        page.page = 9;
        move_panel(&page, &controls, &view, &live, heading[2], "HOLD Z+C");
        sets[side].count = 1;
    }
}

/* Slot addresses, plain then sign extended, then values that must never pass. */
static const uint32_t point_addresses[] = {
    0x00ff3000u, 0x00ff3400u, 0x00ff3800u, 0x00ff3c00u,
    0xffff3000u, 0xffff3400u, 0xffff3800u, 0xffff3c00u,
    0, 0x00003000u, 0x00003800u, 0x00ff2800u, 0x00ff2c00u, 0x00ff4000u, 0x00ff4400u,
    0x00ff3001u, 0x00ff3200u, 0x00ff3801u, 0x01ff3000u, 0x7fff3400u, 0x80ff3800u,
    0xfeff3c00u, 0xff003000u, 0xff7f3400u, 0xffffffffu
};

static MVC_home_point_snapshot point_snapshot(unsigned side, unsigned tagged)
{
    MVC_home_point_snapshot s = {0, 0, {0x10, 0x12, 0x14, 0x16}, {0}, {0},
        {MVC_PAUSE_FACING_RIGHT, MVC_PAUSE_FACING_LEFT,
         MVC_PAUSE_FACING_LEFT, MVC_PAUSE_FACING_RIGHT}, 15};
    s.point = point_addresses[side + 2u * tagged];
    s.waiting = point_addresses[side + 2u * (tagged ^ 1u)];
    return s;
}

static void point_refused(uint8_t side, const MVC_home_point_snapshot *s, int expected)
{
    MVC_pause_point point = {0xa5, 0xa6, 0xa7};
    uint8_t facing = 0xa8;
    assert((int)mvc_home_point(side, s, &point, &facing) == expected);
    assert(point.fighter == 0xa5 && point.variant == 0xa6 && point.form == 0xa7 &&
           facing == 0xa8);
}

static void point_live(uint8_t side, const MVC_home_point_snapshot *s,
                       MVC_pause_moves_request *live)
{
    assert(mvc_home_point(side, s, &live->point[side], &live->facing[side]) == MVC_PAUSE_OK);
}

/* A NULL name expects no list at all. */
static void point_panel(const MVC_pause_state *pause, const MVC_pause_moves_view *view,
    const MVC_pause_moves_request *live, const char *name, const char *command)
{
    MVC_pause_text text;
    assert(mvc_pause_render_current(pause, view, live, &text) == MVC_PAUSE_OK);
    assert(!strcmp(text.row[1], name ? name : ""));
    assert(!strcmp(text.row[2], name ? command : "NOT AVAILABLE"));
}

static void point_pointers(uint8_t side)
{
    const unsigned total = sizeof point_addresses / sizeof point_addresses[0];
    unsigned accepted = 0, fighters = 0, secrets = 0;
    MVC_home_point_snapshot s = point_snapshot(side, 0);
    MVC_pause_point point;
    uint8_t facing;
    for (unsigned i = 0; i < total; ++i) {
        for (unsigned j = 0; j < total; ++j) {
            s.point = point_addresses[i];
            s.waiting = point_addresses[j];
            if (i < 8 && j < 8 && (i & 1u) == side && ((i ^ j) & 3u) == 2u) {
                assert(mvc_home_point(side, &s, &point, &facing) == MVC_PAUSE_OK);
                assert(point.fighter == s.actor_id[i & 3u] && facing == s.facing[i & 3u]);
                assert(!point.variant && !point.form);
                ++accepted;
            } else point_refused(side, &s, MVC_PAUSE_ERR_CONTEXT);
        }
    }
    assert(accepted == 8); /* two orders, each address in either spelling */

    for (unsigned tagged = 0; tagged < 2; ++tagged) {
        const unsigned slot = side + 2u * tagged;
        for (unsigned id = 0; id < 256; ++id) {
            s = point_snapshot(side, tagged);
            memset(s.actor_id, 0x22, sizeof s.actor_id); /* other slots are not judged */
            s.actor_id[slot] = (uint8_t)id;
            if (id >= 2 && id <= 0x2c && !(id & 1u) && id != 0x22) {
                assert(mvc_home_point(side, &s, &point, &facing) == MVC_PAUSE_OK);
                assert(point.fighter == id);
                ++fighters;
                secrets += mvc_secrets_is_secret((uint8_t)id) ? 1u : 0u;
            } else point_refused(side, &s, MVC_PAUSE_ERR_CONTEXT);
        }
        s = point_snapshot(side, tagged);
        s.known = (uint8_t)(15u ^ (1u << slot));
        point_refused(side, &s, MVC_PAUSE_ERR_CONTEXT);
        s.known = (uint8_t)(1u << slot); /* only the point slot matters */
        assert(mvc_home_point(side, &s, &point, &facing) == MVC_PAUSE_OK);
        s.facing[slot] = MVC_PAUSE_FACING_RELATIVE;
        assert(mvc_home_point(side, &s, &point, &facing) == MVC_PAUSE_OK && !facing);
        s.facing[slot] = MVC_PAUSE_FACING_LEFT + 1;
        point_refused(side, &s, MVC_PAUSE_ERR_ARGUMENT);
        s.facing[slot] = 0xff;
        point_refused(side, &s, MVC_PAUSE_ERR_ARGUMENT);
    }
    assert(fighters == 2u * MVC_secrets_ROSTER_COUNT);
    assert(secrets == 2u * MVC_secrets_SECRET_COUNT);

    s = point_snapshot(side, 0);
    point_refused(2, &s, MVC_PAUSE_ERR_ARGUMENT);
    point_refused(MVC_PAUSE_NO_OWNER, &s, MVC_PAUSE_ERR_ARGUMENT);
    point_refused(side, NULL, MVC_PAUSE_ERR_ARGUMENT);
    point.fighter = facing = 0xa5;
    assert(mvc_home_point(side, &s, NULL, &facing) == MVC_PAUSE_ERR_ARGUMENT && facing == 0xa5);
    assert(mvc_home_point(side, &s, &point, NULL) == MVC_PAUSE_ERR_ARGUMENT &&
           point.fighter == 0xa5);
}

/* Synthetic catalog and keys. No real move, variant or form is implied. */
static void point_moves(uint8_t side)
{
    static const uint8_t tokens[] = {
        MVC_PAUSE_TOKEN_FORWARD, MVC_PAUSE_TOKEN_PLUS, MVC_PAUSE_TOKEN_LP
    };
    static const MVC_pause_move rows[] = {
        {"P ONE FIRST", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"P TWO FIRST", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"P ONE SECOND", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"P TWO SECOND", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"FORM", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"VARIANT", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"SECRET", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0}
    };
    static const MVC_pause_move_set sets[] = {
        {{0x10, 0, 0}, 0, 1, &rows[0]}, {{0x12, 0, 0}, 0, 1, &rows[1]},
        {{0x14, 0, 0}, 0, 1, &rows[2]}, {{0x16, 0, 0}, 0, 1, &rows[3]},
        {{0x14, 0, 3}, 0, 1, &rows[4]}, {{0x16, 0, 3}, 0, 1, &rows[4]},
        {{0x14, 2, 3}, 0, 1, &rows[5]}, {{0x16, 2, 3}, 0, 1, &rows[5]}
    };
    const unsigned first = side, second = side + 2u;
    const char *const before = side ? "LF+X" : "RT+X", *const after = side ? "RT+X" : "LF+X";
    MVC_home_point_snapshot s = point_snapshot(side, 0);
    MVC_pause_moves_request live = {0}, old;
    MVC_pause_moves_view view;
    MVC_pause_state pause;
    mvc_controls_settings profile;
    mvc_controls_state controls;
    mvc_controls_defaults(&profile);
    assert(mvc_controls_init(&controls, &profile) == MVC_controls_OK);
    assert(mvc_pause_init(&pause, 0, NULL) == MVC_PAUSE_OK);
    assert(mvc_pause_bindings_default(&live.bindings[side]) == MVC_PAUSE_OK);
    live.sets = sets;
    live.set_count = sizeof sets / sizeof sets[0];
    live.shared = mvc_pause_classic_shared;
    live.shared_count = MVC_PAUSE_CLASSIC_SHARED_COUNT;
    move_press(&pause, &controls, side, MVC_controls_PAD_START);
    move_press(&pause, &controls, side, MVC_controls_PAD_DOWN);
    assert(move_press(&pause, &controls, side, MVC_controls_PAD_A) == MVC_PAUSE_INTENT_LOAD_MOVES);

    point_live(side, &s, &live);
    assert(mvc_pause_moves_open(&pause, &live, &view) == MVC_PAUSE_OK);
    point_panel(&pause, &view, &live, rows[first].name, before);
    s.form[second] = 3; /* waiting and opposing slots never disturb the list */
    s.variant[side ^ 1u] = s.form[side ^ 1u] = 9;
    point_live(side, &s, &live);
    point_panel(&pause, &view, &live, rows[first].name, before);

    /* Half a swap is refused. Keeping the old request would hide that. */
    old = live;
    s.point = s.waiting;
    point_refused(side, &s, MVC_PAUSE_ERR_CONTEXT);
    point_panel(&pause, &view, &old, rows[first].name, before);
    point_panel(&pause, &view, NULL, NULL, NULL);

    /* Tag, then form, variant and facing. Each one retires the open view. */
    s = point_snapshot(side, 1);
    for (unsigned step = 0; step < 4; ++step) {
        static const char *const names[] = {NULL, "FORM", "VARIANT", "VARIANT"};
        const char *name = step ? names[step] : rows[second].name;
        if (step == 1) s.form[second] = 3;
        if (step == 2) s.variant[second] = 2;
        if (step == 3) s.facing[second] = s.facing[first];
        point_live(side, &s, &live);
        point_panel(&pause, &view, &live, NULL, NULL);
        assert(mvc_pause_moves_open(&pause, &live, &view) == MVC_PAUSE_OK);
        assert(view.point.fighter == s.actor_id[second]);
        point_panel(&pause, &view, &live, name, step == 3 ? before : after);
    }

    /* A form without data stays missing. It never falls back to base. */
    s.form[second] = 9;
    point_live(side, &s, &live);
    point_panel(&pause, &view, &live, NULL, NULL);
    assert(mvc_pause_moves_open(&pause, &live, &view) == MVC_PAUSE_ERR_MISSING);
    assert(!view.count && !pause.pages);
    point_panel(&pause, &view, &live, NULL, NULL);

    for (unsigned tagged = 0; tagged < 2; ++tagged) {
        static const uint8_t ids[MVC_secrets_SECRET_COUNT] = {0x10, 0x24, 0x26, 0x28, 0x2a, 0x2c};
        /* The regular fighters these could be mistaken for, then the real one. */
        static const uint8_t regular[MVC_secrets_SECRET_COUNT] = {0x20, 0x0c, 0x06, 0x02, 0x16, 0x1e};
        for (unsigned i = 0; i < MVC_secrets_SECRET_COUNT; ++i) {
            MVC_pause_move_set pair[2] = {{{0, 0, 0}, 0, 1, &rows[0]}, {{0, 0, 0}, 0, 1, &rows[6]}};
            assert(mvc_secrets_is_secret(ids[i]) && !mvc_secrets_is_secret(regular[i]));
            pair[0].context.fighter = regular[i];
            pair[1].context.fighter = ids[i];
            s = point_snapshot(side, tagged);
            s.actor_id[side + 2u * tagged] = ids[i];
            point_live(side, &s, &live);
            live.sets = pair;
            live.set_count = 2;
            assert(mvc_pause_moves_open(&pause, &live, &view) == MVC_PAUSE_OK);
            assert(view.point.fighter == ids[i]);
            point_panel(&pause, &view, &live, "SECRET", tagged ? after : before);
            live.set_count = 1;
            assert(mvc_pause_moves_open(&pause, &live, &view) == MVC_PAUSE_ERR_MISSING);
            point_panel(&pause, &view, &live, NULL, NULL);
        }
    }
}

/* One spare byte gives an odd base whose 64 KiB end exactly at the array. */
static uint8_t ram_bytes[0x10001], ram_before[0x10001];

static void ram_pointers(uint8_t *ram, unsigned side, uint32_t point, uint32_t waiting)
{
    uint8_t *p = ram + (side ? 0x40d0 : 0x40c8);
    for (unsigned i = 0; i < 4; ++i) {
        p[i] = (uint8_t)(point >> (24u - 8u * i));
        p[i + 4u] = (uint8_t)(waiting >> (24u - 8u * i));
    }
}

static uint8_t *ram_actor(uint8_t *ram, unsigned slot)
{
    static const uint16_t at[4] = {0x3053, 0x3453, 0x3853, 0x3c53};
    return ram + at[slot];
}

/* A fight with both sides valid. Every byte the adapter may not use is a5. */
static uint8_t *ram_fight(unsigned odd, unsigned side, const MVC_home_point_snapshot *s)
{
    const MVC_home_point_snapshot away = point_snapshot(side ^ 1u, 0);
    uint8_t *ram = ram_bytes + odd;
    memset(ram_bytes, 0xa5, sizeof ram_bytes);
    ram[0x4104] = 0;
    ram[0x4105] = 8;
    ram_pointers(ram, side, s->point, s->waiting);
    ram_pointers(ram, side ^ 1u, away.point, away.waiting);
    for (unsigned slot = 0; slot < 4; ++slot) *ram_actor(ram, slot) = s->actor_id[slot];
    return ram;
}

/* No call may write to the game or to the caller's keys. */
static MVC_pause_status ram_call(uint8_t side, const uint8_t *ram, size_t size,
    const MVC_home_point_snapshot *captured, MVC_pause_point *point, uint8_t *facing)
{
    uint8_t keys[sizeof(MVC_home_point_snapshot)] = {0};
    MVC_pause_status status;
    memcpy(ram_before, ram_bytes, sizeof ram_bytes);
    if (captured) memcpy(keys, captured, sizeof keys);
    status = mvc_home_point_ram(side, ram, size, captured, point, facing);
    assert(!memcmp(ram_before, ram_bytes, sizeof ram_bytes));
    if (captured) assert(!memcmp(keys, captured, sizeof keys));
    return status;
}

static void ram_refused(uint8_t side, const uint8_t *ram, size_t size,
    const MVC_home_point_snapshot *captured, int expected)
{
    MVC_pause_point point = {0xa5, 0xa6, 0xa7};
    uint8_t facing = 0xa8;
    assert((int)ram_call(side, ram, size, captured, &point, &facing) == expected);
    assert(point.fighter == 0xa5 && point.variant == 0xa6 && point.form == 0xa7 &&
           facing == 0xa8);
}

static void ram_accepted(uint8_t side, const uint8_t *ram,
    const MVC_home_point_snapshot *captured, unsigned slot)
{
    MVC_pause_point point = {0xa5, 0xa6, 0xa7};
    uint8_t facing = 0xa8;
    assert(ram_call(side, ram, 0x10000, captured, &point, &facing) == MVC_PAUSE_OK);
    assert(point.fighter == captured->actor_id[slot]);
    assert(point.variant == captured->variant[slot] && point.form == captured->form[slot] &&
           facing == captured->facing[slot]);
}

static void ram_points(uint8_t side)
{
    static const uint16_t modes[] = {0, 4, 7, 9, 12, 16, 20, 24, 28, 0x88, 0x0108, 0x0800, 0x8008};
    const unsigned total = sizeof point_addresses / sizeof point_addresses[0];
    unsigned fighters = 0, secrets = 0;
    for (unsigned n = 0; n < 4; ++n) {
        const unsigned odd = n & 1u, tagged = n >> 1, slot = side + 2u * tagged;
        MVC_home_point_snapshot s = point_snapshot(side, tagged), c;
        MVC_pause_point point = {0xa5, 0xa6, 0xa7};
        uint8_t facing = 0xa8, *ram = ram_fight(odd, side, &s);
        for (unsigned i = 0; i < 4; ++i) {
            s.variant[i] = (uint8_t)(0x31u + i);
            s.form[i] = (uint8_t)(0x41u + i);
        }
        c = s;
        c.point = c.waiting = 0; /* ignored, zeros would never resolve */
        ram_accepted(side, ram, &c, slot);

        ram_refused(side, ram, 0, &c, MVC_PAUSE_ERR_ARGUMENT);
        ram_refused(side, ram, 0xffff, &c, MVC_PAUSE_ERR_ARGUMENT);
        ram_refused(side, NULL, 0x10000, &c, MVC_PAUSE_ERR_ARGUMENT);
        ram_refused(side, ram, 0x10000, NULL, MVC_PAUSE_ERR_ARGUMENT);
        ram_refused(2, ram, 0x10000, &c, MVC_PAUSE_ERR_ARGUMENT);
        ram_refused(0xff, ram, 0x10000, &c, MVC_PAUSE_ERR_ARGUMENT);
        assert(ram_call(side, ram, 0x10000, &c, NULL, &facing) == MVC_PAUSE_ERR_ARGUMENT &&
               facing == 0xa8);
        assert(ram_call(side, ram, 0x10000, &c, &point, NULL) == MVC_PAUSE_ERR_ARGUMENT &&
               point.fighter == 0xa5 && point.variant == 0xa6 && point.form == 0xa7);

        for (unsigned i = 0; i < sizeof modes / sizeof modes[0]; ++i) {
            ram[0x4104] = (uint8_t)(modes[i] >> 8);
            ram[0x4105] = (uint8_t)modes[i];
            ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_STATE);
        }
        ram[0x4104] = 0;
        ram[0x4105] = 8;

        /* Either spelling of either address. Then each pointer gone bad. */
        for (unsigned i = 0; i < 4; ++i) {
            ram_pointers(ram, side, point_addresses[slot + 4u * (i & 1u)],
                         point_addresses[(slot ^ 2u) + 4u * (i >> 1)]);
            ram_accepted(side, ram, &c, slot);
        }
        for (unsigned i = 0; i < total; ++i) {
            if (i >= 8 || (i & 3u) != slot) {
                ram_pointers(ram, side, point_addresses[i], s.waiting);
                ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_CONTEXT);
            }
            if (i >= 8 || (i & 3u) != (slot ^ 2u)) {
                ram_pointers(ram, side, s.point, point_addresses[i]);
                ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_CONTEXT);
            }
        }
        ram_pointers(ram, side, s.point, s.waiting);

        /* Every ID, first against the old keys and then captured again. */
        for (unsigned id = 0; id < 256; ++id) {
            *ram_actor(ram, slot) = (uint8_t)id;
            c.actor_id[slot] = s.actor_id[slot];
            if (id != s.actor_id[slot])
                ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_CONTEXT);
            c.actor_id[slot] = (uint8_t)id;
            if (id >= 2 && id <= 0x2c && !(id & 1u) && id != 0x22) {
                ram_accepted(side, ram, &c, slot);
                ++fighters;
                secrets += mvc_secrets_is_secret((uint8_t)id) ? 1u : 0u;
            } else ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_CONTEXT);
        }
        *ram_actor(ram, slot) = c.actor_id[slot] = s.actor_id[slot];

        /* Matching IDs with zero keys are still not a base form. */
        c.variant[slot] = c.form[slot] = c.facing[slot] = 0;
        c.known = (uint8_t)(15u ^ (1u << slot));
        ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_CONTEXT);
        c.known = (uint8_t)(1u << slot);
        ram_accepted(side, ram, &c, slot);
        for (unsigned i = 0; i < 4; ++i) /* the other three are not judged */
            if (i != slot) *ram_actor(ram, i) ^= 2u;
        ram_accepted(side, ram, &c, slot);
        c.facing[slot] = MVC_PAUSE_FACING_LEFT + 1;
        ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_ARGUMENT);
    }
    assert(fighters == 4u * MVC_secrets_ROSTER_COUNT);
    assert(secrets == 4u * MVC_secrets_SECRET_COUNT);
}

static void ram_live(uint8_t side, const uint8_t *ram,
    const MVC_home_point_snapshot *captured, MVC_pause_moves_request *live)
{
    assert(ram_call(side, ram, 0x10000, captured, &live->point[side], &live->facing[side])
           == MVC_PAUSE_OK);
}

/* A NULL name expects no list at all. */
static void ram_panel(const MVC_pause_state *pause, const mvc_controls_state *controls,
    const MVC_pause_moves_view *view, const MVC_pause_moves_request *live,
    const char *name, const char *command)
{
    MVC_pause_text text;
    assert(mvc_home_moves_render(pause, controls, view, live, &text) == MVC_PAUSE_OK);
    assert(!strcmp(text.row[1], name ? name : ""));
    assert(!strcmp(text.row[2], name ? command : "NOT AVAILABLE"));
}

/* Work RAM to the drawn list through the routed pause menu. Synthetic catalog
 * and form key. The first pick is a regular fighter, the second a hidden one. */
static void ram_moves(uint8_t side, uint8_t owner)
{
    static const uint8_t picks[4] = {0x20, 0x06, 0x10, 0x26};
    static const uint8_t tokens[] = {
        MVC_PAUSE_TOKEN_FORWARD, MVC_PAUSE_TOKEN_PLUS, MVC_PAUSE_TOKEN_LP
    };
    static const MVC_pause_move rows[] = {
        {"REGULAR", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"HIDDEN", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0},
        {"HIDDEN FORM", tokens, 3, MVC_PAUSE_KIND_SPECIAL, 0, 0}
    };
    static const MVC_pause_move_set sets[] = {
        {{0x20, 0, 0}, 0, 1, &rows[0]}, {{0x06, 0, 0}, 0, 1, &rows[0]},
        {{0x10, 0, 0}, 0, 1, &rows[1]}, {{0x26, 0, 0}, 0, 1, &rows[1]},
        {{0x10, 0, 2}, 0, 1, &rows[2]}, {{0x26, 0, 2}, 0, 1, &rows[2]}
    };
    const unsigned first = side, second = side + 2u;
    const char *const before = side ? "LF+X" : "RT+X", *const after = side ? "RT+X" : "LF+X";
    MVC_home_point_snapshot c = point_snapshot(side, 0);
    MVC_pause_moves_request live = {0};
    MVC_pause_moves_view view;
    MVC_pause_state pause;
    mvc_controls_settings profile;
    mvc_controls_state controls;
    uint8_t *ram;
    memcpy(c.actor_id, picks, sizeof picks);
    ram = ram_fight(1, side, &c);
    c.point = c.waiting = 0;
    mvc_controls_defaults(&profile);
    assert(mvc_controls_init(&controls, &profile) == MVC_controls_OK);
    if (owner != side) assert(mvc_controls_set_route(&controls, 1, 0) == MVC_controls_OK);
    assert(mvc_pause_init(&pause, 0, NULL) == MVC_PAUSE_OK);
    live.sets = sets;
    live.set_count = sizeof sets / sizeof sets[0];
    live.shared = mvc_pause_classic_shared;
    live.shared_count = MVC_PAUSE_CLASSIC_SHARED_COUNT;
    assert(move_press(&pause, &controls, owner, MVC_controls_PAD_START) == MVC_PAUSE_INTENT_FREEZE);
    move_press(&pause, &controls, owner, MVC_controls_PAD_DOWN);
    assert(move_press(&pause, &controls, owner, MVC_controls_PAD_A) == MVC_PAUSE_INTENT_LOAD_MOVES);

    ram_live(side, ram, &c, &live);
    assert(mvc_home_moves_open(&pause, &controls, &live, &view) == MVC_PAUSE_OK);
    ram_panel(&pause, &controls, &view, &live, "REGULAR", before);

    /* Only half of the tag is written, then all of it, sign extended. */
    ram_pointers(ram, side, point_addresses[second + 4u], point_addresses[second]);
    ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_CONTEXT);
    ram_panel(&pause, &controls, &view, NULL, NULL, NULL);
    ram_pointers(ram, side, point_addresses[second + 4u], point_addresses[first + 4u]);
    ram_live(side, ram, &c, &live);
    ram_panel(&pause, &controls, &view, &live, NULL, NULL);
    assert(mvc_home_moves_open(&pause, &controls, &live, &view) == MVC_PAUSE_OK);
    assert(mvc_secrets_is_secret(view.point.fighter));
    ram_panel(&pause, &controls, &view, &live, "HIDDEN", after);

    c.form[second] = 2;
    ram_live(side, ram, &c, &live);
    ram_panel(&pause, &controls, &view, &live, NULL, NULL);
    assert(mvc_home_moves_open(&pause, &controls, &live, &view) == MVC_PAUSE_OK);
    ram_panel(&pause, &controls, &view, &live, "HIDDEN FORM", after);

    /* Another fighter in the same slot. The hidden one's keys never apply, nor
     * do zeros until the caller has established them for the new ID. */
    *ram_actor(ram, second) = picks[first];
    ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_CONTEXT);
    c.actor_id[second] = picks[first];
    c.form[second] = 0;
    c.known = (uint8_t)(15u ^ (1u << second));
    ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_CONTEXT);
    ram_panel(&pause, &controls, &view, NULL, NULL, NULL);
    c.known = 15;
    ram_live(side, ram, &c, &live);
    ram_panel(&pause, &controls, &view, &live, NULL, NULL);
    assert(mvc_home_moves_open(&pause, &controls, &live, &view) == MVC_PAUSE_OK);
    ram_panel(&pause, &controls, &view, &live, "REGULAR", after);

    /* The boss is refused even with keys. So is a fight that has ended. */
    *ram_actor(ram, second) = c.actor_id[second] = 0x22;
    ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_CONTEXT);
    *ram_actor(ram, second) = c.actor_id[second] = picks[second];
    ram_live(side, ram, &c, &live);
    ram[0x4105] = 12;
    ram_refused(side, ram, 0x10000, &c, MVC_PAUSE_ERR_STATE);
    ram_panel(&pause, &controls, &view, NULL, NULL, NULL);

    /* Back to the menu and out. Nothing of the list stays on screen. */
    move_press(&pause, &controls, owner, MVC_controls_PAD_B);
    move_press(&pause, &controls, owner, MVC_controls_PAD_START);
    assert(move_press(&pause, &controls, owner, 0) == MVC_PAUSE_INTENT_RESUME);
}

static uint8_t restart_allowed(void *context, const mvc_reset_setup *candidate)
{
    return (uint8_t)!mvc_reset_setup_diff(context, candidate);
}

static void restart_load(mvc_reset_session *reset, const mvc_reset_manifest *manifest,
                         const mvc_reset_residency *resident)
{
    mvc_reset_plan_result plan;
    mvc_reset_start_state observed;
    uint32_t mismatch;
    assert(mvc_reset_service_load(reset, reset->token, manifest, resident, NULL, 0,
                                  &plan) == MVC_reset_OK);
    assert(!plan.missing && plan.retained == manifest->required_count);
    assert(mvc_reset_restore(&manifest->setup, &observed) == MVC_reset_OK);
    assert(mvc_reset_complete_initialize(reset, reset->token, &observed, &mismatch)
           == MVC_reset_OK);
    assert(!mismatch && reset->phase == MVC_reset_PHASE_RELEASE);
}

/* Mirror the owner-only controller service independently from the input
 * already accepted at the loop boundary. All old polls count exactly once. */
static void practice_restore(MVC_practice_step *step, mvc_training *t, mvc_reset_session *reset,
    mvc_controls_state *controls, mvc_reset_manifest *manifest,
    const mvc_reset_residency *resident, uint8_t reason)
{
    mvc_training_intent intent;
    mvc_controls_input service = {0};
    mvc_controls_state before = *controls;
    uint32_t serial = reset->match_serial;
    uint16_t old, held[2] = {0, 0};
    uint8_t owner = step->owner;
    assert(mvc_training_get_intent(t, &intent) == MVC_TRAINING_OK);
    assert(intent.kind == MVC_TRAINING_INTENT_RESTORE_SETUP && intent.reason == reason);
    if (reason == MVC_TRAINING_REASON_CONFIGURE)
        assert(mvc_reset_start(reset, &manifest->setup, restart_allowed, &manifest->setup)
               == MVC_reset_OK);
    else {
        assert(mvc_reset_restart(reset, serial) == MVC_reset_OK);
        assert(mvc_reset_complete_teardown(reset, reset->token) == MVC_reset_OK);
    }
    restart_load(reset, manifest, resident);
    old = reset->token;
    assert(mvc_home_practice_begin(step, t, reset, intent.token, old, 4, 1)
           == MVC_reset_BAD_ARGUMENT);
    assert(mvc_home_practice_begin(step, t, reset, intent.token, old, 1, 1) == MVC_reset_OK);
    assert(mvc_home_practice_begin(step, t, reset, intent.token, old, 0, 0)
           == MVC_reset_BAD_PHASE);
    service.raw[0] = service.raw[1] = MVC_controls_PAD_NEUTRAL;
    service.connected = (uint8_t)(1u << owner);
    if (reason == MVC_TRAINING_REASON_LOOP) service.raw[owner] ^= MVC_controls_PAD_RIGHT;
    {
        mvc_controls_state lost = *controls;
        assert(mvc_controls_set_route(&lost, MVC_controls_NO_SIDE, MVC_controls_NO_SIDE)
               == MVC_controls_OK);
        assert(mvc_home_practice_release(step, t, reset, intent.token, old, &lost, &service,
                                         1, 0, manifest, resident) == MVC_reset_BAD_INPUT);
    }
    assert(mvc_home_practice_release(step, t, reset, intent.token - 1u, old, controls, &service,
        1, 0, manifest, resident) == MVC_reset_STALE);
    assert(mvc_home_practice_release(step, t, reset, intent.token, (uint16_t)(old - 1u), controls,
        &service, 1, 0, manifest, resident) == MVC_reset_STALE);
    assert(step->remaining == 2);
    for (unsigned i = 0; i < 2; ++i) {
        assert(mvc_home_practice_release(step, t, reset, intent.token, old, controls, &service,
            1u - i, 0, manifest, resident) == MVC_reset_WAITING);
        assert(step->remaining == 1u - i);
    }
    assert(mvc_home_practice_release(step, t, reset, intent.token, old, controls, &service,
        0, 1, manifest, resident) == MVC_reset_WAITING);
    if (reason == MVC_TRAINING_REASON_LOOP) {
        mvc_reset_residency partial = *resident;
        MVC_practice_step lost = *step;
        mvc_controls_input invalid = service;
        unsigned side = t->player;
        assert(step->pending && step->continuing == MVC_controls_RIGHT);
        held[side] = MVC_controls_RIGHT;
        assert(mvc_reset_release_match(reset, old, held, 0, manifest, resident) == MVC_reset_WAITING);
        assert(mvc_reset_release_loop(reset, old, t->player, held, MVC_controls_RIGHT,
                                      1, manifest, resident) == MVC_reset_WAITING);
        assert(mvc_reset_release_loop(reset, old, t->player, held,
            MVC_controls_RIGHT | MVC_controls_LEFT, 0, manifest, resident) == MVC_reset_BAD_INPUT);
        held[side ^ 1u] = MVC_controls_LP;
        assert(mvc_reset_release_loop(reset, old, t->player, held, MVC_controls_RIGHT,
                                      0, manifest, resident) == MVC_reset_WAITING);
        invalid.connected = 0;
        assert(mvc_home_practice_release(&lost, t, reset, intent.token, old, controls, &invalid,
                                         0, 0, manifest, resident) == MVC_reset_WAITING);
        assert(mvc_home_practice_release(&lost, t, reset, intent.token, old, controls, &service,
                                         0, 0, manifest, resident) == MVC_reset_WAITING);
        invalid = service;
        invalid.raw[owner] ^= MVC_controls_PAD_LEFT;
        lost = *step;
        assert(mvc_home_practice_release(&lost, t, reset, intent.token, old, controls, &invalid,
                                         0, 0, manifest, resident) == MVC_reset_WAITING);
        assert(!lost.continuing);
        invalid = service;
        invalid.raw[owner] ^= MVC_controls_PAD_UP;
        assert(mvc_home_practice_release(step, t, reset, intent.token, old, controls, &invalid,
                                         0, 0, manifest, resident) == MVC_reset_WAITING);
        /* A released direction cannot be established again on a queued poll. */
        lost = *step;
        invalid.raw[owner] = MVC_controls_PAD_NEUTRAL;
        assert(mvc_home_practice_release(&lost, t, reset, intent.token, old, controls, &invalid,
                                         1, 0, manifest, resident) == MVC_reset_WAITING);
        assert(mvc_home_practice_release(&lost, t, reset, intent.token, old, controls, &service,
                                         0, 0, manifest, resident) == MVC_reset_WAITING);
        --partial.count;
        assert(mvc_home_practice_release(step, t, reset, intent.token, old, controls, &service,
                                         0, 0, manifest, &partial) == MVC_reset_RESOURCES_MISSING);
        assert(t->mode == MVC_TRAINING_MODE_RESTORING && step->pending);
        restart_load(reset, manifest, resident);
        assert(mvc_home_practice_begin(step, t, reset, intent.token, reset->token, 0, 0)
               == MVC_reset_OK);
        assert(mvc_home_practice_release(step, t, reset, intent.token, old, controls, &service,
                                         0, 0, manifest, resident) == MVC_reset_STALE);
    } else {
        service.connected = 0;
        assert(mvc_home_practice_release(step, t, reset, intent.token, old, controls, &service,
                                         0, 0, manifest, resident) == MVC_reset_WAITING);
        service.connected = (uint8_t)(1u << owner);
        service.raw[owner] ^= MVC_controls_PAD_RIGHT;
        assert(mvc_home_practice_release(step, t, reset, intent.token, old, controls, &service,
                                         0, 0, manifest, resident) == MVC_reset_WAITING);
        service.raw[owner] = MVC_controls_PAD_NEUTRAL;
    }
    old = reset->token;
    for (unsigned bit = 8; bit <= MVC_controls_PAD_START; bit <<= 1) {
        mvc_controls_input blocked = service;
        blocked.raw[owner] ^= (uint16_t)bit;
        assert(mvc_home_practice_release(step, t, reset, intent.token, old, controls, &blocked,
                                         0, 0, manifest, resident) == MVC_reset_WAITING);
    }
    assert(reset->match_serial == serial && t->mode == MVC_TRAINING_MODE_RESTORING);
    assert(!memcmp(&before, controls, sizeof before));
    assert(mvc_home_practice_release(step, t, reset, intent.token, old, controls, &service,
                                     0, 0, manifest, resident) == MVC_reset_OK);
    assert(reset->match_serial != serial && reset->phase == MVC_reset_PHASE_PLAY);
    assert(!memcmp(&before.active, &controls->active, sizeof before.active));
    assert(!memcmp(before.route, controls->route, sizeof before.route));
    if (step->pending) assert(!memcmp(&before, controls, sizeof before));
    else assert(!controls->pad_prev[owner] && !controls->side_prev[t->player]);
    assert(mvc_home_practice_release(step, t, reset, intent.token, old, controls, &service,
                                     0, 0, manifest, resident) == MVC_reset_STALE);
}

/* Legacy separate pause on an already armed recording. Keep the preview
 * and early-commit controls independent of the integrated path below. */
static void practice_pause_capture(MVC_practice_step *step, mvc_training *t,
                                   mvc_controls_state *controls)
{
    static const struct {
        uint16_t owner, peer;
        uint8_t screen, intent;
    } polls[] = {
        {MVC_controls_PAD_START, 0, MVC_PAUSE_SCREEN_MENU, MVC_PAUSE_INTENT_FREEZE},
        {MVC_controls_PAD_UP, 0, MVC_PAUSE_SCREEN_MENU, 0}, /* wrap to Practice */
        {MVC_controls_PAD_A, 0, MVC_PAUSE_SCREEN_PRACTICE, MVC_PAUSE_INTENT_OPEN_PRACTICE},
        {MVC_controls_PAD_A, MVC_controls_PAD_START, MVC_PAUSE_SCREEN_PRACTICE, 0},
        {0, MVC_controls_PAD_A, MVC_PAUSE_SCREEN_PRACTICE, 0},
        {MVC_controls_PAD_A, 0, MVC_PAUSE_SCREEN_PRACTICE, 0},
        {MVC_controls_PAD_B, 0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_START, 0, MVC_PAUSE_SCREEN_RELEASE, 0},
        {MVC_controls_PAD_START | MVC_controls_PAD_A, 0, MVC_PAUSE_SCREEN_RELEASE, 0},
        {0, MVC_controls_PAD_A, MVC_PAUSE_SCREEN_RELEASE, 0},
        {0, 0, MVC_PAUSE_SCREEN_GAME, MVC_PAUSE_INTENT_RESUME},
        {MVC_controls_PAD_A, 0, MVC_PAUSE_SCREEN_GAME, 0},
        {MVC_controls_PAD_A, 0, MVC_PAUSE_SCREEN_GAME, 0}
    };
    MVC_pause_state pause;
    mvc_controls_input in = {0};
    unsigned owner = step->owner, side = step->player, dummy = side ^ 1u;
    unsigned delivered = 0;
    assert(t->mode == MVC_TRAINING_MODE_RECORD && !mvc_training_count(t));
    assert(mvc_pause_init(&pause, MVC_PAUSE_CAP_PRACTICE, NULL) == MVC_PAUSE_OK);
    in.connected = 3;
    in.start_mode = MVC_controls_START_PAUSE;
    for (unsigned i = 0; i < sizeof polls / sizeof polls[0]; ++i) {
        mvc_controls_state preview = *controls;
        mvc_controls_output game;
        MVC_pause_decision d;
        mvc_training_output out;
        in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ polls[i].owner;
        in.raw[owner ^ 1u] = MVC_controls_PAD_NEUTRAL ^ polls[i].peer;
        assert(mvc_home_pause_step(&pause, &preview, &in, 1, (uint8_t)(1u << owner),
                                   &d, &game) == MVC_PAUSE_OK);
        assert(d.screen == polls[i].screen && d.intent == polls[i].intent && d.service);
        assert(!d.unclaimed_start && !game.start_pressed && !game.start_held);
        assert(d.menu_edges == (i == 5 ? MVC_PAUSE_MENU_ACCEPT : 0u));
        if (d.intent == MVC_PAUSE_INTENT_OPEN_PRACTICE) {
            MVC_pause_text text;
            assert(mvc_pause_render(&pause, NULL, NULL, &text) == MVC_PAUSE_OK);
            assert(!strcmp(text.row[0], owner ? "PRACTICE P2" : "PRACTICE P1"));
            assert(!strcmp(text.row[5], "B BACK"));
            for (unsigned row = 1; row <= 4; ++row) assert(!text.row[row][0]);
        }
        if (d.screen != MVC_PAUSE_SCREEN_GAME) {
            assert(d.owner == owner && !d.deliver && !game.deliver);
            assert(!mvc_training_count(t) && t->mode == MVC_TRAINING_MODE_RECORD);
            if (d.menu_edges) {
                /* Ignoring HOME-05 withholding would record the menu A. */
                mvc_controls_step(&preview, &in, &game);
                assert(game.deliver && game.pressed[side] == MVC_controls_LP);
            }
            continue;
        }
        assert(d.deliver && game.deliver && d.owner == MVC_PAUSE_NO_OWNER);
        if (delivered == 1) {
            /* Committing the preview then re-stepping erases fresh A. */
            assert(game.pressed[side] == MVC_controls_LP);
            mvc_controls_step(&preview, &in, &game);
            assert(game.held[side] == MVC_controls_LP && !game.pressed[side]);
        }
        assert(mvc_home_practice_input(step, t, controls, &in, 1, &out) == MVC_TRAINING_OK);
        assert(out.deliver && out.sample_index == delivered && !out.player[side].held);
        assert(out.player[dummy].held == (delivered ? MVC_controls_LP : 0u));
        assert(out.player[dummy].edge == (delivered == 1 ? MVC_controls_LP : 0u));
        ++delivered;
        assert(mvc_training_count(t) == delivered);
    }
    assert(delivered == 3); /* resume neutral, fresh attack, held attack */
}

/* A take already exists. Keep this pause instance alive through the
 * Record request, restore, safe release and first recorded attack. */
static void practice_settings(MVC_practice_step *step, mvc_training *t,
    mvc_controls_state *controls, mvc_reset_session *reset,
    mvc_reset_manifest *manifest, const mvc_reset_residency *resident)
{
    static const struct {
        uint16_t first, peer;
        uint8_t row, mode;
    } polls[] = {
        {MVC_controls_PAD_UP, 0, 0, MVC_TRAINING_MODE_LIVE}, /* wrap to Practice */
        {MVC_controls_PAD_A, 0, 0, MVC_TRAINING_MODE_LIVE}, /* open */
        {MVC_controls_PAD_A, 0, 0, MVC_TRAINING_MODE_LIVE},
        {0, MVC_controls_PAD_A, 0, MVC_TRAINING_MODE_LIVE},
        {MVC_controls_PAD_UP, 0, 3, MVC_TRAINING_MODE_LIVE},
        {0, 0, 3, MVC_TRAINING_MODE_LIVE},
        {MVC_controls_PAD_RIGHT, 0, 3, MVC_TRAINING_MODE_LIVE},
        {0, 0, 3, MVC_TRAINING_MODE_LIVE},
        {MVC_controls_PAD_DOWN, 0, 0, MVC_TRAINING_MODE_LIVE},
        {0, 0, 0, MVC_TRAINING_MODE_LIVE},
        {MVC_controls_PAD_A, 0, 0, MVC_TRAINING_MODE_LIVE}, /* unsafe */
        {MVC_controls_PAD_A, 0, 0, MVC_TRAINING_MODE_LIVE}, /* held */
        {0, 0, 0, MVC_TRAINING_MODE_LIVE},
        {MVC_controls_PAD_A, 0, 0, MVC_TRAINING_MODE_OPPONENT},
        {0, 0, 0, MVC_TRAINING_MODE_OPPONENT},
        {MVC_controls_PAD_A, 0, 0, MVC_TRAINING_MODE_OPPONENT}, /* disabled */
        {0, 0, 0, MVC_TRAINING_MODE_OPPONENT},
        {MVC_controls_PAD_DOWN, 0, 1, MVC_TRAINING_MODE_OPPONENT},
        {0, MVC_controls_PAD_A, 1, MVC_TRAINING_MODE_OPPONENT},
        {MVC_controls_PAD_A, 0, 1, MVC_TRAINING_MODE_RESTORING},
        {MVC_controls_PAD_A, 0, 1, MVC_TRAINING_MODE_RESTORING},
        {0, 0, 1, MVC_TRAINING_MODE_RESTORING},
        {MVC_controls_PAD_A, 0, 1, MVC_TRAINING_MODE_RESTORING}
    };
    MVC_practice_menu menu = {0};
    MVC_pause_state pause;
    MVC_pause_decision d;
    MVC_pause_text text;
    mvc_controls_state before = *controls;
    mvc_controls_input in = {0};
    mvc_training_output out;
    mvc_training_intent intent;
    uint32_t token = t->token;
    unsigned owner = step->owner;
    assert(t->mode == MVC_TRAINING_MODE_LIVE && mvc_training_count(t) == 3);
    assert(mvc_pause_init(&pause, MVC_PAUSE_CAP_PRACTICE, NULL) == MVC_PAUSE_OK);
    in.connected = 3;
    in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_START;
    in.raw[owner ^ 1u] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_home_practice_pause_input(step, t, token, &pause, controls, &in, 1, 1, 0, &d, &out)
           == MVC_TRAINING_OK && d.intent == MVC_PAUSE_INTENT_FREEZE && !out.deliver);
    for (unsigned i = 0; i < sizeof polls / sizeof polls[0]; ++i) {
        in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ polls[i].first;
        in.raw[owner ^ 1u] = MVC_controls_PAD_NEUTRAL ^ polls[i].peer;
        if (i == 13) {
            MVC_practice_step stale = *step;
            MVC_pause_state standalone = pause;
            MVC_pause_decision edge;
            mvc_controls_output game;
            stale.owner ^= 1u;
            assert(mvc_home_practice_menu_poll(&menu, t, &stale, &pause, controls, &in, 1, &d)
                   == MVC_PAUSE_ERR_CONTEXT && !d.deliver);
            /* HOME-05 alone exposes the fresh A but cannot change mode. */
            assert(mvc_home_pause_step(&standalone, controls, &in, 1, (uint8_t)(1u << owner),
                                       &edge, &game) == MVC_PAUSE_OK);
            assert(edge.menu_edges == MVC_PAUSE_MENU_ACCEPT && t->mode == MVC_TRAINING_MODE_LIVE);
        }
        assert(mvc_home_practice_menu_poll(&menu, t, step, &pause, controls, &in,
                                           (uint8_t)(i != 10), &d) == MVC_PAUSE_OK);
        assert(!d.deliver && !d.menu_edges && d.service && d.owner == owner);
        assert(d.intent == (i == 1 ? MVC_PAUSE_INTENT_OPEN_PRACTICE : MVC_PAUSE_INTENT_NONE));
        assert(menu.row == polls[i].row && t->mode == polls[i].mode);
        assert(mvc_training_count(t) == 3 && !memcmp(&before, controls, sizeof before));
        if (!i) continue;
        assert(mvc_home_practice_menu_render(&menu, t, &pause, &text) == MVC_PAUSE_OK);
        assert(!strcmp(text.row[5], "B BACK") && mvc_pause_text_commands(&text) == 6);
        /* The old take survives the request, but its count is not shown. */
        assert(!strcmp(text.row[0] + 11, i < 19 ? " SLOT 3/511" : ""));
        if (i == 1) {
            assert(!strcmp(text.row[1], "> CONTROL OPPONENT"));
            assert(!strcmp(text.row[2], "  - RECORD") && !strcmp(text.row[3], "  - STOP"));
            assert(!strcmp(text.row[4], "  PLAY ONCE < >"));
        }
        if (i == 6) assert(!strcmp(text.row[4], "> PLAY LOOP < >"));
        if (i == 17) assert(!strcmp(text.row[2], "> RECORD") && !strcmp(text.row[3], "  STOP"));
        if (i == 19) {
            assert(token != t->token);
            token = t->token;
            assert(!strcmp(text.row[2], "> RESTORING"));
        }
        assert(token == t->token);
    }
    assert(mvc_training_get_intent(t, &intent) == MVC_TRAINING_OK);
    assert(intent.reason == MVC_TRAINING_REASON_RECORD && intent.token == token);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_B;
    assert(mvc_home_practice_menu_poll(&menu, t, step, &pause, controls, &in, 1, &d)
           == MVC_PAUSE_OK && d.screen == MVC_PAUSE_SCREEN_MENU);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_START;
    assert(mvc_home_practice_menu_poll(&menu, t, step, &pause, controls, &in, 1, &d)
           == MVC_PAUSE_OK && d.screen == MVC_PAUSE_SCREEN_RELEASE);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_home_practice_menu_poll(&menu, t, step, &pause, controls, &in, 1, &d)
           == MVC_PAUSE_ERR_STATE && !d.deliver);
    assert(t->mode == MVC_TRAINING_MODE_RESTORING && t->token == token);
    {
        MVC_pause_state premature = pause;
        mvc_controls_state wrong = *controls;
        mvc_controls_output game;
        /* HOME-05 alone would resume before the requested restore. */
        assert(mvc_home_pause_step(&premature, &wrong, &in, 1, (uint8_t)(1u << owner),
                                   &d, &game) == MVC_PAUSE_OK);
        assert(d.intent == MVC_PAUSE_INTENT_RESUME && game.deliver);
    }
    assert(mvc_home_practice_pause_input(step, t, token, &pause, controls, &in, 1, 1, 0, &d, &out)
           == MVC_TRAINING_WAIT);
    assert(!d.deliver && !out.deliver && d.service && pause.screen == MVC_PAUSE_SCREEN_RELEASE);
    assert(mvc_training_count(t) == 3 && !memcmp(&before, controls, sizeof before));
    practice_restore(step, t, reset, controls, manifest, resident, MVC_TRAINING_REASON_RECORD);
    assert(t->mode == MVC_TRAINING_MODE_RECORD && !mvc_training_count(t));
    assert(pause.screen == MVC_PAUSE_SCREEN_RELEASE && pause.owner == owner);
    assert(mvc_home_practice_pause_input(step, t, token - 1u, &pause, controls, &in,
                                         1, 1, 0, &d, &out) == MVC_TRAINING_ERR_STALE);
    assert(!d.deliver && !out.deliver && !mvc_training_count(t));
    for (unsigned i = 0; i < 7; ++i) {
        /* Old neutral, queued A, held A, peer hold, unsafe neutral,
         * unconsumed service, then fresh neutral on the safe update. */
        in.raw[owner] = MVC_controls_PAD_NEUTRAL;
        in.raw[owner ^ 1u] = MVC_controls_PAD_NEUTRAL;
        if (i == 1 || i == 2) in.raw[owner] ^= MVC_controls_PAD_A;
        if (i == 3) in.raw[owner ^ 1u] ^= MVC_controls_PAD_START;
        assert(mvc_home_practice_pause_input(step, t, token, &pause, controls, &in,
            (uint8_t)(i != 4), (uint8_t)(i != 5), i < 2 ? 2u - i : 0, &d, &out)
            == MVC_TRAINING_OK && d.service);
        if (i < 6) {
            assert(pause.screen == MVC_PAUSE_SCREEN_RELEASE && !d.deliver && !out.deliver);
            assert(!mvc_training_count(t));
        }
    }
    assert(d.intent == MVC_PAUSE_INTENT_RESUME && pause.screen == MVC_PAUSE_SCREEN_GAME);
    assert(out.deliver && out.sample_index == 0 && !out.player[0].held && !out.player[1].held);
    in.raw[owner] ^= MVC_controls_PAD_A;
    for (unsigned i = 1; i <= 2; ++i) {
        assert(mvc_home_practice_pause_input(step, t, token, &pause, controls, &in,
                                             1, 1, 0, &d, &out) == MVC_TRAINING_OK);
        assert(out.deliver && out.sample_index == i && !out.player[t->player].held);
        assert(out.player[t->player ^ 1u].held == MVC_controls_LP);
        assert(out.player[t->player ^ 1u].edge == (i == 1 ? MVC_controls_LP : 0u));
        assert(mvc_training_count(t) == i + 1u);
    }
}

/* Each command starts in gameplay. Enter Practice, wrap to Play, then
 * select Stop above it or toggle Loop. Leave restores to the real helper. */
static void practice_command(MVC_practice_step *step, mvc_training *t,
                             mvc_controls_state *controls, uint8_t target)
{
    const uint16_t inputs[] = {
        MVC_controls_PAD_UP, MVC_controls_PAD_A, 0, MVC_controls_PAD_UP, 0,
        (uint16_t)(target == MVC_TRAINING_MODE_LIVE ? MVC_controls_PAD_UP :
            target == MVC_TRAINING_MODE_LOOP ? MVC_controls_PAD_RIGHT : 0u),
        0, MVC_controls_PAD_A, MVC_controls_PAD_A
    };
    MVC_pause_state pause;
    MVC_practice_menu menu = {0};
    MVC_pause_decision d;
    mvc_controls_input in = {0};
    mvc_controls_output game;
    mvc_training_intent intent;
    uint16_t count = mvc_training_count(t);
    uint32_t token = t->token;
    in.connected = (uint8_t)(1u << step->owner);
    in.raw[step->owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_START;
    in.raw[step->owner ^ 1u] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_pause_init(&pause, MVC_PAUSE_CAP_PRACTICE, NULL) == MVC_PAUSE_OK);
    assert(mvc_home_pause_step(&pause, controls, &in, 1, in.connected, &d, &game)
           == MVC_PAUSE_OK && d.intent == MVC_PAUSE_INTENT_FREEZE && !game.deliver);
    for (unsigned i = 0; i < sizeof inputs / sizeof inputs[0]; ++i) {
        in.raw[step->owner] = MVC_controls_PAD_NEUTRAL ^ inputs[i];
        assert(mvc_home_practice_menu_poll(&menu, t, step, &pause, controls, &in, 1, &d)
               == MVC_PAUSE_OK && !d.deliver && !d.menu_edges && d.service);
        if (i == 6) {
            MVC_pause_text text;
            assert(mvc_home_practice_menu_render(&menu, t, &pause, &text) == MVC_PAUSE_OK);
            if (target == MVC_TRAINING_MODE_LIVE) assert(!strcmp(text.row[3], "> STOP"));
            else if (!count) assert(!strcmp(text.row[4], "> - PLAY ONCE < >"));
            else assert(!strcmp(text.row[4], target == MVC_TRAINING_MODE_LOOP ?
                                "> PLAY LOOP < >" : "> PLAY ONCE < >"));
        }
        if (i == 7 && count) {
            assert(token != t->token);
            token = t->token;
        }
        assert(t->token == token && mvc_training_count(t) == count);
    }
    assert(mvc_training_get_intent(t, &intent) == MVC_TRAINING_OK);
    if (!count) {
        assert(intent.kind == MVC_TRAINING_INTENT_NONE && t->mode == MVC_TRAINING_MODE_LIVE);
        return;
    }
    assert(intent.kind == MVC_TRAINING_INTENT_RESTORE_SETUP && intent.token == token);
    assert(intent.reason == (target == MVC_TRAINING_MODE_LIVE ?
                              MVC_TRAINING_REASON_STOP : MVC_TRAINING_REASON_PLAY));
    assert(t->next_mode == target && t->mode == MVC_TRAINING_MODE_RESTORING);
    {
        mvc_training_output out;
        assert(mvc_home_practice_input(step, t, controls, &in, 1, &out) == MVC_TRAINING_WAIT);
        assert(!out.deliver && mvc_training_count(t) == count);
    }
}

/* Open Practice Settings on copies at any point of a session. status is the
 * text after "PRACTICE Pn ", or empty for the plain heading. */
static void practice_heading(const MVC_practice_step *step, const mvc_training *t,
                             const mvc_controls_state *controls, const char *status)
{
    const uint8_t owner = step->owner;
    mvc_training open, before;
    mvc_controls_state pads = *controls;
    MVC_practice_menu menu = {0}, menu_before, wrong;
    MVC_pause_state pause, pause_before;
    MVC_pause_decision d;
    MVC_pause_text plain, text;
    mvc_controls_input in = {0};
    mvc_controls_output game;
    const char *row = t->mode == MVC_TRAINING_MODE_RESTORING ? "> RESTORING" :
        t->mode == MVC_TRAINING_MODE_BLOCKED ? "> RETRY RESTORE" :
        t->mode == MVC_TRAINING_MODE_LIVE ? "> CONTROL OPPONENT" : "> - CONTROL OPPONENT";
    memcpy(&open, t, sizeof open);
    memcpy(&before, t, sizeof before);
    in.connected = (uint8_t)(1u << owner);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_START;
    in.raw[owner ^ 1u] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_pause_init(&pause, MVC_PAUSE_CAP_PRACTICE, NULL) == MVC_PAUSE_OK);
    assert(mvc_home_pause_step(&pause, &pads, &in, 1, in.connected, &d, &game) == MVC_PAUSE_OK);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_UP;
    assert(mvc_home_practice_menu_poll(&menu, &open, step, &pause, &pads, &in, 1, &d)
           == MVC_PAUSE_OK);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_A;
    assert(mvc_home_practice_menu_poll(&menu, &open, step, &pause, &pads, &in, 1, &d)
           == MVC_PAUSE_OK && d.intent == MVC_PAUSE_INTENT_OPEN_PRACTICE);
    assert(mvc_pause_render(&pause, NULL, NULL, &plain) == MVC_PAUSE_OK);
    assert(!strcmp(plain.row[0], owner ? "PRACTICE P2" : "PRACTICE P1"));
    menu_before = menu;
    pause_before = pause;
    for (unsigned i = 0; i < 2; ++i) { /* reused text must not accumulate */
        assert(mvc_home_practice_menu_render(&menu, &open, &pause, &text) == MVC_PAUSE_OK);
        assert(!memcmp(text.row[0], plain.row[0], 11));
        if (*status) assert(text.row[0][11] == ' ' && !strcmp(text.row[0] + 12, status));
        else assert(!text.row[0][11]);
        assert(strlen(text.row[0]) <= MVC_PAUSE_TEXT_COLUMNS);
        assert(!strcmp(text.row[1], row) && !strcmp(text.row[5], "B BACK"));
        assert(!memcmp(&before, &open, sizeof before));
        assert(!memcmp(&menu_before, &menu, sizeof menu));
        assert(!memcmp(&pause_before, &pause, sizeof pause));
    }
    /* A refused menu keeps the plain screen and never shows a count. */
    for (unsigned i = 0; i < 3; ++i) {
        wrong = menu;
        if (i == 0) --wrong.token;
        if (i == 1) wrong.owner ^= 1u;
        if (i == 2) { /* the request moved on under an open menu */
            if (open.mode == MVC_TRAINING_MODE_RESTORING) continue;
            assert(mvc_training_stop(&open) == MVC_TRAINING_OK && open.token != menu.token);
        }
        assert(mvc_home_practice_menu_render(&wrong, &open, &pause, &text)
               == MVC_PAUSE_ERR_CONTEXT);
        assert(!memcmp(&plain, &text, sizeof text));
    }
}

/* Play a full slot on a copy, up to the widest headings. */
static void practice_heading_full(const MVC_practice_step *step, const mvc_training *from,
                                  const mvc_controls_state *controls)
{
    const mvc_training_sample idle = {0, 0};
    for (uint8_t loop = 0; loop < 2; ++loop) {
        mvc_training t;
        mvc_training_output out;
        memcpy(&t, from, sizeof t);
        assert(mvc_training_play(&t, loop) == MVC_TRAINING_OK);
        practice_heading(step, &t, controls, "");
        assert(mvc_training_restore_complete(&t, t.token, 1) == MVC_TRAINING_OK);
        practice_heading(step, &t, controls, loop ? "LOOP 0/511" : "PLAY 0/511");
        for (unsigned i = 1; i <= MVC_TRAINING_SAMPLE_LIMIT; ++i) {
            assert(mvc_training_consume(&t, idle, 1, &out) == MVC_TRAINING_OK && out.deliver);
            if (i == 10) practice_heading(step, &t, controls, loop ? "LOOP 10/511" : "PLAY 10/511");
            if (i == 510)
                practice_heading(step, &t, controls, loop ? "LOOP 510/511" : "PLAY 510/511");
        }
        practice_heading(step, &t, controls, loop ? "LOOP 511/511" : "FULL 511/511");
    }
}

static void practice_loop(uint8_t owner, uint8_t player)
{
    static const mvc_reset_resource assets[] = {
        {1, 2, MVC_reset_RESOURCE_LOGIC}, {2, 3, MVC_reset_RESOURCE_ART},
        {3, 4, MVC_reset_RESOURCE_AUDIO}
    };
    const uint16_t versions[2] = {2, 3};
    unsigned peer = owner ^ 1u, dummy = player ^ 1u;
    mvc_reset_manifest manifest = {0};
    mvc_reset_residency resident = {42, assets, 3};
    mvc_reset_session reset;
    mvc_training t;
    mvc_training_setup setup;
    mvc_training_output out;
    mvc_controls_settings bindings;
    mvc_controls_state controls, wrong;
    mvc_controls_input in = {0};
    mvc_controls_output twice;
    MVC_practice_step step = {0};
    uint32_t token;
    manifest.build_id = resident.build_id;
    manifest.required = assets;
    manifest.required_count = resident.count;
    manifest.setup.speed = 2;
    manifest.setup.timer = 99;
    manifest.setup.stage = 8;
    manifest.setup.profiles[player] = 8;
    manifest.setup.profiles[dummy] = 11;
    manifest.setup.meter[dummy] = 3;
    manifest.setup.uses[dummy] = 4;
    for (uint8_t i = 0; i < 4; ++i) {
        manifest.setup.teams[i / 2][i % 2] = mvc_selection_cell_fighter(i);
        manifest.setup.facing[i] = (int8_t)(i < 2 ? 1 : -1);
        manifest.setup.health[i] = 144;
    }
    assert(mvc_home_practice(&manifest.setup, manifest.build_id, 17, versions, &setup));
    assert(mvc_reset_session_init(&reset) == MVC_reset_OK);
    assert(mvc_training_init(&t) == MVC_TRAINING_OK);
    assert(mvc_training_configure(&t, &setup, player) == MVC_TRAINING_OK);
    mvc_controls_defaults(&bindings);
    assert(mvc_controls_swap(&bindings, owner, MVC_controls_BTN_X, MVC_controls_BTN_A, 1)
           == MVC_controls_OK);
    assert(mvc_controls_init(&controls, &bindings) == MVC_controls_OK);
    assert(mvc_controls_set_route(&controls, (uint8_t)(owner ? MVC_controls_NO_SIDE : player),
                                  (uint8_t)(owner ? player : MVC_controls_NO_SIDE)) == MVC_controls_OK);
    assert(mvc_home_practice_bind(&step, &t, &controls, (uint8_t)peer)
           == MVC_TRAINING_ERR_ARGUMENT);
    assert(mvc_home_practice_bind(&step, &t, &controls, owner) == MVC_TRAINING_OK);
    practice_heading(&step, &t, &controls, "");
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_CONFIGURE);
    practice_heading(&step, &t, &controls, "SLOT 0/511");
    practice_command(&step, &t, &controls, MVC_TRAINING_MODE_ONCE); /* empty slot */
    in.connected = 3;
    in.credit_play = 1;
    in.raw[peer] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_C;
    in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_A;
    assert(mvc_training_control_opponent(&t) == MVC_TRAINING_OK);
    assert(mvc_training_record(&t) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_RECORD);
    in.connected = (uint8_t)(1u << peer);
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
    assert(!out.deliver && !mvc_training_count(&t));
    in.connected = 3;
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
    assert(!out.deliver && !mvc_training_count(&t)); /* reconnect held */
    /* Wait to arm via Stop, fresh Record and the owner-neutral barrier. */
    assert(mvc_training_stop(&t) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_STOP);
    assert(mvc_training_control_opponent(&t) == MVC_TRAINING_OK);
    assert(mvc_training_record(&t) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_RECORD);
    in.menu_active = 1;
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
    in.menu_active = 0;
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 0, &out) == MVC_TRAINING_OK);
    assert(!out.deliver && !mvc_training_count(&t));
    practice_heading(&step, &t, &controls, "REC 0/511");
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
    practice_heading(&step, &t, &controls, "REC 1/511");
    assert(out.deliver && out.sample_index == 0 && !out.player[player].held);
    assert(out.player[dummy].held == MVC_controls_LP && out.player[dummy].edge == MVC_controls_LP);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
    assert(out.sample_index == 1 && !out.player[dummy].held && mvc_training_count(&t) == 2);
    assert(mvc_training_stop(&t) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_STOP);
    assert(mvc_training_play(&t, 1) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_PLAY);
    in.raw[owner] ^= MVC_controls_PAD_RIGHT;
    for (unsigned i = 0; i < 2; ++i) {
        assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
        assert(out.deliver && out.sample_index == i && out.player[player].held == MVC_controls_RIGHT);
        assert(out.player[dummy].held == (i ? 0u : MVC_controls_LP));
    }
    in.raw[owner] ^= MVC_controls_PAD_Z;
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 0, &out) == MVC_TRAINING_OK);
    assert(!out.deliver && t.cursor == 2);
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_WAIT);
    assert(!out.deliver && step.pending && t.cursor == 2);
    practice_heading(&step, &t, &controls, ""); /* the old cursor is not shown */
    token = step.training;
    wrong = controls;
    mvc_controls_step(&wrong, &in, &twice); /* negative: a second step loses Z */
    assert(twice.held[player] == (MVC_controls_HP | MVC_controls_RIGHT) && !twice.pressed[player]);
    assert(step.live.edge == MVC_controls_HP);
    assert(mvc_home_practice_retry(&step, &t, token, &out) == MVC_TRAINING_WAIT);
    assert(!out.deliver && step.pending && t.cursor == 2);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_LOOP);
    {
        mvc_controls_input later = in;
        later.raw[owner] = MVC_controls_PAD_NEUTRAL;
        assert(mvc_home_practice_input(&step, &t, &controls, &later, 1, &out) == MVC_TRAINING_WAIT);
        assert(!out.deliver && !t.cursor && step.live.edge == MVC_controls_HP);
    }
    assert(mvc_home_practice_retry(&step, &t, token - 1u, &out) == MVC_TRAINING_ERR_STALE);
    assert(!out.deliver && step.pending && !t.cursor);
    assert(mvc_home_practice_retry(&step, &t, token, &out) == MVC_TRAINING_OK);
    assert(out.deliver && !step.pending && out.sample_index == 0 && t.cursor == 1);
    assert(out.player[player].held == (MVC_controls_HP | MVC_controls_RIGHT) && out.player[player].edge == MVC_controls_HP);
    assert(out.player[dummy].held == MVC_controls_LP && out.player[dummy].edge == MVC_controls_LP);
    assert(mvc_home_practice_retry(&step, &t, token, &out) == MVC_TRAINING_ERR_STALE);
    assert(!out.deliver && t.cursor == 1);
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
    assert(out.deliver && out.sample_index == 1 && t.cursor == 2);
    assert(out.player[player].held == (MVC_controls_HP | MVC_controls_RIGHT) && !out.player[player].edge);
    assert(!out.player[dummy].held && mvc_training_count(&t) == 2);
    /* A newly pressed UP and an opposing pair cannot become a continuing
     * direction. Stop supersedes an in-flight automatic release. */
    in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_UP;
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_WAIT);
    assert(!step.continuing && step.live.edge == MVC_controls_UP);
    token = step.training;
    assert(mvc_reset_restart(&reset, reset.match_serial) == MVC_reset_OK);
    assert(mvc_reset_complete_teardown(&reset, reset.token) == MVC_reset_OK);
    restart_load(&reset, &manifest, &resident);
    assert(mvc_home_practice_begin(&step, &t, &reset, token, reset.token, 0, 0) == MVC_reset_OK);
    assert(mvc_home_practice_release(&step, &t, &reset, token, reset.token, &controls, &in, 0, 0,
                                     &manifest, &resident) == MVC_reset_WAITING);
    assert(mvc_training_stop(&t) == MVC_TRAINING_OK);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_home_practice_release(&step, &t, &reset, token, reset.token, &controls, &in, 0, 0,
                                     &manifest, &resident) == MVC_reset_STALE);
    assert(mvc_home_practice_retry(&step, &t, token, &out) == MVC_TRAINING_ERR_STALE);
    assert(!out.deliver && reset.phase == MVC_reset_PHASE_RELEASE);
    assert(mvc_home_practice_begin(&step, &t, &reset, t.token, reset.token, 0, 0) == MVC_reset_OK);
    assert(mvc_home_practice_release(&step, &t, &reset, t.token, reset.token, &controls, &in, 0, 0,
                                     &manifest, &resident) == MVC_reset_OK);
    assert(!step.pending && t.mode == MVC_TRAINING_MODE_LIVE);
    assert(mvc_training_play(&t, 1) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_PLAY);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_LEFT ^ MVC_controls_PAD_RIGHT;
    for (unsigned i = 0; i < 2; ++i)
        assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_WAIT);
    assert(!step.continuing && step.pending);
    {
        /* Without the guard a retry under a new token cannot be proven. */
        mvc_reset_session attempt = reset;
        MVC_practice_step before = step;
        assert(mvc_training_restore_complete(&t, t.token, 0) == MVC_TRAINING_OK);
        practice_heading(&step, &t, &controls, ""); /* blocked */
        assert(mvc_training_retry_restore(&t) == MVC_TRAINING_OK);
        assert(mvc_reset_restart(&attempt, attempt.match_serial) == MVC_reset_OK);
        assert(mvc_reset_complete_teardown(&attempt, attempt.token) == MVC_reset_OK);
        restart_load(&attempt, &manifest, &resident);
        assert(mvc_home_practice_begin(&step, &t, &attempt, t.token, attempt.token, 0, 0)
               == MVC_reset_STALE);
        assert(!memcmp(&before, &step, sizeof before));
    }
    assert(mvc_training_stop(&t) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_STOP);
    /* At capacity the recording stays intact. Resume LIVE once using the
     * interrupted input, without granting a loop hold to this transition. */
    assert(mvc_training_control_opponent(&t) == MVC_TRAINING_OK);
    assert(mvc_training_record(&t) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_RECORD);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_RIGHT;
    for (unsigned i = 0; i < MVC_TRAINING_SAMPLE_LIMIT; ++i) {
        assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
        assert(out.deliver && out.sample_index == i && out.player[dummy].held == MVC_controls_RIGHT);
        assert(out.events == (i + 1u == MVC_TRAINING_SAMPLE_LIMIT ? MVC_TRAINING_EVENT_SLOT_FULL : 0u));
        if (i == 8) practice_heading(&step, &t, &controls, "REC 9/511");
        if (i == 9) practice_heading(&step, &t, &controls, "REC 10/511");
        if (i == 98) practice_heading(&step, &t, &controls, "REC 99/511");
        if (i == 99) practice_heading(&step, &t, &controls, "REC 100/511");
        if (i == 509) { /* one short of full is not FULL */
            mvc_training copy;
            memcpy(&copy, &t, sizeof copy);
            assert(mvc_training_stop(&copy) == MVC_TRAINING_OK);
            assert(mvc_training_restore_complete(&copy, copy.token, 1) == MVC_TRAINING_OK);
            practice_heading(&step, &copy, &controls, "SLOT 510/511");
        }
    }
    practice_heading(&step, &t, &controls, "REC 511/511");
    in.raw[owner] ^= MVC_controls_PAD_Z;
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_WAIT);
    assert(!out.deliver && step.pending && t.reason == MVC_TRAINING_REASON_SLOT_FULL);
    token = step.training;
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_SLOT_FULL);
    assert(mvc_home_practice_retry(&step, &t, token, &out) == MVC_TRAINING_OK);
    assert(out.deliver && out.sample_index == MVC_TRAINING_NO_INDEX && !out.player[dummy].held);
    assert(out.player[player].edge == MVC_controls_HP && t.mode == MVC_TRAINING_MODE_LIVE);
    assert(mvc_home_practice_retry(&step, &t, token, &out) == MVC_TRAINING_ERR_STALE);
    assert(!out.deliver && mvc_training_count(&t) == MVC_TRAINING_SAMPLE_LIMIT);
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
    assert(out.deliver && !out.player[player].edge &&
           out.player[player].held == (MVC_controls_RIGHT | MVC_controls_HP));
    practice_heading(&step, &t, &controls, "FULL 511/511");
    practice_heading_full(&step, &t, &controls);

    /* Stop on a recorded Z. The real service neutral must retire both
     * histories so a new Z on the first LIVE update has exactly one edge. */
    assert(mvc_training_control_opponent(&t) == MVC_TRAINING_OK);
    practice_heading(&step, &t, &controls, "FULL 511/511");
    assert(mvc_training_record(&t) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_RECORD);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL ^ MVC_controls_PAD_Z;
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
    assert(out.deliver && out.player[dummy].edge == MVC_controls_HP && !out.player[player].held);
    assert(controls.pad_prev[owner] == MVC_controls_PAD_Z && controls.side_prev[player] == MVC_controls_HP);
    wrong = controls;
    assert(mvc_training_stop(&t) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_STOP);
    assert(t.mode == MVC_TRAINING_MODE_LIVE && mvc_training_count(&t) == 1);
    mvc_controls_step(&wrong, &in, &twice); /* old path skipped the release */
    assert(twice.held[player] == MVC_controls_HP && !twice.pressed[player]);
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
    assert(out.deliver && out.player[player].edge == MVC_controls_HP &&
           out.player[player].held == MVC_controls_HP && !out.player[dummy].held);
    assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
    assert(out.deliver && !out.player[player].edge && out.player[player].held == MVC_controls_HP);
    assert(mvc_training_count(&t) == 1);
    /* Retain the older detached capture control on its own take. */
    assert(mvc_training_control_opponent(&t) == MVC_TRAINING_OK);
    assert(mvc_training_record(&t) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_RECORD);
    practice_pause_capture(&step, &t, &controls);
    assert(mvc_training_stop(&t) == MVC_TRAINING_OK);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_STOP);
    practice_settings(&step, &t, &controls, &reset, &manifest, &resident);
    practice_command(&step, &t, &controls, MVC_TRAINING_MODE_LIVE);
    practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_STOP);
    in.raw[owner] = MVC_controls_PAD_NEUTRAL;
    for (unsigned loop = 0; loop < 2; ++loop) {
        uint8_t mode = (uint8_t)(loop ? MVC_TRAINING_MODE_LOOP : MVC_TRAINING_MODE_ONCE);
        practice_command(&step, &t, &controls, mode);
        practice_restore(&step, &t, &reset, &controls, &manifest, &resident, MVC_TRAINING_REASON_PLAY);
        assert(t.mode == mode && !t.cursor);
        practice_heading(&step, &t, &controls, loop ? "LOOP 0/3" : "PLAY 0/3");
        for (unsigned i = 0; i < 3; ++i) {
            static const char *const progress[2][3] = {
                {"PLAY 1/3", "PLAY 2/3", "SLOT 3/511"}, {"LOOP 1/3", "LOOP 2/3", "LOOP 3/3"}
            };
            assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
            practice_heading(&step, &t, &controls, progress[loop][i]);
            assert(out.deliver && out.sample_index == i && !out.player[player].held);
            assert(out.player[dummy].held == (i ? MVC_controls_LP : 0u));
            assert(out.player[dummy].edge == (i == 1 ? MVC_controls_LP : 0u));
            assert(out.events == (!loop && i == 2 ? MVC_TRAINING_EVENT_PLAYBACK_ENDED : 0u));
        }
        assert(mvc_training_count(&t) == 3);
        if (!loop) {
            assert(t.mode == MVC_TRAINING_MODE_LIVE);
            assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_OK);
            assert(out.deliver && out.sample_index == MVC_TRAINING_NO_INDEX && !out.player[dummy].held);
        } else {
            assert(mvc_home_practice_input(&step, &t, &controls, &in, 1, &out) == MVC_TRAINING_WAIT);
            assert(!out.deliver && step.pending && t.reason == MVC_TRAINING_REASON_LOOP && t.cursor == 3);
        }
    }
}

/* Independent table of the fighter bit for each logical bit. */
static uint16_t fighter_bits(unsigned logical)
{
    static const uint16_t bit[10] = {
        0x0001, 0x0002, 0x0004, 0x0008, 0x0010, 0x0020, 0x0040, 0x0100, 0x0200, 0x0400
    };
    unsigned word = 0;
    for (unsigned i = 0; i < 10; ++i)
        if (logical & (1u << i)) word |= bit[i];
    return (uint16_t)word;
}

static void fighter_is(const MVC_home_fighter *words, unsigned held, unsigned pressed)
{
    assert(words->held == held && words->pressed == pressed);
}

static void fighter_masks(void)
{
    static uint8_t valid[65536];
    const MVC_home_fighter junk = {0xa5a5, 0x5a5a}, chord = {0x0110, 0x0110};
    const mvc_training_sample none = {0xa5a5, 0x5a5a};
    const mvc_training_output idle = {1, 0, MVC_TRAINING_NO_INDEX, {{0, 0}, {0, 0}}};
    MVC_home_fighter words, pair[2];
    mvc_training_sample sample;
    mvc_training_output out;

    /* X+A. Read as logical bits 0110 would be LP+MK, and 0090 is no fighter
     * word at all. Neither direction may skip the conversion. */
    assert(mvc_home_fighter_import(chord, &sample));
    assert(sample.held == 0x0090 && sample.edge == 0x0090);
    words.held = words.pressed = 0x0090;
    assert(!mvc_home_fighter_import(words, &sample));

    /* Every mask with unrelated held and pressed words, on both sides. */
    for (unsigned mask = 0; mask < 1024; ++mask) {
        const unsigned tap = mask ^ 0x03ffu;
        words.held = fighter_bits(mask);
        words.pressed = fighter_bits(tap);
        valid[words.held] = 1;
        assert(mvc_home_fighter_import(words, &sample));
        assert(sample.held == mask && sample.edge == tap);
        for (unsigned side = 0; side < 2; ++side) {
            out = idle;
            out.player[side] = sample;
            out.player[side ^ 1u].held = (uint16_t)tap;
            pair[0] = pair[1] = junk;
            assert(mvc_home_fighter_export(MVC_TRAINING_OK, &out, pair));
            fighter_is(&pair[side], words.held, words.pressed);
            fighter_is(&pair[side ^ 1u], words.pressed, 0);
        }
    }
    /* Every 16-bit word in every position. One bad bit refuses the lot. */
    for (unsigned word = 0; word < 65536u; ++word) {
        for (unsigned at = 0; at < 2; ++at) {
            words = chord;
            if (at) words.pressed = (uint16_t)word;
            else words.held = (uint16_t)word;
            sample = none;
            assert(mvc_home_fighter_import(words, &sample) == valid[word]);
            if (!valid[word]) assert(!memcmp(&sample, &none, sizeof none));
        }
        for (unsigned at = 0; at < 4; ++at) {
            const int good = word < 1024u;
            out = idle;
            if (at & 1u) out.player[at >> 1].edge = (uint16_t)word;
            else out.player[at >> 1].held = (uint16_t)word;
            pair[0] = pair[1] = junk;
            assert(mvc_home_fighter_export(MVC_TRAINING_OK, &out, pair) == good);
            if (!good) {
                fighter_is(&pair[0], junk.held, junk.pressed);
                fighter_is(&pair[1], junk.held, junk.pressed);
            }
        }
    }
}

/* A refusal must leave both sides alone, even with good samples in out. */
static void fighter_export_is(int status, const mvc_training_output *out, int good)
{
    MVC_home_fighter pair[2] = {{0xa5a5, 0x5a5a}, {0x5a5a, 0xa5a5}}, before[2];
    memcpy(before, pair, sizeof before);
    assert(mvc_home_fighter_export((mvc_training_status)status, out, pair) == good);
    if (!good) assert(!memcmp(before, pair, sizeof before));
    else {
        fighter_is(&pair[0], 0x0110, 0);
        fighter_is(&pair[1], 0, 0x0400);
    }
}

static void fighter_rejects(void)
{
    const mvc_training_output live = {1, 0, MVC_TRAINING_NO_INDEX, {{0x0090, 0}, {0, 0x0200}}};
    mvc_training_output out = live;
    MVC_home_fighter zero = {0, 0};
    fighter_export_is(MVC_TRAINING_OK, &live, 1);
    for (int status = MVC_TRAINING_WAIT; status <= MVC_TRAINING_ERR_SEQUENCE + 1; ++status)
        fighter_export_is(status, &live, 0);
    for (unsigned n = 0; n < 256; ++n) {
        out = live;
        out.deliver = (uint8_t)n;
        fighter_export_is(MVC_TRAINING_OK, &out, n == 1);
        out = live;
        out.sample_index = MVC_TRAINING_SAMPLE_LIMIT - 1u;
        out.events = (uint8_t)n;
        fighter_export_is(MVC_TRAINING_OK, &out, n <= 2);
        out.sample_index = MVC_TRAINING_NO_INDEX; /* an event needs its sample */
        fighter_export_is(MVC_TRAINING_OK, &out, !n);
    }
    out = live;
    for (unsigned n = 0; n < 65536u; ++n) {
        out.sample_index = (uint16_t)n;
        fighter_export_is(MVC_TRAINING_OK, &out,
                          n < MVC_TRAINING_SAMPLE_LIMIT || n == MVC_TRAINING_NO_INDEX);
    }
    fighter_export_is(MVC_TRAINING_OK, NULL, 0);
    assert(!mvc_home_fighter_export(MVC_TRAINING_OK, &live, NULL));
    assert(!mvc_home_fighter_import(zero, NULL));
}

/* Fighter words in and out of the actual guarded delivery, without a pad.
 * game is what the simulated fighters last took. */
typedef struct {
    mvc_training t;
    mvc_training_delivery d;
    mvc_training_output out;
    MVC_home_fighter game[2];
    MVC_home_publication last;
    MVC_home_fighter published[2]; /* must always equal game */
    uint32_t serial;
} FighterFixture;

/* A refusal must leave the pair and the publication record alone. */
static void publish_is(MVC_home_publication *last, const mvc_training_delivery *d,
                       uint32_t serial, unsigned epoch, unsigned ready, mvc_training_status status,
                       const mvc_training_output *out, MVC_home_fighter pair[2], int good)
{
    MVC_home_publication old;
    MVC_home_fighter before[2];
    memcpy(&old, last, sizeof old);
    memcpy(before, pair, sizeof before);
    assert(mvc_home_fighter_publish(last, d, serial, (uint16_t)epoch, (uint8_t)ready,
                                    status, out, pair) == good);
    if (good) assert(last->consumption == serial && last->epoch == epoch);
    else assert(!memcmp(&old, last, sizeof old) && !memcmp(before, pair, sizeof before));
}

static mvc_training_status fighter_send(FighterFixture *f, uint32_t serial, uint8_t consumed,
                                        uint16_t held, uint16_t pressed)
{
    const MVC_home_fighter words = {held, pressed};
    MVC_home_fighter before[2];
    mvc_training_sample live;
    mvc_training_status status;
    int done;
    memcpy(before, f->game, sizeof before);
    assert(mvc_home_fighter_import(words, &live));
    status = mvc_training_deliver(&f->t, &f->d, serial, live, consumed, &f->out);
    done = mvc_home_fighter_export(status, &f->out, f->game);
    assert(done == (status == MVC_TRAINING_OK && f->out.deliver));
    if (!done) assert(!memcmp(before, f->game, sizeof before));
    publish_is(&f->last, &f->d, serial, f->t.epoch, 3, status, &f->out, f->published, done);
    publish_is(&f->last, &f->d, serial, f->t.epoch, 3, status, &f->out, f->published, 0);
    assert(!memcmp(f->game, f->published, sizeof f->game));
    return status;
}

/* One update, then a repeat, a skipped and an older identity and a freeze. */
static void fighter_take(FighterFixture *f, uint16_t held, uint16_t pressed,
                         MVC_home_fighter own, MVC_home_fighter other)
{
    const unsigned player = f->t.player;
    assert(fighter_send(f, f->serial, 1, held, pressed) == MVC_TRAINING_OK && f->out.deliver);
    ++f->serial;
    assert(fighter_send(f, f->serial - 1u, 1, 0x077f, 0x077f) == MVC_TRAINING_OK);
    assert(!f->out.deliver && f->out.events == MVC_TRAINING_EVENT_REPEAT);
    assert(fighter_send(f, f->serial + 1u, 1, 0x077f, 0x077f) == MVC_TRAINING_ERR_SEQUENCE);
    assert(fighter_send(f, f->serial - 2u, 1, 0x077f, 0x077f) == MVC_TRAINING_ERR_STALE);
    assert(fighter_send(f, f->serial, 0, 0x077f, 0x077f) == MVC_TRAINING_OK && !f->out.deliver);
    fighter_is(&f->game[player], own.held, own.pressed);
    fighter_is(&f->game[player ^ 1u], other.held, other.pressed);
}

/* Finish a manual restore. Nothing is published before the new binding. */
static void fighter_bind(FighterFixture *f)
{
    assert(fighter_send(f, f->serial, 1, 0x077f, 0x077f) == MVC_TRAINING_WAIT);
    assert(mvc_training_restore_complete(&f->t, f->t.token, 1) == MVC_TRAINING_OK);
    assert(fighter_send(f, f->serial, 1, 0x077f, 0x077f) == MVC_TRAINING_ERR_STALE);
    assert(mvc_training_delivery_begin(&f->d, &f->t, f->serial) == MVC_TRAINING_OK);
}

static void fighter_open(FighterFixture *f, uint8_t player, uint32_t serial)
{
    mvc_training_setup setup = {0};
    memset(f, 0, sizeof *f);
    f->serial = serial;
    for (unsigned i = 0; i < 2; ++i) {
        setup.profile_version[i] = 1;
        setup.facing[i][0] = setup.facing[i][1] = (int8_t)(i ? -1 : 1);
    }
    assert(mvc_training_init(&f->t) == MVC_TRAINING_OK);
    assert(mvc_training_configure(&f->t, &setup, player) == MVC_TRAINING_OK);
    fighter_bind(f);
}

/* Deliver the due serial without publishing it. */
static void publish_due(FighterFixture *f, uint16_t held, uint16_t pressed)
{
    const MVC_home_fighter words = {held, pressed};
    mvc_training_sample live;
    assert(mvc_home_fighter_import(words, &live));
    assert(mvc_training_deliver(&f->t, &f->d, f->serial, live, 1, &f->out) == MVC_TRAINING_OK);
    assert(f->out.deliver && f->d.next == f->serial + 1u);
}

/* Publish the current output, or expect a refusal, with everything in order. */
static void publish_try(FighterFixture *f, int good)
{
    publish_is(&f->last, &f->d, f->serial, f->t.epoch, 3, MVC_TRAINING_OK, &f->out,
               f->published, good);
    memcpy(f->game, f->published, sizeof f->game);
}

static void fighter_publication(uint8_t player)
{
    const unsigned peer = player ^ 1u;
    MVC_home_publication behind;
    MVC_home_fighter pair[2];
    mvc_training_delivery guard;
    mvc_training_output out, old;
    FighterFixture f;
    unsigned epoch;
    fighter_open(&f, player, UINT32_MAX);

    /* Bound, but nothing was delivered yet. */
    f.out.deliver = 1;
    f.out.sample_index = MVC_TRAINING_NO_INDEX;
    publish_try(&f, 0);
    --f.serial;
    publish_try(&f, 0);
    ++f.serial;

    /* An edge-only tap. Spoil one input at a time, then publish it once. */
    publish_due(&f, 0, 0x0110);
    epoch = f.t.epoch;
    for (unsigned ready = 0; ready < 256; ++ready)
        if (ready != 3)
            publish_is(&f.last, &f.d, f.serial, epoch, ready, MVC_TRAINING_OK, &f.out,
                       f.published, 0);
    for (unsigned bit = 0; bit < 32; ++bit) {
        const uint32_t step = UINT32_C(1) << bit;
        publish_is(&f.last, &f.d, f.serial + step, epoch, 3, MVC_TRAINING_OK, &f.out,
                   f.published, 0);
        publish_is(&f.last, &f.d, f.serial - step, epoch, 3, MVC_TRAINING_OK, &f.out,
                   f.published, 0);
    }
    for (unsigned n = 0; n < 65536u; ++n)
        if (n != epoch)
            publish_is(&f.last, &f.d, f.serial, n, 3, MVC_TRAINING_OK, &f.out, f.published, 0);
    for (int status = MVC_TRAINING_WAIT; status <= MVC_TRAINING_ERR_SEQUENCE; ++status)
        publish_is(&f.last, &f.d, f.serial, epoch, 3, (mvc_training_status)status, &f.out,
                   f.published, 0);
    out = f.out;
    out.deliver = 0;
    publish_is(&f.last, &f.d, f.serial, epoch, 3, MVC_TRAINING_OK, &out, f.published, 0);
    for (unsigned side = 0; side < 2; ++side) {
        out = f.out;
        out.player[side].held = MVC_TRAINING_INPUT_MASK + 1u;
        publish_is(&f.last, &f.d, f.serial, epoch, 3, MVC_TRAINING_OK, &out, f.published, 0);
        out = f.out;
        out.player[side].edge = MVC_TRAINING_INPUT_MASK + 1u;
        publish_is(&f.last, &f.d, f.serial, epoch, 3, MVC_TRAINING_OK, &out, f.published, 0);
    }
    memset(&guard, 0, sizeof guard); /* never bound, even if epoch agrees */
    publish_is(&f.last, &guard, UINT32_MAX, 0, 3, MVC_TRAINING_OK, &f.out, f.published, 0);
    publish_is(&f.last, NULL, f.serial, epoch, 3, MVC_TRAINING_OK, &f.out, f.published, 0);
    publish_is(&f.last, &f.d, f.serial, epoch, 3, MVC_TRAINING_OK, NULL, f.published, 0);
    assert(!mvc_home_fighter_publish(NULL, &f.d, f.serial, f.t.epoch, 3, MVC_TRAINING_OK,
                                     &f.out, f.published));
    assert(!mvc_home_fighter_publish(&f.last, &f.d, f.serial, f.t.epoch, 3, MVC_TRAINING_OK,
                                     &f.out, NULL));
    assert(!f.last.epoch);
    publish_try(&f, 1);
    fighter_is(&f.published[player], 0, 0x0110);
    fighter_is(&f.published[peer], 0, 0);
    /* The saved output again. Negative control: the plain export takes it. */
    publish_try(&f, 0);
    assert(mvc_home_fighter_export(MVC_TRAINING_OK, &f.out, pair));
    old = f.out;

    /* The serial wraps to zero. */
    ++f.serial;
    assert(!f.serial);
    publish_try(&f, 0); /* early: the due serial was not delivered */
    publish_due(&f, 0x0001, 0x0001);
    /* Known limit. An old output under the new serial looks correct. */
    behind = f.last;
    memcpy(pair, f.published, sizeof pair);
    publish_is(&behind, &f.d, f.serial, epoch, 3, MVC_TRAINING_OK, &old, pair, 1);
    publish_try(&f, 1);
    fighter_is(&f.published[player], 0x0001, 0x0001);

    /* An unpublished delivery leaves a gap that only a manual restore ends. */
    for (unsigned i = 0; i < 3; ++i) {
        ++f.serial;
        publish_due(&f, 0x0002, 0);
        if (i) publish_try(&f, 0);
    }
    ++f.serial;
    assert(mvc_training_stop(&f.t) == MVC_TRAINING_OK);
    fighter_bind(&f);
    publish_due(&f, 0x0110, 0x0110);
    publish_try(&f, 1);

    /* Stop lands between delivery and publication. That output is void. */
    ++f.serial;
    publish_due(&f, 0x0004, 0x0004);
    assert(mvc_training_stop(&f.t) == MVC_TRAINING_OK);
    publish_try(&f, 0);
    assert(mvc_training_restore_complete(&f.t, f.t.token, 1) == MVC_TRAINING_OK);
    publish_try(&f, 0); /* not bound again yet */
    assert(mvc_training_delivery_begin(&f.d, &f.t, f.serial + 1u) == MVC_TRAINING_OK);
    publish_try(&f, 0); /* bound, but the old serial is not from this epoch */
    fighter_is(&f.published[player], 0x0110, 0x0110);
    ++f.serial;
    publish_due(&f, 0, 0);
    publish_try(&f, 1);

    /* Record X+A, then replay it up to the loop boundary. */
    ++f.serial;
    assert(mvc_training_control_opponent(&f.t) == MVC_TRAINING_OK);
    assert(mvc_training_record(&f.t) == MVC_TRAINING_OK);
    fighter_bind(&f);
    publish_due(&f, 0x0110, 0x0110);
    publish_try(&f, 1);
    fighter_is(&f.published[player], 0, 0);
    fighter_is(&f.published[peer], 0x0110, 0x0110);
    ++f.serial;
    assert(mvc_training_stop(&f.t) == MVC_TRAINING_OK);
    fighter_bind(&f);
    assert(mvc_training_play(&f.t, 1) == MVC_TRAINING_OK);
    fighter_bind(&f);
    publish_due(&f, 0x0001, 0x0001);
    behind = f.last;
    publish_try(&f, 1);
    fighter_is(&f.published[peer], 0x0110, 0x0110);
    old = f.out;
    epoch = f.t.epoch;
    ++f.serial;
    assert(fighter_send(&f, f.serial, 1, 0, 0x0400) == MVC_TRAINING_WAIT);
    assert(f.d.pending && f.t.epoch == epoch);
    /* Had the update before the WAIT not been published, it is too late now.
     * Neither it nor the due serial passes, before or after the restore. */
    memcpy(pair, f.published, sizeof pair);
    for (unsigned restored = 0; restored < 2; ++restored) {
        publish_is(&behind, &f.d, f.serial - 1u, epoch, 3, MVC_TRAINING_OK, &old, pair, 0);
        publish_is(&behind, &f.d, f.serial, epoch, 3, MVC_TRAINING_OK, &old, pair, 0);
        publish_is(&f.last, &f.d, f.serial, epoch, 3, MVC_TRAINING_WAIT, &f.out, f.published, 0);
        if (!restored)
            assert(mvc_training_restore_complete(&f.t, f.t.token, 1) == MVC_TRAINING_OK);
    }
    guard = f.d;
    guard.pending = 0; /* negative control: only the pending sample refused it */
    publish_is(&behind, &guard, f.serial - 1u, epoch, 3, MVC_TRAINING_OK, &old, pair, 1);
    /* The interrupted kick tap follows once, under the serial that waited. */
    publish_due(&f, 0, 0);
    publish_try(&f, 1);
    publish_try(&f, 0);
    fighter_is(&f.published[player], 0, 0x0400);
    fighter_is(&f.published[peer], 0x0110, 0x0110);
}

/* Synthetic order of six reads with the two collisions of MVC1913: read 2
 * shares a field with read 1, read 6 shares a decode with read 5. */
static void fighter_reads(uint8_t player)
{
    static const uint8_t identity[3][6] = {
        {0, 1, 2, 3, 4, 5}, /* one serial per paired consumption */
        {0, 0, 1, 2, 3, 4}, /* field */
        {0, 1, 2, 3, 4, 4}  /* decode */
    };
    for (unsigned kind = 0; kind < 3; ++kind) {
        const unsigned lost = kind == 1 ? 1u : kind == 2 ? 5u : 6u;
        FighterFixture f;
        fighter_open(&f, player, 0);
        for (unsigned i = 0; i < 6; ++i) {
            /* Each read brings its own edge-only tap. */
            assert(fighter_send(&f, identity[kind][i], 1, 0, fighter_bits(1u << i))
                   == MVC_TRAINING_OK);
            assert(f.out.events == (i == lost ? MVC_TRAINING_EVENT_REPEAT : 0u));
            fighter_is(&f.published[player], 0, fighter_bits(1u << (i == lost ? i - 1u : i)));
        }
    }
}

static void fighter_session(uint8_t player)
{
    /* X+A, held, a kick tap beside a direction, an X+A tap alone, all. */
    static const MVC_home_fighter take[] = {
        {0x0110, 0x0110}, {0x0110, 0}, {0x0001, 0x0400}, {0, 0x0110}, {0x077f, 0x077f}
    };
    static const mvc_training_sample stored[] = {
        {0x0090, 0x0090}, {0x0090, 0}, {0x0001, 0x0200}, {0, 0x0090}, {0x03ff, 0x03ff}
    };
    const unsigned count = sizeof take / sizeof take[0];
    const MVC_home_fighter none = {0, 0}, chord = take[0], own = {0x0200, 0x0040};
    FighterFixture f;
    fighter_open(&f, player, UINT32_MAX - 1u);
    for (unsigned opponent = 0; opponent < 2; ++opponent) {
        if (opponent) assert(mvc_training_control_opponent(&f.t) == MVC_TRAINING_OK);
        for (unsigned mask = 0; mask < 1024; ++mask) {
            MVC_home_fighter words;
            words.held = fighter_bits(mask);
            words.pressed = fighter_bits(mask ^ 0x03ffu);
            fighter_take(&f, words.held, words.pressed, opponent ? none : words,
                         opponent ? words : none);
        }
    }
    assert(mvc_training_record(&f.t) == MVC_TRAINING_OK);
    fighter_bind(&f);
    for (unsigned i = 0; i < count; ++i) {
        mvc_training_sample sample;
        fighter_take(&f, take[i].held, take[i].pressed, none, take[i]);
        assert(mvc_training_count(&f.t) == i + 1u);
        assert(mvc_training_get_sample(&f.t, (uint16_t)i, &sample) == MVC_TRAINING_OK);
        assert(sample.held == stored[i].held && sample.edge == stored[i].edge);
    }
    assert(mvc_training_stop(&f.t) == MVC_TRAINING_OK);
    fighter_bind(&f);
    fighter_take(&f, 0x0110, 0x0110, chord, none);

    for (uint8_t loop = 0; loop < 2; ++loop) {
        assert(mvc_training_play(&f.t, loop) == MVC_TRAINING_OK);
        fighter_bind(&f);
        for (unsigned i = 0; i < count; ++i) /* an own tap absent from held */
            fighter_take(&f, own.held, own.pressed, own, take[i]);
        if (!loop) {
            assert(f.t.mode == MVC_TRAINING_MODE_LIVE);
            fighter_take(&f, own.held, own.pressed, own, none);
        }
    }
    /* X+A lands on the loop boundary. Keep it through a failed restore. */
    assert(fighter_send(&f, f.serial, 1, 0x0110, 0x0110) == MVC_TRAINING_WAIT);
    assert(fighter_send(&f, f.serial - 1u, 1, 0, 0) == MVC_TRAINING_WAIT);
    assert(mvc_training_restore_complete(&f.t, f.t.token, 0) == MVC_TRAINING_OK);
    assert(fighter_send(&f, f.serial, 1, 0, 0) == MVC_TRAINING_WAIT);
    assert(mvc_training_retry_restore(&f.t) == MVC_TRAINING_OK);
    assert(fighter_send(&f, f.serial, 1, 0, 0) == MVC_TRAINING_WAIT);
    assert(mvc_training_restore_complete(&f.t, f.t.token, 1) == MVC_TRAINING_OK);
    fighter_take(&f, 0, 0, chord, take[0]);
    fighter_take(&f, 0x0110, 0, take[1], take[1]);
    assert(mvc_training_stop(&f.t) == MVC_TRAINING_OK);
    fighter_bind(&f);
    fighter_take(&f, 0, 0, none, none);
    assert(mvc_training_end(&f.t) == MVC_TRAINING_OK);
    assert(fighter_send(&f, f.serial, 1, 0x0110, 0x0110) == MVC_TRAINING_ERR_STATE);
}

/* The game side of the exactly-once contract. game is what the simulated
 * hook last published for both sides. serial advances only on delivery.
 * Everything before in must survive a refused, repeated or frozen poll. */
typedef struct {
    MVC_practice_step step;
    mvc_training t;
    mvc_training_delivery d;
    mvc_controls_state controls;
    MVC_pause_state pause;
    mvc_reset_session reset;
    mvc_training_sample game[2];
    MVC_home_fighter fighter[2]; /* the same two sides in fighter words */
    MVC_home_publication last;
    MVC_home_fighter published[2]; /* must always equal fighter */
    uint32_t serial;
    uint8_t through_pause;
    mvc_controls_input in;
    MVC_pause_decision decision;
    mvc_training_output out;
    mvc_reset_manifest manifest;
    mvc_reset_residency resident;
} DeliveryFixture;

static void delivery_keys(DeliveryFixture *f, uint16_t keys)
{
    unsigned owner = f->step.owner;
    f->in.raw[owner] = (uint16_t)(MVC_controls_PAD_NEUTRAL ^ keys);
    /* Peer noise must never reach the game. Resume needs it released. */
    f->in.raw[owner ^ 1u] = MVC_controls_PAD_NEUTRAL;
    if (!f->through_pause) f->in.raw[owner ^ 1u] ^= MVC_controls_PAD_C;
}

static mvc_training_status delivery_send(DeliveryFixture *f, uint32_t serial,
                                         uint8_t consumed, uint8_t safe)
{
    mvc_training_status status;
    if (f->through_pause)
        status = mvc_home_practice_pause_deliver(&f->step, &f->t, &f->d, f->t.token, &f->pause,
            &f->controls, &f->in, serial, safe, consumed, 0, &f->decision, &f->out);
    else
        status = mvc_home_practice_deliver(&f->step, &f->t, &f->d, &f->controls, &f->in,
                                           serial, consumed, &f->out);
    if (f->out.deliver) {
        assert(status == MVC_TRAINING_OK && consumed && serial == f->serial);
        assert(!(f->out.events & MVC_TRAINING_EVENT_REPEAT));
        memcpy(f->game, f->out.player, sizeof f->game);
        ++f->serial;
    }
    /* Only a delivery may change the fighter words, always on both sides. */
    assert(mvc_home_fighter_export(status, &f->out, f->fighter) == f->out.deliver);
    for (unsigned side = 0; side < 2; ++side)
        fighter_is(&f->fighter[side], fighter_bits(f->game[side].held),
                   fighter_bits(f->game[side].edge));
    /* One CPU writer still active holds both sides. Then publish just once. */
    for (unsigned ready = 0; ready < 3; ++ready)
        publish_is(&f->last, &f->d, serial, f->t.epoch, ready, status, &f->out, f->published, 0);
    publish_is(&f->last, &f->d, serial, f->t.epoch, 3, status, &f->out, f->published,
               f->out.deliver);
    publish_is(&f->last, &f->d, serial, f->t.epoch, 3, status, &f->out, f->published, 0);
    assert(!memcmp(f->fighter, f->published, sizeof f->fighter));
    return status;
}

/* Poll with a different pad, including Start, at a safe boundary. */
static void delivery_refused(DeliveryFixture *f, uint32_t serial, uint8_t consumed,
                             mvc_training_status expected, uint8_t events)
{
    DeliveryFixture before;
    unsigned owner = f->step.owner;
    uint16_t raw = f->in.raw[owner];
    memcpy(&before, f, sizeof before);
    f->in.raw[owner] ^= MVC_controls_PAD_START | MVC_controls_PAD_Y;
    assert(delivery_send(f, serial, consumed, 1) == expected);
    assert(!f->out.deliver && f->out.events == events);
    assert(!memcmp(&before, f, offsetof(DeliveryFixture, in)));
    f->in.raw[owner] = raw;
}

/* One consumed update, then a repeat of it and a freeze poll. */
static void delivery_take(DeliveryFixture *f, uint16_t keys, uint8_t safe,
    uint16_t own, uint16_t own_edge, uint16_t other, uint16_t other_edge)
{
    unsigned player = f->step.player;
    delivery_keys(f, keys);
    assert(delivery_send(f, f->serial, 1, safe) == MVC_TRAINING_OK && f->out.deliver);
    assert(f->game[player].held == own && f->game[player].edge == own_edge);
    assert(f->game[player ^ 1u].held == other && f->game[player ^ 1u].edge == other_edge);
    assert(f->d.next == f->serial && !f->d.pending && !f->step.pending);
    delivery_refused(f, f->serial - 1u, 1, MVC_TRAINING_OK, MVC_TRAINING_EVENT_REPEAT);
    delivery_refused(f, f->serial, 0, MVC_TRAINING_OK, 0);
}

static mvc_training_status delivery_bind(DeliveryFixture *f)
{
    return mvc_home_practice_delivery_begin(&f->step, &f->t, &f->d, &f->controls, f->serial);
}

static void delivery_restore(DeliveryFixture *f, uint8_t reason)
{
    int automatic = f->d.epoch == f->t.epoch;
    delivery_refused(f, f->serial, 1, MVC_TRAINING_WAIT, 0);
    assert(delivery_bind(f) == MVC_TRAINING_WAIT);
    practice_restore(&f->step, &f->t, &f->reset, &f->controls, &f->manifest, &f->resident, reason);
    if (automatic) {
        /* The interrupted serial is still due and nothing else is accepted. */
        assert(f->step.pending && f->d.pending && f->d.next == f->serial);
        assert(delivery_bind(f) == MVC_TRAINING_ERR_STATE);
        delivery_refused(f, f->serial - 1u, 1, MVC_TRAINING_OK, MVC_TRAINING_EVENT_REPEAT);
        delivery_refused(f, f->serial, 0, MVC_TRAINING_WAIT, 0);
    } else {
        delivery_refused(f, f->serial, 1, MVC_TRAINING_ERR_STALE, 0); /* old epoch */
        assert(delivery_bind(f) == MVC_TRAINING_OK);
        assert(delivery_bind(f) == MVC_TRAINING_ERR_STATE);
        assert(!f->step.pending && !f->d.pending);
        delivery_refused(f, f->serial - 1u, 1, MVC_TRAINING_ERR_STALE, 0);
    }
    delivery_refused(f, f->serial + 1u, 1, MVC_TRAINING_ERR_SEQUENCE, 0);
    delivery_refused(f, f->serial - 2u, 1, MVC_TRAINING_ERR_STALE, 0);
}

/* Reach the loop or slot boundary. The guard alone keeps the sample. */
static void delivery_wait(DeliveryFixture *f, uint16_t keys, uint8_t safe,
                          uint16_t held, uint16_t edge)
{
    delivery_keys(f, keys);
    assert(delivery_send(f, f->serial, 1, safe) == MVC_TRAINING_WAIT && !f->out.deliver);
    assert(f->step.pending && f->d.pending && f->d.next == f->serial);
    assert(f->d.live.held == held && f->d.live.edge == edge);
    assert(mvc_home_practice_retry(&f->step, &f->t, f->step.training, &f->out)
           == MVC_TRAINING_ERR_STALE && !f->out.deliver);
}

static void delivery_menu_back(DeliveryFixture *f)
{
    MVC_practice_menu menu = {0};
    assert(f->pause.screen == MVC_PAUSE_SCREEN_MENU);
    /* The due serial cannot be played from the menu. A late repeat is harmless. */
    delivery_refused(f, f->serial, 1, MVC_TRAINING_ERR_STATE, 0);
    delivery_refused(f, f->serial - 1u, 1, MVC_TRAINING_OK, MVC_TRAINING_EVENT_REPEAT);
    delivery_keys(f, MVC_controls_PAD_B);
    assert(mvc_home_practice_menu_poll(&menu, &f->t, &f->step, &f->pause, &f->controls, &f->in,
                                       1, &f->decision) == MVC_PAUSE_OK);
    assert(f->pause.screen == MVC_PAUSE_SCREEN_RELEASE);
}

static void delivery_play(DeliveryFixture *f)
{
    assert(mvc_training_play(&f->t, 1) == MVC_TRAINING_OK);
    delivery_restore(f, MVC_TRAINING_REASON_PLAY);
}

static void delivery_stop(DeliveryFixture *f)
{
    assert(mvc_training_stop(&f->t) == MVC_TRAINING_OK);
    delivery_restore(f, MVC_TRAINING_REASON_STOP);
}

/* Failed automatic restores. These never poll gameplay on their own, so
 * practice_begin alone has to recognize the retry. */
static void delivery_reload(DeliveryFixture *f)
{
    assert(mvc_reset_restart(&f->reset, f->reset.match_serial) == MVC_reset_OK);
    assert(mvc_reset_complete_teardown(&f->reset, f->reset.token) == MVC_reset_OK);
    restart_load(&f->reset, &f->manifest, &f->resident);
}

static mvc_reset_result delivery_admit(DeliveryFixture *f, uint32_t token, uint32_t queued)
{
    return mvc_home_practice_begin(&f->step, &f->t, &f->reset, token, f->reset.token, queued, 0);
}

static mvc_reset_result delivery_release(DeliveryFixture *f, uint32_t token, uint16_t keys)
{
    delivery_keys(f, keys);
    return mvc_home_practice_release(&f->step, &f->t, &f->reset, token, f->reset.token,
        &f->controls, &f->in, 0, 0, &f->manifest, &f->resident);
}

static void delivery_fail(DeliveryFixture *f)
{
    MVC_practice_step before = f->step;
    uint32_t old = f->t.token;
    assert(mvc_training_restore_complete(&f->t, old, 0) == MVC_TRAINING_OK);
    assert(delivery_admit(f, old, 0) == MVC_reset_STALE); /* blocked */
    assert(mvc_training_retry_restore(&f->t) == MVC_TRAINING_OK && f->t.token != old);
    assert(delivery_admit(f, old, 0) == MVC_reset_STALE);
    /* The release token is unchanged, but the new attempt was not admitted. */
    assert(delivery_release(f, f->t.token, 0) == MVC_reset_STALE);
    assert(!memcmp(&before, &f->step, sizeof before));
}

/* Admit the current attempt, drain, lose one resource, then release it with
 * the given keys still down. */
static void delivery_finish(DeliveryFixture *f, uint16_t keys)
{
    uint32_t token = f->t.token;
    mvc_controls_state before = f->controls;
    assert(delivery_admit(f, token, 1) == MVC_reset_OK);
    assert(delivery_admit(f, token, 1) == MVC_reset_BAD_PHASE);
    assert(f->step.training == token && f->step.remaining == 1);
    assert(delivery_release(f, token - 1u, keys) == MVC_reset_STALE);
    assert(delivery_release(f, token, keys) == MVC_reset_WAITING && !f->step.remaining);
    assert(delivery_release(f, token, (uint16_t)(keys | MVC_controls_PAD_Z)) == MVC_reset_WAITING);
    if (!keys) /* a direction let go during the restore is a new press */
        assert(delivery_release(f, token, MVC_controls_PAD_RIGHT) == MVC_reset_WAITING);
    --f->resident.count;
    assert(delivery_release(f, token, keys) == MVC_reset_RESOURCES_MISSING);
    ++f->resident.count;
    restart_load(&f->reset, &f->manifest, &f->resident);
    assert(delivery_admit(f, token, 0) == MVC_reset_OK);
    assert(delivery_release(f, token, keys) == MVC_reset_OK);
    assert(f->reset.phase == MVC_reset_PHASE_PLAY && !f->step.release);
    assert(f->step.pending && f->d.pending && !memcmp(&before, &f->controls, sizeof before));
}

static void delivery_failed_loop(DeliveryFixture *f)
{
    const uint16_t lp = MVC_controls_LP, hp = MVC_controls_HP, right = MVC_controls_RIGHT;
    const uint16_t pad_right = MVC_controls_PAD_RIGHT;
    const uint16_t pad_right_z = MVC_controls_PAD_RIGHT | MVC_controls_PAD_Z;
    const mvc_training_setup setup = f->t.setup;
    MVC_practice_step old_step = f->step, foreign;
    mvc_training_delivery old_guard = f->d, guard;
    uint8_t owner = f->step.owner;
    delivery_play(f);
    delivery_take(f, pad_right, 1, right, right, lp, lp);
    delivery_take(f, pad_right, 1, right, 0, (uint16_t)(lp | hp), hp);
    delivery_take(f, pad_right, 1, right, 0, 0, 0);
    for (unsigned polled = 0; polled < 2; ++polled) {
        delivery_wait(f, pad_right_z, 1, (uint16_t)(right | hp), hp);
        old_step = f->step;
        old_guard = f->d;
        delivery_reload(f);
        assert(delivery_admit(f, f->t.token, 1) == MVC_reset_OK);
        delivery_fail(f);
        delivery_fail(f);
        if (polled) {
            /* The optional poll must neither admit the attempt nor block it. */
            delivery_keys(f, 0);
            assert(delivery_send(f, f->serial, 1, 1) == MVC_TRAINING_WAIT && !f->out.deliver);
            assert(f->step.training == f->t.token && !f->step.release);
            assert(delivery_release(f, f->t.token, 0) == MVC_reset_STALE);
        }
        /* Keep the direction down, then let the whole pad go. */
        delivery_finish(f, (uint16_t)(polled ? 0u : pad_right));
        assert(delivery_bind(f) == MVC_TRAINING_ERR_STATE && !f->t.cursor);
        delivery_take(f, 0, 1, (uint16_t)(right | hp), hp, lp, lp);
        delivery_take(f, pad_right_z, 1, (uint16_t)(right | hp), 0, (uint16_t)(lp | hp), hp);
        delivery_take(f, pad_right, 1, right, 0, 0, 0);
    }
    delivery_stop(f);

    /* A new session with the same setup, team and controller. Only the epoch
     * tells its loop retry from the one interrupted in the old session. */
    assert(mvc_training_end(&f->t) == MVC_TRAINING_OK);
    assert(mvc_reset_request_exit(&f->reset, f->reset.token) == MVC_reset_OK);
    assert(mvc_reset_complete_exit(&f->reset, f->reset.token) == MVC_reset_OK);
    assert(mvc_training_configure(&f->t, &setup, f->step.player) == MVC_TRAINING_OK);
    assert(mvc_home_practice_bind(&f->step, &f->t, &f->controls, owner) == MVC_TRAINING_OK);
    delivery_restore(f, MVC_TRAINING_REASON_CONFIGURE);
    assert(mvc_training_control_opponent(&f->t) == MVC_TRAINING_OK);
    assert(mvc_training_record(&f->t) == MVC_TRAINING_OK);
    delivery_restore(f, MVC_TRAINING_REASON_RECORD);
    delivery_take(f, MVC_controls_PAD_X, 1, 0, 0, lp, lp);
    delivery_stop(f);
    delivery_play(f);
    delivery_take(f, pad_right, 1, right, right, lp, lp);
    delivery_wait(f, pad_right_z, 1, (uint16_t)(right | hp), hp);
    delivery_reload(f);
    delivery_fail(f);
    foreign = old_step;
    assert(mvc_home_practice_begin(&foreign, &f->t, &f->reset, f->t.token, f->reset.token, 0, 0)
           == MVC_reset_STALE);
    assert(!memcmp(&foreign, &old_step, sizeof foreign));
    foreign.live.held = f->t.epoch; /* negative control: nothing else refuses it */
    assert(mvc_home_practice_begin(&foreign, &f->t, &f->reset, f->t.token, f->reset.token, 0, 0)
           == MVC_reset_OK);
    foreign = f->step; /* a step from a later request than the one in t */
    foreign.training = f->t.token + 1u;
    assert(mvc_home_practice_begin(&foreign, &f->t, &f->reset, f->t.token, f->reset.token, 0, 0)
           == MVC_reset_STALE);
    delivery_finish(f, pad_right);
    guard = f->d;
    f->d = old_guard;
    assert(delivery_send(f, old_guard.next, 1, 1) == MVC_TRAINING_ERR_STALE && !f->out.deliver);
    f->d = guard;
    delivery_take(f, 0, 1, (uint16_t)(right | hp), hp, lp, lp);
    delivery_stop(f);
}

/* The current attempt is admitted and drained. The fixture's ART resource
 * (kind ART, id 2, version 3) stands for the required partner art. Two
 * versions of it must hold the release without using up the attempt. */
static void delivery_conflict(DeliveryFixture *f, uint16_t keys)
{
    static const mvc_reset_resource live[3][4] = {
        {{1, 2, MVC_reset_RESOURCE_LOGIC}, {2, 3, MVC_reset_RESOURCE_ART},
         {3, 4, MVC_reset_RESOURCE_AUDIO}, {2, 9, MVC_reset_RESOURCE_ART}},
        {{2, 9, MVC_reset_RESOURCE_ART}, {1, 2, MVC_reset_RESOURCE_LOGIC},
         {2, 3, MVC_reset_RESOURCE_ART}, {3, 4, MVC_reset_RESOURCE_AUDIO}},
        {{1, 2, MVC_reset_RESOURCE_LOGIC}, {2, 3, MVC_reset_RESOURCE_ART},
         {3, 4, MVC_reset_RESOURCE_AUDIO}, {2, 3, MVC_reset_RESOURCE_ART}}
    };
    const mvc_reset_residency original = f->resident;
    const uint32_t token = f->t.token, match = f->reset.match_serial;
    DeliveryFixture before;
    mvc_reset_intent intent;
    assert(f->reset.phase == MVC_reset_PHASE_RELEASE && !f->step.remaining);
    f->resident.count = 4;
    for (unsigned i = 0; i < 4; ++i) { /* each order twice on one attempt */
        f->resident.resources = live[i & 1u];
        memcpy(&before, f, sizeof before);
        assert(delivery_release(f, token, keys) == MVC_reset_BAD_MANIFEST);
        /* Service input still counts. Only a direction let go may change. */
        if (!keys) before.step.continuing = 0;
        assert(!memcmp(&before, f, offsetof(DeliveryFixture, in)));
        assert(mvc_reset_get_intent(&f->reset, &intent) == MVC_reset_OK);
        assert(intent.kind == MVC_reset_INTENT_HOLD_FOR_RELEASE && !intent.gameplay_enabled);
        assert(intent.match_serial == match);
        /* Neither side gets words, so the hook has nothing to publish. */
        delivery_refused(f, f->serial, 1, MVC_TRAINING_WAIT, 0);
        for (unsigned side = 0; side < 2; ++side)
            assert(!f->out.player[side].held && !f->out.player[side].edge);
        delivery_refused(f, f->serial, 0, MVC_TRAINING_WAIT, 0);
        assert(delivery_bind(f) == MVC_TRAINING_WAIT);
        assert(delivery_admit(f, token, 0) == MVC_reset_BAD_PHASE); /* still admitted */
        assert(delivery_release(f, token, (uint16_t)(keys | MVC_controls_PAD_Z))
               == MVC_reset_WAITING);
        assert(!memcmp(&before, f, offsetof(DeliveryFixture, in)));
    }
    /* Correct the report only. No reload, new token or second begin. */
    f->resident.resources = live[2];
    if (!keys) /* a direction let go under the conflict stays revoked */
        assert(delivery_release(f, token, MVC_controls_PAD_RIGHT) == MVC_reset_WAITING);
    assert(!memcmp(&before, f, offsetof(DeliveryFixture, in)));
    assert(delivery_release(f, token, keys) == MVC_reset_OK);
    assert(f->reset.phase == MVC_reset_PHASE_PLAY && f->reset.match_serial == match + 1u);
    assert(f->t.mode == f->t.next_mode && f->t.token == token && !f->step.release);
    memcpy(&before, f, sizeof before);
    assert(delivery_release(f, token, keys) == MVC_reset_STALE);
    assert(!memcmp(&before, f, offsetof(DeliveryFixture, in)));
    f->resident = original;
}

/* Starts and ends in LIVE with a take of one LP sample. */
static void delivery_versions(DeliveryFixture *f)
{
    const uint16_t lp = MVC_controls_LP, hp = MVC_controls_HP, right = MVC_controls_RIGHT;
    const uint16_t pad_right = MVC_controls_PAD_RIGHT;
    assert(f->t.mode == MVC_TRAINING_MODE_LIVE && mvc_training_count(&f->t) == 1);
    /* Manual Stop, then manual Play. Z is down at both requests and in the
     * queued sample. A fresh Z after Stop must still make one edge. */
    for (unsigned play = 0; play < 2; ++play) {
        delivery_take(f, MVC_controls_PAD_Z, 1, hp, hp, 0, 0);
        assert((play ? mvc_training_play(&f->t, 1) : mvc_training_stop(&f->t))
               == MVC_TRAINING_OK);
        delivery_reload(f);
        assert(delivery_admit(f, f->t.token, 1) == MVC_reset_OK);
        assert(delivery_release(f, f->t.token, MVC_controls_PAD_Z) == MVC_reset_WAITING);
        delivery_conflict(f, 0);
        assert(!f->step.pending && delivery_bind(f) == MVC_TRAINING_OK);
    }
    assert(f->t.mode == MVC_TRAINING_MODE_LOOP && !f->t.cursor);
    delivery_take(f, pad_right, 1, right, right, lp, lp);
    /* Pending loop. Keep right down through the conflict, then let it go. */
    for (unsigned revoked = 0; revoked < 2; ++revoked) {
        const uint16_t button = (uint16_t)(revoked ? MVC_controls_PAD_X : MVC_controls_PAD_Z);
        const uint16_t hit = (uint16_t)(revoked ? lp : hp);
        delivery_wait(f, (uint16_t)(pad_right | button), 1, (uint16_t)(right | hit), hit);
        assert(f->t.reason == MVC_TRAINING_REASON_LOOP && f->step.continuing == right);
        delivery_reload(f);
        assert(delivery_admit(f, f->t.token, 1) == MVC_reset_OK);
        assert(delivery_release(f, f->t.token, pad_right) == MVC_reset_WAITING);
        assert(f->step.continuing == right);
        delivery_conflict(f, (uint16_t)(revoked ? 0u : pad_right));
        assert(f->step.pending && f->d.pending && !f->t.cursor);
        assert(f->step.continuing == (revoked ? 0u : right));
        assert(delivery_bind(f) == MVC_TRAINING_ERR_STATE);
        /* The interrupted press and the first recorded sample, once each. */
        delivery_take(f, 0, 1, (uint16_t)(right | hit), hit, lp, lp);
        assert(f->t.cursor == 1);
    }
    delivery_stop(f);
}

/* The current attempt is admitted and drained. The manifest lists logic, art
 * and audio for the partner on side 0, then for side 1. Lose the art of one
 * side, then of the other. Each partial report repeats the art that is there,
 * so its length is right and the two together would cover the manifest. */
static void delivery_split_art(DeliveryFixture *f, unsigned absent, uint16_t keys)
{
    const mvc_reset_residency whole = f->resident;
    const uint32_t token = f->t.token, match = f->reset.match_serial;
    mvc_reset_resource partial[2][6];
    DeliveryFixture start, before;
    mvc_reset_intent intent;
    assert(f->reset.phase == MVC_reset_PHASE_RELEASE && !f->step.remaining);
    assert(whole.count == 6 && f->manifest.required_count == 6);
    for (unsigned side = 0; side < 2; ++side) {
        memcpy(partial[side], whole.resources, sizeof partial[side]);
        partial[side][3u * side + 1u] = whole.resources[3u * (side ^ 1u) + 1u];
    }
    memcpy(&start, f, sizeof start);
    for (unsigned pass = 0; pass < 2; ++pass) {
        const unsigned lost = absent ^ pass;
        const uint16_t old = f->reset.token;
        f->resident.resources = partial[lost];
        memcpy(&before, f, sizeof before);
        assert(delivery_release(f, token, keys) == MVC_reset_RESOURCES_MISSING);
        /* Only the reset token moves. The same training request stays open. */
        assert(f->reset.phase == MVC_reset_PHASE_LOAD && f->reset.token != old);
        before.reset.phase = f->reset.phase;
        before.reset.token = f->reset.token;
        if (!keys) before.step.continuing = 0;
        assert(!memcmp(&before, f, offsetof(DeliveryFixture, in)));
        assert(mvc_reset_get_intent(&f->reset, &intent) == MVC_reset_OK);
        assert(intent.kind == MVC_reset_INTENT_LOAD && !intent.gameplay_enabled);
        assert(intent.match_serial == match);
        delivery_refused(f, f->serial, 1, MVC_TRAINING_WAIT, 0);
        for (unsigned side = 0; side < 2; ++side)
            assert(!f->out.player[side].held && !f->out.player[side].edge);
        delivery_refused(f, f->serial, 0, MVC_TRAINING_WAIT, 0);
        assert(delivery_bind(f) == MVC_TRAINING_WAIT);
        /* Alternate the hole, starting with a swap on the very next sample. */
        for (unsigned i = 0; i < 4; ++i) {
            const unsigned hole = lost ^ 1u ^ (i & 1u);
            mvc_reset_plan_result plan;
            uint8_t retained[6];
            f->resident.resources = partial[hole];
            assert(mvc_reset_service_load(&f->reset, f->reset.token, &f->manifest, &f->resident,
                retained, sizeof retained, &plan) == MVC_reset_RESOURCES_MISSING);
            assert(plan.retained == 5 && plan.missing == 1);
            for (unsigned item = 0; item < 6; ++item)
                assert(retained[item] == (item != 3u * hole + 1u));
            assert(delivery_release(f, token, keys) == MVC_reset_BAD_PHASE);
            assert(delivery_admit(f, token, 0) == MVC_reset_BAD_PHASE);
        }
        /* Even a complete report cannot revive the old release token. */
        f->resident = whole;
        {
            mvc_reset_plan_result plan;
            assert(mvc_reset_service_load(&f->reset, old, &f->manifest, &f->resident, NULL, 0,
                                          &plan) == MVC_reset_STALE);
        }
        assert(mvc_home_practice_release(&f->step, &f->t, &f->reset, token, old, &f->controls,
            &f->in, 0, 0, &f->manifest, &f->resident) == MVC_reset_STALE);
        assert(!memcmp(&before, f, offsetof(DeliveryFixture, in)));
        /* Reload, then admit the new release token with the same training token. */
        restart_load(&f->reset, &f->manifest, &f->resident);
        assert(f->reset.token != old);
        assert(delivery_release(f, token, keys) == MVC_reset_STALE); /* not admitted */
        assert(delivery_admit(f, token, 1) == MVC_reset_OK);
        assert(delivery_admit(f, token, 1) == MVC_reset_BAD_PHASE);
        assert(delivery_release(f, token, (uint16_t)(keys | MVC_controls_PAD_Z))
               == MVC_reset_WAITING && !f->step.remaining);
    }
    if (!keys) /* a direction let go during a miss stays revoked */
        assert(delivery_release(f, token, MVC_controls_PAD_RIGHT) == MVC_reset_WAITING);
    /* Two misses later the take, guard, pads, serial and game words are intact. */
    assert(f->step.pending == start.step.pending && f->reset.match_serial == match);
    memcpy(&start.step, &f->step, sizeof start.step);
    memcpy(&start.reset, &f->reset, sizeof start.reset);
    assert(!memcmp(&start, f, offsetof(DeliveryFixture, in)));
    assert(delivery_release(f, token, keys) == MVC_reset_OK);
    assert(f->reset.phase == MVC_reset_PHASE_PLAY && f->reset.match_serial == match + 1u);
    assert(f->t.mode == f->t.next_mode && f->t.token == token && !f->step.release);
    memcpy(&before, f, sizeof before);
    assert(delivery_release(f, token, keys) == MVC_reset_STALE);
    assert(!memcmp(&before, f, offsetof(DeliveryFixture, in)));
}

/* Starts and ends in LIVE. Put partner code 0x20 on each side in turn. Codes
 * and resource keys are synthetic, with a different art key for each side. */
static void delivery_partners(DeliveryFixture *f)
{
    static const mvc_reset_resource assets[2][6] = {
        {{0x120, 1, MVC_reset_RESOURCE_LOGIC}, {0x120, 2, MVC_reset_RESOURCE_ART},
         {0x120, 3, MVC_reset_RESOURCE_AUDIO}, {0x224, 1, MVC_reset_RESOURCE_LOGIC},
         {0x224, 2, MVC_reset_RESOURCE_ART}, {0x224, 3, MVC_reset_RESOURCE_AUDIO}},
        {{0x124, 1, MVC_reset_RESOURCE_LOGIC}, {0x124, 2, MVC_reset_RESOURCE_ART},
         {0x124, 3, MVC_reset_RESOURCE_AUDIO}, {0x220, 1, MVC_reset_RESOURCE_LOGIC},
         {0x220, 2, MVC_reset_RESOURCE_ART}, {0x220, 3, MVC_reset_RESOURCE_AUDIO}}
    };
    const uint16_t versions[2] = {2, 3};
    const uint16_t lp = MVC_controls_LP, hp = MVC_controls_HP, right = MVC_controls_RIGHT;
    const uint16_t pad_right = MVC_controls_PAD_RIGHT, pad_z = MVC_controls_PAD_Z;
    const uint8_t owner = f->step.owner, player = f->step.player;
    for (unsigned side = 0; side < 2; ++side) {
        mvc_training_setup setup;
        assert(mvc_training_end(&f->t) == MVC_TRAINING_OK);
        assert(mvc_reset_request_exit(&f->reset, f->reset.token) == MVC_reset_OK);
        assert(mvc_reset_complete_exit(&f->reset, f->reset.token) == MVC_reset_OK);
        f->manifest.setup.partners[side] = 0x20;
        f->manifest.setup.partners[side ^ 1u] = 0x24;
        f->manifest.required = f->resident.resources = assets[side];
        f->manifest.required_count = f->resident.count = 6;
        assert(mvc_home_practice(&f->manifest.setup, f->manifest.build_id, 17, versions, &setup));
        assert(setup.partner[side] == 0x20 && setup.partner[side ^ 1u] == 0x24);
        assert(mvc_training_configure(&f->t, &setup, player) == MVC_TRAINING_OK);
        assert(mvc_home_practice_bind(&f->step, &f->t, &f->controls, owner) == MVC_TRAINING_OK);
        delivery_restore(f, MVC_TRAINING_REASON_CONFIGURE);
        assert(mvc_training_control_opponent(&f->t) == MVC_TRAINING_OK);
        assert(mvc_training_record(&f->t) == MVC_TRAINING_OK);
        delivery_restore(f, MVC_TRAINING_REASON_RECORD);
        delivery_take(f, MVC_controls_PAD_X, 1, 0, 0, lp, lp);
        delivery_stop(f);
        for (unsigned absent = 0; absent < 2; ++absent) {
            /* Manual Stop, then Play, with Z down at the request and queued. */
            for (unsigned play = 0; play < 2; ++play) {
                delivery_take(f, pad_z, 1, hp, hp, 0, 0);
                assert((play ? mvc_training_play(&f->t, 1) : mvc_training_stop(&f->t))
                       == MVC_TRAINING_OK);
                delivery_reload(f);
                assert(delivery_admit(f, f->t.token, 1) == MVC_reset_OK);
                assert(delivery_release(f, f->t.token, pad_z) == MVC_reset_WAITING);
                delivery_split_art(f, absent, 0);
                assert(!f->step.pending && delivery_bind(f) == MVC_TRAINING_OK);
            }
            /* A fresh Z beside the first recorded sample, which is still due. */
            assert(f->t.mode == MVC_TRAINING_MODE_LOOP && !f->t.cursor);
            delivery_take(f, (uint16_t)(pad_right | pad_z), 1,
                          (uint16_t)(right | hp), (uint16_t)(right | hp), lp, lp);
            /* Automatic loop. Keep right down through the misses, then let go. */
            for (unsigned revoked = 0; revoked < 2; ++revoked) {
                const uint16_t button = (uint16_t)(revoked ? pad_z : MVC_controls_PAD_X);
                const uint16_t hit = (uint16_t)(revoked ? hp : lp);
                delivery_wait(f, (uint16_t)(pad_right | button), 1, (uint16_t)(right | hit), hit);
                assert(f->t.reason == MVC_TRAINING_REASON_LOOP && f->step.continuing == right);
                delivery_reload(f);
                assert(delivery_admit(f, f->t.token, 1) == MVC_reset_OK);
                assert(delivery_release(f, f->t.token, pad_right) == MVC_reset_WAITING);
                delivery_split_art(f, absent, (uint16_t)(revoked ? 0u : pad_right));
                assert(f->step.pending && f->d.pending && !f->t.cursor);
                assert(f->step.continuing == (revoked ? 0u : right));
                assert(delivery_bind(f) == MVC_TRAINING_ERR_STATE);
                /* The interrupted press and the first recorded sample, once each. */
                delivery_take(f, 0, 1, (uint16_t)(right | hit), hit, lp, lp);
                assert(f->t.cursor == 1 && mvc_training_count(&f->t) == 1);
            }
            delivery_stop(f);
        }
        delivery_take(f, pad_z, 1, hp, hp, 0, 0);
    }
}

/* The take is LP, LP with fresh HP, then release. */
static void delivery_pause(DeliveryFixture *f)
{
    const uint16_t lp = MVC_controls_LP, hp = MVC_controls_HP, right = MVC_controls_RIGHT;
    const uint16_t start = MVC_controls_PAD_START;
    delivery_play(f);
    assert(mvc_home_practice_pause_deliver(&f->step, &f->t, &f->d, f->t.token - 1u, &f->pause,
        &f->controls, &f->in, f->serial, 1, 1, 0, &f->decision, &f->out) == MVC_TRAINING_ERR_STALE);
    delivery_take(f, MVC_controls_PAD_X, 1, lp, lp, lp, lp);
    /* Unsafe Start repeats the last words. Repeating that serial at a safe
     * boundary (inside take) must not freeze the game. */
    delivery_take(f, (uint16_t)(start | MVC_controls_PAD_Z), 0, lp, 0, (uint16_t)(lp | hp), hp);
    assert(f->pause.screen == MVC_PAUSE_SCREEN_PENDING);
    assert(delivery_send(f, f->serial, 1, 1) == MVC_TRAINING_OK && !f->out.deliver);
    assert(f->decision.intent == MVC_PAUSE_INTENT_FREEZE);
    delivery_menu_back(f);
    delivery_keys(f, MVC_controls_PAD_A);
    assert(delivery_send(f, f->serial, 1, 1) == MVC_TRAINING_OK && !f->out.deliver);
    delivery_keys(f, 0);
    assert(delivery_send(f, f->serial, 1, 0) == MVC_TRAINING_OK && !f->out.deliver);
    assert(f->pause.screen == MVC_PAUSE_SCREEN_RELEASE && f->t.cursor == 2);
    delivery_take(f, 0, 1, 0, 0, 0, 0); /* Resume */
    assert(f->pause.screen == MVC_PAUSE_SCREEN_GAME && f->t.cursor == 3);
    delivery_stop(f);

    /* Pause requested on the loop boundary survives the restore. */
    delivery_play(f);
    delivery_take(f, MVC_controls_PAD_RIGHT, 1, right, right, lp, lp);
    delivery_take(f, MVC_controls_PAD_RIGHT, 1, right, 0, (uint16_t)(lp | hp), hp);
    delivery_take(f, MVC_controls_PAD_RIGHT, 1, right, 0, 0, 0);
    delivery_wait(f, (uint16_t)(start | MVC_controls_PAD_RIGHT), 0, right, 0);
    delivery_restore(f, MVC_TRAINING_REASON_LOOP);
    delivery_take(f, 0, 1, right, 0, lp, lp); /* the retry, not the pad */
    assert(f->pause.screen == MVC_PAUSE_SCREEN_PENDING);
    assert(delivery_send(f, f->serial, 1, 1) == MVC_TRAINING_OK && !f->out.deliver);
    delivery_menu_back(f);
    delivery_take(f, 0, 1, 0, 0, (uint16_t)(lp | hp), hp);
    delivery_take(f, 0, 1, 0, 0, 0, 0);

    /* Resume itself lands on the boundary. Its intent appears once. */
    delivery_keys(f, start);
    assert(delivery_send(f, f->serial, 1, 1) == MVC_TRAINING_OK && !f->out.deliver);
    assert(f->decision.intent == MVC_PAUSE_INTENT_FREEZE && f->t.cursor == 3);
    delivery_menu_back(f);
    delivery_keys(f, 0);
    assert(delivery_send(f, f->serial, 1, 1) == MVC_TRAINING_WAIT && !f->out.deliver);
    assert(f->decision.intent == MVC_PAUSE_INTENT_RESUME);
    assert(f->pause.screen == MVC_PAUSE_SCREEN_GAME && f->d.pending && !f->d.live.held);
    assert(mvc_reset_restart(&f->reset, f->reset.match_serial) == MVC_reset_OK);
    assert(mvc_reset_complete_teardown(&f->reset, f->reset.token) == MVC_reset_OK);
    restart_load(&f->reset, &f->manifest, &f->resident);
    assert(mvc_home_practice_begin(&f->step, &f->t, &f->reset, f->t.token, f->reset.token, 0, 0)
           == MVC_reset_OK);
    assert(mvc_home_practice_release(&f->step, &f->t, &f->reset, f->t.token, f->reset.token,
        &f->controls, &f->in, 0, 0, &f->manifest, &f->resident) == MVC_reset_OK);
    delivery_take(f, 0, 1, 0, 0, lp, lp);
    assert(f->decision.intent == MVC_PAUSE_INTENT_NONE && f->t.cursor == 1);
    delivery_stop(f);
}

/* Physical X+A through the routed pad. Starts and ends in LIVE. */
static void delivery_fighter(DeliveryFixture *f)
{
    const uint16_t both = MVC_controls_LP | MVC_controls_LK, right = MVC_controls_RIGHT;
    const uint16_t pad_both = MVC_controls_PAD_X | MVC_controls_PAD_A;
    const uint16_t pad_right = MVC_controls_PAD_RIGHT;
    const MVC_home_fighter *own = &f->fighter[f->step.player];
    const MVC_home_fighter *other = &f->fighter[f->step.player ^ 1u];
    assert(mvc_training_control_opponent(&f->t) == MVC_TRAINING_OK);
    assert(mvc_training_record(&f->t) == MVC_TRAINING_OK);
    delivery_restore(f, MVC_TRAINING_REASON_RECORD);
    delivery_take(f, pad_both, 1, 0, 0, both, both);
    fighter_is(own, 0, 0);
    fighter_is(other, 0x0110, 0x0110);
    delivery_take(f, pad_both, 1, 0, 0, both, 0);
    fighter_is(other, 0x0110, 0);
    delivery_take(f, 0, 1, 0, 0, 0, 0);
    delivery_stop(f);
    for (uint8_t loop = 0; loop < 2; ++loop) {
        assert(mvc_training_play(&f->t, loop) == MVC_TRAINING_OK);
        delivery_restore(f, MVC_TRAINING_REASON_PLAY);
        delivery_take(f, pad_right, 1, right, right, both, both);
        fighter_is(own, 0x0001, 0x0001);
        fighter_is(other, 0x0110, 0x0110);
        delivery_take(f, pad_right, 1, right, 0, both, 0);
        delivery_take(f, pad_right, 1, right, 0, 0, 0);
        assert(f->t.mode == (loop ? MVC_TRAINING_MODE_LOOP : MVC_TRAINING_MODE_LIVE));
        if (!loop) delivery_take(f, pad_right, 1, right, 0, 0, 0);
    }
    delivery_wait(f, (uint16_t)(pad_right | pad_both), 1, (uint16_t)(right | both), both);
    fighter_is(own, 0x0001, 0); /* still the last update */
    fighter_is(other, 0, 0);
    delivery_restore(f, MVC_TRAINING_REASON_LOOP);
    delivery_take(f, 0, 1, (uint16_t)(right | both), both, both, both);
    fighter_is(own, 0x0111, 0x0110);
    fighter_is(other, 0x0110, 0x0110);
    delivery_stop(f);
}

static void practice_delivery(uint8_t owner, uint8_t player, uint8_t through_pause)
{
    static const mvc_reset_resource assets[] = {
        {1, 2, MVC_reset_RESOURCE_LOGIC}, {2, 3, MVC_reset_RESOURCE_ART},
        {3, 4, MVC_reset_RESOURCE_AUDIO}
    };
    const mvc_reset_residency resident = {42, assets, 3};
    const uint16_t versions[2] = {2, 3};
    const uint16_t lp = MVC_controls_LP, hp = MVC_controls_HP, right = MVC_controls_RIGHT;
    const uint16_t pad_right = MVC_controls_PAD_RIGHT;
    const uint16_t pad_right_z = MVC_controls_PAD_RIGHT | MVC_controls_PAD_Z;
    mvc_training_setup setup;
    mvc_controls_settings bindings;
    mvc_controls_state wrong;
    mvc_controls_output pad;
    DeliveryFixture f;
    uint32_t token;
    memset(&f, 0, sizeof f);
    f.through_pause = through_pause;
    f.serial = UINT32_MAX; /* wraps after the first update */
    f.resident = resident;
    f.manifest.build_id = resident.build_id;
    f.manifest.required = assets;
    f.manifest.required_count = resident.count;
    f.manifest.setup.speed = 2;
    f.manifest.setup.timer = 99;
    f.manifest.setup.stage = 8;
    f.manifest.setup.profiles[0] = 8;
    f.manifest.setup.profiles[1] = 11;
    for (uint8_t i = 0; i < 4; ++i) {
        f.manifest.setup.teams[i / 2][i % 2] = mvc_selection_cell_fighter(i);
        f.manifest.setup.facing[i] = (int8_t)(i < 2 ? 1 : -1);
        f.manifest.setup.health[i] = 144;
    }
    assert(mvc_home_practice(&f.manifest.setup, f.manifest.build_id, 17, versions, &setup));
    assert(mvc_reset_session_init(&f.reset) == MVC_reset_OK);
    assert(mvc_training_init(&f.t) == MVC_TRAINING_OK);
    assert(mvc_training_configure(&f.t, &setup, player) == MVC_TRAINING_OK);
    mvc_controls_defaults(&bindings);
    assert(mvc_controls_init(&f.controls, &bindings) == MVC_controls_OK);
    assert(mvc_controls_set_route(&f.controls, (uint8_t)(owner ? MVC_controls_NO_SIDE : player),
                                  (uint8_t)(owner ? player : MVC_controls_NO_SIDE)) == MVC_controls_OK);
    assert(mvc_home_practice_bind(&f.step, &f.t, &f.controls, owner) == MVC_TRAINING_OK);
    assert(mvc_pause_init(&f.pause, 0, NULL) == MVC_PAUSE_OK);
    f.in.connected = 3;
    f.in.start_mode = MVC_controls_START_PAUSE;
    delivery_keys(&f, 0);
    delivery_restore(&f, MVC_TRAINING_REASON_CONFIGURE);
    assert(mvc_home_practice_delivery_begin(&f.step, &f.t, NULL, &f.controls, 0)
           == MVC_TRAINING_ERR_ARGUMENT);
    assert(mvc_home_practice_deliver(&f.step, &f.t, NULL, &f.controls, &f.in, f.serial, 1, &f.out)
           == MVC_TRAINING_ERR_ARGUMENT && !f.out.deliver);
    assert(mvc_home_practice_pause_deliver(&f.step, &f.t, NULL, f.t.token, &f.pause, &f.controls,
        &f.in, f.serial, 1, 1, 0, &f.decision, &f.out) == MVC_TRAINING_ERR_ARGUMENT);
    assert(!f.out.deliver && !f.decision.deliver);

    assert(mvc_training_control_opponent(&f.t) == MVC_TRAINING_OK);
    assert(mvc_training_record(&f.t) == MVC_TRAINING_OK);
    delivery_restore(&f, MVC_TRAINING_REASON_RECORD);
    delivery_take(&f, MVC_controls_PAD_X, 1, 0, 0, lp, lp);
    assert(f.serial == 0);
    /* Negative control. Mapping a poll before checking its serial spends
     * the Z edge, so the update that is really consumed loses it. */
    wrong = f.controls;
    delivery_keys(&f, MVC_controls_PAD_X | MVC_controls_PAD_Z);
    mvc_controls_step(&wrong, &f.in, &pad);
    assert(pad.pressed[player] == hp);
    mvc_controls_step(&wrong, &f.in, &pad);
    assert(!pad.pressed[player]);
    delivery_take(&f, MVC_controls_PAD_X | MVC_controls_PAD_Z, 1, 0, 0, (uint16_t)(lp | hp), hp);
    delivery_take(&f, 0, 1, 0, 0, 0, 0); /* one release sample */
    assert(mvc_training_count(&f.t) == 3 && !f.controls.side_prev[player]);
    delivery_refused(&f, f.serial + 1u, 1, MVC_TRAINING_ERR_SEQUENCE, 0);
    delivery_refused(&f, f.serial - 2u, 1, MVC_TRAINING_ERR_STALE, 0);
    delivery_stop(&f);

    delivery_play(&f);
    delivery_take(&f, pad_right, 1, right, right, lp, lp);
    delivery_take(&f, pad_right, 1, right, 0, (uint16_t)(lp | hp), hp);
    delivery_take(&f, pad_right, 1, right, 0, 0, 0);
    delivery_wait(&f, pad_right_z, 1, (uint16_t)(right | hp), hp);
    assert(f.step.continuing == right && f.t.cursor == 3);
    delivery_refused(&f, f.serial - 1u, 1, MVC_TRAINING_WAIT, 0);
    /* A failed restore gets a new token. The same serial follows it. */
    token = f.t.token;
    assert(mvc_training_restore_complete(&f.t, token, 0) == MVC_TRAINING_OK);
    delivery_refused(&f, f.serial, 1, MVC_TRAINING_WAIT, 0);
    assert(mvc_training_retry_restore(&f.t) == MVC_TRAINING_OK && f.t.token != token);
    assert(delivery_send(&f, f.serial, 1, 1) == MVC_TRAINING_WAIT && !f.out.deliver);
    assert(f.step.training == f.t.token && f.d.live.edge == hp);
    delivery_restore(&f, MVC_TRAINING_REASON_LOOP);
    assert(!f.t.cursor);
    /* The pad is neutral now. The retry still delivers the original press. */
    delivery_take(&f, 0, 1, (uint16_t)(right | hp), hp, lp, lp);
    assert(f.t.cursor == 1);
    delivery_take(&f, pad_right_z, 1, (uint16_t)(right | hp), 0, (uint16_t)(lp | hp), hp);
    delivery_take(&f, 0, 1, 0, 0, 0, 0);
    /* Stop supersedes the interrupted sample. */
    delivery_wait(&f, pad_right, 1, right, right);
    delivery_stop(&f);
    delivery_take(&f, pad_right, 1, right, right, 0, 0);

    /* A missing or returning pad does not use up the serial. */
    f.in.connected = (uint8_t)(1u << (owner ^ 1u));
    assert(delivery_send(&f, f.serial, 1, 1) == MVC_TRAINING_OK && !f.out.deliver);
    f.in.connected = 3;
    assert(delivery_send(&f, f.serial, 1, 1) == MVC_TRAINING_OK && !f.out.deliver);
    delivery_take(&f, 0, 1, 0, 0, 0, 0);
    if (through_pause) delivery_pause(&f);
    delivery_failed_loop(&f);
    delivery_versions(&f);

    for (unsigned pass = 0; pass < 4; ++pass) {
        unsigned stopped = pass & 1u, failed = pass & 2u;
        assert(mvc_training_control_opponent(&f.t) == MVC_TRAINING_OK);
        assert(mvc_training_record(&f.t) == MVC_TRAINING_OK);
        delivery_restore(&f, MVC_TRAINING_REASON_RECORD);
        delivery_keys(&f, pad_right);
        for (unsigned i = 0; i < MVC_TRAINING_SAMPLE_LIMIT; ++i)
            assert(delivery_send(&f, f.serial, 1, 1) == MVC_TRAINING_OK && f.out.sample_index == i);
        delivery_wait(&f, pad_right_z, 1, (uint16_t)(right | hp), hp);
        assert(f.t.reason == MVC_TRAINING_REASON_SLOT_FULL);
        if (failed) {
            delivery_reload(&f);
            assert(delivery_admit(&f, f.t.token, 1) == MVC_reset_OK);
        }
        if (stopped) {
            /* Same token and reason, new epoch. The press is dropped and its
             * old edge must not swallow the next one. */
            token = f.t.token;
            assert(mvc_training_stop(&f.t) == MVC_TRAINING_OK && f.t.token == token);
        }
        if (failed) {
            delivery_fail(&f);
            assert(f.t.reason == MVC_TRAINING_REASON_SLOT_FULL);
            delivery_finish(&f, 0);
            if (stopped) {
                /* The restore succeeded, the cancelled press must not. */
                delivery_refused(&f, f.serial, 1, MVC_TRAINING_ERR_STALE, 0);
                assert(mvc_home_practice_retry(&f.step, &f.t, f.t.token, &f.out)
                       == MVC_TRAINING_ERR_STALE && !f.out.deliver);
                assert(delivery_bind(&f) == MVC_TRAINING_OK);
                assert(!f.step.pending && !f.d.pending);
            } else assert(delivery_bind(&f) == MVC_TRAINING_ERR_STATE);
        } else delivery_restore(&f, MVC_TRAINING_REASON_SLOT_FULL);
        assert(f.t.mode == MVC_TRAINING_MODE_LIVE);
        if (stopped) delivery_take(&f, MVC_controls_PAD_Z, 1, hp, hp, 0, 0);
        else delivery_take(&f, 0, 1, (uint16_t)(right | hp), hp, 0, 0);
        assert(mvc_training_count(&f.t) == MVC_TRAINING_SAMPLE_LIMIT);
    }
    delivery_fighter(&f);
    delivery_partners(&f);
    assert(mvc_training_end(&f.t) == MVC_TRAINING_OK);
    if (!through_pause) delivery_refused(&f, f.serial, 1, MVC_TRAINING_ERR_STATE, 0);
}

typedef struct {
    uint16_t keys;
    uint8_t screen, intent;
} ExitPoll;

/* Physical menu polls by the practice owner. None may reach the game or
 * change the gameplay button history. */
static void exit_walk(DeliveryFixture *f, MVC_practice_menu *menu,
                      const ExitPoll *polls, size_t count)
{
    const mvc_controls_state before = f->controls;
    const uint8_t owner = f->step.owner;
    for (size_t i = 0; i < count; ++i) {
        MVC_pause_status status;
        mvc_controls_output game = {0};
        delivery_keys(f, polls[i].keys);
        if (f->pause.screen == MVC_PAUSE_SCREEN_MENU ||
            f->pause.screen == MVC_PAUSE_SCREEN_PRACTICE)
            status = mvc_home_practice_menu_poll(menu, &f->t, &f->step, &f->pause, &f->controls,
                                                 &f->in, 1, &f->decision);
        else
            status = mvc_home_pause_step(&f->pause, &f->controls, &f->in, 1,
                                         (uint8_t)(1u << owner), &f->decision, &game);
        assert(status == MVC_PAUSE_OK && f->decision.service && f->decision.owner == owner);
        assert(f->decision.screen == polls[i].screen && f->decision.intent == polls[i].intent);
        assert(!f->decision.deliver && !f->decision.menu_edges && !game.deliver);
        assert(!memcmp(&before, &f->controls, sizeof before));
    }
}

/* Callbacks that still carry the cancelled attempt's tokens, with every
 * resource present. Each must be refused without changing anything. */
static void exit_late(DeliveryFixture *f, uint32_t training, uint16_t load, uint16_t release,
                      const mvc_reset_manifest *manifest, const mvc_reset_residency *whole)
{
    const uint16_t idle[2] = {0, 0};
    const uint8_t phase = f->reset.phase;
    mvc_reset_start_state observed;
    mvc_reset_plan_result plan;
    uint32_t mismatch;
    DeliveryFixture before;
    memcpy(&before, f, sizeof before);
    assert(mvc_reset_restore(&manifest->setup, &observed) == MVC_reset_OK);
    assert(mvc_reset_service_load(&f->reset, load, manifest, whole, NULL, 0, &plan)
           == (phase == MVC_reset_PHASE_LOAD ? MVC_reset_STALE : MVC_reset_BAD_PHASE));
    assert(mvc_reset_complete_initialize(&f->reset, load, &observed, &mismatch)
           == MVC_reset_BAD_PHASE);
    assert(mvc_reset_release_match(&f->reset, release, idle, 0, manifest, whole)
           == MVC_reset_BAD_PHASE);
    assert(mvc_reset_request_exit(&f->reset, load)
           == (phase == MVC_reset_PHASE_LOAD || phase == MVC_reset_PHASE_PLAY ?
               MVC_reset_STALE : MVC_reset_BAD_PHASE));
    assert(mvc_training_restore_complete(&f->t, training, 1) == MVC_TRAINING_ERR_STALE);
    assert(mvc_training_restore_complete(&f->t, training, 0) == MVC_TRAINING_ERR_STALE);
    assert(mvc_training_retry_restore(&f->t) == MVC_TRAINING_ERR_STATE);
    assert(mvc_home_practice_begin(&f->step, &f->t, &f->reset, training, release, 0, 0)
           == MVC_reset_STALE);
    assert(mvc_home_practice_release(&f->step, &f->t, &f->reset, training, release, &f->controls,
        &f->in, 0, 0, manifest, whole) == MVC_reset_STALE);
    assert(mvc_home_practice_retry(&f->step, &f->t, training, &f->out) == MVC_TRAINING_ERR_STALE);
    assert(!f->out.deliver && !memcmp(&before, f, offsetof(DeliveryFixture, in)));
}

/* One Practice Settings poll on a failed or retried restore. Only the pause
 * and menu may change, plus a new request when retried is set. */
typedef struct {
    uint16_t keys, peer;
    uint8_t safe, lost, retried;
} RetryPoll;

static void retry_polls(DeliveryFixture *f, MVC_practice_menu *menu,
                        const RetryPoll *polls, size_t count)
{
    const size_t tail = offsetof(DeliveryFixture, reset);
    const uint8_t owner = f->step.owner, row = menu->row;
    const int automatic = f->t.reason == MVC_TRAINING_REASON_LOOP ||
                          f->t.reason == MVC_TRAINING_REASON_SLOT_FULL;
    for (size_t i = 0; i < count; ++i) {
        DeliveryFixture before;
        MVC_pause_text text;
        memcpy(&before, f, sizeof before);
        delivery_keys(f, polls[i].keys);
        f->in.raw[owner ^ 1u] ^= polls[i].peer;
        if (polls[i].lost) f->in.connected = (uint8_t)(3u ^ (1u << owner));
        assert(mvc_home_practice_menu_poll(menu, &f->t, &f->step, &f->pause, &f->controls,
            &f->in, polls[i].safe, &f->decision) == MVC_PAUSE_OK);
        f->in.connected = 3;
        assert(f->decision.screen == MVC_PAUSE_SCREEN_PRACTICE && f->decision.owner == owner);
        assert(f->decision.service && !f->decision.deliver && !f->decision.menu_edges);
        assert(f->decision.intent == MVC_PAUSE_INTENT_NONE);
        if (polls[i].retried) {
            assert(before.t.mode == MVC_TRAINING_MODE_BLOCKED);
            before.t.mode = MVC_TRAINING_MODE_RESTORING;
            ++before.t.token;
            if (!automatic) ++before.t.epoch;
        }
        assert(menu->token == f->t.token && menu->row == row);
        assert(!memcmp(&before, f, offsetof(DeliveryFixture, pause)));
        assert(!memcmp((const char *)&before + tail, (const char *)f + tail,
                       offsetof(DeliveryFixture, in) - tail));
        assert(mvc_home_practice_menu_render(menu, &f->t, &f->pause, &text) == MVC_PAUSE_OK);
        assert(!strcmp(text.row[5], "B BACK"));
        assert(!strcmp(text.row[0], owner ? "PRACTICE P2" : "PRACTICE P1"));
        if (f->t.mode == MVC_TRAINING_MODE_BLOCKED) {
            assert(!strcmp(text.row[row + 1u], "> RETRY RESTORE"));
            assert(mvc_pause_text_commands(&text) == 3);
        } else assert(!strcmp(text.row[row + 1u], "> RESTORING"));
    }
}

/* From a missing pack under the main or practice menu. Retry there twice,
 * failing once more after the attempt was admitted, then resume normally. */
static void restore_retry_menu(const DeliveryFixture *from, const MVC_practice_menu *opened,
                               const mvc_reset_residency *whole)
{
    static const uint16_t a = MVC_controls_PAD_A;
    static const ExitPoll open[] = {
        {MVC_controls_PAD_UP, MVC_PAUSE_SCREEN_MENU, 0}, /* wrap to Main Menu */
        {0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_UP, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_PRACTICE, MVC_PAUSE_INTENT_OPEN_PRACTICE}
    };
    static const ExitPoll back[] = {
        {MVC_controls_PAD_B, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_START, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_A | MVC_controls_PAD_B, MVC_PAUSE_SCREEN_MENU, 0}
    };
    static const ExitPoll resume[] = {
        {MVC_controls_PAD_B, MVC_PAUSE_SCREEN_MENU, 0},
        {0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_B, MVC_PAUSE_SCREEN_RELEASE, 0}
    };
    static const RetryPoll arm[] = {
        {MVC_controls_PAD_A, 0, 1, 0, 0}, /* held since opening or the request */
        {0, MVC_controls_PAD_A, 1, 0, 0}  /* wrong pad */
    };
    static const RetryPoll first[] = {
        {MVC_controls_PAD_A | MVC_controls_PAD_C, 0, 1, 0, 0},
        {MVC_controls_PAD_A, 0, 1, 0, 0},
        {0, 0, 1, 0, 0},
        {MVC_controls_PAD_UP, 0, 1, 0, 0},
        {MVC_controls_PAD_UP | MVC_controls_PAD_A, 0, 1, 0, 0},
        {0, 0, 1, 0, 0},
        {MVC_controls_PAD_UP | MVC_controls_PAD_A, 0, 1, 0, 0},
        {0, 0, 1, 0, 0},
        {MVC_controls_PAD_A, 0, 0, 0, 0}, /* unsafe */
        {MVC_controls_PAD_A, 0, 1, 0, 0},
        {0, 0, 1, 0, 0},
        {MVC_controls_PAD_A, 0, 1, 1, 0}, /* pad lost, then back with A down */
        {MVC_controls_PAD_A, 0, 1, 0, 0},
        {0, 0, 1, 0, 0},
        {MVC_controls_PAD_A, 0, 1, 0, 1},
        {MVC_controls_PAD_A, 0, 1, 0, 0}, /* nothing to do while restoring */
        {0, 0, 1, 0, 0},
        {MVC_controls_PAD_A, 0, 1, 0, 0},
        {0, 0, 1, 0, 0}
    };
    static const RetryPoll again[] = {
        {MVC_controls_PAD_A, 0, 1, 0, 0}, /* no neutral since the failure */
        {0, 0, 1, 0, 0},
        {MVC_controls_PAD_A, 0, 1, 0, 1},
        {0, 0, 1, 0, 0}
    };
    const uint8_t next = from->t.next_mode, pending = from->step.pending;
    const int record = next == MVC_TRAINING_MODE_RECORD;
    const uint16_t lp = MVC_controls_LP, count = mvc_training_count(&from->t);
    const uint32_t serial = from->serial, match = from->reset.match_serial;
    MVC_practice_menu menu = *opened;
    DeliveryFixture f;
    uint32_t old, token;
    memcpy(&f, from, sizeof f);
    if (f.t.mode == MVC_TRAINING_MODE_RESTORING)
        assert(mvc_training_restore_complete(&f.t, f.t.token, 0) == MVC_TRAINING_OK);
    assert(f.t.mode == MVC_TRAINING_MODE_BLOCKED);
    if (f.pause.screen == MVC_PAUSE_SCREEN_MENU)
        exit_walk(&f, &menu, open, sizeof open / sizeof open[0]);
    retry_polls(&f, &menu, arm, sizeof arm / sizeof arm[0]);
    old = f.t.token;
    for (unsigned i = 0; i < 7; ++i) {
        DeliveryFixture trial;
        MVC_practice_menu wrong = menu;
        memcpy(&trial, &f, sizeof trial);
        if (i < 3) exit_walk(&trial, &wrong, &back[i], 1);
        else {
            if (i == 5 && !pending) continue;
            delivery_keys(&trial, a);
            if (i == 3) --wrong.token;
            if (i == 4) trial.step.owner ^= 1u;
            if (i == 5) trial.step.pending = 1; /* the unguarded path */
            if (i == 6) trial.step.training = old + 1u; /* step of later work */
            assert(mvc_home_practice_menu_poll(&wrong, &trial.t, &trial.step, &trial.pause,
                &trial.controls, &trial.in, 1, &trial.decision)
                == (i < 5 ? MVC_PAUSE_ERR_CONTEXT : MVC_PAUSE_ERR_STATE));
            assert(!trial.decision.deliver && !trial.decision.menu_edges);
        }
        assert(trial.t.token == old && trial.t.mode == MVC_TRAINING_MODE_BLOCKED);
    }

    retry_polls(&f, &menu, first, sizeof first / sizeof first[0]);
    token = f.t.token;
    assert(token != old);
    assert(mvc_training_restore_complete(&f.t, old, 1) == MVC_TRAINING_ERR_STALE);
    assert(mvc_training_restore_complete(&f.t, old, 0) == MVC_TRAINING_ERR_STALE);
    f.resident = *whole;
    restart_load(&f.reset, &f.manifest, &f.resident);
    assert(delivery_admit(&f, old, 1) == MVC_reset_STALE);
    assert(delivery_admit(&f, token, 1) == MVC_reset_OK);
    assert(delivery_release(&f, token, a) == MVC_reset_WAITING && !f.step.remaining);

    /* Fail with the release still bound to the step. */
    assert(mvc_training_restore_complete(&f.t, token, 0) == MVC_TRAINING_OK);
    assert(f.step.release && f.step.training == token && f.step.pending == pending);
    assert(delivery_release(&f, token, 0) == MVC_reset_STALE);
    retry_polls(&f, &menu, again, sizeof again / sizeof again[0]);
    old = token;
    token = f.t.token;
    assert(token != old);
    assert(mvc_training_restore_complete(&f.t, old, 1) == MVC_TRAINING_ERR_STALE);
    assert(delivery_release(&f, old, 0) == MVC_reset_STALE);
    assert(delivery_release(&f, token, 0) == MVC_reset_STALE); /* not admitted */
    assert(delivery_admit(&f, token, 0) == MVC_reset_OK);
    assert(delivery_release(&f, token, a) == MVC_reset_WAITING);
    assert(f.t.mode == MVC_TRAINING_MODE_RESTORING && mvc_training_count(&f.t) == count);
    assert(delivery_release(&f, token, 0) == MVC_reset_OK);
    assert(f.t.mode == next && f.reset.match_serial == match + 1u);
    assert(mvc_training_count(&f.t) == (record ? 0u : count));

    /* Still paused. Only a normal Resume lets the next update out. */
    assert(f.pause.screen == MVC_PAUSE_SCREEN_PRACTICE && f.step.pending == pending);
    if (!pending) assert(delivery_bind(&f) == MVC_TRAINING_OK);
    delivery_refused(&f, serial, 1, MVC_TRAINING_ERR_STATE, 0);
    exit_walk(&f, &menu, resume, sizeof resume / sizeof resume[0]);
    if (pending) {
        const uint16_t replay = (uint16_t)(next == MVC_TRAINING_MODE_LOOP ? lp : 0u);
        delivery_take(&f, 0, 1, from->d.live.held, from->d.live.edge, replay, replay);
        assert(f.pause.screen == MVC_PAUSE_SCREEN_RELEASE);
    }
    delivery_take(&f, 0, 1, 0, 0, 0, 0);
    assert(f.pause.screen == MVC_PAUSE_SCREEN_GAME);
    assert(f.serial == serial + (pending ? 2u : 1u));
    if (!pending) {
        const uint16_t own = (uint16_t)(record ? 0u : lp), other = (uint16_t)(record ? lp : 0u);
        delivery_take(&f, MVC_controls_PAD_X, 1, own, own, other, other);
    }
}

/* The partner pack of one side never returns. automatic selects a loop
 * restore with Start already accepted, otherwise Record from the open menu.
 * late loses the pack at release instead of during the load. The player
 * confirms Main Menu, then starts again with the same partners once the pack
 * is readable, or with another partner on that side if changed. Partner
 * codes and resource keys are synthetic. */
static void practice_exit(uint8_t owner, uint8_t player, unsigned absent,
                          unsigned automatic, unsigned late, unsigned changed)
{
    static const mvc_reset_resource packs[3][6] = {
        {{0x120, 1, MVC_reset_RESOURCE_LOGIC}, {0x120, 2, MVC_reset_RESOURCE_ART},
         {0x120, 3, MVC_reset_RESOURCE_AUDIO}, {0x224, 1, MVC_reset_RESOURCE_LOGIC},
         {0x224, 2, MVC_reset_RESOURCE_ART}, {0x224, 3, MVC_reset_RESOURCE_AUDIO}},
        {{0x128, 1, MVC_reset_RESOURCE_LOGIC}, {0x128, 2, MVC_reset_RESOURCE_ART},
         {0x128, 3, MVC_reset_RESOURCE_AUDIO}, {0x224, 1, MVC_reset_RESOURCE_LOGIC},
         {0x224, 2, MVC_reset_RESOURCE_ART}, {0x224, 3, MVC_reset_RESOURCE_AUDIO}},
        {{0x120, 1, MVC_reset_RESOURCE_LOGIC}, {0x120, 2, MVC_reset_RESOURCE_ART},
         {0x120, 3, MVC_reset_RESOURCE_AUDIO}, {0x228, 1, MVC_reset_RESOURCE_LOGIC},
         {0x228, 2, MVC_reset_RESOURCE_ART}, {0x228, 3, MVC_reset_RESOURCE_AUDIO}}
    };
    static const ExitPoll record[] = {
        {MVC_controls_PAD_UP, MVC_PAUSE_SCREEN_MENU, 0}, /* wrap to Main Menu */
        {0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_UP, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_PRACTICE, MVC_PAUSE_INTENT_OPEN_PRACTICE},
        {0, MVC_PAUSE_SCREEN_PRACTICE, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_PRACTICE, 0}, /* Control Opponent */
        {0, MVC_PAUSE_SCREEN_PRACTICE, 0},
        {MVC_controls_PAD_DOWN, MVC_PAUSE_SCREEN_PRACTICE, 0},
        {0, MVC_PAUSE_SCREEN_PRACTICE, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_PRACTICE, 0} /* Record */
    };
    static const ExitPoll from_practice[] = {
        {0, MVC_PAUSE_SCREEN_PRACTICE, 0},
        {MVC_controls_PAD_B, MVC_PAUSE_SCREEN_MENU, 0},
        {0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_DOWN, MVC_PAUSE_SCREEN_MENU, 0}
    };
    static const ExitPoll from_pending[] = {
        {0, MVC_PAUSE_SCREEN_MENU, MVC_PAUSE_INTENT_FREEZE},
        {MVC_controls_PAD_UP, MVC_PAUSE_SCREEN_MENU, 0}
    };
    static const ExitPoll confirm[] = {
        {0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_CONFIRM, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_CONFIRM, 0}, /* held A is no answer */
        {MVC_controls_PAD_B, MVC_PAUSE_SCREEN_MENU, 0},
        {0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_CONFIRM, 0},
        {0, MVC_PAUSE_SCREEN_CONFIRM, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_HANDOFF, MVC_PAUSE_INTENT_MAIN_MENU},
        {0, MVC_PAUSE_SCREEN_HANDOFF, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_HANDOFF, 0} /* requested once */
    };
    const mvc_reset_residency whole = {42, packs[0], 6};
    const uint16_t versions[2] = {2, 3};
    const uint16_t lp = MVC_controls_LP, pad_x = MVC_controls_PAD_X;
    const uint8_t caps = MVC_PAUSE_CAP_PRACTICE | MVC_PAUSE_CAP_MAIN_MENU;
    uint16_t held[2] = {0, 0}, load, release, leaving;
    uint32_t training;
    MVC_practice_menu menu = {0};
    mvc_training_setup setup;
    mvc_training_intent request;
    mvc_controls_settings bindings;
    mvc_reset_manifest old;
    mvc_reset_plan_result plan;
    mvc_reset_intent intent;
    DeliveryFixture f, trial;

    memset(&f, 0, sizeof f);
    f.through_pause = 1;
    f.resident = whole;
    f.manifest.build_id = whole.build_id;
    f.manifest.required = packs[0];
    f.manifest.required_count = whole.count;
    f.manifest.setup.speed = 2;
    f.manifest.setup.timer = 99;
    f.manifest.setup.profiles[0] = 8;
    f.manifest.setup.profiles[1] = 11;
    f.manifest.setup.partners[0] = 0x20;
    f.manifest.setup.partners[1] = 0x24;
    for (uint8_t i = 0; i < 4; ++i) {
        f.manifest.setup.teams[i / 2][i % 2] = mvc_selection_cell_fighter(i);
        f.manifest.setup.facing[i] = (int8_t)(i < 2 ? 1 : -1);
        f.manifest.setup.health[i] = 144;
    }
    assert(mvc_home_practice(&f.manifest.setup, f.manifest.build_id, 17, versions, &setup));
    assert(mvc_reset_session_init(&f.reset) == MVC_reset_OK);
    assert(mvc_training_init(&f.t) == MVC_TRAINING_OK);
    assert(mvc_training_configure(&f.t, &setup, player) == MVC_TRAINING_OK);
    mvc_controls_defaults(&bindings);
    assert(mvc_controls_init(&f.controls, &bindings) == MVC_controls_OK);
    assert(mvc_controls_set_route(&f.controls, (uint8_t)(owner ? MVC_controls_NO_SIDE : player),
                                  (uint8_t)(owner ? player : MVC_controls_NO_SIDE)) == MVC_controls_OK);
    assert(mvc_home_practice_bind(&f.step, &f.t, &f.controls, owner) == MVC_TRAINING_OK);
    assert(mvc_pause_init(&f.pause, caps, NULL) == MVC_PAUSE_OK);
    f.in.connected = 3;
    f.in.start_mode = MVC_controls_START_PAUSE;
    delivery_keys(&f, 0);
    delivery_restore(&f, MVC_TRAINING_REASON_CONFIGURE);

    /* X is down in the last delivered update on both paths. */
    if (automatic) {
        assert(mvc_training_control_opponent(&f.t) == MVC_TRAINING_OK);
        assert(mvc_training_record(&f.t) == MVC_TRAINING_OK);
        delivery_restore(&f, MVC_TRAINING_REASON_RECORD);
        delivery_take(&f, pad_x, 1, 0, 0, lp, lp);
        delivery_stop(&f);
        delivery_play(&f);
        delivery_take(&f, pad_x, 1, lp, lp, lp, lp);
        delivery_wait(&f, MVC_controls_PAD_START | MVC_controls_PAD_X, 0, lp, 0);
        assert(f.pause.screen == MVC_PAUSE_SCREEN_PENDING);
    } else {
        delivery_take(&f, pad_x, 1, lp, lp, 0, 0);
        delivery_keys(&f, MVC_controls_PAD_START | MVC_controls_PAD_X);
        assert(delivery_send(&f, f.serial, 1, 1) == MVC_TRAINING_OK && !f.out.deliver);
        assert(f.decision.intent == MVC_PAUSE_INTENT_FREEZE);
        exit_walk(&f, &menu, record, sizeof record / sizeof record[0]);
    }
    assert(mvc_training_get_intent(&f.t, &request) == MVC_TRAINING_OK);
    assert(request.kind == MVC_TRAINING_INTENT_RESTORE_SETUP);
    assert(request.reason == (automatic ? MVC_TRAINING_REASON_LOOP : MVC_TRAINING_REASON_RECORD));
    training = request.token;

    /* From here the pack is gone for good. */
    if (late) {
        delivery_reload(&f);
        release = f.reset.token;
        assert(delivery_admit(&f, training, 0) == MVC_reset_OK);
    } else {
        assert(mvc_reset_restart(&f.reset, f.reset.match_serial) == MVC_reset_OK);
        assert(mvc_reset_complete_teardown(&f.reset, f.reset.token) == MVC_reset_OK);
        release = f.reset.token; /* never admitted */
    }
    f.resident.resources = &packs[0][3u * (absent ^ 1u)];
    f.resident.count = 3;
    if (late)
        assert(delivery_release(&f, training, 0) == MVC_reset_RESOURCES_MISSING);
    else /* this path also reports the failure, so a retry could be queued */
        assert(mvc_training_restore_complete(&f.t, training, 0) == MVC_TRAINING_OK);
    load = f.reset.token;
    memcpy(&trial, &f, sizeof trial);
    for (unsigned i = 0; i < 600; ++i) {
        assert(mvc_reset_service_load(&f.reset, load, &f.manifest, &f.resident, NULL, 0, &plan)
               == MVC_reset_RESOURCES_MISSING && plan.missing == 3 && plan.retained == 3);
        delivery_refused(&f, f.serial, 1, MVC_TRAINING_WAIT, 0);
    }
    /* Waiting alone neither exits nor retries. */
    assert(!memcmp(&trial, &f, offsetof(DeliveryFixture, in)));
    assert(mvc_reset_get_intent(&f.reset, &intent) == MVC_reset_OK);
    assert(intent.kind == MVC_reset_INTENT_LOAD && !intent.gameplay_enabled);
    if (!automatic) {
        /* Record failed before its first begin, or after its release. */
        assert(late ? f.step.release && f.step.training == training :
                      !f.step.release && f.step.training != training);
        restore_retry_menu(&f, &menu, &whole);
    }

    if (automatic)
        exit_walk(&f, &menu, from_pending, sizeof from_pending / sizeof from_pending[0]);
    else exit_walk(&f, &menu, from_practice, sizeof from_practice / sizeof from_practice[0]);
    assert(mvc_pause_item_at(&f.pause, f.pause.index) == MVC_PAUSE_ITEM_MAIN_MENU);
    exit_walk(&f, &menu, confirm, sizeof confirm / sizeof confirm[0]);
    memcpy(&trial.pause, &f.pause, sizeof trial.pause);
    assert(!memcmp(&trial, &f, offsetof(DeliveryFixture, in)));

    /* Negative control. Without the cancellation the same late callbacks
     * are accepted, so the refusals below come from it. */
    assert(mvc_reset_service_load(&trial.reset, load, &f.manifest, &whole, NULL, 0, &plan)
           == MVC_reset_OK);
    if (late)
        assert(mvc_training_restore_complete(&trial.t, training, 1) == MVC_TRAINING_OK);
    else assert(mvc_training_retry_restore(&trial.t) == MVC_TRAINING_OK);

    /* The confirmed exit. Both calls belong to one serialized step. */
    assert(mvc_training_end(&f.t) == MVC_TRAINING_OK);
    assert(mvc_reset_request_exit(&f.reset, load) == MVC_reset_OK);
    leaving = f.reset.token;
    assert(mvc_reset_get_intent(&f.reset, &intent) == MVC_reset_OK);
    assert(intent.kind == MVC_reset_INTENT_EXIT_TO_MENU && !intent.gameplay_enabled);
    old = f.manifest;
    for (unsigned closed = 0; closed < 2; ++closed) {
        assert(f.t.mode == MVC_TRAINING_MODE_OFF && !mvc_training_count(&f.t));
        assert(mvc_training_get_intent(&f.t, &request) == MVC_TRAINING_OK);
        assert(request.kind == MVC_TRAINING_INTENT_NONE);
        exit_late(&f, training, load, release, &old, &whole);
        delivery_refused(&f, f.serial, 1, automatic && late ?
                         MVC_TRAINING_ERR_STALE : MVC_TRAINING_ERR_STATE, 0);
        if (!closed) assert(mvc_reset_complete_exit(&f.reset, leaving) == MVC_reset_OK);
    }
    assert(f.reset.phase == MVC_reset_PHASE_CLOSED);
    assert(mvc_reset_complete_exit(&f.reset, leaving) == MVC_reset_BAD_PHASE);
    assert(f.serial == trial.serial && !memcmp(f.game, trial.game, sizeof f.game));

    /* Keep the training, guard, serial and button history. Only the step and
     * the terminal pause instance are replaced. The confirming A is still held. */
    if (changed) {
        f.manifest.setup.partners[absent] = 0x28;
        f.manifest.required = packs[1u + absent];
    }
    f.resident.resources = f.manifest.required;
    f.resident.count = 6;
    assert(mvc_home_practice(&f.manifest.setup, f.manifest.build_id, 17, versions, &setup));
    assert(mvc_training_configure(&f.t, &setup, player) == MVC_TRAINING_OK);
    assert(f.t.mode == MVC_TRAINING_MODE_RESTORING && f.t.token != training);
    assert(mvc_home_practice_bind(&f.step, &f.t, &f.controls, owner) == MVC_TRAINING_OK);
    held[owner] = mvc_pause_menu_from_saturn(f.in.raw[owner]);
    assert(mvc_pause_init(&f.pause, caps, held) == MVC_PAUSE_OK);
    /* The old callbacks again, now against an outstanding new load. */
    memcpy(&trial, &f, sizeof trial);
    assert(mvc_reset_start(&trial.reset, &trial.manifest.setup, restart_allowed,
                           &trial.manifest.setup) == MVC_reset_OK);
    exit_late(&trial, training, load, release, &old, &whole);
    delivery_refused(&trial, trial.serial, 1, MVC_TRAINING_WAIT, 0);
    assert(mvc_reset_complete_exit(&trial.reset, leaving) == MVC_reset_BAD_PHASE);
    if (changed) /* even the new token cannot admit the old partner's manifest */
        assert(mvc_reset_service_load(&trial.reset, trial.reset.token, &old, &whole, NULL, 0,
                                      &plan) == MVC_reset_SETUP_CHANGED);

    delivery_restore(&f, MVC_TRAINING_REASON_CONFIGURE);
    assert(f.t.mode == MVC_TRAINING_MODE_LIVE && !mvc_training_count(&f.t));
    assert(f.reset.setup.partners[absent] == (changed ? 0x28 : absent ? 0x24 : 0x20));
    exit_late(&f, training, load, release, &old, &whole);
    /* Nothing held, pending or pressed in the menu carries over. A new X
     * makes one edge even though X was down when the old fight stopped. */
    if (changed) delivery_take(&f, 0, 1, 0, 0, 0, 0);
    delivery_take(&f, pad_x, 1, lp, lp, 0, 0);
    delivery_take(&f, pad_x, 1, lp, 0, 0, 0);
    assert(f.pause.screen == MVC_PAUSE_SCREEN_GAME);
}

/* One restore poll with the peer holding Start and C. Only the pause may
 * change, and only on OK. */
static void restore_poll(DeliveryFixture *f, uint32_t token, uint16_t keys, uint8_t safe,
                         MVC_pause_status expected, uint8_t screen, uint8_t intent)
{
    const size_t tail = offsetof(DeliveryFixture, reset);
    DeliveryFixture before;
    MVC_pause_status status;
    memcpy(&before, f, sizeof before);
    delivery_keys(f, keys);
    f->in.raw[f->step.owner ^ 1u] ^= MVC_controls_PAD_START | MVC_controls_PAD_C;
    status = mvc_home_practice_restore_poll(&f->step, &f->t, token, &f->pause, &f->controls,
                                            &f->in, safe, &f->decision);
    assert(status == expected && f->pause.screen == screen);
    assert(f->decision.screen == screen && f->decision.intent == intent);
    assert(f->decision.owner == f->pause.owner && f->decision.service);
    assert(!f->decision.deliver && !f->decision.game[0] && !f->decision.game[1]);
    assert(!f->decision.menu_edges && !f->decision.unclaimed_start);
    if (expected != MVC_PAUSE_OK)
        assert(!memcmp(&before.pause, &f->pause, sizeof before.pause));
    assert(!memcmp(&before, f, offsetof(DeliveryFixture, pause)));
    assert(!memcmp((const char *)&before + tail, (const char *)f + tail,
                   offsetof(DeliveryFixture, in) - tail));
}

/* From the open menu on a failed loop or full-slot restore. The retry ends
 * while each menu screen is still up. The interrupted X+Z must wait there
 * for Resume, or be dropped by a confirmed exit. */
static void restore_open_menu(const DeliveryFixture *from, int loop)
{
    static const ExitPoll idle = {0, MVC_PAUSE_SCREEN_MENU, 0};
    static const ExitPoll down = {MVC_controls_PAD_DOWN, MVC_PAUSE_SCREEN_MENU, 0};
    static const ExitPoll close = {MVC_controls_PAD_B, MVC_PAUSE_SCREEN_MENU, 0};
    static const ExitPoll resume = {MVC_controls_PAD_B, MVC_PAUSE_SCREEN_RELEASE, 0};
    static const ExitPoll accept[] = { /* by menu row, Resume unused */
        {0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_MOVES, MVC_PAUSE_INTENT_LOAD_MOVES},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_CONTROLS, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_PRACTICE, MVC_PAUSE_INTENT_OPEN_PRACTICE},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_CONFIRM, 0}
    };
    static const ExitPoll leave[] = {
        {0, MVC_PAUSE_SCREEN_CONFIRM, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_HANDOFF, MVC_PAUSE_INTENT_MAIN_MENU}
    };
    static const mvc_training_sample none = {0, 0};
    const uint16_t both = MVC_controls_LP | MVC_controls_HP, hp = MVC_controls_HP;
    const uint16_t replay = (uint16_t)(loop ? MVC_controls_LP : 0u);
    const uint32_t serial = from->serial;
    const unsigned player = from->step.player;
    DeliveryFixture f, trial;
    for (unsigned target = 0; target < 6; ++target) { /* five rows, then HANDOFF */
        const unsigned row = target < 5 ? target : 4u;
        MVC_practice_menu menu = {0};
        memcpy(&f, from, sizeof f);
        assert(f.pause.screen == MVC_PAUSE_SCREEN_MENU && !f.pause.index);
        assert(f.t.mode == MVC_TRAINING_MODE_BLOCKED && f.step.pending && f.d.pending);
        ++f.resident.count;
        assert(mvc_training_retry_restore(&f.t) == MVC_TRAINING_OK);
        /* Under the menu even the optional poll of a new attempt is inert. */
        delivery_refused(&f, serial, 1, MVC_TRAINING_WAIT, 0);
        restart_load(&f.reset, &f.manifest, &f.resident);
        assert(delivery_admit(&f, f.t.token, 0) == MVC_reset_OK);
        exit_walk(&f, &menu, &idle, 1);
        for (unsigned i = 0; i < row; ++i) {
            exit_walk(&f, &menu, &down, 1);
            exit_walk(&f, &menu, &idle, 1);
        }
        if (row) exit_walk(&f, &menu, &accept[row], 1);
        if (target == 5) exit_walk(&f, &menu, leave, 2);
        assert(delivery_release(&f, f.t.token, 0) == MVC_reset_OK);
        assert(f.reset.phase == MVC_reset_PHASE_PLAY && !f.step.release);
        assert(f.t.mode == (loop ? MVC_TRAINING_MODE_LOOP : MVC_TRAINING_MODE_LIVE));
        assert(f.step.pending && f.d.pending && f.d.next == serial);

        /* Control. HOME-02 alone would publish the attack here. */
        memcpy(&trial, &f, sizeof trial);
        assert(mvc_training_deliver(&trial.t, &trial.d, serial, none, 1, &trial.out)
               == MVC_TRAINING_OK && trial.out.deliver);
        assert(trial.out.player[player].held == both && trial.out.player[player].edge == hp);

        for (unsigned i = 0; i < 4; ++i) {
            delivery_refused(&f, serial, 1, MVC_TRAINING_ERR_STATE, 0);
            delivery_refused(&f, serial, 0, MVC_TRAINING_ERR_STATE, 0);
        }
        delivery_refused(&f, serial - 1u, 1, MVC_TRAINING_OK, MVC_TRAINING_EVENT_REPEAT);
        delivery_refused(&f, serial - 2u, 1, MVC_TRAINING_ERR_STALE, 0);
        delivery_refused(&f, serial + 1u, 1, MVC_TRAINING_ERR_SEQUENCE, 0);
        assert(delivery_bind(&f) == MVC_TRAINING_ERR_STATE);
        if (target == 5) {
            assert(mvc_training_end(&f.t) == MVC_TRAINING_OK);
            delivery_refused(&f, serial, 1, MVC_TRAINING_ERR_STATE, 0);
            assert(mvc_reset_request_exit(&f.reset, f.reset.token) == MVC_reset_OK);
            assert(mvc_reset_complete_exit(&f.reset, f.reset.token) == MVC_reset_OK);
            delivery_refused(&f, serial, 1, MVC_TRAINING_ERR_STATE, 0);
            assert(f.serial == serial && !memcmp(f.game, from->game, sizeof f.game));
            continue;
        }
        if (target) {
            exit_walk(&f, &menu, &close, 1);
            delivery_refused(&f, serial, 1, MVC_TRAINING_ERR_STATE, 0);
        }
        exit_walk(&f, &menu, &idle, 1);
        exit_walk(&f, &menu, &resume, 1);

        /* Resume was chosen, but by the wrong port. */
        memcpy(&trial, &f, sizeof trial);
        trial.pause.owner ^= 1u;
        delivery_refused(&trial, serial, 1, MVC_TRAINING_ERR_STATE, 0);
        delivery_refused(&trial, serial - 1u, 1, MVC_TRAINING_OK, MVC_TRAINING_EVENT_REPEAT);
        trial.pause.screen = MVC_PAUSE_SCREEN_PENDING;
        delivery_refused(&trial, serial, 1, MVC_TRAINING_ERR_STATE, 0);
        trial.step.owner ^= 1u; /* now both agree on the unrouted port */
        delivery_refused(&trial, serial, 1, MVC_TRAINING_ERR_ARGUMENT, 0);

        /* The interrupted press once, then the Resume neutral. */
        delivery_take(&f, 0, 1, both, hp, replay, replay);
        assert(f.pause.screen == MVC_PAUSE_SCREEN_RELEASE);
        delivery_take(&f, 0, 1, 0, 0, 0, 0);
        assert(f.pause.screen == MVC_PAUSE_SCREEN_GAME && f.serial == serial + 2u);
    }
}

/* Start is first pressed after the restore began and a pack is missing.
 * The first load, a loop or a full slot then either exits through Main Menu
 * or fails once, loads again and resumes. */
static void practice_restore_pause(uint8_t owner, uint8_t player, uint8_t reason,
                                   unsigned leaving)
{
    static const mvc_reset_resource assets[] = {
        {1, 2, MVC_reset_RESOURCE_LOGIC}, {2, 3, MVC_reset_RESOURCE_ART},
        {3, 4, MVC_reset_RESOURCE_AUDIO}
    };
    static const ExitPoll back[] = {
        {MVC_controls_PAD_START, MVC_PAUSE_SCREEN_MENU, 0}, /* still held */
        {0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_B, MVC_PAUSE_SCREEN_RELEASE, 0}
    };
    static const ExitPoll leave[] = {
        {0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_UP, MVC_PAUSE_SCREEN_MENU, 0}, /* wrap to Main Menu */
        {0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_CONFIRM, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_CONFIRM, 0},
        {MVC_controls_PAD_B, MVC_PAUSE_SCREEN_MENU, 0},
        {0, MVC_PAUSE_SCREEN_MENU, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_CONFIRM, 0},
        {0, MVC_PAUSE_SCREEN_CONFIRM, 0},
        {MVC_controls_PAD_A, MVC_PAUSE_SCREEN_HANDOFF, MVC_PAUSE_INTENT_MAIN_MENU}
    };
    const mvc_reset_residency whole = {42, assets, 3};
    const uint16_t versions[2] = {2, 3};
    const uint16_t lp = MVC_controls_LP, both = MVC_controls_LP | MVC_controls_HP;
    const uint16_t start = MVC_controls_PAD_START, pad_x = MVC_controls_PAD_X;
    const uint8_t bit = (uint8_t)(1u << owner);
    const int first = reason == MVC_TRAINING_REASON_CONFIGURE;
    const int loop = reason == MVC_TRAINING_REASON_LOOP;
    uint16_t held[2] = {0, 0}, load;
    uint32_t token, old, serial;
    MVC_practice_menu menu = {0};
    mvc_training_setup setup;
    mvc_controls_settings bindings;
    mvc_controls_output game;
    mvc_reset_plan_result plan;
    DeliveryFixture f, trial;

    memset(&f, 0, sizeof f);
    f.through_pause = 1;
    f.resident = whole;
    f.manifest.build_id = whole.build_id;
    f.manifest.required = assets;
    f.manifest.required_count = whole.count;
    f.manifest.setup.speed = 2;
    f.manifest.setup.timer = 99;
    f.manifest.setup.profiles[0] = 8;
    f.manifest.setup.profiles[1] = 11;
    for (uint8_t i = 0; i < 4; ++i) {
        f.manifest.setup.teams[i / 2][i % 2] = mvc_selection_cell_fighter(i);
        f.manifest.setup.facing[i] = (int8_t)(i < 2 ? 1 : -1);
        f.manifest.setup.health[i] = 144;
    }
    assert(mvc_home_practice(&f.manifest.setup, f.manifest.build_id, 17, versions, &setup));
    assert(mvc_reset_session_init(&f.reset) == MVC_reset_OK);
    assert(mvc_training_init(&f.t) == MVC_TRAINING_OK);
    assert(mvc_training_configure(&f.t, &setup, player) == MVC_TRAINING_OK);
    mvc_controls_defaults(&bindings);
    assert(mvc_controls_init(&f.controls, &bindings) == MVC_controls_OK);
    assert(mvc_controls_set_route(&f.controls, (uint8_t)(owner ? MVC_controls_NO_SIDE : player),
                                  (uint8_t)(owner ? player : MVC_controls_NO_SIDE)) == MVC_controls_OK);
    assert(mvc_home_practice_bind(&f.step, &f.t, &f.controls, owner) == MVC_TRAINING_OK);
    if (first) held[owner] = MVC_PAUSE_MENU_START; /* carried in from selection */
    assert(mvc_pause_init(&f.pause, MVC_PAUSE_CAP_PRACTICE | MVC_PAUSE_CAP_MAIN_MENU, held)
           == MVC_PAUSE_OK);
    f.in.connected = 3;
    f.in.start_mode = MVC_controls_START_PAUSE;
    delivery_keys(&f, 0);
    if (first) {
        assert(mvc_reset_start(&f.reset, &f.manifest.setup, restart_allowed, &f.manifest.setup)
               == MVC_reset_OK);
    } else {
        delivery_restore(&f, MVC_TRAINING_REASON_CONFIGURE);
        assert(mvc_training_control_opponent(&f.t) == MVC_TRAINING_OK);
        assert(mvc_training_record(&f.t) == MVC_TRAINING_OK);
        delivery_restore(&f, MVC_TRAINING_REASON_RECORD);
        if (loop) {
            delivery_take(&f, pad_x, 1, 0, 0, lp, lp);
            delivery_take(&f, 0, 1, 0, 0, 0, 0);
            delivery_stop(&f);
            delivery_play(&f);
            delivery_take(&f, pad_x, 1, lp, lp, lp, lp);
            delivery_take(&f, pad_x, 1, lp, 0, 0, 0);
        } else {
            delivery_keys(&f, pad_x);
            for (unsigned i = 0; i < MVC_TRAINING_SAMPLE_LIMIT; ++i)
                assert(delivery_send(&f, f.serial, 1, 1) == MVC_TRAINING_OK && f.out.deliver);
        }
        delivery_wait(&f, (uint16_t)(pad_x | MVC_controls_PAD_Z), 1, both, MVC_controls_HP);
        assert(mvc_reset_restart(&f.reset, f.reset.match_serial) == MVC_reset_OK);
        assert(mvc_reset_complete_teardown(&f.reset, f.reset.token) == MVC_reset_OK);
    }
    assert(f.t.reason == reason && f.pause.screen == MVC_PAUSE_SCREEN_GAME);
    token = f.t.token;
    load = f.reset.token;
    serial = f.serial;
    --f.resident.count;
    assert(mvc_reset_service_load(&f.reset, load, &f.manifest, &f.resident, NULL, 0, &plan)
           == MVC_reset_RESOURCES_MISSING);

    /* Controls. The delivery call ignores Start, the plain pause step runs
     * the torn-down match. */
    delivery_refused(&f, f.serial, 1, MVC_TRAINING_WAIT, 0);
    memcpy(&trial, &f, sizeof trial);
    delivery_keys(&trial, 0);
    assert(mvc_home_pause_step(&trial.pause, &trial.controls, &trial.in, 1, bit,
                               &trial.decision, &game) == MVC_PAUSE_OK && game.deliver);

    restore_poll(&f, token - 1u, start, 1, MVC_PAUSE_ERR_CONTEXT, MVC_PAUSE_SCREEN_GAME, 0);
    restore_poll(&f, 0, start, 1, MVC_PAUSE_ERR_CONTEXT, MVC_PAUSE_SCREEN_GAME, 0);
    restore_poll(&f, token, start, 2, MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_SCREEN_GAME, 0);
    memcpy(&trial, &f, sizeof trial);
    trial.step.owner ^= 1u;
    restore_poll(&trial, token, start, 1, MVC_PAUSE_ERR_CONTEXT, MVC_PAUSE_SCREEN_GAME, 0);
    trial.step.owner ^= 1u;
    trial.step.player ^= 1u;
    restore_poll(&trial, token, start, 1, MVC_PAUSE_ERR_CONTEXT, MVC_PAUSE_SCREEN_GAME, 0);
    assert(mvc_home_practice_restore_poll(&f.step, &f.t, token, NULL, &f.controls, &f.in, 1,
                                          &f.decision) == MVC_PAUSE_ERR_ARGUMENT);
    assert(!f.decision.deliver);
    assert(mvc_home_practice_restore_poll(&f.step, &f.t, token, &f.pause, &f.controls, &f.in, 1,
                                          NULL) == MVC_PAUSE_ERR_ARGUMENT);

    /* Start held since before the load, across a lost pad or under another
     * menu is not a press. */
    if (first) restore_poll(&f, token, start, 1, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_GAME, 0);
    for (uint8_t masked = 0; masked < 2; ++masked) {
        restore_poll(&f, token, 0, 1, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_GAME, 0);
        f.in.connected = (uint8_t)(masked ? 3u : 3u ^ bit);
        f.in.menu_active = masked;
        restore_poll(&f, token, start, 1, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_GAME, 0);
        f.in.connected = 3;
        f.in.menu_active = 0;
        restore_poll(&f, token, start, 1, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_GAME, 0);
    }
    for (unsigned i = 0; i < 600; ++i)
        restore_poll(&f, token, 0, 1, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_GAME, 0);

    if (reason == MVC_TRAINING_REASON_SLOT_FULL) {
        /* Stop drops the interrupted sample under the same token, so an
         * unsafe pause may not repeat its words either. */
        memcpy(&trial, &f, sizeof trial);
        assert(mvc_training_stop(&trial.t) == MVC_TRAINING_OK && trial.t.token == token);
        restore_poll(&trial, token, start, 0, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_PENDING, 0);
        assert(!trial.pause.last_game[player]);
    }
    for (unsigned i = 0; i < 2; ++i)
        restore_poll(&f, token, start, 0, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_PENDING, 0);
    assert(f.pause.last_game[player] == (first ? 0u : both));
    restore_poll(&f, token, start, 1, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_MENU,
                 MVC_PAUSE_INTENT_FREEZE);
    restore_poll(&f, token, 0, 1, MVC_PAUSE_ERR_STATE, MVC_PAUSE_SCREEN_MENU, 0);

    /* Back, Start and Resume all hold in RELEASE. Start returns to the menu. */
    for (unsigned i = 0; i < 3; ++i) {
        static const uint16_t keys[3] = {
            MVC_controls_PAD_B, MVC_controls_PAD_START, MVC_controls_PAD_A
        };
        const uint16_t key = keys[i];
        ExitPoll polls[3];
        memcpy(polls, back, sizeof polls);
        polls[2].keys = key;
        exit_walk(&f, &menu, polls, 3);
        restore_poll(&f, token, key, 1, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_RELEASE, 0);
        restore_poll(&f, token, 0, 1, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_RELEASE, 0);
        if (!i) {
            /* Control: the plain step resumes here. */
            memcpy(&trial, &f, sizeof trial);
            delivery_keys(&trial, 0);
            assert(mvc_home_pause_step(&trial.pause, &trial.controls, &trial.in, 1, bit,
                                       &trial.decision, &game) == MVC_PAUSE_OK);
            assert(game.deliver && trial.decision.intent == MVC_PAUSE_INTENT_RESUME);
            memcpy(&trial, &f, sizeof trial);
            trial.pause.owner ^= 1u;
            restore_poll(&trial, token, start, 1, MVC_PAUSE_ERR_CONTEXT,
                         MVC_PAUSE_SCREEN_RELEASE, 0);
            /* The rest runs on a failed restore. */
            assert(mvc_training_restore_complete(&f.t, token, 0) == MVC_TRAINING_OK);
            restore_poll(&f, token, 0, 1, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_RELEASE, 0);
        }
        restore_poll(&f, token, start, (uint8_t)(i & 1u), MVC_PAUSE_OK, MVC_PAUSE_SCREEN_MENU, 0);
    }
    assert(f.serial == serial && f.t.mode == MVC_TRAINING_MODE_BLOCKED && f.reset.token == load);

    if (leaving) {
        exit_walk(&f, &menu, leave, sizeof leave / sizeof leave[0]);
        restore_poll(&f, token, start, 1, MVC_PAUSE_ERR_STATE, MVC_PAUSE_SCREEN_HANDOFF, 0);
        assert(mvc_training_end(&f.t) == MVC_TRAINING_OK);
        assert(mvc_reset_request_exit(&f.reset, load) == MVC_reset_OK);
        exit_late(&f, token, load, load, &f.manifest, &whole);
        restore_poll(&f, token, start, 1, MVC_PAUSE_ERR_STATE, MVC_PAUSE_SCREEN_HANDOFF, 0);
        assert(mvc_reset_complete_exit(&f.reset, f.reset.token) == MVC_reset_OK);
        assert(f.serial == serial);
        return;
    }

    if (!first) restore_open_menu(&f, loop);
    restore_retry_menu(&f, &menu, &whole);

    /* The pack returns. Back out during the retry, then resume once it ends. */
    exit_walk(&f, &menu, back, sizeof back / sizeof back[0]);
    ++f.resident.count;
    old = token;
    assert(mvc_training_retry_restore(&f.t) == MVC_TRAINING_OK && f.t.token != old);
    token = f.t.token;
    restore_poll(&f, old, start, 1, MVC_PAUSE_ERR_CONTEXT, MVC_PAUSE_SCREEN_RELEASE, 0);
    restart_load(&f.reset, &f.manifest, &f.resident);
    assert(delivery_admit(&f, token, 0) == MVC_reset_OK);
    restore_poll(&f, token, 0, 1, MVC_PAUSE_OK, MVC_PAUSE_SCREEN_RELEASE, 0);
    assert(delivery_release(&f, token, 0) == MVC_reset_OK);
    assert(mvc_training_restore_complete(&f.t, old, 0) == MVC_TRAINING_ERR_STALE);
    restore_poll(&f, token, start, 1, MVC_PAUSE_ERR_STATE, MVC_PAUSE_SCREEN_RELEASE, 0);
    assert(f.serial == serial);
    if (first) assert(delivery_bind(&f) == MVC_TRAINING_OK);
    else {
        /* The interrupted press arrives once, before the Resume neutral. */
        const uint16_t replay = (uint16_t)(loop ? MVC_controls_LP : 0u);
        delivery_take(&f, 0, 1, both, MVC_controls_HP, replay, replay);
        assert(f.pause.screen == MVC_PAUSE_SCREEN_RELEASE);
    }
    delivery_take(&f, 0, 1, 0, 0, 0, 0);
    assert(f.pause.screen == MVC_PAUSE_SCREEN_GAME);
    if (loop) delivery_stop(&f);
    delivery_take(&f, pad_x, 1, lp, lp, 0, 0);

    /* Start during a direct Stop, still unsafe afterwards. The new match may
     * not receive the X that the old one was holding. */
    assert(mvc_training_stop(&f.t) == MVC_TRAINING_OK);
    restore_poll(&f, f.t.token, (uint16_t)(start | pad_x), 0, MVC_PAUSE_OK,
                 MVC_PAUSE_SCREEN_PENDING, 0);
    delivery_restore(&f, MVC_TRAINING_REASON_STOP);
    delivery_take(&f, 0, 0, 0, 0, 0, 0);
    assert(f.pause.screen == MVC_PAUSE_SCREEN_PENDING);
}

static void confirmed_restart(uint8_t owner)
{
    static const mvc_reset_resource assets[] = {
        {1, 2, MVC_reset_RESOURCE_LOGIC}, {2, 3, MVC_reset_RESOURCE_ART},
        {3, 4, MVC_reset_RESOURCE_AUDIO}
    };
    const uint16_t idle[2] = {0, 0};
    uint16_t held[2] = {0, 0};
    mvc_reset_manifest manifest = {0};
    mvc_reset_setup *setup = &manifest.setup;
    mvc_reset_residency resident = {42, assets, 3};
    mvc_reset_session reset;
    mvc_reset_intent intent;
    mvc_scoring_state score, wrong;
    MVC_pause_state pause;
    MVC_pause_decision request, duplicate;
    mvc_controls_state controls;
    mvc_controls_settings profile;
    mvc_controls_input in = {0};
    mvc_controls_output out;
    uint32_t token, serial, fresh = 0;
    uint16_t teardown, release;
    manifest.build_id = 42;
    manifest.required = assets;
    manifest.required_count = 3;
    setup->profiles[0] = 8;
    setup->profiles[1] = 11;
    setup->speed = 2;
    setup->stage = 8;
    setup->timer = 99;
    setup->seed = 42;
    setup->partners[1] = 2;
    setup->uses[0] = 3;
    setup->uses[1] = 5;
    for (uint8_t i = 0; i < 4; ++i) {
        setup->teams[i / 2][i % 2] = mvc_selection_cell_fighter(i);
        setup->facing[i] = (int8_t)(i < 2 ? 1 : -1);
        setup->health[i] = 144;
    }
    assert(mvc_reset_session_init(&reset) == MVC_reset_OK);
    assert(mvc_reset_start(&reset, setup, restart_allowed, setup) == MVC_reset_OK);
    restart_load(&reset, &manifest, &resident);
    assert(mvc_reset_release_match(&reset, reset.token, idle, 0, &manifest, &resident)
           == MVC_reset_OK);
    serial = reset.match_serial;
    /* One earlier scored game makes the two authorities' IDs distinct. */
    assert(mvc_scoring_init(&score, MVC_SCORING_MODE_FIRST_TO_3).status == MVC_SCORING_OK);
    assert(mvc_scoring_match_begin(&score, MVC_SCORING_CONTEXT_VERSUS, &token).status
           == MVC_SCORING_OK);
    assert(mvc_scoring_match_report(&score, token, MVC_SCORING_EVENT_TEAM_KO, owner).status
           == MVC_SCORING_AWARDED);
    assert(mvc_scoring_match_begin(&score, MVC_SCORING_CONTEXT_VERSUS, &token).status
           == MVC_SCORING_OK);
    assert(token != serial);

    mvc_controls_defaults(&profile);
    assert(mvc_controls_init(&controls, &profile) == MVC_controls_OK);
    assert(mvc_pause_init(&pause, MVC_PAUSE_CAP_RESTART, NULL) == MVC_PAUSE_OK);
    assert(move_press(&pause, &controls, owner, MVC_controls_PAD_START)
           == MVC_PAUSE_INTENT_FREEZE);
    move_press(&pause, &controls, owner, MVC_controls_PAD_UP); /* wrap to Restart */
    move_press(&pause, &controls, owner, MVC_controls_PAD_A);
    assert(pause.screen == MVC_PAUSE_SCREEN_CONFIRM);
    move_press(&pause, &controls, owner, 0);
    in.connected = 3;
    in.raw[0] = in.raw[1] = MVC_controls_PAD_NEUTRAL;
    in.raw[owner] ^= MVC_controls_PAD_A;
    assert(mvc_home_pause_step(&pause, &controls, &in, 1, 3, &request, &out) == MVC_PAUSE_OK);
    assert(request.intent == MVC_PAUSE_INTENT_RESTART && request.owner == owner && !out.deliver);

    /* Negative control. Early abandonment leaves the still-live match
     * unable to score after the stale reset request is refused. */
    wrong = score;
    assert(mvc_scoring_navigate(&wrong, MVC_SCORING_NAV_REMATCH).status == MVC_SCORING_NO_AWARD);
    assert(mvc_reset_restart(&reset, token) == MVC_reset_STALE);
    assert(mvc_scoring_match_report(&wrong, token, MVC_SCORING_EVENT_TEAM_KO, owner).status
           == MVC_SCORING_CONFLICT);
    for (unsigned i = 0; i < 4; ++i) {
        mvc_reset_session trial = reset;
        mvc_reset_setup captured = *setup;
        mvc_scoring_state tally = score, before;
        MVC_pause_state menu = pause;
        MVC_pause_decision d = request;
        mvc_reset_result expected = MVC_reset_STALE;
        if (i == 2) {
            ++captured.profiles[owner];
            expected = MVC_reset_SETUP_CHANGED;
        }
        if (i == 3) {
            assert(mvc_scoring_match_report(&tally, token, MVC_SCORING_EVENT_TEAM_KO,
                                             owner).status == MVC_SCORING_AWARDED);
            expected = MVC_reset_BAD_PHASE;
        }
        memcpy(&before, &tally, sizeof before);
        assert(mvc_home_restart(&menu, &d, &trial, &tally, &captured, i == 0 ? token : serial,
                                 i == 1 ? serial : token) == expected);
        assert(menu.screen == MVC_PAUSE_SCREEN_MENU && d.intent == MVC_PAUSE_INTENT_NONE);
        assert(trial.phase == MVC_reset_PHASE_PLAY && trial.token == reset.token);
        assert(!mvc_reset_setup_diff(&trial.setup, setup) && !memcmp(&before, &tally, sizeof before));
        if (i != 3)
            assert(mvc_scoring_match_report(&tally, token, MVC_SCORING_EVENT_TEAM_KO,
                                             owner).status == MVC_SCORING_AWARDED);
    }

    duplicate = request;
    assert(mvc_home_restart(&pause, &request, &reset, &score, setup, serial, token) == MVC_reset_OK);
    assert(score.wins[owner] == 1 && score.latched_event == MVC_SCORING_EVENT_ABANDON);
    assert(mvc_reset_get_intent(&reset, &intent) == MVC_reset_OK);
    assert(intent.kind == MVC_reset_INTENT_TEAR_DOWN && intent.action == MVC_reset_ACTION_RESTART);
    teardown = intent.token;
    assert(mvc_home_restart(&pause, &request, &reset, &score, setup, serial, token)
           == MVC_reset_BAD_PHASE);
    assert(mvc_home_restart(&pause, &duplicate, &reset, &score, setup, serial, token)
           == MVC_reset_BAD_PHASE);
    assert(pause.screen == MVC_PAUSE_SCREEN_HANDOFF && reset.token == teardown);
    assert(mvc_reset_complete_teardown(&reset, teardown) == MVC_reset_OK);
    assert(mvc_reset_complete_teardown(&reset, teardown) == MVC_reset_BAD_PHASE);
    restart_load(&reset, &manifest, &resident);
    release = reset.token;
    assert(mvc_home_restart_release(&reset, &score, teardown, token, idle, 0,
                                    &manifest, &resident, &fresh) == MVC_reset_STALE);
    assert(mvc_home_restart_release(&reset, &score, release, serial, idle, 0,
                                    &manifest, &resident, &fresh) == MVC_reset_STALE);
    held[owner] = MVC_reset_KEY_ACCEPT;
    assert(mvc_home_restart_release(&reset, &score, release, token, held, 0,
                                    &manifest, &resident, &fresh) == MVC_reset_WAITING);
    assert(mvc_home_restart_release(&reset, &score, release, token, idle, 1,
                                    &manifest, &resident, &fresh) == MVC_reset_WAITING);
    resident.count = 2;
    assert(mvc_home_restart_release(&reset, &score, release, token, idle, 0,
                                    &manifest, &resident, &fresh) == MVC_reset_RESOURCES_MISSING);
    assert(!fresh && reset.phase == MVC_reset_PHASE_LOAD && score.match_serial == token);
    resident.count = 3;
    restart_load(&reset, &manifest, &resident);
    release = reset.token;
    assert(mvc_home_restart_release(&reset, &score, release, token, idle, 0,
                                    &manifest, &resident, &fresh) == MVC_reset_OK);
    assert(fresh && fresh != token && score.match_serial == fresh && score.wins[owner] == 1);
    assert(reset.phase == MVC_reset_PHASE_PLAY && reset.match_serial != serial);
    assert(!mvc_reset_setup_diff(&reset.setup, setup));
    assert(mvc_home_restart_release(&reset, &score, release, token, idle, 0,
                                    &manifest, &resident, &fresh) == MVC_reset_STALE);
    assert(mvc_scoring_match_report(&score, token, MVC_SCORING_EVENT_TEAM_KO, owner).status
           == MVC_SCORING_STALE_MATCH);
    assert(mvc_scoring_match_report(&score, fresh, MVC_SCORING_EVENT_TIMEOUT, owner).status
           == MVC_SCORING_AWARDED);
    assert(mvc_scoring_match_report(&score, fresh, MVC_SCORING_EVENT_TIMEOUT, owner).status
           == MVC_SCORING_ALREADY_LATCHED);
    assert(score.wins[owner] == 2 && !score.wins[owner ^ 1u]);
}

static const uint16_t both_accept[2] = {MVC_reset_KEY_ACCEPT, MVC_reset_KEY_ACCEPT};
static const uint16_t neutral[2] = {0, 0};

/* Deliver one unpacked active-low pair. First key is the selected port,
 * second is its peer. Exercise both physical orderings with the same flow. */
typedef struct {
    mvc_reset_session reset;
    mvc_scoring_state score;
    MVC_home_offer_input input;
    mvc_scoring_result result;
    uint32_t token;
    uint8_t port;
} OfferFixture;

static mvc_reset_result offer_pair(OfferFixture *f, uint8_t connected,
    uint16_t first, uint16_t peer, uint32_t queued, uint8_t prepolled)
{
    mvc_controls_input sample = {0};
    sample.connected = connected;
    sample.raw[f->port] = MVC_controls_PAD_NEUTRAL ^ first;
    sample.raw[f->port ^ 1u] = MVC_controls_PAD_NEUTRAL ^ peer;
    return mvc_home_offer_sample(&f->reset, &f->score, f->reset.match_serial,
        f->token, &sample, queued, prepolled, &f->input, &f->result);
}

static void offer_wait(OfferFixture *f, uint16_t first, uint16_t peer)
{
    assert(offer_pair(f, 3, first, peer, 0, 0) == MVC_reset_WAITING);
    assert(!f->result.intents && f->reset.phase == MVC_reset_PHASE_OFFER);
}

static void physical_offer(const mvc_reset_session *reset, const mvc_scoring_state *score,
    uint32_t token, const MVC_home_offer_input *input, uint8_t port, int via_reset)
{
    const uint16_t a = MVC_controls_PAD_A, b = MVC_controls_PAD_B;
    const uint16_t peer = (uint16_t)(score->set_phase == MVC_SCORING_SET_OPEN ? a : 0u);
    uint8_t other = (uint8_t)(1u << (port ^ 1u));
    OfferFixture f = {0};
    MVC_home_offer_input before;
    f.port = port;
    f.reset = *reset;
    f.score = *score;
    f.input = *input;
    f.token = token;
    assert(offer_pair(&f, 3, 0, 0, 0, 0) == MVC_reset_BAD_PHASE);
    assert(mvc_home_offer_begin(&f.input, 4, 1) == MVC_reset_BAD_ARGUMENT);
    assert(mvc_home_offer_begin(&f.input, 1, 1) == MVC_reset_OK);
    assert(mvc_home_offer_begin(&f.input, 0, 0) == MVC_reset_BAD_PHASE);
    before = f.input;
    assert(offer_pair(&f, 4, a, 0, 0, 0) == MVC_reset_BAD_ARGUMENT);
    assert(offer_pair(&f, 3, a, 0, 4, 1) == MVC_reset_BAD_ARGUMENT);
    assert(offer_pair(&f, 3, a, 0, 0, 2) == MVC_reset_BAD_ARGUMENT);
    f.token = 0;
    assert(offer_pair(&f, 3, a, 0, 0, 0) == MVC_reset_STALE);
    f.token = token;
    assert(!memcmp(&before, &f.input, sizeof before) && !f.result.intents);
    /* Neutral already queued, then forced pre-poll. Held into the real
     * screen and released. Retrying Continue on neutral below would advance. */
    assert(offer_pair(&f, 3, 0, 0, 3, 1) == MVC_reset_WAITING);
    assert(offer_pair(&f, 3, a, peer, 3, 1) == MVC_reset_WAITING);
    assert(!f.input.remaining);
    offer_wait(&f, a, peer);
    offer_wait(&f, 0, 0);
    if (score->set_phase == MVC_SCORING_SET_SHOWING) {
        mvc_scoring_state wrong = *score;
        mvc_reset_session old = *reset;
        MVC_home_offer_input unguarded = *input;
        assert(mvc_home_offer(&old, &wrong, old.match_serial, token, MVC_HOME_CONTINUE,
            both_accept, 1, &unguarded, &f.result) == MVC_reset_WAITING);
        assert(mvc_home_offer(&old, &wrong, old.match_serial, token, MVC_HOME_CONTINUE,
            neutral, 0, &unguarded, &f.result) == MVC_reset_OK);
        assert(wrong.set_phase == MVC_SCORING_SET_FINISHED);
        assert(f.score.set_phase == MVC_SCORING_SET_SHOWING);
        offer_wait(&f, a, 0);
        assert(offer_pair(&f, other, a, 0, 0, 0) == MVC_reset_WAITING);
        offer_wait(&f, a, 0); /* reconnect held */
        offer_wait(&f, 0, 0);
        offer_wait(&f, a, a);
        offer_wait(&f, 0, 0);
        offer_wait(&f, MVC_controls_PAD_START, 0);
        offer_wait(&f, a, 0); /* changed without neutral */
        offer_wait(&f, 0, 0);
        assert(f.score.set_phase == MVC_SCORING_SET_SHOWING);
        offer_wait(&f, a, 0);
        offer_wait(&f, a, 0);
        before = f.input;
        assert(offer_pair(&f, 3, 0, 0, 4, 1) == MVC_reset_BAD_ARGUMENT);
        assert(!memcmp(&before, &f.input, sizeof before));
        assert(offer_pair(&f, 3, 0, 0, 0, 1) == MVC_reset_OK);
        assert(f.score.set_phase == MVC_SCORING_SET_FINISHED);
        {
            MVC_home_offer_input active = f.input;
            f.input = before; /* old Continue latch against the new screen */
            assert(offer_pair(&f, 3, 0, 0, 0, 0) == MVC_reset_BAD_PHASE);
            assert(!memcmp(&before, &f.input, sizeof before) && !f.result.intents);
            f.input = active;
        }
        offer_wait(&f, a, 0); /* forced old Continue cannot start a set */
        offer_wait(&f, a, 0);
        offer_wait(&f, 0, 0);
        assert(f.score.set_phase == MVC_SCORING_SET_FINISHED);
        if (via_reset) {
            offer_wait(&f, b, 0);
            assert(offer_pair(&f, 3, 0, 0, 1, 0) == MVC_reset_OK);
            assert(f.result.status == MVC_SCORING_CONFIRM_REQUIRED);
            offer_wait(&f, a, 0); /* queued before Reset prompt */
            offer_wait(&f, a, 0);
            offer_wait(&f, 0, 0);
            offer_wait(&f, 0, a); /* peer cannot confirm */
            offer_wait(&f, 0, 0);
            assert(f.score.pending == MVC_SCORING_CONFIRM_RESET);
            assert(offer_pair(&f, other, 0, 0, 0, 0) == MVC_reset_WAITING);
            offer_wait(&f, 0, 0);
            offer_wait(&f, a, 0); /* unplug revoked confirmation ownership */
            offer_wait(&f, 0, 0);
            offer_wait(&f, 0, b);
            assert(offer_pair(&f, 3, 0, 0, 0, 0) == MVC_reset_OK && !f.score.pending);
            offer_wait(&f, b, 0);
            assert(offer_pair(&f, 3, 0, 0, 0, 0) == MVC_reset_OK);
            assert(f.score.pending == MVC_SCORING_CONFIRM_RESET);
            offer_wait(&f, 0, 0);
        }
        assert(f.score.wins[0] + f.score.wins[1] == 2);
        offer_wait(&f, a, 0); /* distinct Confirm or New Set */
        assert(offer_pair(&f, 3, 0, 0, 1, 1) == MVC_reset_OK);
        assert(f.result.status == MVC_SCORING_CLEARED && !f.score.pending);
        assert(!f.score.wins[0] && !f.score.wins[1]);
        offer_wait(&f, 0, 0);
        offer_wait(&f, a, a);
        offer_wait(&f, a, a);
        offer_wait(&f, 0, 0);
    }
    assert(f.score.set_phase == MVC_SCORING_SET_OPEN);
    assert(!f.reset.votes[0].choice && !f.reset.votes[1].choice);
    offer_wait(&f, MVC_controls_PAD_DOWN, 0);
    offer_wait(&f, 0, 0);
    assert(f.reset.cursor[port] == 1);
    offer_wait(&f, MVC_controls_PAD_UP, 0);
    offer_wait(&f, 0, 0);
    offer_wait(&f, a, 0);
    assert(f.reset.votes[port].choice == MVC_reset_ACTION_REMATCH);
    assert(offer_pair(&f, other, a, 0, 0, 0) == MVC_reset_WAITING);
    assert(!f.reset.votes[port].choice);
    offer_wait(&f, a, a); /* only continuously connected peer gets a vote */
    assert(!f.reset.votes[port].choice &&
           f.reset.votes[port ^ 1u].choice == MVC_reset_ACTION_REMATCH);
    offer_wait(&f, 0, 0);
    assert(offer_pair(&f, 3, a, 0, 0, 0) == MVC_reset_OK);
    assert(f.reset.phase == MVC_reset_PHASE_TEARDOWN);
    assert(offer_pair(&f, 3, a, 0, 0, 0) == MVC_reset_BAD_PHASE);
}

static void finish_set(mvc_reset_session *reset, mvc_scoring_state *score,
                       uint32_t token, int via_reset, MVC_home_offer_input *input)
{
    mvc_scoring_result r;
    mvc_reset_session wrong;
    uint32_t serial = reset->match_serial;
    uint8_t clear = MVC_HOME_NEW_SET;
    assert(score->set_phase == MVC_SCORING_SET_SHOWING);
    assert(mvc_home_offer(reset, score, serial, token, MVC_HOME_VOTE, both_accept, 0, input, &r)
           == MVC_reset_WAITING);
    assert(mvc_home_offer(reset, score, serial, token, MVC_HOME_CONTINUE, both_accept, 0, input, &r)
           == MVC_reset_WAITING);
    assert(mvc_home_offer(reset, score, serial, token, MVC_HOME_CONTINUE, neutral, 1, input, &r)
           == MVC_reset_WAITING);
    assert(score->set_phase == MVC_SCORING_SET_SHOWING);
    assert(mvc_home_offer(reset, score, serial, token, MVC_HOME_CONTINUE, neutral, 0, input, &r)
           == MVC_reset_OK);
    assert(score->set_phase == MVC_SCORING_SET_FINISHED);
    /* Negative control. Polling first irreversibly leaves the offer even
     * though scoring refuses another game in the finished set. */
    wrong = *reset;
    assert(mvc_reset_poll_offer(&wrong, neutral) == MVC_reset_WAITING);
    assert(mvc_reset_poll_offer(&wrong, both_accept) == MVC_reset_OK);
    assert(wrong.phase == MVC_reset_PHASE_TEARDOWN);
    assert(mvc_scoring_navigate(score, MVC_SCORING_NAV_REMATCH).status
           == MVC_SCORING_NEW_SET_REQUIRED);
    assert(mvc_home_offer(reset, score, serial, token, MVC_HOME_VOTE, neutral, 0, input, &r)
           == MVC_reset_WAITING);
    assert(mvc_home_offer(reset, score, serial, token, MVC_HOME_VOTE, both_accept, 0, input, &r)
           == MVC_reset_WAITING);
    if (via_reset) {
        assert(mvc_home_offer(reset, score, serial, token, MVC_HOME_RESET_SCORE, neutral, 0, input, &r)
               == MVC_reset_OK && r.status == MVC_SCORING_CONFIRM_REQUIRED);
        assert(mvc_home_offer(reset, score, serial, token, MVC_HOME_NEW_SET, neutral, 0, input, &r)
               == MVC_reset_BAD_PHASE);
        assert(mvc_home_offer(reset, score, serial, token, MVC_HOME_VOTE, both_accept, 0, input, &r)
               == MVC_reset_WAITING);
        assert(mvc_home_offer(reset, score, serial, token, MVC_HOME_CANCEL_RESET, neutral, 0, input, &r)
               == MVC_reset_OK && !score->pending);
        assert(mvc_home_offer(reset, score, serial, token, MVC_HOME_RESET_SCORE, neutral, 0, input, &r)
               == MVC_reset_OK && r.status == MVC_SCORING_CONFIRM_REQUIRED);
        clear = MVC_HOME_CONFIRM_RESET;
    }
    assert(mvc_home_offer(reset, score, serial, token, clear, both_accept, 0, input, &r)
           == MVC_reset_WAITING);
    assert(mvc_home_offer(reset, score, serial, token, clear, neutral, 1, input, &r)
           == MVC_reset_WAITING);
    assert(score->wins[0] + score->wins[1] == 2 && reset->phase == MVC_reset_PHASE_OFFER);
    assert(mvc_home_offer(reset, score, serial, token, clear, neutral, 0, input, &r) == MVC_reset_OK);
    assert(r.status == MVC_SCORING_CLEARED && !score->wins[0] && !score->wins[1]);
    assert(!reset->votes[0].choice && !reset->votes[1].choice);
    assert(mvc_home_offer(reset, score, serial, token, clear, neutral, 0, input, &r)
           == MVC_reset_BAD_PHASE);
}

static void versus_set(uint8_t winner, int via_reset)
{
    static const mvc_reset_resource assets[] = {
        {1, 2, MVC_reset_RESOURCE_LOGIC}, {2, 3, MVC_reset_RESOURCE_ART},
        {3, 4, MVC_reset_RESOURCE_AUDIO}
    };
    mvc_reset_manifest manifest = {0};
    mvc_reset_residency resident = {42, assets, 3};
    mvc_reset_session reset;
    mvc_scoring_state score;
    mvc_scoring_result r;
    MVC_home_offer_input guard = {0}, *input = &guard;
    uint32_t token;
    uint16_t first[2] = {0, 0};
    const uint16_t invalid[2] = {0x8000, 0};
    first[winner] = MVC_reset_KEY_ACCEPT;
    manifest.build_id = 42;
    manifest.required = assets;
    manifest.required_count = 3;
    manifest.setup.profiles[0] = 8;
    manifest.setup.profiles[1] = 11;
    manifest.setup.speed = 2;
    manifest.setup.stage = 8;
    manifest.setup.timer = 99;
    for (uint8_t i = 0; i < 4; ++i) {
        manifest.setup.teams[i / 2][i % 2] = mvc_selection_cell_fighter(i);
        manifest.setup.facing[i] = (int8_t)(i < 2 ? 1 : -1);
        manifest.setup.health[i] = 144;
    }
    assert(mvc_reset_session_init(&reset) == MVC_reset_OK);
    assert(mvc_reset_start(&reset, &manifest.setup, restart_allowed, &manifest.setup) == MVC_reset_OK);
    restart_load(&reset, &manifest, &resident);
    assert(mvc_reset_release_match(&reset, reset.token, neutral, 0, &manifest, &resident)
           == MVC_reset_OK);
    assert(mvc_scoring_init(&score, MVC_SCORING_MODE_FIRST_TO_2).status == MVC_SCORING_OK);
    /* Start the scoring sequence one ahead of the independent reset serial. */
    assert(mvc_scoring_match_begin(&score, MVC_SCORING_CONTEXT_VERSUS, &token).status
           == MVC_SCORING_OK);
    assert(mvc_scoring_match_report(&score, token, MVC_SCORING_EVENT_DRAW,
                                     MVC_SCORING_NO_SIDE).status == MVC_SCORING_NO_AWARD);
    assert(mvc_scoring_match_begin(&score, MVC_SCORING_CONTEXT_VERSUS, &token).status
           == MVC_SCORING_OK);
    for (unsigned final = 0; final < 2; ++final) {
        uint32_t serial = reset.match_serial, fresh = 0;
        uint8_t event = (uint8_t)(final ? MVC_SCORING_EVENT_TIMEOUT : MVC_SCORING_EVENT_TEAM_KO);
        uint16_t release;
        assert(serial != token);
        assert(mvc_home_verdict(&reset, &score, token, token, event, winner, neutral, input, &r)
               == MVC_reset_STALE);
        assert(mvc_home_verdict(&reset, &score, serial, serial, event, winner, neutral, input, &r)
               == MVC_reset_STALE);
        assert(mvc_home_verdict(&reset, &score, serial, token, MVC_SCORING_EVENT_FIGHTER_KO,
                                winner, neutral, input, &r) == MVC_reset_WAITING);
        assert(mvc_home_verdict(&reset, &score, serial, token, event, winner, invalid, input, &r)
               == MVC_reset_BAD_INPUT && !r.intents);
        assert(score.wins[winner] == final && score.match_phase == MVC_SCORING_MATCH_LIVE);
        assert(reset.phase == MVC_reset_PHASE_PLAY);
        assert(mvc_home_verdict(&reset, &score, serial, token, event, winner, both_accept, input, &r)
               == MVC_reset_OK);
        assert(r.status == (final ? MVC_SCORING_SET_WON : MVC_SCORING_AWARDED));
        assert(mvc_home_verdict(&reset, &score, serial, token, event, winner, neutral, input, &r)
               == MVC_reset_BAD_PHASE && r.status == MVC_SCORING_ALREADY_LATCHED);
        assert(mvc_home_verdict(&reset, &score, serial, token, event, (uint8_t)(winner ^ 1u),
                                neutral, input, &r) == MVC_reset_BAD_PHASE && r.status == MVC_SCORING_CONFLICT);
        assert(score.wins[winner] == final + 1u && !score.wins[winner ^ 1u]);
        physical_offer(&reset, &score, token, input, winner, via_reset);
        if (final) finish_set(&reset, &score, token, via_reset, input);
        else {
            assert(mvc_home_offer(&reset, &score, serial, token, MVC_HOME_VOTE, both_accept, 0, input, &r)
                   == MVC_reset_WAITING); /* held through the verdict */
            assert(mvc_home_offer(&reset, &score, serial, token, MVC_HOME_VOTE, neutral, 0, input, &r)
                   == MVC_reset_WAITING);
        }
        /* Negative control. Skipping the old delivery but forwarding the
         * held pair immediately afterward would count two fresh votes. */
        {
            mvc_reset_session wrong = reset;
            assert(mvc_reset_poll_offer(&wrong, both_accept) == MVC_reset_OK);
            assert(wrong.phase == MVC_reset_PHASE_TEARDOWN);
        }
        assert(mvc_home_offer(&reset, &score, serial, token, MVC_HOME_VOTE, both_accept, 1, input, &r)
               == MVC_reset_WAITING);
        assert(mvc_home_offer(&reset, &score, serial, token, MVC_HOME_VOTE, both_accept, 0, input, &r)
               == MVC_reset_WAITING);
        assert(mvc_home_offer(&reset, &score, serial, token, MVC_HOME_VOTE, first, 0, input, &r)
               == MVC_reset_WAITING);
        assert(!reset.votes[0].choice && !reset.votes[1].choice);
        assert(mvc_home_offer(&reset, &score, serial, token, MVC_HOME_VOTE, neutral, 0, input, &r)
               == MVC_reset_WAITING);
        assert(mvc_home_offer(&reset, &score, serial, token, MVC_HOME_VOTE, first, 0, input, &r)
               == MVC_reset_WAITING && reset.votes[winner].choice == MVC_reset_ACTION_REMATCH);
        assert(mvc_home_offer(&reset, &score, serial, token, MVC_HOME_VOTE, both_accept, 0, input, &r)
               == MVC_reset_OK);
        assert(reset.phase == MVC_reset_PHASE_TEARDOWN && reset.action == MVC_reset_ACTION_REMATCH);
        assert(mvc_reset_complete_teardown(&reset, reset.token) == MVC_reset_OK);
        restart_load(&reset, &manifest, &resident);
        release = reset.token;
        assert(mvc_home_restart_release(&reset, &score, release, token, neutral, 0, &manifest,
                                         &resident, &fresh) == MVC_reset_BAD_PHASE);
        assert(mvc_home_rematch_release(&reset, &score, release, serial, neutral, 0, &manifest,
                                         &resident, &fresh) == MVC_reset_STALE);
        assert(mvc_home_rematch_release(&reset, &score, release, token, first, 0, &manifest,
                                         &resident, &fresh) == MVC_reset_WAITING);
        assert(mvc_home_rematch_release(&reset, &score, release, token, neutral, 1, &manifest,
                                         &resident, &fresh) == MVC_reset_WAITING);
        assert(!fresh && reset.phase == MVC_reset_PHASE_RELEASE);
        assert(mvc_home_rematch_release(&reset, &score, release, token, neutral, 0, &manifest,
                                         &resident, &fresh) == MVC_reset_OK);
        assert(fresh != token && !mvc_reset_setup_diff(&reset.setup, &manifest.setup));
        assert(mvc_home_verdict(&reset, &score, serial, token, event, winner, neutral, input, &r)
               == MVC_reset_STALE);
        assert(score.wins[winner] == (final ? 0u : 1u));
        token = fresh;
    }
}

/* Everything one Change Team handoff reads. Uses and health are synthetic. */
typedef struct {
    mvc_reset_session reset;
    MVC_selection_state pick;
    mvc_reset_setup fresh;
    uint32_t token;
    uint16_t select;
    uint16_t session; /* the adapter's own record for the live offer */
} TeamFixture;

typedef struct {
    const mvc_reset_setup *want;
    uint8_t allow, calls;
} TeamGate;

static uint8_t team_eligible(void *context, const mvc_reset_setup *candidate)
{
    TeamGate *gate = context;
    ++gate->calls;
    return (uint8_t)(gate->allow && (!gate->want || !mvc_reset_setup_diff(gate->want, candidate)));
}

/* Both pads pick at once. With a previous setup each first pick moves one
 * cell right and each partner one down. reversed is a mask of sides. */
static void team_select(MVC_selection_state *s, uint16_t session, const uint8_t buttons[2][2],
    unsigned reversed, const MVC_selection_setup *previous, MVC_selection_intent *commit)
{
    const MVC_selection_config build = {
        MVC_selection_ALL_FIGHTERS, MVC_selection_NAMED_PARTNERS, 42, 1u << 8,
        MVC_selection_ATTACKS ^ MVC_selection_BUTTON6, MVC_selection_BUTTON6, session,
        {0, 1}, MVC_selection_ALLOW_VS_SWAP, 0
    };
    MVC_secrets_config policy;
    uint16_t dropped = 1;
    mvc_secrets_default_config(&policy);
    assert(mvc_home_select_begin(s, &build, &policy, MVC_secrets_ORIGINAL, MVC_secrets_VERSUS,
                                 previous, &dropped) == MVC_selection_OK && !dropped);
    for (unsigned step = 0; step < 7; ++step) {
        uint16_t held[2];
        for (unsigned p = 0; p < 2; ++p) {
            unsigned keys = MVC_selection_BUTTON1;
            if (step == 0) keys = previous ? MVC_selection_RIGHT : 0u;
            else if (step < 3) keys <<= buttons[p][step - 1u];
            else if (step == 3) keys = (reversed >> p) & 1u ? MVC_selection_DOWN : 0u;
            else if (step == 5) keys = previous ? MVC_selection_DOWN : 0u;
            held[p] = (uint16_t)keys;
        }
        assert(mvc_selection_update(s, neutral, commit) == MVC_selection_OK);
        assert(commit->kind == MVC_selection_INTENT_NONE);
        assert(mvc_selection_update(s, held, commit) == MVC_selection_OK);
        assert(commit->kind == (step == 6 ? MVC_selection_INTENT_COMMIT : MVC_selection_INTENT_NONE));
    }
}

/* The game reports the sides in swapped in the opposite order. */
static void team_load(MVC_selection_state *s, const MVC_selection_intent *commit,
                      unsigned swapped, uint32_t resident)
{
    MVC_selection_observed seen = {0};
    MVC_selection_intent intent;
    seen.token = commit->token;
    seen.resident = resident;
    seen.stage = 8;
    for (unsigned p = 0; p < 2; ++p) {
        seen.partner[p] = commit->setup.partner[p];
        for (unsigned i = 0; i < 2; ++i)
            seen.fighters[p][i] = commit->setup.fighters[p][i ^ ((swapped >> p) & 1u)];
    }
    assert(mvc_selection_report_load(s, &seen, &intent) == MVC_selection_OK);
    assert(intent.kind == (resident == MVC_selection_ALL_RESOURCES ?
                           MVC_selection_INTENT_START : MVC_selection_INTENT_NONE));
}

/* cells and buttons are in pick order, order is the final reversed mask. */
static void team_check(const mvc_reset_setup *s, const uint8_t cells[4],
                       const uint8_t buttons[2][2], unsigned order, uint8_t partner)
{
    assert(s->seed == 42 && s->stage == 8 && s->setting_count == 6);
    for (unsigned p = 0; p < 2; ++p) {
        assert(s->partners[p] == partner);
        for (unsigned i = 0; i < 2; ++i) {
            unsigned from = i ^ ((order >> p) & 1u), n = 2u * p + i;
            assert(s->teams[p][i] == mvc_selection_cell_fighter(cells[2u * p + from]));
            assert(s->settings[n].key == n + 1u && s->settings[n].value == buttons[p][from]);
        }
    }
    assert(s->settings[4].key == 9 && s->settings[4].value == 40);
    assert(s->settings[5].key == 12 && s->settings[5].value == 7);
}

static void team_refused(const TeamFixture *from, mvc_reset_result expected)
{
    TeamFixture f;
    TeamGate gate = {NULL, (uint8_t)(expected != MVC_reset_INELIGIBLE), 0};
    memcpy(&f, from, sizeof f);
    assert(mvc_home_change_team(&f.reset, f.select, &f.pick, f.session, f.token, &f.fresh,
                                team_eligible, &gate) == expected);
    assert(!memcmp(&f, from, sizeof f));
    assert(gate.calls == (expected == MVC_reset_INELIGIBLE));
}

/* Submits in place. Eligibility must see the exact expected setup once. */
static void team_accept(TeamFixture *f)
{
    mvc_reset_setup want = f->fresh;
    TeamGate gate = {NULL, 1, 0};
    assert(mvc_home_selected_setup(&f->pick, f->token, &want) == MVC_reset_OK);
    gate.want = &want;
    assert(mvc_home_change_team(&f->reset, f->select, &f->pick, f->session, f->token, &f->fresh,
                                team_eligible, &gate) == MVC_reset_OK && gate.calls == 1);
    assert(!mvc_reset_setup_diff(&f->reset.setup, &want));
    assert(f->reset.phase == MVC_reset_PHASE_TEARDOWN && f->reset.action == MVC_reset_ACTION_TEAM);
}

/* Outside SELECT_TEAM neither the current callback nor the old one acts. */
static void team_late(const TeamFixture *f, const TeamFixture *old)
{
    TeamFixture t = *old;
    t.reset = f->reset;
    team_refused(f, MVC_reset_BAD_PHASE);
    team_refused(&t, MVC_reset_BAD_PHASE);
}

/* from has just entered SELECT_TEAM and still holds the first match's pick.
 * Cancel a loaded selection, reopen and replace it. Every stale value below
 * is one the adapter really held for the cancelled offer. */
static void team_cancel(const TeamFixture *from, uint8_t owner, const uint8_t cells[4],
    const uint8_t buttons[2][2][2], const mvc_reset_manifest *match,
    const mvc_reset_residency *resident)
{
    const unsigned mine = 1u << owner;
    const MVC_selection_setup *previous = mvc_selection_started(&from->pick, from->token);
    mvc_reset_manifest manifest = *match;
    MVC_selection_intent commit;
    TeamFixture f = *from, old, t;
    uint16_t held[2] = {MVC_reset_KEY_ACCEPT, MVC_reset_KEY_ACCEPT};
    assert(previous);

    team_select(&f.pick, 2, buttons[0], mine, previous, &commit);
    f.session = 2;
    f.token = commit.token;
    team_load(&f.pick, &commit, 0, MVC_selection_ALL_RESOURCES);
    old = f;
    t = old;
    team_accept(&t); /* control: good until the cancel */

    assert(mvc_reset_cancel_select(&f.reset, f.select, held) == MVC_reset_OK);
    f.session = 0; /* the caller revokes its record */
    assert(f.reset.phase == MVC_reset_PHASE_OFFER);
    team_late(&f, &old);
    /* Confirm stays held, even while the owner moves onto Change Team. */
    for (unsigned i = 0; i < 4; ++i) {
        held[owner] = (uint16_t)(MVC_reset_KEY_ACCEPT | (i == 1 ? MVC_reset_KEY_DOWN : 0u));
        assert(mvc_reset_poll_offer(&f.reset, held) == MVC_reset_WAITING);
        assert(f.reset.phase == MVC_reset_PHASE_OFFER && f.reset.cursor[owner] == (i > 0));
        assert(!f.reset.votes[0].choice && !f.reset.votes[1].choice);
    }
    assert(mvc_reset_poll_offer(&f.reset, neutral) == MVC_reset_WAITING);
    held[owner ^ 1u] = 0;
    assert(mvc_reset_poll_offer(&f.reset, held) == MVC_reset_OK);
    assert(f.reset.phase == MVC_reset_PHASE_SELECT_TEAM && f.reset.token != old.select);
    f.select = f.reset.token;
    team_refused(&f, MVC_reset_STALE); /* reopened, no selection bound yet */

    team_select(&f.pick, 3, buttons[1], 3u ^ mine, previous, &commit);
    f.session = 3;
    f.token = commit.token;
    team_load(&f.pick, &commit, 0, MVC_selection_ALL_RESOURCES);
    assert(f.session != f.select && f.token != old.token);
    assert(mvc_selection_started(&old.pick, old.token)); /* still valid on its own */
    /* Bit 0 is the old reset token, bit 1 the old selection with its own
     * commit, bit 2 the old session ID. So 1 is a stale reset alone and 2 a
     * stale selection alone. Control 6 takes the ID from the callback, which
     * the adapter must never do, and shows that only the live ID refuses 2. */
    for (unsigned n = 1; n < 8; ++n) {
        t = f;
        if (n & 1u) t.select = old.select;
        if (n & 2u) {
            t.pick = old.pick;
            t.token = old.token;
        }
        if (n & 4u) t.session = old.session;
        if (n == 6) team_accept(&t);
        else team_refused(&t, MVC_reset_STALE);
    }
    /* The two picks differ, so a wrong replacement would show below. */
    assert(memcmp(old.pick.setup.fighters, f.pick.setup.fighters, sizeof f.pick.setup.fighters));

    team_accept(&f);
    team_check(&f.reset.setup, cells, buttons[1], 3u ^ mine, 1);
    manifest.setup = f.reset.setup;
    team_late(&f, &old);
    assert(mvc_reset_complete_teardown(&f.reset, f.reset.token) == MVC_reset_OK);
    team_late(&f, &old);
    restart_load(&f.reset, &manifest, resident);
    team_late(&f, &old);
    assert(mvc_reset_release_match(&f.reset, f.reset.token, neutral, 0, &manifest, resident)
           == MVC_reset_OK && f.reset.phase == MVC_reset_PHASE_PLAY);
    team_late(&f, &old);
    assert(!mvc_reset_setup_diff(&f.reset.setup, &manifest.setup));
}

static void change_team(uint8_t owner)
{
    static const mvc_reset_resource assets[] = {
        {1, 2, MVC_reset_RESOURCE_LOGIC}, {2, 3, MVC_reset_RESOURCE_ART},
        {3, 4, MVC_reset_RESOURCE_AUDIO}
    };
    static const uint8_t buttons[2][2][2] = {{{0, 1}, {2, 3}}, {{4, 0}, {3, 1}}};
    static const uint8_t opening[4] = {1, 4, 7, 10}; /* arcade cursors */
    static const mvc_reset_setting unrelated[2] = {{9, 40}, {12, 7}};
    const unsigned mine = 1u << owner;
    mvc_reset_manifest manifest = {.build_id = 42, .required = assets, .required_count = 3};
    mvc_reset_residency resident = {42, assets, 3};
    mvc_reset_setup prior, want;
    MVC_selection_intent commit;
    MVC_selection_state old;
    TeamFixture f, t, before;
    TeamGate gate = {NULL, 1, 0};
    uint8_t cells[4];
    uint16_t held[2] = {0, 0};
    uint32_t old_token, old_commit;
    memset(&f, 0, sizeof f);
    f.fresh.profiles[0] = 8;
    f.fresh.profiles[1] = 11;
    f.fresh.speed = 2;
    f.fresh.timer = 99;
    f.fresh.setting_count = 2;
    memcpy(f.fresh.settings, unrelated, sizeof unrelated);
    f.fresh.uses[0] = f.fresh.uses[1] = 3;
    for (unsigned i = 0; i < 4; ++i) {
        f.fresh.facing[i] = (int8_t)(i < 2 ? 1 : -1);
        f.fresh.health[i] = 144;
    }

    /* First match. The owner's side reverses its order. */
    team_select(&f.pick, 1, buttons[0], mine, NULL, &commit);
    team_load(&f.pick, &commit, 0, MVC_selection_ALL_RESOURCES);
    old_token = commit.token;
    manifest.setup = f.fresh;
    assert(mvc_home_selected_setup(&f.pick, old_token, &manifest.setup) == MVC_reset_OK);
    team_check(&manifest.setup, opening, buttons[0], mine, 0);
    prior = manifest.setup;
    assert(mvc_reset_start(&f.reset, &prior, restart_allowed, &prior) == MVC_reset_OK);
    restart_load(&f.reset, &manifest, &resident);
    assert(mvc_reset_release_match(&f.reset, f.reset.token, neutral, 0, &manifest, &resident)
           == MVC_reset_OK);
    assert(mvc_reset_match_complete(&f.reset, f.reset.match_serial, neutral) == MVC_reset_OK);
    held[owner] = MVC_reset_KEY_DOWN;
    assert(mvc_reset_poll_offer(&f.reset, held) == MVC_reset_WAITING);
    held[owner] = MVC_reset_KEY_ACCEPT;
    assert(mvc_reset_poll_offer(&f.reset, held) == MVC_reset_OK);
    assert(f.reset.phase == MVC_reset_PHASE_SELECT_TEAM);
    f.select = f.reset.token;
    memcpy(&old, &f.pick, sizeof old);

    /* Only the peer picks reversed. The game then swaps the owner's side. */
    for (unsigned p = 0; p < 2; ++p) {
        unsigned point = p == owner;
        cells[2u * p] = (uint8_t)(opening[2u * p + point] + 1u);
        cells[2u * p + 1u] = opening[2u * p + (point ^ 1u)];
        f.fresh.uses[p] = 5;
        f.fresh.health[2u * p] = 150;
    }
    f.token = old_token;
    team_cancel(&f, owner, cells, buttons, &manifest, &resident);
    team_select(&f.pick, 2, buttons[1], 3u ^ mine, mvc_selection_started(&f.pick, old_token), &commit);
    f.session = 2;
    assert(f.session != f.select); /* independent counters */
    f.token = old_commit = commit.token;
    team_load(&f.pick, &commit, mine, MVC_selection_ALL_RESOURCES ^ MVC_selection_RESOURCE(4, 1));
    team_refused(&f, MVC_reset_BAD_PHASE); /* not STARTED yet */
    /* Abandon that load and confirm the same partners in the same session. */
    assert(mvc_selection_reselect(&f.pick, old_commit, &commit) == MVC_selection_OK);
    assert(mvc_selection_update(&f.pick, neutral, &commit) == MVC_selection_OK);
    held[0] = held[1] = MVC_selection_BUTTON1;
    assert(mvc_selection_update(&f.pick, held, &commit) == MVC_selection_OK);
    assert(commit.kind == MVC_selection_INTENT_COMMIT && commit.token != old_commit);
    assert(commit.token >> 16 == old_commit >> 16);
    f.token = commit.token;
    team_load(&f.pick, &commit, mine, MVC_selection_ALL_RESOURCES);
    t = f;
    t.token = old_commit;
    team_refused(&t, MVC_reset_STALE);

    for (unsigned i = 0; i < 3; ++i) { /* stale reset, selection, then both */
        t = f;
        if (i != 1) --t.select;
        if (i != 0) t.token = old_token;
        team_refused(&t, MVC_reset_STALE);
    }
    for (unsigned i = 0; i < 4; ++i) {
        t = f;
        t.pick.setup.buttons[i / 2][i % 2] = MVC_selection_BUTTON_UNKNOWN;
        team_refused(&t, MVC_reset_BAD_SETUP);
    }
    for (unsigned i = 0; i < 13; ++i) { /* outside a team change */
        t = f;
        switch (i) {
        case 0: ++t.fresh.speed; break;
        case 1: --t.fresh.timer; break;
        case 2: ++t.fresh.profiles[owner]; break;
        case 3: ++t.fresh.meter[owner]; break;
        case 4: ++t.fresh.camera[owner]; break;
        case 5: t.fresh.facing[owner] = -1; t.fresh.facing[3] = 1; break;
        case 6: ++t.fresh.settings[1].value; break;
        case 7: ++t.fresh.settings[1].key; break;
        case 8: t.fresh.setting_count = 1; t.fresh.settings[1] = t.fresh.settings[2]; break;
        case 9: t.fresh.setting_count = 3; t.fresh.settings[2].key = 20; break;
        case 10: ++t.pick.setup.seed; break;
        case 11: ++t.pick.setup.stage; break;
        default: /* the previous match never recorded its confirmations */
            memcpy(t.reset.setup.settings, f.fresh.settings, sizeof f.fresh.settings);
            t.reset.setup.setting_count = f.fresh.setting_count;
            break;
        }
        team_refused(&t, MVC_reset_SCOPE);
    }
    t = f;
    t.fresh = f.reset.setup; /* the old block already has keys 1..4 */
    team_refused(&t, MVC_reset_BAD_SETUP);
    t = f;
    t.fresh.setting_count = 5;
    for (unsigned i = 2; i < 5; ++i) t.fresh.settings[i].key = (uint16_t)(20u + i);
    team_refused(&t, MVC_reset_CAPACITY);
    t = f;
    t.reset.phase = MVC_reset_PHASE_SELECT_STAGE;
    team_refused(&t, MVC_reset_BAD_PHASE);
    team_refused(&f, MVC_reset_INELIGIBLE);
    memcpy(&before, &f, sizeof before);
    for (unsigned i = 0; i < 4; ++i)
        assert(mvc_home_change_team(i == 0 ? NULL : &f.reset, f.select, i == 1 ? NULL : &f.pick,
                                    f.session, f.token, i == 2 ? NULL : &f.fresh,
                                    i == 3 ? NULL : team_eligible, &gate) == MVC_reset_BAD_ARGUMENT);
    assert(!gate.calls && !memcmp(&before, &f, sizeof f));

    /* A kept copy of the first selection is still valid with its own token.
     * Only the live offer's session ID refuses it. */
    want = f.fresh;
    assert(mvc_home_selected_setup(&old, old_token, &want) == MVC_reset_OK);
    assert(!(mvc_reset_setup_diff(&want, &prior) & MVC_reset_DIFF_TEAMS));
    t = f;
    memcpy(&t.pick, &old, sizeof old);
    t.token = old_token;
    team_refused(&t, MVC_reset_STALE);
    t.session = 0; /* revoked by cancel */
    team_refused(&t, MVC_reset_STALE);
    /* Wrong origin, although the current selection and its token agree. */
    for (unsigned i = 0; i < 4; ++i) {
        t = f;
        t.session = (uint16_t)(i == 3 ? f.select : i == 2 ? 3u : i);
        team_refused(&t, MVC_reset_STALE);
    }
    /* Zero is never an origin, even if a selection was begun with it. */
    t = f;
    t.session = t.pick.config.session = 0;
    t.token &= UINT16_MAX;
    assert(mvc_selection_started(&t.pick, t.token));
    team_refused(&t, MVC_reset_STALE);

    want = f.fresh;
    assert(mvc_home_selected_setup(&f.pick, f.token, &want) == MVC_reset_OK);
    gate.want = &want;
    gate.calls = 0;
    assert(mvc_home_change_team(&f.reset, f.select, &f.pick, f.session, f.token, &f.fresh,
                                team_eligible, &gate) == MVC_reset_OK && gate.calls == 1);
    team_check(&f.reset.setup, cells, buttons[1], 3, 1);
    assert(mvc_reset_setup_diff(&prior, &f.reset.setup) ==
           (MVC_reset_DIFF_TEAMS | MVC_reset_DIFF_PARTNERS | MVC_reset_DIFF_USES |
            MVC_reset_DIFF_HEALTH | MVC_reset_DIFF_SETTINGS));
    assert(f.reset.phase == MVC_reset_PHASE_TEARDOWN && f.reset.action == MVC_reset_ACTION_TEAM);
    assert(!memcmp(&before.pick, &f.pick, sizeof f.pick));
    assert(!memcmp(&before.fresh, &f.fresh, sizeof f.fresh));
    team_refused(&f, MVC_reset_BAD_PHASE); /* a repeated callback */
    manifest.setup = f.reset.setup;
    assert(mvc_reset_complete_teardown(&f.reset, f.reset.token) == MVC_reset_OK);
    restart_load(&f.reset, &manifest, &resident);
    assert(mvc_reset_release_match(&f.reset, f.reset.token, neutral, 0, &manifest, &resident)
           == MVC_reset_OK && f.reset.phase == MVC_reset_PHASE_PLAY);
}

/* Expected prompts come only from the test's own button-to-action table. */
static void prompt_check(const mvc_controls_settings *settings, uint8_t port,
                         const uint8_t action[MVC_controls_BTN_COUNT])
{
    static const uint8_t keys[MVC_controls_BTN_COUNT] = {
        MVC_PAUSE_BUTTON_A, MVC_PAUSE_BUTTON_B, MVC_PAUSE_BUTTON_C, MVC_PAUSE_BUTTON_X,
        MVC_PAUSE_BUTTON_Y, MVC_PAUSE_BUTTON_Z, MVC_PAUSE_BUTTON_L, MVC_PAUSE_BUTTON_R
    };
    for (uint8_t credit = 0; credit < 2; ++credit) {
        MVC_pause_bindings want = {{0}, 0, 0}, got;
        for (unsigned b = 0; b < MVC_controls_BTN_COUNT; ++b) {
            if (credit && b == MVC_controls_BTN_L) continue; /* coin */
            if (action[b] >= MVC_controls_ACT_LP && action[b] <= MVC_controls_ACT_HK)
                want.attack[action[b] - MVC_controls_ACT_LP] = keys[b];
            else if (action[b] == MVC_controls_ACT_TAG) want.tag = keys[b];
            else if (action[b] == MVC_controls_ACT_PARTNER) want.partner = keys[b];
        }
        memset(&got, 0xa5, sizeof got);
        assert(mvc_home_prompts(settings, port, credit, &got));
        assert(!memcmp(&got, &want, sizeof got));
    }
}

static void prompt_remaps(uint8_t port)
{
    static const uint8_t extras[] = {
        MVC_controls_ACT_NONE, MVC_controls_ACT_TAG, MVC_controls_ACT_PARTNER,
        MVC_controls_ACT_TWO_PUNCH, MVC_controls_ACT_THREE_PUNCH
    };
    /* No attack shares a button with the Classic layout. */
    static const uint8_t other[MVC_controls_BTN_COUNT] = {
        MVC_controls_ACT_LP, MVC_controls_ACT_MP, MVC_controls_ACT_HP,
        MVC_controls_ACT_LK, MVC_controls_ACT_MK, MVC_controls_ACT_HK,
        MVC_controls_ACT_PARTNER, MVC_controls_ACT_TAG
    };
    const uint8_t peer = (uint8_t)(port ^ 1u);
    /* Every shortcut pair on L and the spare button, every spare position,
     * then every button pair. Only an attack moving to L is refused. */
    for (unsigned n = 0; n < 25u * MVC_controls_BTN_COUNT; ++n) {
        const uint8_t left = extras[n % 5u], right = extras[n / 5u % 5u];
        const unsigned spare = n / 25u;
        uint8_t base[MVC_controls_BTN_COUNT] = {
            MVC_controls_ACT_LK, MVC_controls_ACT_MK, MVC_controls_ACT_HK,
            MVC_controls_ACT_LP, MVC_controls_ACT_MP, MVC_controls_ACT_HP, 0, 0
        };
        if (spare == MVC_controls_BTN_L || (left && left == right)) continue;
        base[MVC_controls_BTN_L] = left;
        base[MVC_controls_BTN_R] = base[spare];
        base[spare] = right;
        for (uint8_t a = 0; a < MVC_controls_BTN_COUNT; ++a)
            for (uint8_t b = (uint8_t)(a + 1u); b < MVC_controls_BTN_COUNT; ++b) {
                mvc_controls_settings draft;
                uint8_t action[MVC_controls_BTN_COUNT];
                const int to_left = a == MVC_controls_BTN_L ? base[b] :
                    b == MVC_controls_BTN_L ? base[a] : MVC_controls_ACT_NONE;
                const int refused = to_left >= MVC_controls_ACT_LP &&
                                    to_left <= MVC_controls_ACT_HK;
                mvc_controls_defaults(&draft);
                memcpy(draft.port[port].action, base, sizeof base);
                memcpy(draft.port[peer].action, other, sizeof other);
                memcpy(action, base, sizeof base);
                if (!refused) {
                    action[a] = base[b];
                    action[b] = base[a];
                }
                assert(mvc_controls_swap(&draft, port, a, b, 0) ==
                       (refused ? MVC_controls_COIN_RESERVED : MVC_controls_OK));
                prompt_check(&draft, port, action);
                prompt_check(&draft, peer, other);
            }
    }
}

static void prompt_refused(const mvc_controls_settings *settings, uint8_t port, uint8_t credit)
{
    MVC_pause_bindings got, before;
    memset(&before, 0xa5, sizeof before);
    got = before;
    assert(!mvc_home_prompts(settings, port, credit, &got));
    assert(!memcmp(&got, &before, sizeof got));
}

static void prompt_rejects(void)
{
    /* One bad edit each, from Classic with Tag on L and Partner on R. */
    static const struct { uint8_t button, action, reason; } bad[] = {
        {MVC_controls_BTN_A, MVC_controls_ACT_LP, MVC_controls_DUPLICATE},
        {MVC_controls_BTN_R, MVC_controls_ACT_LK, MVC_controls_DUPLICATE},
        {MVC_controls_BTN_R, MVC_controls_ACT_TAG, MVC_controls_DUPLICATE},
        {MVC_controls_BTN_A, MVC_controls_ACT_NONE, MVC_controls_MISSING_ATTACK},
        {MVC_controls_BTN_L, MVC_controls_ACT_LP, MVC_controls_COIN_RESERVED},
        {MVC_controls_BTN_R, MVC_controls_ACT_COUNT, MVC_controls_BAD_ACTION},
        {MVC_controls_BTN_R, MVC_controls_ACT_COIN, MVC_controls_BAD_ACTION}
    };
    mvc_controls_settings good, draft;
    mvc_controls_defaults(&good);
    for (unsigned p = 0; p < MVC_controls_PORTS; ++p) {
        good.port[p].action[MVC_controls_BTN_L] = MVC_controls_ACT_TAG;
        good.port[p].action[MVC_controls_BTN_R] = MVC_controls_ACT_PARTNER;
    }
    for (uint8_t port = 0; port < MVC_controls_PORTS; ++port) {
        prompt_check(&good, port, good.port[port].action);
        assert(!mvc_home_prompts(&good, port, 0, NULL));
        prompt_refused(&good, port, 2);
        prompt_refused(&good, port, UINT8_MAX);
        for (uint8_t credit = 0; credit < 2; ++credit) {
            prompt_refused(NULL, port, credit);
            prompt_refused(&good, MVC_controls_PORTS, credit);
            prompt_refused(&good, UINT8_MAX, credit);
            /* Damage on either port refuses both. */
            for (unsigned p = 0; p < MVC_controls_PORTS; ++p) {
                for (unsigned i = 0; i < sizeof bad / sizeof bad[0]; ++i) {
                    draft = good;
                    draft.port[p].action[bad[i].button] = bad[i].action;
                    assert((int)mvc_controls_validate(&draft) == bad[i].reason);
                    prompt_refused(&draft, port, credit);
                }
                draft = good;
                draft.port[p].profile = UINT8_MAX;
                prompt_refused(&draft, port, credit);
            }
        }
    }
}

/* Pause pages behind delayed plots. Serials are the test's own counters. */
typedef struct {
    MVC_home_pause_gate gate;
    MVC_pause_state pause;
    mvc_controls_state controls;
    MVC_pause_decision d;
    mvc_controls_output game;
    uint32_t started, shown;
    uint8_t owner, connected;
} GateFixture;

static int gate_same(const MVC_home_pause_gate *a, const MVC_home_pause_gate *b)
{
    return a->generation == b->generation && a->serial == b->serial && a->phase == b->phase &&
           a->remaining == b->remaining && a->connected == b->connected;
}

static mvc_controls_input gate_input(const GateFixture *f, uint16_t first, uint16_t peer)
{
    mvc_controls_input in = {0};
    in.raw[f->owner] = MVC_controls_PAD_NEUTRAL ^ first;
    in.raw[f->owner ^ 1u] = MVC_controls_PAD_NEUTRAL ^ peer;
    in.connected = f->connected;
    in.start_mode = MVC_controls_START_PAUSE;
    return in;
}

static void gate_deliver(GateFixture *f, const mvc_controls_input *in, uint8_t safe)
{
    assert(mvc_home_pause_step(&f->pause, &f->controls, in, safe, (uint8_t)(1u << f->owner),
                               &f->d, &f->game) == MVC_PAUSE_OK);
}

/* The adapter's sample path. Returns whether HOME-05 saw the sample. */
static int gate_poll(GateFixture *f, uint16_t first, uint16_t peer, uint8_t safe)
{
    const mvc_controls_input in = gate_input(f, first, peer);
    if (!mvc_home_pause_gate_sample(&f->gate, &in, safe)) return 0;
    gate_deliver(f, &in, safe);
    return 1;
}

/* Negative control. The screen the same sample reaches without the gate. */
static uint8_t gate_bypass(const GateFixture *from, uint16_t first, uint16_t peer)
{
    GateFixture f = *from;
    const mvc_controls_input in = gate_input(&f, first, peer);
    gate_deliver(&f, &in, 1);
    return f.pause.screen;
}

/* Request, fail one plot, plot, then show it. Every second page is first seen
 * through a blink, which plots the same list again under a later serial. */
static void gate_page(GateFixture *f, uint32_t unpublished)
{
    MVC_home_pause_gate before;
    const uint32_t old = f->gate.generation;
    const uint32_t now = mvc_home_pause_gate_request(&f->gate, f->started);
    assert(now && now != old);
    before = f->gate;
    assert(!mvc_home_pause_gate_bind(&f->gate, now, f->started)); /* plot returned 0 */
    assert(!mvc_home_pause_gate_bind(&f->gate, now, f->started - 1u));
    assert(!mvc_home_pause_gate_bind(&f->gate, old, f->started + 1u));
    assert(!mvc_home_pause_gate_shown(&f->gate, now, f->started, 0));
    assert(!gate_poll(f, 0, 0, 1) && gate_same(&before, &f->gate));

    ++f->started;
    assert(mvc_home_pause_gate_bind(&f->gate, now, f->started));
    before = f->gate;
    assert(!mvc_home_pause_gate_bind(&f->gate, now, f->started + 1u));
    assert(!mvc_home_pause_gate_shown(&f->gate, now, f->shown, 0)); /* old picture */
    assert(!mvc_home_pause_gate_shown(&f->gate, now, f->started - 1u, 0));
    assert(!mvc_home_pause_gate_shown(&f->gate, old, f->started, 0));
    assert(!mvc_home_pause_gate_shown(&f->gate, now, f->started, 6));
    assert(!mvc_home_pause_gate_shown(&f->gate, now, f->started, UINT32_MAX));
    assert(!gate_poll(f, 0, 0, 1) && gate_same(&before, &f->gate));

    f->started += now & 1u;
    f->shown = f->started;
    assert(mvc_home_pause_gate_shown(&f->gate, now, f->shown, unpublished));
    before = f->gate;
    assert(!mvc_home_pause_gate_shown(&f->gate, now, f->shown, 0)); /* repeated */
    assert(gate_same(&before, &f->gate) && f->gate.remaining == unpublished);
}

/* One fresh press that changes the page, still held when it is shown. */
static void gate_step(GateFixture *f, uint16_t key)
{
    assert(gate_poll(f, key, 0, 1) && !f->game.deliver);
    gate_page(f, 0);
    assert(!gate_poll(f, key, 0, 1));
    assert(gate_poll(f, 0, 0, 1) && !f->game.deliver && !f->d.menu_edges);
}

static void gate_open(GateFixture *f, uint8_t owner, uint32_t serial)
{
    static const GateFixture empty = {0};
    mvc_controls_settings profile;
    *f = empty;
    f->owner = owner;
    f->connected = 3;
    f->started = f->shown = serial;
    mvc_controls_defaults(&profile);
    assert(mvc_controls_init(&f->controls, &profile) == MVC_controls_OK);
    assert(mvc_controls_set_route(&f->controls, 1, 0) == MVC_controls_OK);
    assert(mvc_pause_init(&f->pause, MVC_PAUSE_CAP_PRACTICE, NULL) == MVC_PAUSE_OK);
    /* A closed gate is transparent. The last real gameplay sample holds X. */
    assert(gate_poll(f, MVC_controls_PAD_X, 0, 1) && f->game.deliver);
    assert(f->game.pressed[owner ^ 1u] == MVC_controls_LP);
    assert(gate_poll(f, MVC_controls_PAD_X | MVC_controls_PAD_START, 0, 1));
    assert(f->d.intent == MVC_PAUSE_INTENT_FREEZE && !f->game.deliver);
}

static void gate_pause(uint8_t owner, uint32_t serial)
{
    static const uint16_t stale[5][2] = {
        {MVC_controls_PAD_DOWN, 0}, {MVC_controls_PAD_A, MVC_controls_PAD_A}, {0, 0},
        {MVC_controls_PAD_START, 0}, {MVC_controls_PAD_A, MVC_controls_PAD_START}
    };
    const unsigned side = owner ^ 1u;
    GateFixture f, wrong;
    mvc_controls_input in;
    gate_open(&f, owner, serial);
    gate_page(&f, 5);
    assert(gate_bypass(&f, MVC_controls_PAD_A, 0) == MVC_PAUSE_SCREEN_RELEASE);
    for (unsigned i = 0; i < 5; ++i) {
        assert(!gate_poll(&f, stale[i][0], stale[i][1], 1));
        assert(f.gate.remaining == 4u - i);
    }
    /* Drained, but a button on either port still blocks, as do no pads. */
    assert(!gate_poll(&f, MVC_controls_PAD_A, 0, 1));
    assert(!gate_poll(&f, 0, MVC_controls_PAD_L, 1));
    f.connected = 0;
    assert(!gate_poll(&f, 0, 0, 1));
    f.connected = 3;
    assert(f.pause.screen == MVC_PAUSE_SCREEN_MENU && !f.pause.index);
    assert(gate_poll(&f, 0, 0, 1) && f.pause.screen == MVC_PAUSE_SCREEN_MENU);
    assert(!f.pause.index && !f.game.deliver);
    assert(gate_poll(&f, 0, MVC_controls_PAD_A, 1)); /* the peer cannot navigate */
    assert(f.pause.screen == MVC_PAUSE_SCREEN_MENU && gate_poll(&f, 0, 0, 1));

    /* Highlight to Move List. Dropping the opening neutral loses a press. */
    assert(gate_poll(&f, MVC_controls_PAD_DOWN, 0, 1) && f.pause.index == 1);
    gate_page(&f, 0);
    wrong = f;
    in = gate_input(&wrong, 0, 0);
    assert(mvc_home_pause_gate_sample(&wrong.gate, &in, 1)); /* not delivered */
    assert(gate_poll(&wrong, MVC_controls_PAD_DOWN, 0, 1) && wrong.pause.index == 1);
    assert(!gate_poll(&f, MVC_controls_PAD_DOWN, 0, 1) && gate_poll(&f, 0, 0, 1));

    assert(gate_poll(&f, MVC_controls_PAD_A, 0, 1));
    assert(f.d.intent == MVC_PAUSE_INTENT_LOAD_MOVES);
    gate_page(&f, 2);
    assert(gate_bypass(&f, MVC_controls_PAD_B, 0) == MVC_PAUSE_SCREEN_MENU);
    assert(!gate_poll(&f, MVC_controls_PAD_B, 0, 1) && !gate_poll(&f, 0, 0, 1));
    assert(!gate_poll(&f, MVC_controls_PAD_B, 0, 1)); /* held across the boundary */
    assert(f.pause.screen == MVC_PAUSE_SCREEN_MOVES && gate_poll(&f, 0, 0, 1));
    gate_step(&f, MVC_controls_PAD_B);
    assert(f.pause.screen == MVC_PAUSE_SCREEN_MENU && f.pause.index == 1);

    gate_step(&f, MVC_controls_PAD_DOWN);
    gate_step(&f, MVC_controls_PAD_DOWN);
    gate_step(&f, MVC_controls_PAD_A);
    assert(f.pause.screen == MVC_PAUSE_SCREEN_PRACTICE);
    assert(gate_poll(&f, MVC_controls_PAD_A, 0, 1) && f.d.menu_edges == MVC_PAUSE_MENU_ACCEPT);
    assert(gate_poll(&f, 0, 0, 1));
    gate_step(&f, MVC_controls_PAD_B);
    assert(f.pause.screen == MVC_PAUSE_SCREEN_MENU);

    /* Unplug on a visible page, then return with B already down. */
    f.connected = (uint8_t)(1u << side);
    assert(gate_poll(&f, 0, 0, 1));
    f.connected = 3;
    assert(gate_bypass(&f, MVC_controls_PAD_B, 0) == MVC_PAUSE_SCREEN_RELEASE);
    assert(!gate_poll(&f, MVC_controls_PAD_B, 0, 1) && !gate_poll(&f, MVC_controls_PAD_B, 0, 1));
    assert(f.pause.screen == MVC_PAUSE_SCREEN_MENU && gate_poll(&f, 0, 0, 1));

    /* Resume. An old neutral may not release the fight ahead of an old A. */
    assert(gate_poll(&f, MVC_controls_PAD_START, 0, 1));
    assert(f.pause.screen == MVC_PAUSE_SCREEN_RELEASE && !f.game.deliver);
    assert(!mvc_home_pause_gate_leave(&f.gate, 6));
    assert(mvc_home_pause_gate_leave(&f.gate, 3) && !mvc_home_pause_gate_leave(&f.gate, 3));
    assert(!mvc_home_pause_gate_bind(&f.gate, f.gate.generation, f.started + 1u));
    assert(!mvc_home_pause_gate_shown(&f.gate, f.gate.generation, f.started, 0));
    assert(gate_bypass(&f, 0, 0) == MVC_PAUSE_SCREEN_GAME);
    assert(!gate_poll(&f, 0, 0, 1) && !gate_poll(&f, MVC_controls_PAD_A, 0, 1));
    assert(!gate_poll(&f, 0, 0, 1) && !f.gate.remaining);
    assert(!gate_poll(&f, 0, MVC_controls_PAD_X, 1) && !gate_poll(&f, 0, 0, 0));
    assert(gate_poll(&f, 0, 0, 1) && f.d.intent == MVC_PAUSE_INTENT_RESUME);
    /* History still starts from the X before the pause, and only once. */
    assert(f.game.deliver && f.game.released[side] == MVC_controls_LP && !f.game.held[side]);
    assert(!mvc_home_pause_gate_leave(&f.gate, 0)); /* closed itself */
    for (unsigned i = 0; i < 2; ++i) {
        assert(gate_poll(&f, MVC_controls_PAD_A, 0, 1) && f.game.deliver);
        assert(f.game.held[side] == MVC_controls_LK && !f.game.released[side]);
        assert(f.game.pressed[side] == (i ? 0u : MVC_controls_LK));
    }
}

/* A page replaced while plotted, then a replacement that never draws. */
static void gate_abandon(uint8_t owner, uint32_t serial)
{
    const unsigned side = owner ^ 1u;
    GateFixture f;
    mvc_controls_input in;
    uint32_t first, next;
    gate_open(&f, owner, serial);
    first = mvc_home_pause_gate_request(&f.gate, f.started);
    assert(mvc_home_pause_gate_bind(&f.gate, first, ++f.started));
    next = mvc_home_pause_gate_request(&f.gate, f.started);
    assert(next && next != first);
    assert(!mvc_home_pause_gate_shown(&f.gate, first, f.started, 0));
    assert(!mvc_home_pause_gate_shown(&f.gate, next, f.started, 0));
    ++f.started; /* blink of the old list */
    assert(!mvc_home_pause_gate_shown(&f.gate, next, f.started, 0));
    assert(!mvc_home_pause_gate_bind(&f.gate, first, f.started + 1u));
    assert(mvc_home_pause_gate_bind(&f.gate, next, f.started + 1u));
    assert(!mvc_home_pause_gate_shown(&f.gate, next, f.started, 0));
    assert(mvc_home_pause_gate_shown(&f.gate, next, ++f.started, 4));
    assert(!gate_poll(&f, 0, 0, 1) && f.gate.remaining == 3);
    assert(!mvc_home_pause_gate_leave(&f.gate, 2)); /* cannot forget old samples */

    assert(mvc_home_pause_gate_request(&f.gate, f.started));
    for (unsigned i = 0; i < 8; ++i) assert(!gate_poll(&f, 0, 0, 1));
    assert(mvc_home_pause_gate_leave(&f.gate, 1));
    assert(!gate_poll(&f, 0, 0, 1)); /* old */
    assert(!gate_poll(&f, MVC_controls_PAD_A, 0, 1) && !gate_poll(&f, 0, 0, 0));
    in = gate_input(&f, 0, 0);
    assert(mvc_home_pause_gate_sample(&f.gate, &in, 1));
    assert(mvc_pause_init(&f.pause, MVC_PAUSE_CAP_PRACTICE, NULL) == MVC_PAUSE_OK);
    gate_deliver(&f, &in, 1);
    assert(f.pause.screen == MVC_PAUSE_SCREEN_GAME && f.d.intent == MVC_PAUSE_INTENT_NONE);
    assert(f.game.deliver && f.game.released[side] == MVC_controls_LP && !f.game.held[side]);
    assert(gate_poll(&f, MVC_controls_PAD_A, 0, 1) && f.game.pressed[side] == MVC_controls_LK);
}

static void gate_refused(MVC_home_pause_gate gate)
{
    const MVC_home_pause_gate before = gate;
    mvc_controls_input in = {0};
    in.raw[0] = in.raw[1] = MVC_controls_PAD_NEUTRAL;
    in.connected = 3;
    assert(!mvc_home_pause_gate_request(&gate, 0));
    assert(!mvc_home_pause_gate_bind(&gate, gate.generation, gate.serial + 1u));
    assert(!mvc_home_pause_gate_shown(&gate, gate.generation, gate.serial, 5));
    assert(!mvc_home_pause_gate_leave(&gate, 5));
    assert(!mvc_home_pause_gate_sample(&gate, &in, 1) && gate_same(&before, &gate));
}

static void gate_rejects(void)
{
    const uint32_t half = UINT32_C(0x80000000);
    const uint32_t bases[] = {0, 1, half - 1u, half, UINT32_MAX - 1u, UINT32_MAX};
    MVC_home_pause_gate gate = {0}, before;
    mvc_controls_input in = {0}, bad;
    uint32_t now;
    in.raw[0] = in.raw[1] = MVC_controls_PAD_NEUTRAL;
    in.connected = 3;
    assert(!mvc_home_pause_gate_request(NULL, 0) && !mvc_home_pause_gate_bind(NULL, 1, 1));
    assert(!mvc_home_pause_gate_shown(NULL, 1, 1, 0) && !mvc_home_pause_gate_leave(NULL, 0));
    assert(!mvc_home_pause_gate_sample(NULL, &in, 1));
    /* A zeroed gate has generation 0 but nothing that answers to it. */
    assert(!mvc_home_pause_gate_bind(&gate, 0, 1) && !mvc_home_pause_gate_shown(&gate, 0, 0, 0));
    assert(!mvc_home_pause_gate_leave(&gate, 0) && mvc_home_pause_gate_sample(&gate, &in, 0));

    for (unsigned i = 0; i < sizeof bases / sizeof bases[0]; ++i) {
        const uint32_t base = bases[i];
        now = mvc_home_pause_gate_request(&gate, base);
        assert(!mvc_home_pause_gate_bind(&gate, now, base));
        assert(!mvc_home_pause_gate_bind(&gate, now, base + half));
        assert(!mvc_home_pause_gate_bind(&gate, now, base - 1u));
        assert(mvc_home_pause_gate_bind(&gate, now, base + half - 1u));
        now = mvc_home_pause_gate_request(&gate, base - 1u);
        assert(mvc_home_pause_gate_bind(&gate, now, base));
        assert(!mvc_home_pause_gate_shown(&gate, now, base - 1u, 0));
        assert(!mvc_home_pause_gate_shown(&gate, now, base + half, 0));
        assert(mvc_home_pause_gate_shown(&gate, now, i & 1u ? base : base + half - 1u, 5));
    }
    before = gate; /* five old samples left */
    assert(!mvc_home_pause_gate_sample(&gate, NULL, 1));
    assert(!mvc_home_pause_gate_sample(&gate, &in, 2));
    bad = in;
    bad.connected = 4;
    assert(!mvc_home_pause_gate_sample(&gate, &bad, 1));
    assert(!mvc_home_pause_gate_leave(&gate, 4) && !mvc_home_pause_gate_leave(&gate, 6));
    assert(gate_same(&before, &gate) && gate.remaining == 5);
    for (unsigned i = 0; i < 4; ++i) {
        MVC_home_pause_gate broken = before;
        if (i == 0) broken.phase = UINT8_MAX;
        if (i == 1) broken.remaining = 6;
        if (i == 2) broken.connected = 4;
        if (i == 3) broken.generation = 0;
        gate_refused(broken);
    }
    for (unsigned i = 0; i < 5; ++i) assert(!mvc_home_pause_gate_sample(&gate, &in, 1));
    /* One pad alone works. An absent port's word and bits 0..2 mean nothing. */
    in.connected = 1;
    in.raw[0] = MVC_controls_PAD_ALL;
    in.raw[1] = 0;
    assert(mvc_home_pause_gate_sample(&gate, &in, 1));

    gate.generation = UINT32_MAX;
    assert(mvc_home_pause_gate_request(&gate, 0) == 1);
    assert(!mvc_home_pause_gate_bind(&gate, 0, 1));
    assert(!mvc_home_pause_gate_bind(&gate, UINT32_MAX, 1));
    assert(mvc_home_pause_gate_bind(&gate, 1, 1));
}

/* The compact path: SMPC reply, poll owner, gate and HOME-05 in one step. */
typedef struct {
    MVC_home_poll poll;
    MVC_home_pause_gate gate;
    MVC_pause_state pause;
    MVC_pause_decision d;
    uint32_t raw, started;
    uint16_t game[2];
    uint8_t connected, owner;
} StepFixture;

static MVC_home_pause_result step_send(StepFixture *f, uint8_t safe)
{
    const MVC_home_pause_gate gate = f->gate;
    const MVC_pause_state pause = f->pause;
    const MVC_home_pause_result result = mvc_home_pause_gated_step(&f->gate, &f->pause,
        f->raw, f->connected, f->game, safe, (uint8_t)(1u << f->owner), &f->d);
    assert(f->d.service && f->d.deliver == (result == MVC_HOME_PAUSE_DELIVERED));
    if (result == MVC_HOME_PAUSE_ERROR) assert(gate_same(&gate, &f->gate));
    if (result == MVC_HOME_PAUSE_ERROR || result == MVC_HOME_PAUSE_GATED) {
        assert(!memcmp(&pause, &f->pause, sizeof pause));
        assert(f->d.screen == pause.screen && f->d.owner == pause.owner);
        assert(!f->d.intent && !f->d.menu_edges && !f->d.unclaimed_start);
        assert(!f->d.game[0] && !f->d.game[1]);
    }
    return result;
}

static MVC_home_pause_result step_poll(StepFixture *f, uint8_t connected,
                                       uint16_t first, uint16_t peer, uint8_t safe)
{
    uint8_t oreg[8];
    const size_t n = poll_reply(oreg, f->owner, connected, first, peer);
    const uint32_t token = mvc_home_poll_begin(&f->poll, 1, 0);
    assert(token);
    assert(mvc_home_poll_finish(&f->poll, 1, token, 0, 0xc0, oreg, n, &f->raw, &f->connected)
           == MVC_HOME_POLL_OK);
    for (unsigned p = 0; p < 2; ++p) {
        const unsigned held = ~(unsigned)(f->raw >> (16u * p));
        f->game[p] = (uint16_t)((held & MVC_controls_PAD_X ? MVC_PAUSE_GAME_LP : 0u) |
                                (held & MVC_controls_PAD_A ? MVC_PAUSE_GAME_LK : 0u));
    }
    return step_send(f, safe);
}

/* Negative control. What HOME-05 alone makes of the owner's keys. */
static MVC_pause_state step_bypass(const StepFixture *f, uint16_t first)
{
    MVC_pause_state pause = f->pause;
    MVC_pause_input in = {0};
    MVC_pause_decision d;
    in.pad[f->owner].menu = mvc_pause_menu_from_saturn((uint16_t)(MVC_controls_PAD_NEUTRAL ^ first));
    in.safe = 1;
    in.openers = (uint8_t)(1u << f->owner);
    assert(mvc_pause_poll(&pause, &in, &d) == MVC_PAUSE_OK);
    return pause;
}

/* Neither a neutral nor a wrong generation admits a page before it is shown. */
static void step_page(StepFixture *f, uint32_t unpublished)
{
    const uint32_t now = mvc_home_pause_gate_request(&f->gate, f->started);
    assert(now && step_poll(f, 3, 0, 0, 1) == MVC_HOME_PAUSE_GATED);
    ++f->started;
    assert(!mvc_home_pause_gate_bind(&f->gate, now - 1u, f->started));
    assert(mvc_home_pause_gate_bind(&f->gate, now, f->started));
    assert(!mvc_home_pause_gate_shown(&f->gate, now - 1u, f->started, 0));
    assert(!mvc_home_pause_gate_shown(&f->gate, now + 1u, f->started, 0));
    assert(step_poll(f, 3, 0, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(mvc_home_pause_gate_shown(&f->gate, now, f->started, unpublished));
}

/* Play, unsafe Start, menu, move list, back and release on either port. */
static void step_walk(uint8_t owner)
{
    const uint16_t start = MVC_controls_PAD_START, a = MVC_controls_PAD_A;
    const uint16_t b = MVC_controls_PAD_B, x = MVC_controls_PAD_X, down = MVC_controls_PAD_DOWN;
    const uint16_t start_a = MVC_controls_PAD_START | MVC_controls_PAD_A;
    const unsigned other = owner ^ 1u;
    const uint8_t peer = (uint8_t)(1u << other);
    StepFixture f = {0}, wrong;
    f.owner = owner;
    f.started = UINT32_MAX - 1u;
    assert(mvc_pause_init(&f.pause, 0, NULL) == MVC_PAUSE_OK);

    /* Start held since boot is not a press. Ordinary play passes through. */
    assert(step_poll(&f, 3, start, 0, 1) == MVC_HOME_PAUSE_DELIVERED);
    assert(f.connected == peer && !f.d.unclaimed_start && f.d.screen == MVC_PAUSE_SCREEN_GAME);
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_DELIVERED);
    for (unsigned i = 0; i < 2; ++i) { /* the peer may not pause, so its Start is left */
        assert(step_poll(&f, 3, x, start, 1) == MVC_HOME_PAUSE_DELIVERED);
        assert(f.d.unclaimed_start == (i ? 0u : peer));
        assert(f.d.game[owner] == MVC_PAUSE_GAME_LP && !f.d.game[other]);
    }
    /* Waiting for the boundary repeats X and hides the new A. */
    for (unsigned i = 0; i < 2; ++i) {
        assert(step_poll(&f, 3, start_a, 0,0) == MVC_HOME_PAUSE_DELIVERED);
        assert(f.d.screen == MVC_PAUSE_SCREEN_PENDING && f.d.owner == owner);
        assert(f.d.game[owner] == MVC_PAUSE_GAME_LP && !f.d.unclaimed_start);
    }
    assert(step_poll(&f, 3, start_a, 0,1) == MVC_HOME_PAUSE_CONSUMED);
    assert(f.d.intent == MVC_PAUSE_INTENT_FREEZE && f.d.screen == MVC_PAUSE_SCREEN_MENU);

    /* The menu is refused until its page is requested. */
    assert(step_bypass(&f, down).index == 1);
    assert(step_poll(&f, 3, down, 0, 1) == MVC_HOME_PAUSE_ERROR);
    step_page(&f, 3);
    assert(step_bypass(&f, down).index == 1);
    assert(step_poll(&f, 3, down, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(step_poll(&f, 3, start, 0, 1) == MVC_HOME_PAUSE_GATED && !f.gate.remaining);
    assert(step_poll(&f, 3, start, 0, 1) == MVC_HOME_PAUSE_GATED); /* still held */
    assert(step_poll(&f, 3, 0, MVC_controls_PAD_L, 1) == MVC_HOME_PAUSE_GATED);
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_CONSUMED && !f.pause.index);
    assert(step_poll(&f, 3, 0, down, 1) == MVC_HOME_PAUSE_CONSUMED && !f.pause.index);
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_CONSUMED);

    assert(step_poll(&f, 3, down, 0, 1) == MVC_HOME_PAUSE_CONSUMED && f.pause.index == 1);
    step_page(&f, 0);
    assert(step_poll(&f, 3, down, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(step_poll(&f, 3, a, 0, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(f.d.intent == MVC_PAUSE_INTENT_LOAD_MOVES && f.d.screen == MVC_PAUSE_SCREEN_MOVES);
    step_page(&f, 1);
    assert(step_bypass(&f, b).screen == MVC_PAUSE_SCREEN_MENU);
    assert(step_poll(&f, 3, b, 0, 1) == MVC_HOME_PAUSE_GATED); /* old */
    assert(step_poll(&f, 3, b, 0, 1) == MVC_HOME_PAUSE_GATED); /* held */
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_CONSUMED);

    /* Unplug on the visible list and return with B down. The poll owner hides
     * the port until neutral. The gate also stops a reply that skipped it. */
    assert(step_poll(&f, peer, 0, 0, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(step_bypass(&f, b).screen == MVC_PAUSE_SCREEN_MENU);
    wrong = f;
    wrong.connected = 3;
    wrong.raw = UINT32_MAX ^ ((uint32_t)b << (16u * owner));
    assert(step_send(&wrong, 1) == MVC_HOME_PAUSE_GATED);
    /* An absent port's word is never read as a menu press. */
    wrong = f;
    wrong.raw &= ~(UINT32_C(0xffff) << (16u * owner));
    assert(step_send(&wrong, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(wrong.pause.screen == MVC_PAUSE_SCREEN_MOVES && !wrong.pause.previous[owner]);
    for (unsigned i = 0; i < 2; ++i) {
        assert(step_poll(&f, 3, b, 0, 1) == MVC_HOME_PAUSE_CONSUMED);
        assert(f.connected == peer && f.d.screen == MVC_PAUSE_SCREEN_MOVES);
    }
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_CONSUMED && f.connected == 3);
    assert(step_poll(&f, 3, b, 0, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(f.d.screen == MVC_PAUSE_SCREEN_MENU && f.pause.index == 1);
    step_page(&f, 0);
    assert(step_poll(&f, 3, b, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_CONSUMED);

    /* Without leave an old neutral would resume ahead of an old A. */
    assert(step_poll(&f, 3, start, 0, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(f.d.screen == MVC_PAUSE_SCREEN_RELEASE);
    assert(step_bypass(&f, 0).screen == MVC_PAUSE_SCREEN_GAME);
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_ERROR);
    assert(mvc_home_pause_gate_leave(&f.gate, 2));
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(step_poll(&f, 3, a, 0, 1) == MVC_HOME_PAUSE_GATED && !f.gate.remaining);
    assert(step_poll(&f, 3, 0, x, 1) == MVC_HOME_PAUSE_GATED);
    assert(step_poll(&f, 3, 0, 0, 0) == MVC_HOME_PAUSE_GATED); /* unsafe */
    assert(step_poll(&f, 0, 0, 0, 1) == MVC_HOME_PAUSE_GATED); /* no pads */
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_DELIVERED);
    assert(f.d.intent == MVC_PAUSE_INTENT_RESUME && f.d.screen == MVC_PAUSE_SCREEN_GAME);
    assert(!f.d.game[0] && !f.d.game[1] && !f.d.unclaimed_start);
    assert(step_poll(&f, 3, a, 0, 1) == MVC_HOME_PAUSE_DELIVERED);
    assert(f.d.intent == MVC_PAUSE_INTENT_NONE && f.d.game[owner] == MVC_PAUSE_GAME_LK);
    f.game[0] = MVC_PAUSE_GAME_MASK;
    f.game[1] = 0x0155;
    assert(step_send(&f, 1) == MVC_HOME_PAUSE_DELIVERED);
    assert(f.d.game[0] == MVC_PAUSE_GAME_MASK && f.d.game[1] == 0x0155);

    /* A page that never draws. The fresh pause gets the first safe neutral. */
    assert(step_poll(&f, 3, start, 0, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(mvc_home_pause_gate_request(&f.gate, f.started));
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(mvc_home_pause_gate_leave(&f.gate, 1));
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_ERROR); /* menu still there */
    assert(mvc_pause_init(&f.pause, 0, NULL) == MVC_PAUSE_OK);
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_GATED); /* old */
    assert(step_poll(&f, 3, start, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(step_poll(&f, 3, 0, 0, 0) == MVC_HOME_PAUSE_GATED);
    assert(step_poll(&f, 3, 0, 0, 1) == MVC_HOME_PAUSE_DELIVERED && !f.d.intent);
    assert(step_poll(&f, 3, start, 0, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(f.d.intent == MVC_PAUSE_INTENT_FREEZE);
}

/* Refuse a fresh Start in play, then the neutral that would open a page. The
 * same sample must still work afterwards, so no refusal may spend it. */
static void step_rejects(uint8_t owner)
{
    StepFixture f = {0};
    f.owner = owner;
    f.connected = 3;
    f.raw = UINT32_MAX ^ ((uint32_t)MVC_controls_PAD_START << (16u * owner));
    assert(mvc_pause_init(&f.pause, 0, NULL) == MVC_PAUSE_OK);
    for (unsigned menu = 0; menu < 2; ++menu) {
        if (menu) {
            const uint32_t now = mvc_home_pause_gate_request(&f.gate, 0);
            assert(mvc_home_pause_gate_bind(&f.gate, now, 1));
            assert(mvc_home_pause_gate_shown(&f.gate, now, 1, 0));
            f.raw = UINT32_MAX;
        }
        for (unsigned i = 0; i < 15; ++i) {
            StepFixture t = f, before;
            MVC_home_pause_gate *gate = &t.gate;
            MVC_pause_state *pause = &t.pause;
            MVC_pause_decision *decision = &t.d;
            const uint16_t *game = t.game;
            uint8_t safe = 1, openers = (uint8_t)(1u << owner);
            switch (i) {
            case 0: gate = NULL; break;
            case 1: pause = NULL; break;
            case 2: game = NULL; break;
            case 3: decision = NULL; break;
            case 4: t.connected = 4; break;
            case 5: safe = 2; break;
            case 6: openers = 4; break;
            case 7: t.game[0] = 0x0400; break; /* native kick bit */
            case 8: t.game[1] = 0x8000; break;
            case 9: memset(&t.pause, 0, sizeof t.pause); break;
            case 10: t.pause.screen = MVC_PAUSE_SCREEN_COUNT; break;
            case 11: t.gate.phase = UINT8_MAX; break;
            case 12: t.gate.remaining = 6; break;
            case 13: /* play behind a page gate, or a menu without one */
                if (menu) memset(&t.gate, 0, sizeof t.gate);
                else assert(mvc_home_pause_gate_request(&t.gate, 0));
                break;
            default: /* a menu without its gate, or one already leaving */
                if (menu) assert(mvc_home_pause_gate_leave(&t.gate, 0));
                else {
                    t.pause.screen = MVC_PAUSE_SCREEN_MENU;
                    t.pause.owner = owner;
                }
                break;
            }
            memset(&t.d, 0xff, sizeof t.d); /* an old result must not survive */
            before = t;
            assert(mvc_home_pause_gated_step(gate, pause, t.raw, t.connected, game, safe,
                                             openers, decision) == MVC_HOME_PAUSE_ERROR);
            assert(gate_same(&before.gate, &t.gate));
            assert(!memcmp(&before.pause, &t.pause, sizeof t.pause));
            if (!decision) continue;
            assert(!t.d.deliver && t.d.service == 1 && !t.d.intent && !t.d.menu_edges);
            assert(!t.d.unclaimed_start && !t.d.game[0] && !t.d.game[1]);
        }
        assert(step_send(&f, 1) == MVC_HOME_PAUSE_CONSUMED);
        assert(f.d.intent == (menu ? MVC_PAUSE_INTENT_NONE : MVC_PAUSE_INTENT_FREEZE));
        assert(f.d.screen == MVC_PAUSE_SCREEN_MENU && f.d.owner == owner);
    }
}

/* Independent reference: map_pad of saturn/rt/pad.c, without the EEPROM bit. */
typedef struct {
    unsigned in0, in1, in2;
} NativePorts;

static NativePorts classic_native(unsigned p)
{
    NativePorts n = {0xff, 0xff, 0xffff};
    if (!(p & 0x8000)) n.in0 &= ~1u;
    if (!(p & 0x4000)) n.in0 &= ~2u;
    if (!(p & 0x2000)) n.in0 &= ~4u;
    if (!(p & 0x1000)) n.in0 &= ~8u;
    if (!(p & 0x0040)) n.in0 &= ~0x10u;
    if (!(p & 0x0020)) n.in0 &= ~0x20u;
    if (!(p & 0x0010)) n.in0 &= ~0x40u;
    if (!(p & 0x0400)) n.in1 &= ~1u;
    if (!(p & 0x0100)) n.in1 &= ~2u;
    if (!(p & 0x0200)) n.in1 &= ~4u;
    if (!(p & 0x0800)) n.in2 &= ~0x0100u;
    if (!(p & 0x0008)) n.in2 &= ~0x1000u;
    return n;
}

typedef struct {
    MVC_home_classic classic;
    MVC_home_pause_gate gate;
    MVC_pause_state pause;
    MVC_pause_decision d;
    uint16_t out[2];
    uint8_t owner, openers;
} ClassicFixture;

/* Every call starts from a sentinel. Only DELIVERED may replace it. */
static MVC_home_pause_result classic_send(ClassicFixture *f, uint8_t connected,
                                          uint32_t raw, uint8_t safe)
{
    const MVC_home_classic before = f->classic;
    MVC_home_pause_result result;
    f->out[0] = 0x5aa5;
    f->out[1] = 0xa55a;
    result = mvc_home_classic_step(&f->classic, &f->gate, &f->pause, raw, connected, safe,
                                   f->openers, &f->d, f->out);
    assert(f->d.deliver == (result == MVC_HOME_PAUSE_DELIVERED));
    if (result != MVC_HOME_PAUSE_DELIVERED) {
        assert(f->out[0] == 0x5aa5 && f->out[1] == 0xa55a);
        assert(!memcmp(&before, &f->classic, sizeof before));
    }
    return result;
}

/* Both pads present, given the held raw bits of the owner and the peer. */
static MVC_home_pause_result classic_keys(ClassicFixture *f, unsigned first,
                                          unsigned peer, uint8_t safe)
{
    const uint32_t held = ((uint32_t)first << (16u * f->owner)) |
                          ((uint32_t)peer << (16u * (f->owner ^ 1u)));
    return classic_send(f, 3, ~held, safe);
}

static void classic_is(const ClassicFixture *f, unsigned first, unsigned peer)
{
    assert(f->out[f->owner] == (0xffffu ^ first));
    assert(f->out[f->owner ^ 1u] == (0xffffu ^ peer));
}

static void classic_words(void)
{
    ClassicFixture f = {0};
    unsigned swapped = 0;
    assert(mvc_pause_init(&f.pause, 0, NULL) == MVC_PAUSE_OK);
    for (unsigned raw = 0; raw <= 0xffffu; ++raw) {
        const NativePorts n = classic_native(raw);
        const unsigned want = (~n.in0 & 0x7fu) | ((~n.in1 & 7u) << 7);
        const unsigned game = mvc_home_classic_game((uint16_t)raw);
        const unsigned back = mvc_home_classic_raw((uint16_t)game);
        const unsigned mixed = raw ^ 0xa5c3u;
        const NativePorts b = classic_native(back);
        assert(game == want);
        assert(b.in0 == n.in0 && b.in1 == n.in1 && b.in2 == 0xffffu);
        assert((back | 0xf770u) == 0xffffu);
        /* Negative control: B and C exchanged must not match the reference. */
        swapped += ((game & 0xffu) | ((game & 0x100u) << 1) | ((game & 0x200u) >> 1)) != want;

        for (unsigned p = 0; p < 2; ++p) { /* P1, then the same word on P2 */
            const uint32_t pair = ((uint32_t)raw << (16u * p)) | ((uint32_t)mixed << (16u * (p ^ 1u)));
            const uint8_t peer = (uint8_t)(1u << (p ^ 1u));
            assert(classic_send(&f, 3, pair, (uint8_t)(raw & 1u)) == MVC_HOME_PAUSE_DELIVERED);
            assert(f.out[p] == raw && f.out[p ^ 1u] == mixed);
            assert(f.d.game[p] == want);
            assert(classic_send(&f, peer, pair, 1) == MVC_HOME_PAUSE_DELIVERED);
            assert(f.out[p] == 0xffffu && f.out[p ^ 1u] == mixed && !f.d.game[p]);
        }
        assert(classic_send(&f, 0, raw, 1) == MVC_HOME_PAUSE_DELIVERED);
        assert(f.out[0] == 0xffffu && f.out[1] == 0xffffu);
    }
    assert(swapped == 0x8000u);
    for (unsigned game = 0; game <= 0xffffu; ++game)
        assert(mvc_home_classic_game(mvc_home_classic_raw((uint16_t)game)) ==
               (game & MVC_PAUSE_GAME_MASK));
}

/* A pending pause that is dropped, then one that freezes and resumes. */
static void classic_pause(uint8_t owner)
{
    const unsigned start = MVC_controls_PAD_START, coin = MVC_controls_PAD_L;
    const unsigned r = MVC_controls_PAD_R, x = MVC_controls_PAD_X, a = MVC_controls_PAD_A;
    const unsigned all = start | coin | r | x | a | 7u;
    const uint8_t bit = (uint8_t)(1u << owner), peer = (uint8_t)(bit ^ 3u);
    ClassicFixture f = {0}, t, wrong;
    uint32_t page;
    f.owner = owner;
    f.openers = bit;
    assert(mvc_pause_init(&f.pause, 0, NULL) == MVC_PAUSE_OK);
    for (unsigned i = 0; i < 2; ++i) {
        assert(classic_keys(&f, x | coin | r, start, 1) == MVC_HOME_PAUSE_DELIVERED);
        classic_is(&f, x | coin | r, start);
        assert(f.d.unclaimed_start == (i ? 0u : peer));
    }
    /* The raw word would start and add a coin. Only the approved X remains. */
    assert(classic_native(0xffffu ^ all).in2 == 0xeeffu);
    for (unsigned i = 0; i < 3; ++i) {
        assert(classic_keys(&f, all, start | coin | a, 0) == MVC_HOME_PAUSE_DELIVERED);
        assert(f.d.screen == MVC_PAUSE_SCREEN_PENDING && !f.d.unclaimed_start);
        classic_is(&f, x, 0);
    }
    t = f;
    assert(classic_send(&t, peer, UINT32_MAX, 0) == MVC_HOME_PAUSE_DELIVERED);
    classic_is(&t, x, 0); /* unplugged, still no release */

    /* Pausing is withdrawn with everything held. No late Start or second coin. */
    t = f;
    t.openers = 0;
    wrong = t;
    memset(&wrong.classic, 0, sizeof wrong.classic);
    assert(classic_keys(&wrong, all, start | coin, 0) == MVC_HOME_PAUSE_DELIVERED);
    classic_is(&wrong, all, start | coin); /* negative control: both leak */
    for (unsigned i = 0; i < 2; ++i) {
        assert(classic_keys(&t, all, start | coin, 0) == MVC_HOME_PAUSE_DELIVERED);
        assert(t.d.screen == MVC_PAUSE_SCREEN_GAME && !t.d.unclaimed_start);
        classic_is(&t, x | a, 0);
    }
    assert(classic_keys(&t, start, start | coin, 0) == MVC_HOME_PAUSE_DELIVERED);
    classic_is(&t, 0, 0);
    assert(classic_keys(&t, start | coin, coin, 0) == MVC_HOME_PAUSE_DELIVERED);
    classic_is(&t, coin, 0); /* each button returns on its own release */
    assert(classic_keys(&t, 0, start | coin, 0) == MVC_HOME_PAUSE_DELIVERED);
    assert(t.d.unclaimed_start == peer);
    classic_is(&t, 0, start);
    assert(classic_keys(&t, start, 0, 0) == MVC_HOME_PAUSE_DELIVERED);
    assert(t.d.unclaimed_start == bit);
    classic_is(&t, start, 0);

    /* Let go while pending, then a fresh Start on the very sample that drops it. */
    t = f;
    assert(classic_keys(&t, 0, 0, 0) == MVC_HOME_PAUSE_DELIVERED);
    classic_is(&t, x, 0);
    t.openers = 0;
    assert(classic_keys(&t, start, start, 0) == MVC_HOME_PAUSE_DELIVERED);
    assert(t.d.unclaimed_start == 3);
    classic_is(&t, start, start);

    /* classic_send checks that nothing below reaches out before DELIVERED. */
    assert(classic_keys(&f, all, 0, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(f.d.intent == MVC_PAUSE_INTENT_FREEZE);
    assert(classic_keys(&f, 0, 0, 1) == MVC_HOME_PAUSE_ERROR); /* no page requested */
    page = mvc_home_pause_gate_request(&f.gate, 8);
    assert(page && classic_keys(&f, 0, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(!mvc_home_pause_gate_bind(&f.gate, page - 1u, 9)); /* stale callback */
    assert(mvc_home_pause_gate_bind(&f.gate, page, 9));
    assert(!mvc_home_pause_gate_shown(&f.gate, page, 8, 0)); /* stale picture */
    assert(classic_keys(&f, 0, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(mvc_home_pause_gate_shown(&f.gate, page, 9, 0));
    assert(classic_keys(&f, start, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(classic_keys(&f, 0, 0, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(classic_keys(&f, start, 0, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(f.d.screen == MVC_PAUSE_SCREEN_RELEASE);
    assert(mvc_home_pause_gate_leave(&f.gate, 1));
    assert(classic_keys(&f, 0, 0, 1) == MVC_HOME_PAUSE_GATED); /* old */
    assert(classic_keys(&f, coin, 0, 1) == MVC_HOME_PAUSE_GATED);
    assert(classic_keys(&f, 0, start, 1) == MVC_HOME_PAUSE_GATED);
    assert(classic_keys(&f, 0, 0, 0) == MVC_HOME_PAUSE_GATED);
    assert(classic_keys(&f, 7, 7, 1) == MVC_HOME_PAUSE_DELIVERED);
    assert(f.d.intent == MVC_PAUSE_INTENT_RESUME);
    classic_is(&f, 0, 0); /* even the unused bits */
    assert(classic_keys(&f, a | coin, start, 1) == MVC_HOME_PAUSE_DELIVERED);
    classic_is(&f, a | coin, start);
}

/* A refused call may not write, nor spend the Start or the block it carried. */
static void classic_rejects(uint8_t owner)
{
    const unsigned keys = MVC_controls_PAD_START | MVC_controls_PAD_L;
    const uint32_t raw = ~((uint32_t)keys << (16u * owner));
    ClassicFixture f = {0};
    f.owner = owner;
    f.openers = (uint8_t)(1u << owner);
    f.classic.blocked[owner] = MVC_controls_PAD_L;
    assert(mvc_pause_init(&f.pause, 0, NULL) == MVC_PAUSE_OK);
    for (unsigned i = 0; i < 11; ++i) {
        ClassicFixture t = f, before;
        MVC_home_classic *classic = &t.classic;
        MVC_home_pause_gate *gate = &t.gate;
        MVC_pause_state *pause = &t.pause;
        MVC_pause_decision *decision = &t.d;
        uint16_t *out = t.out;
        uint8_t connected = 3, safe = 1;
        switch (i) {
        case 0: classic = NULL; break;
        case 1: gate = NULL; break;
        case 2: pause = NULL; break;
        case 3: decision = NULL; break;
        case 4: out = NULL; break;
        case 5: connected = 4; break;
        case 6: safe = 2; break;
        case 7: t.openers = 4; break;
        case 8: memset(&t.pause, 0, sizeof t.pause); break;
        case 9: t.gate.phase = UINT8_MAX; break;
        default: assert(mvc_home_pause_gate_request(&t.gate, 0)); break;
        }
        t.out[0] = 0x5aa5;
        t.out[1] = 0xa55a;
        memset(&t.d, 0xff, sizeof t.d); /* an old DELIVERED must not survive */
        before = t;
        assert(mvc_home_classic_step(classic, gate, pause, raw, connected, safe, t.openers,
                                     decision, out) == MVC_HOME_PAUSE_ERROR);
        assert(t.out[0] == 0x5aa5 && t.out[1] == 0xa55a);
        assert(!memcmp(&before.classic, &t.classic, sizeof t.classic));
        assert(!memcmp(&before.pause, &t.pause, sizeof t.pause));
        assert(gate_same(&before.gate, &t.gate));
        if (decision) assert(!t.d.deliver && !t.d.intent && !t.d.game[0] && !t.d.game[1]);
    }
    assert(classic_send(&f, 3, raw, 1) == MVC_HOME_PAUSE_CONSUMED);
    assert(f.d.intent == MVC_PAUSE_INTENT_FREEZE && f.d.owner == owner);
}

int main(void)
{
    mvc_controls_settings controls;
    MVC_pause_bindings classic, actual;
    mvc_scoring_state score;
    mvc_reset_vote vote = {MVC_reset_ACTION_REMATCH, 0};
    uint8_t action, nav;
    uint32_t mask, token;
    assert(mvc_home_roster(MVC_secrets_SECRET_MASK, &mask));
    assert(mask == MVC_selection_SECRET_FIGHTERS);
    assert(mvc_home_roster(MVC_secrets_REGULAR_MASK, &mask));
    assert(mask == MVC_selection_NORMAL_FIGHTERS);
    assert(!mvc_home_roster(UINT32_MAX, &mask));
    for (uint8_t i=0; i<MVC_secrets_ROSTER_COUNT; ++i) {
        uint8_t id = mvc_selection_cell_fighter(i);
        assert(id == mvc_secrets_fighter(i));
        assert(mvc_home_roster(UINT32_C(1) << i, &mask));
        assert(mask == MVC_selection_FIGHTER_BIT(id));
        if (mvc_secrets_is_secret(id)) {
            practice(0, id);
            practice(1, id);
        }
    }
    mvc_controls_defaults(&controls);
    assert(mvc_pause_bindings_default(&classic) == MVC_PAUSE_OK);
    assert(mvc_home_prompts(&controls, 0, 0, &actual));
    assert(!memcmp(&actual, &classic, sizeof classic));
    assert(mvc_controls_swap(&controls, 1, MVC_controls_BTN_X, MVC_controls_BTN_A, 0) == MVC_controls_OK);
    assert(mvc_home_prompts(&controls, 1, 0, &actual));
    assert(actual.attack[0] == MVC_PAUSE_BUTTON_A && actual.attack[3] == MVC_PAUSE_BUTTON_X);
    assert(mvc_home_prompts(&controls, 0, 0, &actual));
    assert(!memcmp(&actual, &classic, sizeof classic));
    prompt_remaps(0);
    prompt_remaps(1);
    prompt_rejects();
    puts("HOME prompt remaps, credit-play L and rejected settings passed");
    assert(mvc_scoring_init(&score, MVC_SCORING_MODE_FIRST_TO_2).status == MVC_SCORING_OK);
    assert(mvc_scoring_match_begin(&score, MVC_SCORING_CONTEXT_VERSUS, &token).status == MVC_SCORING_OK);
    assert(mvc_scoring_match_report(&score, token, MVC_SCORING_EVENT_TEAM_KO, 1).status == MVC_SCORING_AWARDED);
    assert(mvc_reset_resolve(vote, vote, &action) == MVC_reset_OK);
    assert(mvc_home_navigation(action, &nav) && nav == MVC_SCORING_NAV_REMATCH);
    assert(mvc_scoring_navigate(&score, nav).status == MVC_SCORING_OK && score.wins[1] == 1);
    assert(!mvc_home_navigation(MVC_reset_ACTION_RESTART, &nav));
    smpc_reports();
    puts("HOME SMPC two-port reports and atomic rejection passed");
    smpc_ownership();
    secret_selection();
    fighter_masks();
    fighter_rejects();
    gate_rejects();
    classic_words();
    for (uint8_t owner = 0; owner < 2; ++owner) {
        classic_pause(owner);
        classic_rejects(owner);
        /* Let the display serial pass zero at each page in turn. */
        for (uint32_t i = 0; i < 24; ++i) {
            gate_pause(owner, UINT32_MAX - i);
            gate_abandon(owner, UINT32_MAX - i);
        }
        gate_pause(owner, 0);
        gate_pause(owner, UINT32_C(0x7ffffffc));
        step_walk(owner);
        step_rejects(owner);
        fighter_session(owner);
        fighter_publication(owner);
        fighter_reads(owner);
        poll_routing(owner);
        join_routing(owner);
        routed_moves(owner);
        move_routes(owner);
        point_pointers(owner);
        point_moves(owner);
        ram_points(owner);
        ram_moves(owner, 0);
        ram_moves(owner, 1);
        confirmed_restart(owner);
        versus_set(owner, 0);
        versus_set(owner, 1);
        change_team(owner);
        for (uint8_t holder = 0; holder < 2; ++holder) {
            practice_loop(owner, holder);
            practice_delivery(owner, holder, 0);
            practice_delivery(owner, holder, 1);
            for (unsigned i = 0; i < 16; ++i)
                practice_exit(owner, holder, i & 1u, (i >> 1) & 1u, (i >> 2) & 1u, i >> 3);
            for (unsigned leaving = 0; leaving < 2; ++leaving) {
                practice_restore_pause(owner, holder, MVC_TRAINING_REASON_CONFIGURE, leaving);
                practice_restore_pause(owner, holder, MVC_TRAINING_REASON_LOOP, leaving);
                practice_restore_pause(owner, holder, MVC_TRAINING_REASON_SLOT_FULL, leaving);
            }
            pause_history(owner, holder, 0);
            pause_history(owner, holder, 1);
        }
    }
    printf("HOME SMPC poll ownership, stale Start and held reconnect passed, state %u bytes\n",
           (unsigned)sizeof(MVC_home_poll));
    puts("HOME Start routing and wrong-side controls passed");
    printf("HOME practice restore and loop retry passed, temporary state %u bytes\n",
           (unsigned)sizeof(MVC_practice_step));
    puts("HOME practice manual Stop, first fresh Z and automatic history passed");
    puts("HOME practice settings owner edges, withheld menu and resumed capture passed");
    printf("HOME practice settings to Record intent passed, menu state %u bytes\n",
           (unsigned)sizeof(MVC_practice_menu));
    puts("HOME practice menu Stop, Play Once, Loop and empty slot passed");
    puts("HOME uninterrupted Record restore, safe Resume and first attack passed");
    printf("HOME practice exactly-once delivery, pause and retry passed, guard %u bytes\n",
           (unsigned)sizeof(mvc_training_delivery));
    puts("HOME fighter words, X+A, edge-only taps and withheld outputs passed");
    printf("HOME paired fighter publication, gaps and shared reads passed, state %u bytes\n",
           (unsigned)sizeof(MVC_home_publication));
    puts("HOME practice failed restore, retry and changed epoch controls passed");
    puts("HOME practice conflicting art versions held release and one retry passed");
    puts("HOME practice alternating missing partner art, reload and one retry passed");
    puts("HOME practice exit with a lost partner pack, from an open or accepted pause, passed");
    puts("HOME practice Start during a first load, loop or full-slot restore passed");
    puts("HOME practice interrupted input held under every open menu screen passed");
    puts("HOME practice Retry Restore after first load, Record, loop and full-slot failures passed");
    puts("HOME routed point, tag, variant, form and stale move views passed");
    puts("HOME move list routing refusals, recovery and headings passed");
    printf("HOME point slot, tag, form, stale view and secret IDs passed, snapshot %u bytes\n",
           (unsigned)sizeof(MVC_home_point_snapshot));
    puts("HOME work RAM point, pointers, mode, stale ID and routed menu passed");
    puts("HOME versus restart, refusal and late verdict controls passed");
    puts("HOME FT2 mirrored verdict, rematch, set modal and held vote controls passed");
    puts("HOME mirrored post-match FIFO, hotplug and separate Reset confirmation passed");
    puts("HOME Change Team confirmations, order, stale token and scope controls passed");
    puts("HOME Change Team cancel, held confirm, reopen and stale callback controls passed");
    puts("HOME pause history and early commit controls passed");
    printf("HOME pause pages held until shown, drained and released passed, gate %u bytes\n",
           (unsigned)sizeof(MVC_home_pause_gate));
    puts("HOME compact pause step, move list, release, hotplug and refusals passed");
    printf("HOME fixed Classic words, pending Start and coin, Resume and refusals passed, state %u bytes\n",
           (unsigned)sizeof(MVC_home_classic));
    puts("HOME bridge passed");
    return 0;
}
