/* boot_sums.h: after the last file is loaded, the four large start files are read back from where the game will use them, past the cache, and compared with
   the sums in EE.BIN (words 507 to 510: RT, OPX, LW, CART; word 511 is ee_check's sum over the other 511, so a wrong table is found first).
   Sum: s = s * 0x9e3779b1 + word, then the last 1 to 3 bytes one by one. A wrong file stops with its number and 7: 0407 RT, 0607 OPX, 0107 LW, 0207 CART. */
/* boot_size[]: bytes of each file, by the number in its stop code (load) */
static unsigned long boot_sum(unsigned long at, unsigned long bytes)
{
    const volatile unsigned long *p = (const volatile unsigned long *)(at | 0x20000000u);
    const volatile unsigned char *t;
    unsigned long s = 0;
    for (; bytes >= 4; bytes -= 4) s = s * 0x9e3779b1u + *p++;
    for (t = (const volatile unsigned char *)p; bytes; bytes--) s = s * 0x9e3779b1u + *t++;
    return s;
}
static void boot_check(void)
{
    static const unsigned long at[4] = { ENTRY, 0x00200000u, SAT_LW_BASE, 0x02400000u };
    static const unsigned short code[4] = { 0x400, 0x600, 0x100, 0x200 };
    const volatile unsigned long *want = (const volatile unsigned long *)(0x26013000u + 4 * 507);
    int k;
    for (k = 0; k < 4; k++) {
        unsigned long s = boot_sum(at[k], boot_size[code[k] >> 8]);
        if (s != want[k]) halt(code[k] | 7, s);
        diag_tick();
    }
}
