/* Optional word-aligned long crossing two resident ROMG units. The caller
 * holds the master critical section until the value has been copied. Never
 * expose a temporary pointer, use an eviction slot or follow a tail table. */
#ifndef MVC_RESIDENT_LONG_H
#define MVC_RESIDENT_LONG_H
static inline int mvc_resident_long(u32 a, const u16 *index, const u16 *tables,
                                    const volatile u8 *arena, u32 nt, u32 top,
                                    u32 *result)
{
    u32 page = (a >> 12) & 1023u, g = (a >> 6) & 63u, ti, left, right;
    const u16 *t;
    if ((a & 0x00c0003fu) != 62u || g == 63u) return 0;
    ti = index[page];
    if (!ti || ti > nt) return 0;
    t = tables + (ti - 1u) * 64u + g;
    left = t[0]; right = t[1];
    if (!left || !right || left > top / 64u || right > top / 64u ||
        right == left || right == left + 1u) return 0;
    /* Explicit bytes give the same big-endian value in the host tests. */
    left = left * 64u - 2u;
    right = (right - 1u) * 64u;
    *result = ((u32)arena[left] << 24) | ((u32)arena[left + 1u] << 16) |
              ((u32)arena[right] << 8) | arena[right + 1u];
    return 1;
}
#endif
