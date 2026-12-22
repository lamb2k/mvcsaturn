#include <assert.h>
#include "attract_art.h"

int main(void)
{
    AttractArt a = {0};
    assert(sizeof(a) == 4);
    assert(!attract_keep(&a, 8, 0, 1, 0));
    assert(!attract_keep(&a, 0, 1, 1, 0));
    assert(!attract_keep(&a, 4, 2, 1, 0));
    assert(!attract_keep(&a, 8, 3, 1, 0));
    assert(!attract_keep(&a, 0, 4, 0, 0));
    assert(!attract_keep(&a, 8, 5, 0, 0));
    assert(!attract_keep(&a, 8, 6, 1, 0));
    assert(!attract_keep(&a, 0, 2091, 1, 0));
    assert(attract_keep(&a, 8, 2095, 1, 0));
    assert(attract_keep(&a, 8, 2437, 1, 0));
    assert(!attract_keep(&a, 8, 2438, 1, 1));
    assert(!attract_keep(&a, 8, 2439, 1, 0));
    assert(!attract_keep(&a, 0, 65499, 1, 0));
    assert(attract_keep(&a, 8, 65500, 1, 0));
    uint16_t end = (uint16_t)((65500u + MVC_ATTRACT_UPDATES) & 65535u);
    assert(attract_keep(&a, 8, (uint16_t)(end - 1u), 1, 0));
    assert(!attract_keep(&a, 8, end, 1, 0));
    assert(!attract_keep(&a, 8, (uint16_t)(end + 1u), 1, 0));
    assert(!attract_keep(&a, 0, 2091, 1, 0));
    assert(attract_keep(&a, 8, 2095, 1, 0));
    assert(attract_keep(&a, 8, 2512, 1, 0) == (MVC_ATTRACT_UPDATES > 417u));
    assert(!attract_keep(&a, 8, 2513, 1, 1));
    assert(!attract_keep(&a, 8, 2514, 1, 0));
    return 0;
}
