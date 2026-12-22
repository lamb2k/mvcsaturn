#include "fill_extend.h"
#include <assert.h>
#include <string.h>

int main(void)
{
    unsigned short owners[48], index[1024] = {0}, tables[64*24] = {0};
    unsigned i, j, cap = 278528u, top = cap - MVC_EXTRA_BYTES - MVC_EXT_RESERVE;
    for (i = 0; i < 48; ++i) owners[i] = (unsigned short)(i*16u);
    assert(!mvc_extend_begin(owners, 16, cap, top, 0, 0));
    assert(!mvc_extend_begin(owners, 24, cap, top, 1, 0));
    assert(!mvc_extend_begin(owners, 24, cap, top, 0, 1));
    assert(!mvc_extend_begin(owners, 24, cap, top+64, 0, 0));
    assert(!mvc_extend_begin(owners, 24, cap, cap+64, 0, 0));
    assert(!mvc_extend_begin(owners, 24, cap, top-1, 0, 0));
    for (i = 0; i < 48; ++i) assert(owners[i] == i*16u);
    assert(mvc_extend_begin(owners, 24, cap, top, 0, 0));
    assert(!mvc_extend_begin(owners, 48, cap, top, 0, 0));
    for (i = 0; i < 24; ++i) {
        unsigned page = 1023u-i;
        assert(owners[i] == 65535 && owners[i+24] == i*16u);
        owners[i] = (unsigned short)(page*64u+48u);
        index[page] = (unsigned short)(i+1u);
        for (j = 0; j < 16; ++j)
            tables[i*64+48+j] = (unsigned short)(4352u-384u+i*16u+j+1u);
        tables[i*64+49] = 4354;
        tables[i*64+50] = 1;
    }
    assert(mvc_extend_end(owners, 47, 4352, index, tables) == 23);
    for (i = 0; i < 24; ++i) {
        assert(owners[i] == i*16u && owners[i+24] == 65535);
        for (j = 0; j < 16; ++j)
            assert(tables[i*64+48+j] == (j==1 ? 4354 : j==2 ? 1 : 0));
    }
    assert(mvc_extend_begin(owners, 24, cap, top, 0, 0));
    assert(!mvc_extend_end(owners, 23, 4352, index, tables));
    return 0;
}
