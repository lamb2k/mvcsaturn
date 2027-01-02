/* Trial 4 slave SH-2 probe. The recorder selects an exclusive slot,
 * dispatches once after the first packed put and again after a matching
 * single-sector miss. Keep normal hits, multi-sector reads and audio alone. */
typedef unsigned int u32;
typedef int size_check[sizeof(u32) == 4 ? 1 : -1];
typedef u32 (*sum_fn)(const volatile u32 *, u32);
typedef void (*whole_fn)(u32, const volatile u32 *, unsigned char *);
typedef void (*out_fn)(volatile unsigned char *, const unsigned char *, u32);

u32 entry(volatile u32 *slot, u32 tag, u32 arg, u32 dst)
{
    u32 i, n = (((tag >> 12) & 7) + 1) * 64;
    sum_fn sum = (sum_fn)0x060106b4;
    if (!tag) return 1;  /* normal cache already served the request */
    if (!dst) {
        const u32 *source = (const u32 *)arg;
        for (i = 0; i < n; ++i) slot[i+2] = source[i];
        slot[1] = sum(source, n);
        slot[0] = tag;
        return 0;
    }
    if (slot[0] == tag && slot[1] == sum(slot+2, n)) {
        u32 start = arg >> 16, bytes = arg & 65535;
        unsigned char *scratch = (unsigned char *)0x060e3010;
        if (!bytes || start + bytes > 2048) return 0;
        ((whole_fn)0x06010bf0)(tag, slot+2, scratch+start+bytes);
        ((out_fn)0x06010b14)((unsigned char *)(dst | 0x20000000), scratch+start, bytes);
        return 1;
    }
    return 0;
}
