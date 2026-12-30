/* Run a code group from its own cart pages instead of copying it into a slot.
 *
 * A cart slot (kind 1) is executed from the cart, and so can a pool page be. From a group's second
 * disc read on it gets pages of its own; a later load only points the slot's base at them. The group
 * is owned (OVR_OWN) while it has pages, so nothing writes them, and no copy or checksum is needed.
 * Only the slave moves a slot's base, so the slave alone knows which pages are in use: an entry that
 * no slot points at is idle. Idle pages count as free and are given back when graphics runs out.
 * A slot goes back to its home base for any other load. Included after ovl_keep_final.h. */
#ifndef MVC_OVL_RUN_H
#define MVC_OVL_RUN_H
#ifndef OVR_N
#define OVR_N 24u
#endif
#ifndef OVR_SPARE
#define OVR_SPARE 32u        /* pages that stay unowned after a group gets its own */
#endif
#define OVR_OWN 0xfeu
#define OVR_OPXN 128u        /* rt.c OPXC_SETS * 2 (SAT_OPX_V2) */
#define OVR_CART static __attribute__((noinline, optimize("Os"), section(".keep_lw")))     /* low RAM: the cart section has 40 bytes left */
typedef struct { u16 g1, ix, np, pad; u32 base, opxa; } Ovr;       /* g1: group + 1, 0 empty; pad: with MVC_BOSS_GIVE the number of the last request for it */
typedef struct { u32 lo, d, w; } OvrOpx;       /* rt.c opx_c (SAT_OPX_V2); w: length << 16 | 0x8000 main list | slot << 8 | group */
extern u32 ovl_sbase[];                                            /* rt.c: the master reads it after the purge that ends every load */
extern OvrOpx sat_opx_c[];
volatile u32 mvc_ovl_run __attribute__((section(".keep_lw.on"))) = MVC_OVL_RUN - 1;      /* run time switch; -DMVC_OVL_RUN=1: compiled in, off; 2: on */
volatile u32 ovr_ctr[4] __attribute__((section(".lwbss")));        /* 0 loads without a copy, 1 groups given pages, 2 pages given back, 3 no room */
static Ovr ovr[OVR_N] __attribute__((section(".lwbss")));
static u32 ovr_next __attribute__((section(".lwbss")));
static u32 ovr_home[OVL_NSLOT] __attribute__((section(".lwbss")));      /* taken from ovl_sbase at the first load, before any slot moved */

KEEP_FN u32 ovr_slot(u32 base) { u32 s; for (s = 0; s < OVL_NSLOT; s++) if (UNCACHED(ovl_sbase[s]) == base) break; return s; }     /* OVL_NSLOT: no slot is there */
/* Table positions the master remembered for a group that moves. It reads them again only after the load (and its purge). */
OVR_CART void ovr_forget(u32 g)
{
#ifndef OVR_BAD_OPX
    volatile OvrOpx *e = (volatile OvrOpx *)((u32)sat_opx_c | 0x20000000u); u32 i, w;
    for (i = 0; i < OVR_OPXN; i++) { w = e[i].w; if (!(w & 0x8000u) && (w & 0xffu) == g) e[i].w = w & 0xffffu; }
#endif
}
OVR_CART u32 ovr_drop(Ovr *k)      /* 1: the idle entry's pages are free again */
{
    u32 j;
#ifndef OVR_BAD_IDLE
    if (!k->g1 || ovr_slot(k->base) != OVL_NSLOT) return 0;
#else
    if (!k->g1) return 0;
#endif
    for (j = 0; j < k->np; j++) pool_own[k->ix + j] = 0;
    k->g1 = 0; ovr_ctr[2] += j;
    return 1;
}
#if MVC_KEEP_SCATTER
/* lane speed, off by default: a group that finds no run of neighbours for its copy (37 KB want 10 pages; 32 were free, the longest run 8) was read from the disc 8 times a second, in turn with another group of its slot. Its copy goes to single pages. They are owned like the pages of a group that runs in place and counted as free, and go back with those as soon as graphics finds no page */
#define KS_N 4u
#define KS_OWN 0xf0u      /* + entry: the pages of a copy, highest first, are the pages with this owner */
#define KS_LOW 8u         /* the lowest pages are left to graphics, which takes them first */
#define KS_FN static __attribute__((noinline, optimize("Os")))
typedef struct { u32 g1, nb, base; } KeepS;
static KeepS ks[KS_N] __attribute__((section(".lwbss")));
static u32 ks_next __attribute__((section(".lwbss")));
KEEP_FN u32 ks_idle(u32 drop)      /* pages in copies; drop: the oldest copy's go back */
{
    u32 e = ks_next, n = 0;
    do {
        KeepS *k = &ks[e & (KS_N - 1u)];
        if (k->g1) {
            n += (k->nb + 4095u) / 4096u;
            if (drop) {
                k->g1 = 0;
#ifdef KS_BAD_DROP       /* failing control: the pages of the next copy */
                e++;
#endif
                pool_release(KS_OWN + (e & (KS_N - 1u))); break;
            }
        }
    } while ((++e ^ ks_next) & (KS_N - 1u));
    return n;
}
/* nb 0: the group's copy into its slot (1: done); else a copy of the slot, after keep_store. The slot is big enough: the master took one for this group's size */
KS_FN u32 ks_do(u32 g, u32 dst, u32 nb)
{
    KeepS *k = ks; u8 *o = pool_own + pool_n; u32 own = KS_OWN, n, d = dst | 0x20000000u; const u16 *q = pool_pg + pool_n;
    if (nb) {
        if (keep_find(g)) return 0;
        n = ks_next & (KS_N - 1u); k += n; own += n;
        pool_release(own);
        k->g1 = 0; k->nb = nb;
#ifndef KS_BAD_BASE      /* failing control */
        k->base = dst;
#endif
    } else while (k->g1 != g + 1u) { own++; if (++k == ks + KS_N) return 0; }
    n = k->nb;
    do {      /* from the top down, both ways */
        u32 m, p; q--;
        if (*--o != (nb ? 0u : own) || !n) continue;
        *o = (u8)own;
        m = n > 4096u ? 4096u : n; n -= m;
        p = (0x02400000u + 4096u * (u32)*q) | 0x20000000u;
        keep_copy((volatile u32 *)(nb ? p : d), (const volatile u32 *)(nb ? d : p), (m + 3u) / 4u);
        d += 4096u;
    } while (o != pool_own + KS_LOW);
    if (!nb) { keep_ctr[5]++; return ovl_fix(dst, k->nb, dst - k->base); }
    if (n) pool_release(own); else { k->g1 = g + 1u; ks_next++; }      /* too few free pages: no copy, the others stay */
    return 0;
}
#define KS_YIELD if (!n) n = ks_idle(1);      /* only when the groups that run in place gave nothing, one at a time */
#define KS_IDLE ks_idle(0)
#else
#define KS_YIELD
#define KS_IDLE 0
#endif
#if MVC_BOSS_GIVE
#define OVR_NOW ((u16)(keep_ctr[7] + ovr_ctr[0]))      /* requests so far: every one counts in one of the two */
#ifdef GIVE_BAD_USED      /* failing control: a part in use gives way too */
#define GIVE_IDLE(b) 1
#else
#define GIVE_IDLE(b) (ovr_slot(b) == OVL_NSLOT)
#endif
#ifdef MVC_DATA_RIGHT
/* the unused half of keep_seen (240 parts, 512 bits): part g1 - 1 had to give its pages back */
#define PART_GONE(g1) keep_seen[8u + ((g1) >> 5 & 7u)]
KEEP_FN void part_gone(u32 g1) { PART_GONE(g1) |= 1u << (g1 & 31u); }
/* the idle part that runs in place, more than b requests unused, the longest unused of them, gives its pages back: 1 */
KEEP_FN u32 ovr_old(u32 b)
{
    u32 i, a, now = OVR_NOW; Ovr *k = 0;
    for (i = 0; i < OVR_N; i++) if (ovr[i].g1 && GIVE_IDLE(ovr[i].base)) {
        a = (u16)(now - ovr[i].pad);
        if (a > b) { b = a; k = &ovr[i]; }
    }
    if (!k) return 0;
    part_gone(k->g1);
    return ovr_drop(k);
}
/* lane speed, MVC_DATA_RIGHT (off by default; the share of 256 that parts may have). Asked by the store of game data when it is full: of the pages no file owns, program parts hold more than their share, in place and as copies: one goes, the idle one in place unused the longest, else the longest unused copy. 1: one went.
   A part that had to go and is read from the disc again shows that parts are short of room: nothing goes until RIGHT_PAUSE more sectors were stored. rk_ctr[4]: that number of rk_ctr[1] */
#ifndef RIGHT_PAUSE
#define RIGHT_PAUSE 256u
#endif
extern volatile u32 rk_ctr[8];
GIVE_FN u32 part_room(u32 np)      /* np: pages a part is about to take: 0 = it gets none. Without: 1 = something went */
{
    u32 went = np;
    if ((int)(rk_ctr[1] - rk_ctr[4]) < 0) return np;
    for (;;) {
        u32 i, j, f = 0, u = np; Keep *k, *l = 0;
        for (i = 0; i < pool_n; i++) { j = pool_own[i]; if (j == OVR_OWN) u++; if (!j || j == OVR_OWN) f++; }
        for (k = keep; k < keep + KEEP_N; k++) if (k->g1) { l = k; for (j = 0; j < KEEP_R; j++) u += k->r[j] & 15u; }
        if (u << 8 <= f * MVC_DATA_RIGHT) return went;
        if (!ovr_old(0)) { if (!l) return 0; part_gone(l->g1); l->g1 = 0; }
        went = 1;
    }
}
#endif
GIVE_FN u32 ovr_give(void)      /* a copy was refused (give_t is still this request: the same one again, not counted twice). 1: the idle part unused for the longest time gave its pages back */
{
    u32 i, a, now, b = GIVE_AGE - 1u; Ovr *k = 0;
#if MVC_CRAWL_GIVE
    a = (u16)keep_ctr[7];
    if (a != give_t) {
        u32 g = UNCACHED(sat_ovl_g) & 0xffu, l = give_4, hit = 0;
        for (i = 0; i < 4u; i++, l >>= 8) if ((l & 0xffu) == g) hit = 0x100u;
        if ((u16)(a - give_t) > GIVE_GAP) give_n = 0;
        give_n = (u16)(GIVE_LAST ? (give_n & 0xffu) + 1u : ((give_n & 0xffu) + (hit >> 8)) | hit);      /* bit 8: this part is one of them */
        give_t = (u16)a; give_4 = give_4 << 8 | g;
    }
    if (GIVE_LAST ? give_n < GIVE_TURN : give_n < 0x100u + GIVE_AGAIN) return 0;
#else
#if MVC_PART_ROOM
    if (!((PART_ROW ^ PART_ROW >> 16) & 0xffffu)) b = ROW_AGE - 1u;
    else if (RAMB[0x4113] != 9u) return 0;
    else
#endif
    { a = (u16)keep_ctr[7]; if (a != give_t) { give_n = (u16)(a - give_t) <= GIVE_GAP ? (u16)(give_n + 1u) : 1u; give_t = (u16)a; }
    if (give_n < GIVE_TURN) return 0; }
#endif
#ifdef MVC_DATA_RIGHT
    (void)now; (void)k; (void)i; return ovr_old(b);
#else
    now = OVR_NOW;
    for (i = 0; i < OVR_N; i++) if (ovr[i].g1 && GIVE_IDLE(ovr[i].base)) {
        a = (u16)(now - ovr[i].pad);
        if (a > b) { b = a; k = &ovr[i]; }
    }
    return k ? ovr_drop(k) : 0;
#endif
}
#endif
OVR_CART u32 ovr_yield(void) { u32 i, n = 0; for (i = 0; i < OVR_N; i++) n += ovr_drop(&ovr[i]); KS_YIELD return n; }
#if MVC_BOSS_GIVE      /* in high RAM: makes the room in low RAM for the two stamps */
KEEP_HI
#else
OVR_CART
#endif
u32 ovr_idle(void) { u32 i, n = KS_IDLE; for (i = 0; i < OVR_N; i++) if (ovr[i].g1 && ovr_slot(ovr[i].base) == OVL_NSLOT) n += ovr[i].np; return n; }
#if MVC_PART_HOME      /* lane speed, own switch, off by default. While a slot runs a part from pool pages its own 16 KB lie idle (up to 128 KB). The homes of the cartridge slots serve every slot: a part is read into the one unused for the longest time that no slot stands on, and a part that still lies in one is run from there without a read */
static u16 home_g[OVL_NSLOT] __attribute__((section(".lwbss"))), home_t[OVL_NSLOT] __attribute__((section(".lwbss")));      /* group + 1, 0 none; the last request for it */
#ifndef HOME_FN
#define HOME_FN static __attribute__((noinline, optimize("Os"), section(".keep_lw")))
#endif
HOME_FN u32 home_take(u32 g, u32 v)      /* 0: the part lies in a home, the slot stands there. Else the home to load it to; the slot stands there, the mark is off */
{
    u32 h, a, b = 0, n = v, now = OVR_NOW;
    for (h = 0; h < OVL_NSLOT; h++) {
        if (ovr_home[h] < 0x02400000u) continue;
        if (home_g[h] == g + 1u) {
            UNCACHED(ovl_sbase[v]) = ovr_home[h]; home_t[h] = (u16)now;
            if (ovl_fix(ovr_home[h], OVL_NB(g), 0)) return 0;      /* no shift: only the range list is published */
        }
#ifndef HOME_BAD_USED      /* failing control */
        if (ovr_slot(ovr_home[h]) != OVL_NSLOT) continue;
#endif
        a = home_g[h] ? (u16)(now - home_t[h]) + 1u : 0x20000u;
        if (a > b) { b = a; n = h; }
    }
#ifndef HOME_BAD_MARK      /* failing control */
    home_g[n] = 0;
#endif
    home_t[n] = (u16)now;
    UNCACHED(ovl_sbase[v]) = ovr_home[n];
    return ovr_home[n];
}
HOME_FN void home_mark(u32 g, u32 dst) { u32 h; for (h = 0; h < OVL_NSLOT; h++) if (ovr_home[h] == dst && dst >= 0x02400000u && ovr_slot(dst) != OVL_NSLOT) home_g[h] = (u16)(g + 1u); }
#define HOME_MARK(g, dst) home_mark(g, dst)
#else
#define HOME_MARK(g, dst) ((void)0)
#endif
/* 0: the group runs from its pages, the request is answered. Else the address to load it to: the slot's home. */
KEEP_FN u32 ovr_serve(u32 g, u32 dst)
{
    u32 v = ovr_slot(dst), i;
    if (!ovr_home[0]) for (i = 0; i < OVL_NSLOT; i++) ovr_home[i] = UNCACHED(ovl_sbase[i]);
    if (v == OVL_NSLOT || ovr_home[v] < 0x02400000u) return dst;
#if MVC_PART_HOME
    UNCACHED(ovl_sbase[v]) = 0;      /* on no place: the home it stood on may be taken again */
#else
    UNCACHED(ovl_sbase[v]) = ovr_home[v];
#endif
    for (i = 0; i < OVR_N; i++) if (ovr[i].g1 == g + 1u) {
        if (!mvc_ovl_run) { ovr_drop(&ovr[i]); break; }      /* switched off: the group moves home */
        UNCACHED(ovl_sbase[v]) = ovr[i].base; UNCACHED(sat_ovl_opxa) = ovr[i].opxa; ovr_ctr[0]++;
#if MVC_BOSS_GIVE
        ovr[i].pad = OVR_NOW;
#endif
        ovl_done(1, 0);
        return 0;
    }
#if MVC_PART_HOME
    if (!(i = home_take(g, v))) { ovl_done(1, 0); return 0; }
    ovr_forget(g);
    return i;
#else
    ovr_forget(g);
    return ovr_home[v];
#endif
}
/* The group was just loaded to dst and the master still waits: give it pages and point the slot there. */
#if MVC_PART_SUM
#define OVR_PIN(g, dst, nb) ovr_pin(g, dst)
OVR_CART void ovr_pin(u32 g, u32 dst)
{
    u32 nb = OVL_NB(g);
#else
#define OVR_PIN ovr_pin
OVR_CART void ovr_pin(u32 g, u32 dst, u32 nb)
{
#endif
    u32 v = ovr_slot(dst), np = (nb + 4095u) / 4096u, i, n = 0, was; int ix; Ovr *k = 0; Keep *c;
    if (!mvc_ovl_run || v == OVL_NSLOT || ovr_home[v] < 0x02400000u) return;
#ifdef MVC_DATA_RIGHT
    if (!part_room(np)) return;
#endif
    for (i = 0; i < pool_n; i++) n += !pool_own[i];
    if (n < np + OVR_SPARE) { ovr_ctr[3]++; return; }
    for (i = 0; i < OVR_N && !k; i++) if (!ovr[i].g1) k = &ovr[i];
    for (i = 0; i < OVR_N && !k; i++) { Ovr *q = &ovr[ovr_next]; ovr_next = (ovr_next + 1u) % OVR_N; if (ovr_drop(q)) k = q; }
    if ((c = keep_find(g)) != 0) c->g1 = 0;
    if (!k || (ix = keep_run(np)) < 0) { ovr_ctr[3]++; return; }
    k->base = POOLA((u32)ix);
#if MVC_PART_SUM      /* it runs there without another look: read back once. Wrong: no pages of its own this time, the slot is used */
    if (keep_copy((volatile u32 *)(k->base | 0x20000000u), (const volatile u32 *)(dst | 0x20000000u), (nb + 3u) / 4u) != keep_copy((volatile u32 *)(k->base | 0x20000000u), (const volatile u32 *)(k->base | 0x20000000u), (nb + 3u) / 4u)) { ovr_ctr[3]++; return; }
#else
    keep_copy((volatile u32 *)(k->base | 0x20000000u), (const volatile u32 *)(dst | 0x20000000u), (nb + 3u) / 4u);
#endif
    was = UNCACHED(sat_ovl_opxa);
    if (!ovl_fix(k->base, nb, k->base - dst)) { UNCACHED(sat_ovl_opxa) = was; return; }
    for (i = 0; i < np; i++) pool_own[(u32)ix + i] = OVR_OWN;
    k->opxa = UNCACHED(sat_ovl_opxa); k->ix = (u16)ix; k->np = (u16)np; k->g1 = (u16)(g + 1u);
#if MVC_BOSS_GIVE
    k->pad = OVR_NOW;
#endif
    UNCACHED(ovl_sbase[v]) = k->base; ovr_ctr[1]++;
}
#endif
