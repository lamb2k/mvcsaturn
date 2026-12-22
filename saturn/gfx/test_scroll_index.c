#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "scroll_index.h"

static MvcScrollIndex index_data;
static uint32_t log_data[1024], reference[1024];
static unsigned count, expected;
static void check(uint32_t key)
{
    unsigned i = 0;
    while (i < expected && reference[i] != key) ++i;
    if (i == expected && i < 1024) reference[expected++] = key;
    count = mvc_scroll_record(&index_data, log_data, count, key);
    assert(count == expected && !memcmp(log_data, reference, 4 * count));
}
int main(void)
{
    unsigned f, layer, code, attr, q, stage;
    assert(sizeof(index_data) == 1280);
    while (scanf("%u%u%u%u%u%u", &f, &layer, &code, &attr, &q, &stage) == 6)
        check(layer << 30 | (attr & 31u) << 25 | (stage & 511u) << 16 | code);
    printf("trace unique %u\n", count);
    memset(&index_data, 0, sizeof(index_data));
    count = expected = 0;
    check(0);
    check(UINT32_MAX);
    for (unsigned i = 0; i < 1100; ++i) {
        check(i * 1048576u);
        check(i * 1048576u);
    }
    assert(count == 1024);
    return 0;
}
