#include "read_order.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint8_t copy[MVC_TRAINING_SLOT_BYTES];

static void check(unsigned side)
{
    unsigned base = 0xff3000u + side*1024;
    unsigned count = MVC_TRAINING_SAMPLE_LIMIT;
    memset(copy, 0, sizeof copy);
    copy[0] = MVC_TRAINING_SLOT_SCHEMA;
    copy[1] = (uint8_t)side;
    copy[2] = (uint8_t)(count >> 8);
    copy[3] = (uint8_t)count;
    mvc_read_order r = {0, (uint8_t)side, 1};
    for (unsigned i = 0; i < count; ++i) {
        unsigned pattern = i % 63 + 1;
        for (unsigned bit = 32, started = 0; bit; bit >>= 1) {
            if (started) assert(mvc_read_append(&r, base + ((pattern & bit) ? 2048u : 0u)));
            if (pattern & bit) started = 1;
        }
        copy[6+4*i] = 3;
        copy[7+4*i] = 255;
        assert(mvc_read_close(&r, copy, sizeof copy, i, 0) == 1);
        assert(copy[6+4*i] == (pattern << 2) + 3 && copy[7+4*i] == 255);
    }
    assert(mvc_read_finished(&r, count));
    assert(mvc_read_close(&r, copy, sizeof copy, count, 0) == -1);
    r = (mvc_read_order){0, (uint8_t)side, 1};
    assert(mvc_read_close(&r, copy, sizeof copy, 0, 1) == 1);
    assert(!mvc_read_finished(&r, count));
    assert(mvc_read_append(&r, base+2048));
    assert(mvc_read_close(&r, copy, sizeof copy, 1, 1) == 0);
    assert(mvc_read_close(&r, copy, sizeof copy, 3, 1) == -1);
    assert(!mvc_read_append(&r, base));
    r = (mvc_read_order){0, (uint8_t)side, 1};
    for (unsigned i = 0; i < 5; i++) assert(mvc_read_append(&r, base));
    assert(!mvc_read_append(&r, base));
    assert(mvc_read_close(&r, copy, sizeof copy, 0, 1) == -1);
    r = (mvc_read_order){0, (uint8_t)side, 1};
    assert(!mvc_read_append(&r, base ^ 1024u));
    r = (mvc_read_order){0, (uint8_t)side, 1};
    assert(mvc_read_close(&r, copy, sizeof copy, 0, 0) == -1);
    r = (mvc_read_order){0, (uint8_t)side, 1};
    assert(mvc_read_close(&r, copy, sizeof copy-1, 0, 1) == -1);
    r = (mvc_read_order){0, (uint8_t)(1-side), 1};
    assert(mvc_read_close(&r, copy, sizeof copy, 0, 1) == -1);
}

int main(void)
{
    check(0);
    check(1);
    printf("host order cursor %zu, slot %zu, all 63 patterns on both sides\n",
           sizeof(mvc_read_order), sizeof copy);
    return 0;
}
