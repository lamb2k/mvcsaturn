/* Experimental big-endian sparse data reader. No disc or game dependencies.
 * Page 0 holds the directory. Page count excludes scratch and optional cache.
 * Only call on a prevalidated, pinned bank. Reset both tags and zero the
 * cache when replacing it. Version 2 uses another page, version 3 uses
 * a separate 1792-byte region at the same pointer index.
 * M16_SPARSE_MAIN alone builds a version 4 reader. The last payload page
 * has at least 3328 unused bytes, reserved for the main task. No IRQ calls.
 * M16_SPARSE_SHARED selects version 5 instead. The last payload page has
 * at least 2048 unused bytes for scratch. A separate page holds the cache.
 * One caller per context, no recursion. A successful pointer expires on the
 * next successful read in that context. Never publish it as a full fill slot.
 * M16_SPARSE_BORROW is only for the shared assembly adapter. It consumes
 * a full line immediately, before ANY subsequent call (including a miss).
 */
typedef unsigned char byte;

#if defined(M16_SPARSE_BORROW) && !defined(M16_SPARSE_SHARED)
#error Borrowed lines require the single-caller shared adapter
#endif

#if defined(M16_SPARSE_PAIR) && !defined(M16_SPARSE_MAIN)
#error The second scratch half belongs to IRQ readers outside main-only mode
#endif
#if defined(M16_SPARSE_SHARED) && (!defined(M16_SPARSE_MAIN) || defined(M16_SPARSE_PAIR))
#error Shared scratch needs a single main-task decoder
#endif

static unsigned get16(const byte *p)
{
    return ((unsigned)p[0] << 8) | p[1];
}

static unsigned population(unsigned x)
{
    x -= (x >> 1) & 0x55555555u;
    x = (x & 0x33333333u) + ((x >> 2) & 0x33333333u);
    x = (x + (x >> 4)) & 0x0f0f0f0fu;
    x += x >> 8;
    return (x + (x >> 16)) & 63;
}

/* Decode only within the declared block. Overlapping references copy forward. */
static int expand(const byte *p, unsigned len, byte *out, unsigned size)
{
    unsigned i = 0, j = 0;
    while (i < len) {
        unsigned tag = p[i++], n, back;
        if (tag < 128) {
            n = tag + 1;
            if (n > len - i || n > size - j) return 0;
            while (n--) out[j++] = p[i++];
        } else {
            if (i == len) return 0;
            back = ((tag & 7) << 8) + p[i++] + 1;
            n = ((tag >> 3) & 15) + 3;
            if (n == 18) {
                if (i == len) return 0;
                n += p[i++];
            }
            if (back > j || n > size - j) return 0;
            while (n--) {
                out[j] = out[j-back];
                ++j;
            }
        }
    }
    return j == size;
}

/* Entry: group, 32 presence bits, bank-relative offset in words of four
 * bytes, payload length. Page 0 has a 16-byte header, 32 SH-2 pointers and
 * two 68-byte outputs and two 64-byte staging buffers before the entries. */
#define DIRECTORY 408
static const byte *lookup(byte *const *pages, unsigned key, unsigned context)
{
    byte *head = pages[0], *scratch, *tag = head + 8 + 2*context;
    const byte *entry, *data;
    unsigned group = key >> 5, index = key & 31;
    unsigned count = get16(head+4), banks = get16(head+6), lo = 0, hi = count;
    unsigned mask, off, page, len, size, bit = 1, i;
    if (count > (4096-DIRECTORY)/10 || !banks || banks > 31) return 0;
    while (lo < hi) {
        unsigned mid = (lo+hi) >> 1;
        if (get16(head+DIRECTORY+10*mid) < group) lo = mid+1;
        else hi = mid;
    }
    if (lo == count) return 0;
    entry = head + DIRECTORY + 10*lo;
    if (get16(entry) != group) return 0;
    mask = (get16(entry+2) << 16) | get16(entry+4);
    for (i = 0; i < index; ++i) bit += bit;
    if (!(mask & bit)) return 0;
    off = get16(entry+6) << 2;
    page = off >> 12;
    off &= 4095;
    len = get16(entry+8);
    size = population(mask) << 6;
    if (page >= banks || !len || len > size || off+len > 4096 ||
        (!page && off < DIRECTORY+10*count)) return 0;
#ifdef M16_SPARSE_SHARED
    if (page+1 == banks && off+len > 2048) return 0;
#endif
    data = pages[page] + off;
    if (len < size) {
#ifdef M16_SPARSE_PAIR
        /* Main-only banks have no interrupt caller. Reuse that scratch half
         * and its tag. Byte 212 is in the unused second output buffer. */
        unsigned slot = head[212] & 1;
        if (get16(head+8+2*slot) != group+1) slot ^= 1;
        tag = head+8+2*slot;
        scratch = pages[banks] + slot*2048;
        head[212] = (byte)slot;
#else
        scratch = pages[banks] + context*2048;
#endif
        if (get16(tag) != group+1) {
            tag[0] = tag[1] = 0;
            if (!expand(data, len, scratch, size)) return 0;
#ifdef M16_SPARSE_COUNT
            /* Sequential replay only. Big endian counter occupies header bytes 12..15. */
            for (i = 16; i > 12; ) if (++head[--i]) break;
#endif
            tag[0] = (byte)((group+1) >> 8);
            tag[1] = (byte)(group+1);
        }
        data = scratch;
    }
    return data + (population(mask & (bit-1)) << 6);
}

/* Four or eight sets per context. Versions 2 and 3 give the main task
 * four ways and the IRQ two. Versions 4 and 5 give the main task six ways.
 * Only complete, individually indexed 64-byte units get a slot. */
static const byte *cached(byte *const *pages, unsigned k, unsigned context)
{
    unsigned set, ways, base, i, way, count, sets;
    byte *cache, *tags, *hand, *dst;
    const byte *data;
    if (pages[0][3] == 1) return lookup(pages, k, context);
    count = get16(pages[0]+6);
    if (!count || count > 30) return 0;
    cache = pages[count+1];
#ifdef M16_SPARSE_MAIN
    sets = 8;
    ways = 6;
    set = (k ^ (k >> 5) ^ (k >> 10)) & (sets-1);
    base = set*ways;
#else
    sets = pages[0][3] == 3 ? 4 : 8;
    set = (k ^ (k >> 5) ^ (k >> 10)) & (sets-1);
    ways = context ? 2 : 4;
    base = context*4*sets + set*ways;
#endif
    tags = cache + 384*sets + 4*base;
    for (i = 0; i < ways; ++i) {
        if (tags[4*i+2] && get16(tags+4*i) == k)
            return cache + ((base+i) << 6);
    }
    data = lookup(pages, k, context);
    if (!data) return 0;
    hand = cache + 408*sets + sets*context + set;
#ifdef M16_SPARSE_MAIN
    way = *hand;
    if (way >= ways) return 0;
    *hand = way+1 == ways ? 0 : (byte)(way+1);
#else
    way = *hand & (ways-1);
    *hand = (byte)(way+1);
#endif
    dst = cache + ((base+way) << 6);
    for (i = 0; i < 64; ++i) dst[i] = data[i];
    tags[4*way] = (byte)(k >> 8);
    tags[4*way+1] = (byte)k;
    tags[4*way+2] = 1;
    return dst;
}

const byte *sparse_read(byte *const *pages, unsigned address, unsigned n, unsigned context)
{
    byte *head = pages[0], *result, *tmp;
    const byte *p;
    unsigned offset = address & 63, k = address >> 6, i, first = 64-offset;
    if (!n || n > 64 || address > 0x400000u-n || context > 1 ||
        get16(head) != 0x5347 ||
#ifdef M16_SPARSE_SHARED
        context != 0 || get16(head+2) != 5 ||
#elif defined(M16_SPARSE_MAIN)
        context != 0 || get16(head+2) != 4 ||
#else
        get16(head+2) < 1 || get16(head+2) > 3 ||
#endif
        k == 0x5500 || (n > first && k+1 == 0x5500)) return 0;
    p = cached(pages, k, context);
    if (!p) return 0;
#ifdef M16_SPARSE_BORROW
    /* afterread copies this pinned cache line to its own direct slot.
       Partial and crossing requests still need the stable header result. */
    if (!offset && n == 64) return p;
#endif
    p += offset;
    result = head + 144 + context*68 + (address & 3);
    if (n > first) {
        /* A second group can replace the first in scratch. Stage the prefix
         * before looking it up. On failure the prior result is untouched. */
        byte *prefix = head + 280 + context*64;
        for (i = 0; i < first; ++i) prefix[i] = p[i];
        p = cached(pages, k+1, context);
        if (!p) return 0;
        for (i = 0; i < first; ++i) result[i] = prefix[i];
        tmp = result+first;
        n -= first;
    } else tmp = result;
    for (i = 0; i < n; ++i) tmp[i] = p[i];
    return result;
}
