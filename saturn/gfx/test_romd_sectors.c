#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "romd_sectors.h"
#include "sh2zam/memo_experimental.h"

static uint32_t src[512], dst[258];

static void copy_test(unsigned half)
{
    unsigned i;
    for (i = 0; i < 512; ++i) src[i] = (i & 1u) ? ~i : 0xffffffffu;
    memset(dst, 0x5a, sizeof(dst));
    assert(sh2z_memo_copy8_until((uint16_t *)(dst + 1),
        (const uint16_t *)(src + half * 256), 128, 65536, 65536) == 128);
    assert(!memcmp(dst + 1, src + half * 256, 1024));
    assert(dst[0] == 0x5a5a5a5au && dst[257] == 0x5a5a5a5au);
}

int main(void)
{
    MvcSectors s;
    unsigned i, j, top = 278528u - MVC_SECTOR_MIN;
    _Static_assert(sizeof(MvcSectors) == 64, "sector tag budget");
    assert(mvc_sector_allowed(278528, top, 3070, 1024, 1024));
    assert(mvc_sector_allowed(278528, 215104, 0, 0, 1024));
    assert(!mvc_sector_allowed(278528, top + 64, 0, 0, 1024));
    assert(!mvc_sector_allowed(278528, 0, 0, 0, 1024));
    assert(!mvc_sector_allowed(278528, top - 1, 0, 0, 1024));
    assert(!mvc_sector_allowed(278528, 278592, 0, 0, 1024));
    assert(!mvc_sector_allowed(278528, top, 3072, 0, 1024));
    assert(!mvc_sector_allowed(278528, top, 2, 0, 1024));
    assert(!mvc_sector_allowed(278528, top, 0, 512, 1024));
    assert(!mvc_sector_allowed(278528, top, 0, 0, 2048));
    mvc_sectors_clear(&s);
    for (i = 0; i < MVC_SECTOR_COUNT; ++i) {
        j = mvc_sector_index(&s, 3*i);
        assert(j == MVC_SECTOR_COUNT && mvc_sector_begin(&s, j) == i);
        assert(mvc_sector_index(&s, 3*i) == MVC_SECTOR_COUNT);
        mvc_sector_commit(&s, j, 3*i);
        assert(mvc_sector_index(&s, 3*i) == i);
    }
    assert(!s.next && s.used == MVC_SECTOR_COUNT);
    assert(mvc_sector_begin(&s, 7) == 7);
    assert(mvc_sector_index(&s, 21) == MVC_SECTOR_COUNT);
    mvc_sector_commit(&s, 7, 21);
    assert(!s.next && mvc_sector_index(&s, 21) == 7);
    assert(!mvc_sector_begin(&s, MVC_SECTOR_COUNT));
    assert(mvc_sector_index(&s, 0) == MVC_SECTOR_COUNT);
    /* No commit after a short read. Retry the same slot. */
    assert(!mvc_sector_begin(&s, MVC_SECTOR_COUNT));
    mvc_sector_commit(&s, MVC_SECTOR_COUNT, 900);
    assert(s.next == 1 && !mvc_sector_index(&s, 900));
    mvc_sectors_clear(&s);
    assert(!s.next && !s.used && mvc_sector_index(&s, 900) == MVC_SECTOR_COUNT);
    copy_test(0);
    copy_test(1);
    puts("Sector guards, failed reads, wrap and both SH2ZAM halves passed.");
    return 0;
}
