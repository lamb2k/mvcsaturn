#include <assert.h>
#include "m17_program.c"

static B data[16384], input[6136];
static U cached, decoded, fixed, called, decode_calls, fix_calls;

static U normal(U g, U dst, U capacity)
{
    assert(g && dst && capacity);
    called++;
    return cached;
}

int m17_restore(const B *p, U n, U group, B *dst, U capacity)
{
    assert(p == input && n == sizeof(input) && group == 58);
    assert(dst == data && capacity == sizeof(data));
    decode_calls++;
    return (int)decoded;
}

static U relocate(U dst, U bytes, U delta)
{
    assert(dst == 0x02797000 && bytes == 7552 && delta == 0x0256ae20);
    fix_calls++;
    return fixed;
}

int main(void)
{
    KEEP = normal;
    FIX = relocate;
    scratch = data;
    PACKET = input;
    cached = 1;
    assert(m17_program(58, 0x02797000, 16384));
    cached = 0;
    assert(!m17_program(57, 0x02797000, 16384));
    assert(!m17_program(58, 0x02793000, 16384));
    assert(!m17_program(58, 0x02797000, 8192));
    assert(!decode_calls && !fix_calls);
    assert(!m17_program(58, 0x02797000, 16384));
    assert(decode_calls == 1 && !fix_calls);
    decoded = 1;
    assert(!m17_program(58, 0x02797000, 16384));
    fixed = 1;
    assert(m17_program(58, 0x02797000, 16384));
    assert(called == 7 && decode_calls == 3 && fix_calls == 2);
    return 0;
}
