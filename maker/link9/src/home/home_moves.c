/* HOME-05 move lists: one compact table of names and commands, made by
 * moves/mkdata.py from the game's own input records. Text is byte pairs. */
#include "home_pause.h"
#include "home_moves.h"
typedef uint8_t u8;
typedef uint16_t u16;
#ifdef HOME_CART   /* the tables lie behind the art pool's page list in the cart: a page that the pool never gives out */
#define MV_DATA __attribute__((section(".menu_data")))
#define MENU_BASE 0x0245e580u
#define MENU_WORDS 672u     /* the last one, at 0x245effc, is the sum of the others */
volatile uint32_t menu_checks, menu_refused;
int home_cart_ok(uint32_t at, unsigned words)      /* the last word is the sum of the others */
{
    const volatile uint32_t *p = (const volatile uint32_t *)(at | 0x20000000u);
    uint32_t s = 0x484d454eu;
    for (; --words; ) s = (s << 1 | s >> 31) + *p++;
    menu_checks++;
    if (s != *p) { menu_refused++; return 0; }
    *(volatile u8 *)0xfffffe92u = 0x11;     /* purge: what follows is read from the cart that was summed */
    return 1;
}
#define menu_ok() home_cart_ok(MENU_BASE, MENU_WORDS)
#else
#define MV_DATA
#define menu_ok() 1
#endif
#include "home_moves.inc"
static const u8 *bind;

static char *put(char *d, unsigned c)
{
    if (c >= 71u) {
        d = put(d, mv_pair[c*2u - 142u]);
        return put(d, mv_pair[c*2u - 141u]);
    }
    c += 0x1fu;
    *d++ = c < 0x60u ? (char)c : "-ABCXYZLR"[bind[c - 0x60u]];
    return d;
}
static char *add(char *d, unsigned group, unsigned n)
{
    const u8 *p = mv_text + mv_base[group];
    while (n) if (!*p++) n--;
    while (*p) d = put(d, *p++);
    *d = 0;
    return d;
}
static char *num(char *d, unsigned n)
{
    if (n > 9u) { *d++ = (char)('0' + n/10u); n %= 10u; }
    *d++ = (char)('0' + n);
    *d = 0;
    return d;
}
static const u8 *list(unsigned key)
{
    const u8 *p = mv_list;
    while (*p != key && *p != 255u) p += 2u + 3u*p[1];
    return p;
}
/* Pages for this fighter, 0 = no list. */
unsigned home_moves_pages(const MVC_pause_point *p)
{
    if (!menu_ok()) return 0;
    const u8 *l = list(p->fighter*2u + p->form);
    return p->fighter && *l != 255u ? (l[1] + MV_SHARED + 1u)/2u : 0u;
}
void home_moves_name(char *d, unsigned id) { add(d, 0, id/2u); }
void home_moves_text(MVC_pause_text *t, const MVC_pause_point *p, const MVC_pause_bindings *b,
                     unsigned owner, unsigned page)
{
    const unsigned pages = home_moves_pages(p);
    if (!menu_ok()) return;     /* the pause keeps its own "unavailable" page */
    char *d;
    bind = b->attack;
    for (unsigned r = 0; r < 6u; r++) t->row[r][0] = 0;
    if (!pages) {   /* the switch is off: the two team rows and the name */
        add(t->row[0], 1, 5u + owner);
        for (unsigned r = 0; r < 4u; r++) add(t->row[1u + r], 1, 9u + r);
        add(add(t->row[5], 0, p->fighter/2u), 1, 7);
        return;
    }
    const u8 *l = list(p->fighter*2u + p->form);
    d = add(t->row[0], 0, p->form ? (p->fighter == 0x12u ? 22u : 24u) + p->form : p->fighter/2u);
    *d++ = ' ';
    d = num(d, page + 1u);
    *d++ = '/';
    num(d, pages);
    for (unsigned r = 0; r < 2u; r++) {
        unsigned n = page*2u + r;
        const u8 *m = l;
        if (n >= l[1]) { n -= l[1]; m = list(0); }
        if (n >= m[1]) break;
        m += 2u + 3u*n;
        add(t->row[1u + r*2u], 2, m[0]);
        const unsigned where = m[1]>>2 & 3u, level = m[1] & 3u;
        unsigned easy = m[2] & 15u;
        if (easy < 13u && !p->variant) easy = 0;   /* 13 up: text in both modes */
        d = t->row[2u + r*2u];
        if (where == 2u) d = add(d, 1, 1);
        if (easy) d = add(d, 5, easy - 1u);
        else d = add(add(d, 3, m[1]>>4), 4, m[2]>>4);
        if (where == 1u) d = add(d, 1, 0);
        if (level) num(add(d, 1, 3), level);
    }
    add(t->row[5], 1, 4);
}
