/* M17 private feasibility probe. The caller owns a verified, immutable
 * packet and an idle destination slot. Output is scratch until success.
 * On failure reread from the disc. On success the normal relocation,
 * publication and instruction-cache invalidation still have to run. */
typedef unsigned char U8;
typedef unsigned int U;
#include "unpack25.h"

static U half(const U8 *p) { return ((U)p[0] << 8) | p[1]; }
static U word(const U8 *p) { return (half(p) << 16) | half(p+2); }

int m17_restore(const U8 *packet, U bytes, U group, U8 *dst, U capacity)
{
    U i, pos = 16, sum = 0;
    if (!packet || !dst || bytes != 6136 || group != 58 || capacity < 8192 ||
        word(packet) != 0x50473031u || half(packet+4) != 1 ||
        half(packet+6) != bytes-8 || half(packet+8) != group ||
        half(packet+10) != 7552 || word(packet+12) != 0xff57bbabu)
        return 0;
    for (i = 0; i < 4; ++i) {
        U n;
        if (pos+4 > bytes || half(packet+pos) != 499+i) return 0;
        n = half(packet+pos+2);
        pos += 4;
        if (!n || n > 2048 || pos+n > bytes ||
            !unpack25(packet+pos, n, dst+2048*i, 2048)) return 0;
        pos += n;
        while (pos & 3) if (packet[pos++]) return 0;
    }
    if (pos != bytes) return 0;
    for (i = 0; i < 7552; i += 4)
        sum = ((sum << 1) | (sum >> 31)) + word(dst+i);
    for (; i < 8192; i += 4) if (word(dst+i)) return 0;
    return sum == 0xff57bbabu;
}
