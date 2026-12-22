#include "return_slot.h"
#include <assert.h>
#include <stdio.h>

static mvc_take load(unsigned owner)
{
    mvc_take t;
    assert(mvc_take_stop(&t, 7, owner, 1, owner^1u, 327));
    assert(!mvc_take_ready(&t, 8, owner, 1, owner^1u, 327));
    for (unsigned i = 0; i < 2; ++i) assert(mvc_take_transition(&t, 12, 2));
    for (unsigned i = 0; i < 2; ++i) assert(mvc_take_transition(&t, 4, 2));
    for (unsigned i = 0; i < 2; ++i) assert(mvc_take_transition(&t, 8, 0));
    return t;
}

int main(void)
{
    mvc_reset_setup s = {0};
    mvc_reset_start_state a = {0};
    s.stage = a.stage = 3;
    s.timer = a.timer = 99;
    s.seed = a.seed = 28485;
    for (unsigned i = 0; i < 4; ++i) {
        unsigned p = i/2;
        s.teams[p][i%2] = a.teams[p][i%2] = (uint8_t)(18+i);
        s.positions[i][0] = a.positions[i][0] = (int32_t)(256u*(p+1u)<<16);
        s.positions[i][1] = a.positions[i][1] = 472<<16;
        s.health[i] = a.health[i] = 144;
        s.partners[p] = a.partners[p] = (uint8_t)(7+12*p);
        s.uses[p] = a.uses[p] = a.reserve_uses[p] = (uint8_t)(9-p);
        a.point[p] = (uint8_t)(2*p);
    }
    for (unsigned p = 0; p < 2; ++p) {
        mvc_take t = load(p);
        assert(mvc_take_open(&t, 8, &s, &a));
        assert(mvc_take_ready(&t, 8, p, 1, p^1u, 327));
        assert(!mvc_take_ready(&t, 7, p, 1, p^1u, 327));
        assert(!mvc_take_ready(&t, 8, p^1u, 1, p^1u, 327));
        assert(!mvc_take_ready(&t, 8, p, 2, p^1u, 327));
        assert(!mvc_take_ready(&t, 8, p, 1, p, 327));
        assert(!mvc_take_ready(&t, 8, p, 1, p^1u, 328));
        assert(!mvc_take_open(&t, 8, &s, &a) && !t.phase);
        t = load(p);
        assert(!mvc_take_open(&t, 9, &s, &a) && !t.phase);
        assert(!mvc_take_stop(&t, 0, p, 1, p^1u, 1));
        assert(!mvc_take_stop(&t, UINT32_MAX, p, 1, p^1u, 1));
        assert(!mvc_take_stop(&t, 7, p, 1, p, 1));
        assert(!mvc_take_stop(&t, 7, p, 1, p^1u, 0));
        assert(!mvc_take_stop(&t, 7, p, 1, p^1u, 512));
        assert(mvc_take_stop(&t, 7, p, 1, p^1u, 511));
        assert(!mvc_take_transition(&t, 4, 2) && !t.phase);
        assert(mvc_take_stop(&t, 7, p, 1, p^1u, 1));
        assert(mvc_take_transition(&t, 12, 0));
        assert(!mvc_take_transition(&t, 8, 0) && !t.phase);
        t = load(p);
        assert(!mvc_take_transition(&t, 0, 0) && !t.phase);
        for (unsigned i = 0; i <= 7; ++i) {
            unsigned b = p^1u;
            assert(mvc_take_stop(&t, 7, p, 1, b, 327));
            int ok = mvc_take_timeout(&t, i == 1, i == 2 ? 3 : 2-p,
                p^(i == 3), b^(i == 4), p^(i == 5), b^(i == 6));
            assert(ok == (i == 0 || i == 7));
            assert(!mvc_take_ready(&t, 8, p, 1, b, 327));
            if (i == 0) {
                assert(mvc_take_transition(&t, 12, 0));
                assert(mvc_take_transition(&t, 4, 2));
                assert(mvc_take_transition(&t, 8, 0));
                assert(mvc_take_open(&t, 8, &s, &a));
                assert(mvc_take_ready(&t, 8, p, 1, b, 327));
            } else if (i == 7) {
                assert(!mvc_take_timeout(&t, 0, 2-p, p, b, p, b));
                assert(!t.phase);
            } else assert(!t.phase);
        }
    }
#define CHANGE(member) do { mvc_take t = load(0); mvc_reset_start_state bad = a; \
    bad.member ^= 1; assert(!mvc_take_open(&t, 8, &s, &bad) && !t.phase); } while (0)
    CHANGE(stage); CHANGE(seed); CHANGE(update_parity); CHANGE(timer);
    for (unsigned j = 0; j < 4; ++j) {
        CHANGE(teams[j/2][j%2]); CHANGE(health[j]);
        CHANGE(positions[j][0]); CHANGE(positions[j][1]);
    }
    for (unsigned j = 0; j < 2; ++j) {
        CHANGE(partners[j]); CHANGE(uses[j]); CHANGE(reserve_uses[j]);
        CHANGE(point[j]); CHANGE(meter[j]);
    }
    printf("both owners, transition failures, 30 opening mutations, %zu bytes\n",
           sizeof(mvc_take));
    return 0;
}
