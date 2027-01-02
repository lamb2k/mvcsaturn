/* Private Trial 4 experiment. Called by the slave at gran_poll's read site,
   after the caller checked the exact roster, earlier registrations and sector.
   No new open, seek, close or completion signal here. */
typedef unsigned int U;
typedef unsigned short H;
typedef unsigned char B;
typedef int (*Read)(volatile U *, int);

typedef struct { H key, at; U sum; } Tag;
typedef struct { H group, other[5], run[3], age; } Copy;

static inline __attribute__((always_inline)) int
deliver(volatile U *stage, int count, Read read, volatile U *pool, volatile U *arena,
        volatile U *top, volatile B *owners, const volatile H *pages,
        volatile Tag *tags, const volatile Copy *copies, U expected)
{
    U i, j, sum = 0;
    if (count != 16 || *top != 252160) return -1;
    for (i = 620; i < 638; ++i)
        if (owners[i] || pages[i] != 211+i) return -1;
    for (i = 0; i < 32; ++i) if (copies[i].group) {
        for (j = 0; j < 3; ++j) {
            U r = copies[i].run[j], lo = r >> 4, n = r & 15;
            if (n && lo < 638 && lo+n > 620) return -1;
        }
    }
    *top = 274432;
    for (i = 620; i < 638; ++i) owners[i] = 0xfd;
    /* Retire stale tags even if the transfer subsequently fails. The old
       stage end can share a 256-byte unit with the rounded transfer. */
    for (i = 0; i < 160; ++i) {
        U k = tags[i].key, a = tags[i].at, end = a + ((k >> 12) & 7) + 1;
        if (k && ((a < 638*16 && end > 620*16) ||
                  (a < 0x3000+67*16 && end > 0x3000+220160/256)))
            tags[i].key = 0;
    }
    if (read(stage, 16) != 32768 || read(pool, 35) != 71680 ||
        read(arena, 7) != 14336) goto fail;
    for (i = 35*512; i < 36*512; ++i) pool[i] = 0;
    for (i = 7*512; i < 10*512; ++i) arena[i] = 0;
    /* Same rotate/add convention as the packed data reader. */
    for (i = 0; i < 16*512; ++i) sum = ((sum << 1) | (sum >> 31)) + stage[i];
    for (i = 0; i < 35*512; ++i) sum = ((sum << 1) | (sum >> 31)) + pool[i];
    for (i = 0; i < 7*512; ++i) sum = ((sum << 1) | (sum >> 31)) + arena[i];
    if (sum == expected) return 32768;
fail:
    for (i = 620; i < 638; ++i) owners[i] = 0;
    *top = 252160;
    return -1;
}

#ifdef TRIAL4_EXPECTED
#ifdef MVC_M17
/* The fixture offers only the opening bank, at the original stage sector.
   The disc view observes this word on entry to d_seek. A zero leaves it alone.
   Use the first 1 KiB of the final arena page. Data storage ends before it
   and the 24 tail tables grow down from the top of the remaining 3 KiB. */
extern unsigned m17_bank(const volatile B *ram);
#define M17_VIEW (*(volatile U *)0x227f93fcu)
#define M17_RAM ((const volatile B *)0x260bf180u)
#define M17_OPENING 2u

long m17_seek(long sector)
{
    long rc;
    const volatile B *done = (const volatile B *)0x260dfd08u;
    U id = m17_bank(M17_RAM);
    M17_VIEW = 0;
    if (sector == 880 && id == M17_OPENING && M17_RAM[0x4105] == 8 &&
        done[63] == 1 && done[18] == 1 && done[38] == 1 &&
        *(volatile U *)0x260dfd48 == 51 && *(volatile U *)0x260dfd4c == 220160 &&
        *(volatile U *)0x260dfd5c == 1 && *(volatile U *)0x260dfd60 == 252160 &&
        *(volatile U *)0x260dfd64 == 271)
        M17_VIEW = id;
    rc = ((long (*)(long))0x0601e3c0)(sector);
    if (rc < 0) M17_VIEW = 0;
    return rc;
}
#endif

int stage_read(volatile U *stage, int count)
{
#ifdef MVC_M17
    U view = M17_VIEW;
    M17_VIEW = 0;
    if (!view) return ((Read)0x024d293c)(stage, count);
    /* A changed roster after seek cannot consume a substituted stage as stock. */
    if (view != M17_OPENING || m17_bank(M17_RAM) != view) return -1;
#endif
    if ((U)stage != 0x227ebc00 || *(volatile U *)0x260e72e8 != 691 ||
        *(volatile U *)0x260dfd48 != 51 || *(volatile U *)0x260dfd4c != 220160 ||
        *(volatile U *)0x260dfd5c != 1) return -1;
    return deliver(stage, count, (Read)0x024d293c, (volatile U *)0x2273f000,
                   (volatile U *)0x227f4000, (volatile U *)0x260dfd60,
                   (volatile B *)0x002f9900, *(const volatile H *volatile *)0x260e72ec,
                   (volatile Tag *)0x002d4834, (const volatile Copy *)0x002d4d98, TRIAL4_EXPECTED);
}
#endif
