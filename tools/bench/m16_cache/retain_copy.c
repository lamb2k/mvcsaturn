/* Trial 4 half-sector probe. The caller owns a checked, aligned packet
 * and 1024 bytes of scratch. Publish scratch only on success. */
typedef unsigned int u32;
typedef unsigned char u8;
typedef int check_size[sizeof(u32) == 4 ? 1 : -1];

static unsigned get16(const u8 *p)
{
    return ((unsigned)p[0] << 8) | p[1];
}

#ifdef _MSC_VER
__declspec(dllexport)
#endif
int entry(const u8 *packet, unsigned bytes, unsigned key, u8 *scratch)
{
    const u8 *p = packet;
    unsigned count, n;
    if (bytes < 8 || bytes > 7412 || (bytes & 3) || key >= 7680 ||
        get16(p) != 0x524b || get16(p+2) != 0x4831 || get16(p+6) != bytes-8)
        return 0;
    count = get16(p+4);
    p += 8;
    bytes -= 8;
    while (count--) {
        unsigned index, pos = 0;
        if (bytes < 4) return 0;
        index = get16(p);
        n = get16(p+2);
        bytes -= 4;
        p += 4;
        if (!n || n > 1024 || n > bytes) return 0;
        if (index != key) {
            n = (n+3) & ~3u;
            bytes -= n;
            p += n;
            continue;
        }
        if (n == 1024) {
            while (pos < 1024) { scratch[pos] = p[pos]; ++pos; }
            return 1;
        }
        while (n) {
            unsigned t = *p++, length;
            --n;
            if (t < 128) {
                length = t+1;
                if (length > n || length > 1024-pos) return 0;
                n -= length;
                do scratch[pos++] = *p++; while (--length);
            } else {
                unsigned back;
                if (!n) return 0;
                back = 1 + ((t & 7) << 8) + *p++;
                --n;
                length = 3 + ((t >> 3) & 15);
                if (length == 18) {
                    if (!n) return 0;
                    length += *p++;
                    --n;
                }
                if (back > pos || length > 1024-pos) return 0;
                do {
                    scratch[pos] = scratch[pos-back];
                    ++pos;
                } while (--length);
            }
        }
        return pos == 1024;
    }
    return 0;
}
