#include <assert.h>
#include <stdio.h>
#include "stage_ready.h"
#include "stage_zero.h"

static void same_stage(void)
{
    mvc_stage_zero z = {0};
    assert(!mvc_stage_keep_zero(&z, 4, 0, 3, 1, 0, 0));
    for (unsigned i = 0; i < 32; ++i) {
        unsigned next = (i+1) & 31;
        for (unsigned j = 0; j < 32; ++j) {
            mvc_stage_zero x = {0};
            assert(!mvc_stage_keep_zero(&x, 4, 0, 2, i, 1, 0));
            assert(mvc_stage_keep_zero(&x, 4, 0, 3, j, 0, 0) == (next == j));
        }
    }
    assert(!mvc_stage_keep_zero(&z, 4, 0, 2, 14, 1, 0));
    assert(mvc_stage_keep_zero(&z, 4, 0, 3, 15, 0, 0));
    for (unsigned i = 0; i < 400; ++i)
        assert(mvc_stage_keep_zero(&z, i < 36 ? 4 : 8, 0, 3, 15, 0, 0));
    for (unsigned i = 0; i < 7; ++i) {
        mvc_stage_zero x = z;
        assert(!mvc_stage_keep_zero(&x, i == 0 ? 12 : 8, i == 1, i == 2 ? 0 :
            i == 3 ? 4 : 3, i == 4 ? 32 : i == 5 ? 16 : 15, 0, i == 6));
        assert(!mvc_stage_keep_zero(&x, 8, 0, 3, 15, 0, 0));
    }
    assert(!mvc_stage_keep_zero(&z, 4, 0, 3, 15, 0, 0));
    for (unsigned i = 0; i < 6; ++i) {
        mvc_stage_zero x = {0};
        assert(!mvc_stage_keep_zero(&x, i == 0 ? 8 : 4, i == 1, i == 2 ? 0 : 2,
                                    14, i != 3, i == 4));
        assert(!mvc_stage_keep_zero(&x, 4, 0, i == 5 ? 2 : 3, 15, 0, 0));
    }
}

int main(void)
{
    same_stage();
    unsigned s;
    unsigned dir[64][2] = {0};
    dir[48][1] = 35264;
    dir[54][1] = 41664;
    dir[57][1] = 53760;
    dir[63][1] = 999999;
    assert(!mvc_stage_risk(dir, 286720 - 162560));
    assert(mvc_stage_risk(dir, 286720 - 228288));
    assert(!mvc_stage_risk(dir, 89024));
    assert(mvc_stage_risk(dir, 89023));
    assert(mvc_stage_risk(dir, 0));
    for (s = 1; s <= 11; ++s) {
        assert(mvc_stage_pending(4, 1, 11, s));
        assert(!mvc_stage_pending(8, 1, 11, s));
        assert(!mvc_stage_pending(4, 3, 11, s));
        assert(!mvc_stage_pending(4, 0, 11, s));
    }
    assert(!mvc_stage_pending(4, 1, 11, 0));
    assert(!mvc_stage_pending(4, 1, 0, 11));
    assert(!mvc_stage_pending(4, 1, 11, 255));
    assert(!mvc_stage_pending(4, 2, 11, 11));
    puts("stage selection checks passed");
    return 0;
}
