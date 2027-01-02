#include <assert.h>
#include "opening_tiles.c"

static int answer;
static unsigned calls;
static uint8_t normal[128];

static int fetch(void *ctx, uint32_t key, const uint8_t **out)
{
    assert(ctx == &answer && key < 64);
    calls++;
    if (answer == 1) *out = normal;
    return answer;
}

int main(void)
{
    OpeningTile rows[13] = {0};
    unsigned i;
    FETCH = fetch;
    RECORDS = rows;
    for (i = 0; i < 13; i++) rows[i].key = 2*i+1;
    for (answer = -1; answer <= 1; answer++) {
        for (i = 0; i < 28; i++) {
            const uint8_t *out = 0;
            int rc = opening_tiles(&answer, i, &out);
            if (answer == -1 && (i & 1) && i < 26) {
                assert(rc == 1 && out == rows[i/2].pixels);
            } else {
                assert(rc == answer && out == (answer == 1 ? normal : 0));
            }
        }
    }
    assert(calls == 84 && sizeof(OpeningTile) == 132);
    return 0;
}
