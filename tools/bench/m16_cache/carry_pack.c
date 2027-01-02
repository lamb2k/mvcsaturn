/* Trial 4 bench only. Build the two entry points separately. The probe
 * chooses the confirmed stage 3 route and verifies the page map and bytes.
 * All copies, ownership changes and decoder calls run on the slave SH-2. */
typedef unsigned char U8;
typedef unsigned short U16;
typedef unsigned int U32;
typedef struct {
    U32 state, reg, priority, wait, lo, hi, head, body, got, ix;
    U32 decoder[29];
    int block;
    U16 pages[148];
} Pack;

#define TEMP_OWNER 0xec
#ifdef CARRY_HOST
static Pack pack;
#endif
#ifndef CARRY_HOST
#define PACK ((Pack *)0x002dbee0u)
#define OWNER ((volatile U8 *)0x002f9900u)
#define CACHED ((volatile U16 *)0x002d4834u)
#define PAGE(i) ((volatile U32 *)(0x224d3000u + ((i) << 12)))
#define KEPT(i) ((int (*)(U32))0x06010730u)(i)
#define RELEASE(i) ((void (*)(U32))0x0601e2c8u)(i)
#define STEP(i) ((int (*)(U32))0x060216b8u)(i)
#define TAKE(i) ((int (*)(int))0x0601e5b8u)(i)
#define OPEN(p) ((int (*)(void *, void *, void *))0x060a31a8u)((p)->decoder, (void *)0x024d3000u, (void *)(0x060e3c7cu+0x880u*(U32)(p)->block))
#define TABLE(p) ((void (*)(Pack *))0x0028b870u)(p)
#define SET(p) ((void (*)(void *, U16 *, void *, U32))0x060a3444u)((p)->decoder, (p)->pages, (void *)0x02400000u, 8)
#define FORGET() ((void (*)(void *))0x060a38e0u)((void *)0x060e72f0u)
#define LOADED() (++*(volatile U32 *)0x060ea6b0u)
#define IDLE() (*(volatile int *)0x060265b8u == -1)
#endif

static U32 staging(U32 i)
{
    /* Only before the stage claim. The top of the pool holds ROMD entries. */
    return i < 48 ? 609 + i : 526 + i;
}

static U32 target(U32 i)
{
    return i < 33 ? i : i < 45 ? i + 9 : i == 45 ? 60 : i < 48 ? i + 133 : i + 526;
}

static void transfer(U32 to, U32 from)
{
    volatile U32 *d = PAGE(to);
    const volatile U32 *s = PAGE(from);
    U32 i;
    for (i = 0; i < 1024; i += 4) {
        U32 a = s[i], b = s[i+1], c = s[i+2], e = s[i+3];
        d[i] = a; d[i+1] = b; d[i+2] = c; d[i+3] = e;
    }
}

void carry_save(U32 owner)
{
    Pack *p = PACK;
    U32 i;
    if (owner != 2 || p->state != 2 || p->reg != 1 || p->head != 8 || p->body != 75)
        goto drop;
    if (p->ix > 691-8) goto drop;
    for (i = 0; i < 83; i++) {
        U32 src = i < 8 ? p->ix+i : (U32)p->pages[i-8]-211;
        U32 dst = staging(i);
        if (src >= 691 || OWNER[src] != 2 || OWNER[dst] || KEPT(dst)) goto drop;
    }
    /* A cache entry can use an unowned page. Invalidate before writing,
     * even if the temporary owner will disappear before the next lookup. */
    for (i = 0; i < 160; i++) {
        U32 page = CACHED[4*i+1] >> 4;
        if (page >= 574 && page <= 656) CACHED[4*i] = 0;
    }
    for (i = 0; i < 83; i++) {
        U32 dst = staging(i);
        OWNER[dst] = TEMP_OWNER;
        transfer(dst, i < 8 ? p->ix+i : (U32)p->pages[i-8]-211);
    }
drop:
    RELEASE(owner);
}

int carry_restore(U32 slot)
{
    Pack *p = PACK;
    U32 i;
    if (slot || p->state != 1 || p->reg != 1 || !IDLE()) goto fallback;
    for (i = 0; i < 83; i++) {
        U32 dst = target(i);
        if (OWNER[staging(i)] != TEMP_OWNER || (i < 48 && (OWNER[dst] || KEPT(dst)))) goto fallback;
    }
    p->block = TAKE(0);
    if (p->block < 0) goto fallback;
    p->ix = 0; p->head = 8; p->body = 75;
    for (i = 0; i < 83; i++) {
        U32 dst = target(i);
        OWNER[dst] = 2;
        if (i < 48) transfer(dst, staging(i));
        if (i >= 8) p->pages[i-8] = (U16)(211+dst);
    }
    RELEASE(TEMP_OWNER);
    if (OPEN(p) < 0) {
        RELEASE(2);
        return STEP(slot);
    }
    TABLE(p);
    SET(p);
    p->lo = p->decoder[16]; p->hi = p->decoder[17];
    p->state = 2;
    FORGET();
    LOADED();
    return 1;
fallback:
    RELEASE(TEMP_OWNER);
    return STEP(slot);
}
