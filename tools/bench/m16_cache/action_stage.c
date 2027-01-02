/* Standalone SH-2 timing probes for action_preload.py. Build each entry
 * separately. The harness verifies the package, slot lifetimes and output.
 * All fragment accesses bypass the CPU cache. */
typedef unsigned int word;
typedef unsigned short half;
#define A 0x202369e0u
#define B 0x202414f0u
#if STAGE == 0
#define C 0x20254f40u
#elif STAGE == 3
#define C 0x2024ace0u
#else
#error Unsupported stage
#endif

#ifdef SETUP
typedef long (*reader)(void *, long);
long entry(void *dst, long sectors)
{
    reader read = *(reader volatile *)0x06013fc4u;
    long count = read(dst, sectors);
    if (count == 8192 && read((void *)A, 5) == 10240 &&
        read((void *)B, 5) == 10240)
        read((void *)C, 7);
    /* The original caller owns only the first four sectors. The probe
     * checks all extra transfers before enabling any use of the package. */
    return count;
}
#else
/* The caller supplies the requested block index after a cache miss.
 * The game checks the ordinary block sum before decoding it. */
long entry(word *dst, unsigned index)
{
    const half *row;
    unsigned i, n;
    if (index >= 7) return -1;
    row = (const half *)(A + 128*(index+1));
    n = row[1];
    if (n < 1 || n > 8 || n != row[4] || row[5]) return -1;
    for (i = 0; i < n + 2; ++i) dst[i] = ((const word *)(row+2))[i];
    for (; i < 2048; ++i) dst[i] = 0;
    for (i = 0; i < n; ++i) {
        unsigned offset = row[24+2*i], bytes = row[25+2*i];
        unsigned start = row[7+2*i], end = i+1 < n ? row[9+2*i] : 2048;
        unsigned base = offset < 10240 ? A : offset < 20480 ? B-10240 : C-20480;
        unsigned limit = offset < 10240 ? 10240 : offset < 20480 ? 20480 : 34176;
        const word *src = (const word *)(base+offset);
        if (offset < 1024 || !bytes || ((bytes|offset)&3) || offset+bytes > limit ||
            start < n+2 || start+bytes/4 > end || end > 2048) return -1;
        for (; bytes; bytes -= 4) dst[start++] = *src++;
    }
    return 8192;
}
#endif
