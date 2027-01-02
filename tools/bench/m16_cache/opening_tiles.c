/* Private matched-opening probe. The caller restricts this callback to the
 * verified stage transfer and the opening, before its arena can be reused. */
#include <stdint.h>

typedef struct {
    uint32_t key;
    uint8_t pixels[128];
} OpeningTile;

typedef int (*FetchTile)(void *, uint32_t, const uint8_t **);

#ifdef TRIAL4_OPENING
#define FETCH ((FetchTile)0x0601edb8u)
#define RECORDS ((const OpeningTile *)0x2274f8ccu)
#else
static FetchTile FETCH;
static const OpeningTile *RECORDS;
#endif

int opening_tiles(void *ctx, uint32_t key, const uint8_t **payload)
{
    int rc = FETCH(ctx, key, payload);
    unsigned lo = 0, hi = 13;
    if (rc != -1) return rc;
    while (lo < hi) {
        unsigned mid = (lo + hi) >> 1;
        const OpeningTile *tile = RECORDS + mid;
        if (tile->key == key) {
            *payload = tile->pixels;
            return 1;
        }
        if (tile->key < key) lo = mid + 1;
        else hi = mid;
    }
    return rc;
}
