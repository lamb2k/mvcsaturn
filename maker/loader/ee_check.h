/* ee_check.h (lane home): the code row in EE.BIN is run by the slave at its first sound call, so the loader must not go on with a wrong sector.
   EE.BIN is 2,048 bytes: 128 EEPROM bytes, the row, zeros, and in the last word the sum of the 511 words before it (tools: ee_sum.py, written by the link step).
   Returns 0 if the file has 2,048 bytes, all of them were read and the sum is right; else a number for the error screen's detail: 1 wrong size, 2 short read, 3 wrong sum. Used after the read, before the runtime is entered:
       { unsigned e = ee_check(size, got, (const volatile unsigned long *)0x26013000u); if (e) halt(0x504, e); }      (0x26...: past the cache) */
static unsigned ee_check(long size, long got, const volatile unsigned long *p)
{
    unsigned long v = 0x484d454eul; unsigned i;
    if (size != 2048) return 1;
    if (got != 2048) return 2;
    for (i = 0; i < 511; i++) v = ((v << 1 | v >> 31) + p[i]) & 0xfffffffful;
    return v == p[511] ? 0 : 3;
}
