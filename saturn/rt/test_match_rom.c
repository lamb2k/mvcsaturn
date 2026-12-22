#define MVC_MATCH_ROM 2
#include <assert.h>
#include "match_rom.h"
static void test_stage5(void)
{
    unsigned char p[6] = {18,24,24,8,53,63}, d[64] = {0};
    unsigned i, j;
    for (i = 0; i < 6; ++i) d[p[i]] = 1;
    assert(mvc_stage5_room(p,d,4,1,50752,134,18432));
    for (i = 0; i < 6; ++i) {
        unsigned char orig = p[i];
        d[orig] = 0;
        assert(!mvc_stage5_room(p,d,4,1,50752,134,18432));
        d[orig] = 1;
        for (j = 0; j <= 255; ++j) {
            p[i] = (unsigned char)j;
            assert(mvc_stage5_room(p,d,4,1,22016,123,18432) == (j == orig));
        }
        p[i] = orig;
    }
    for (i = 0; i <= 255; ++i) {
        assert(mvc_stage5_room(p,d,i,1,22016,123,18432) == (i == 4));
        assert(mvc_stage5_room(p,d,4,i,22016,123,18432) == (i == 1));
    }
    assert(!mvc_stage5_room(p,d,4,1,22015,123,18432));
    assert(!mvc_stage5_room(p,d,4,1,22016,122,18432));
    assert(!mvc_stage5_room(p,d,4,1,22016,123,18431));
    assert(!mvc_stage5_room(p,d,4,1,22016,123,18433));
    d[62] = 1;
    assert(!mvc_stage5_room(p,d,4,1,50752,134,18432));
    d[62] = 0;
    d[61] = 1;
    assert(!mvc_stage5_room(p,d,4,1,22016,123,18432));
}

int main(void)
{
    unsigned char p[6] = {6,12,20,8,51,63}, d[64] = {0};
    unsigned i, j;
    for (i = 0; i < 6; ++i) d[p[i]] = 1;
    assert(mvc_match_room(p,d,4,1,50752,134,30144));
    for (i = 0; i < 6; ++i) {
        unsigned char orig = p[i];
        d[orig] = 0;
        assert(!mvc_match_room(p,d,4,1,50752,134,30144));
        d[orig] = 1;
        for (j = 0; j <= 255; ++j) {
            p[i] = (unsigned char)j;
            assert(mvc_match_room(p,d,4,1,34304,119,30144) == (j == orig));
        }
        p[i] = orig;
    }
    for (i = 0; i <= 255; ++i) {
        assert(mvc_match_room(p,d,i,1,34304,119,30144) == (i == 4));
        assert(mvc_match_room(p,d,4,i,34304,119,30144) == (i == 1));
    }
    assert(!mvc_match_room(p,d,4,1,34303,119,30144));
    assert(!mvc_match_room(p,d,4,1,34304,118,30144));
    assert(!mvc_match_room(p,d,4,1,34304,119,30143));
    assert(!mvc_match_room(p,d,4,1,34304,119,30145));
    d[62] = 1;
    assert(!mvc_match_room(p,d,4,1,50752,134,30144));
    test_stage5();
    return 0;
}
