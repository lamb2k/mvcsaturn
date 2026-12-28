/* HOME main menu (pattern: AvP and Capcom's Saturn Marvel Super Heroes vs. Street Fighter). The whole unit lies in the block at
 * 0x06011800 (codeswapt copies it once at start). While a page is up the game gets no interrupt, so its title stands still.
 * The slave draws: home_append calls menu_draw at the end of the game's own sprite list. */
#include "home_api.h"
#include "pause_live.h"
#include "menu_font.h"
typedef signed short s16_;
#define U(x) (*(__typeof__(&(x)))((u32)&(x) | 0x20000000u))
#define MODE16 (*(volatile u16 *)(RAMB + 0x4104))
#define HUMANS (RAMB[0x4101] & 3u)
#define TOP 188u                /* y of the first of the four rows: the one place to move them */
#define HIDE_Y 180              /* sprites of the title from here down are left out while the menu is up (subtitle, PRESS START) */
/* The attract task's own words: step at 0x266a, updates left of the step at 0x266e. The title is the only picture whose step 4 starts above 0xb0. */
#define STEP4 (RAMB[0x2666] && RAMB[0x266a] == 4u)
#define LEFT (*(volatile u16 *)(RAMB + 0x266e))
#define DEMO (*(volatile u16 *)(RAMB + 0xf974))          /* updates left of a demo fight */
#define STANDS 92u              /* the logo, VS. and the subtitle are complete from here on */
#define IDLE 1800u              /* 30 s, then back to the attract mode */
/* The speed line of the speed lane's block: shown as a row only where the block is on the disc. */
#define TELE (*(volatile u32 *)0x2600e000u == 0x54454c45u)
#define TELE_ON (*(volatile u8 *)0x2600e004u)
#define ROW(i) (64u + 16u * (i))

extern u8 match_on, practice_on, score_goal;
extern u8 home_secrets;
extern volatile u8 match_req, menu_title;
extern u16 cram_shadow[2048];
void menu_dark(u32);
extern void keys_text(char *, unsigned);
extern int keys_edit(unsigned, unsigned);

struct line { u16 x, y; u8 hi, n; char s[26]; };
struct page { u32 n, hide; struct line l[10]; };
static struct page page;          /* written by the master before the request, read by the slave after its purge */
static struct line *add(u32 x, u32 y, u32 hi, const char *s)
{
    struct line *l = &U(page).l[U(page).n++];
    u32 k = 0;
    while (s[k] && k < 26u) { l->s[k] = s[k]; k++; }
    l->x = (u16)x; l->y = (u16)y; l->hi = (u8)hi; l->n = (u8)k;
    return l;
}
static u32 len(const char *s) { u32 n = 0; while (s[n]) n++; return n; }
static void centre(u32 y, u32 hi, const char *s) { add(176u - 4u * len(s), y, hi, s); }
static void pair(u32 i, u32 hi, const char *a, const char *b)
{
    add(8u * (21u - len(a)), ROW(i), hi, a);
    if (b) add(8u * 23u, ROW(i), hi, b);
}

/* ---- slave: the rows behind the game's list. Returns the new end, or end when nothing can be drawn. */
static volatile u8 *draw(const struct page *g, volatile u8 *vram, u32 base, volatile u8 *end, u32 count, u32 *memo)
{
    volatile u16 *cmd = (volatile u16 *)end, *to = (volatile u16 *)(vram + base + MVC_MODE_TAIL);
    u32 i, k, source = (base + MVC_MODE_TAIL) >> 3, cells = 0;
    for (i = 0; i < g->n; i++) cells += g->l[i].n;
    if (!g->n || cells > (MVC_MODE_LOADER - MVC_MODE_TAIL) / 32u || 0x60u + 32u * (count + g->n + 1u) > MVC_MODE_TAIL) return end;
    if (g->hide)
        for (k = 0; k < count; k++) {
            volatile u16 *c = (volatile u16 *)(vram + base + 0x60u + 32u * k);
            if ((s16_)c[7] >= HIDE_Y) { c[0] |= 0x4000u; if (k < MVC_MODE_MEMO) memo[k] = 0xffffffffu; }    /* skip it, and have it written again later */
        }
    for (i = 0; i < g->n; i++, cmd += 16) {
        const struct line *l = &g->l[i];
        const u32 hi = l->hi ? 0x77777777u : 0;
        u32 y, x;
        for (y = 0; y < 8u; y++) for (x = 0; x < l->n; x++) {
            const u32 q = (u8)l->s[x], c = GLYPH(q);
            u32 v = c < GLYPHS ? menu_glyph[c][y] : 0;
            if (hi) {       /* pens 2 to 8 have a second set 9 to 15 */
                u32 m = (v | v >> 1 | v >> 2 | v >> 3) & 0x11111111u, one = v ^ 0x11111111u;
                one = (one | one >> 1 | one >> 2 | one >> 3) & 0x11111111u;         /* 1 where the pen is not 1 */
                v += (m & one) * 7u;
            }
            *to++ = (u16)(v >> 16); *to++ = (u16)v;
        }
        if (cmd != (volatile u16 *)end) cmd[0] = 0;
        cmd[1] = 0; cmd[2] = 0x0880u; cmd[3] = 0xe5f0u; cmd[4] = (u16)source;
        cmd[5] = (u16)((u32)l->n << 8 | 8u); cmd[6] = l->x; cmd[7] = l->y;
        for (k = 8; k < 16u; k++) cmd[k] = 0;
        source += l->n * 4u;
        if (count + i < MVC_MODE_MEMO) memo[count + i] = 0xffffffffu;
    }
    if (count + i < MVC_MODE_MEMO) memo[count + i] = 0xffffffffu;
    *cmd = 0x8000u;
    *(volatile u16 *)end = 0;
    for (i = 0; i < 15u; i++) ((volatile u16 *)0x25f00000u)[95u * 16u + 1u + i] = menu_colour[i];
    return (volatile u8 *)cmd;
}

volatile u8 *menu_draw(volatile u8 *vram, u32 base, volatile u8 *end, u32 count, u32 *memo) { return draw(&page, vram, base, end, count, memo); }
/* The six rows of a pause, practice, controls, move list or after-match page: each row centred, the row with the cursor in the other colour. */
volatile u8 *menu_text(volatile u8 *vram, u32 base, volatile u8 *end, u32 count, u32 *memo, const char *t, u32 down)
{
    u32 r, n, hi;
    U(page).n = U(page).hide = 0;               /* the main menu and these pages are never up together */
    for (r = 0; r < 6u; r++, t += 25) {
        for (n = hi = 0; t[n]; n++) if (r && r < 5u && (t[n] == '>' || t[n] == '<')) hi = 1;
        if (n) add(176u - 4u * n, 64u + 16u * r + (r == 1u || r == 5u ? 16u : 8u) - (r ? 0 : 8u) - (r == 1u ? 8u : 0) + down, hi, t);
    }
    return draw(&U(page), vram, base, end, count, memo);
}

/* ---- master. The colours the game has in CRAM, half as bright, and back. Bank 95 is ours. Only while the slave is idle. */
void menu_dark(u32 on)
{
    volatile u16 *c = (volatile u16 *)0x25f00000u;
    for (u32 i = 0; i < 2048u; i++) {
        const u32 v = U(cram_shadow[i]);   /* 1: half as bright, 2: a quarter */
        if (i >> 4 != 95u && v) c[i] = (u16)(on ? (v >> on & (on > 1u ? 0x1ce7u : 0x3defu)) | 0x8000u : v);
    }
}
enum { CLOSED, WANTED, OPENING, UP, CLOSING, STARTING };
enum { P_MAIN, P_OPTION, P_GAME, P_KEYS, P_WAIT };         /* the three option pages are the darker ones */
static u8 state, at, cur[4], who, armed, title;
static u16 prev[2], idle, start;
extern u16 menu_start __attribute__((alias("start")));   /* m2e: the pads that started the game (3 = VERSUS MODE), read by home_match.c */
volatile u32 menu_trace[4];
extern void home_menu_request(void);            /* driver: hand the page to the slave */
extern u32 home_menu_ready(void);               /* driver: the last page is on the screen */
extern void home_menu_release(void);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);
extern u32 home_menu_pad(u32);

static const char *const score_name[4] = {"NO LIMIT", "FIRST TO 2", "FIRST TO 3", "FIRST TO 5"};
static u32 rows(void) { return at == P_MAIN ? 4u : at == P_OPTION ? 3u : 4u + TELE; }
static void show(void)
{
    static const char *const main_[4] = {"ARCADE MODE", "VERSUS MODE", "PRACTICE MODE", "OPTION MODE"};
    static const char *const opt[3] = {"GAME OPTION", "BUTTON CONFIG.", "EXIT"};
    u32 i;
    U(page).n = 0;
    U(page).hide = 1;
    menu_dark(at - 1u < 3u ? 2u : 1u);
    if (at == P_MAIN) for (i = 0; i < 4u; i++) centre(TOP + 8u * i, cur[0] == i, main_[i]);
    else if (at == P_WAIT) { centre(TOP + 8u, 1, "VERSUS MODE"); centre(TOP + 16u, 0, who ? "PRESS START ON PAD 1" : "PRESS START ON PAD 2"); }
    else if (at == P_KEYS) {
        char t[6][25];
        keys_text(t[0], who);
        for (i = 0; i < 6u; i++) add(80, i ? 72u + 16u * i - (i == 5u ? 0 : 8u) : 48u, 0, t[i]);
    } else {
        centre(32, 0, at == P_GAME ? "GAME OPTION" : "OPTION MODE");
        if (at == P_OPTION) for (i = 0; i < 3u; i++) pair(i, cur[1] == i, opt[i], 0);
        else {
            pair(0, cur[2] == 0, "SECRET CHARACTERS", home_secrets ? "ON" : "OFF");
            pair(1, cur[2] == 1, "AFTER A MATCH", match_on ? "MENU" : "ARCADE");
            pair(2, cur[2] == 2, "VERSUS SCORE", score_name[score_goal & 3u]);
            i = rows() - 1u;
            if (i > 3u) pair(3, cur[2] == 3, "SPEED LINE", TELE_ON ? "ON" : "OFF");
            pair(i, cur[2] == i, "EXIT", 0);
        }
    }
    home_menu_request();
}
static void leave(u32 pads) { start = (u16)pads; state = CLOSING; U(page).n = 0; home_menu_release(); menu_dark(0); }
static void pick(u32 p)
{
    if (p == 3u) { at = P_OPTION; cur[1] = 0; show(); return; }
    practice_on = p == 2u;
    if (p == 1u) { at = P_WAIT; show(); return; }
    leave(1u << who);
}
static void step(u32 p, u32 e)      /* e: Saturn pad bits, pressed now, of pad p */
{
    const u32 ok = e & 0x0e00u, back = e & 0x0100u, n = rows();      /* START A C; B */
    u8 *c = &cur[at == P_MAIN ? 0 : at == P_OPTION ? 1 : 2];
    if (at == P_WAIT) {
        if (back) { at = P_MAIN; show(); }
        else if (p != who && (e & 0x0800u)) leave(3);
        return;
    }
    if (at == P_KEYS) {
        if (p != who) return;
        if (back | (e & 0x0800u)) at = P_OPTION;
        else if (!keys_edit(who, home_menu_pad((u16)~e))) return;
        show(); return;
    }
    if (e & 0x3000u) { *c = (u8)((*c + (e & 0x1000u ? n - 1u : 1u)) % n); show(); return; }
    if (at == P_MAIN) { if (ok) { who = (u8)p; pick(*c); } return; }
    if (at == P_OPTION) {
        if (back || (ok && *c == 2u)) at = P_MAIN;
        else if (!ok) return;
        else { who = (u8)p; at = *c ? P_KEYS : P_GAME; cur[2] = 0; }
        show(); return;
    }
    if (back || (e & 0x0800u) || (ok && *c == n - 1u)) at = P_OPTION;
    else if (*c < n - 1u && (e & 0xc600u)) {
        if (*c == 0) home_secrets ^= 1u;
        else if (*c == 1u) match_on ^= 1u;
        else if (*c == 3u) TELE_ON ^= 1u;
        else score_goal = (score_goal + (e & 0x4000u ? 3u : 1u)) & 3u;
    } else return;
    show();
}
/* After a fight's EXIT TO MENU: the menu comes up with the next title picture. */
extern void f_a968(void);
void menu_wanted(void) { if (!state) state = WANTED; f_a968(); }   /* m1j: the game's own attract clear (0x4100..0x413f), as its reset and title modes do */
u32 menu_skip(void) { return state == WANTED; }      /* the attract mode goes straight to its title (home_match.c) */

/* Once per field. raw: what the game would get, seen: the pads of this field (good = 1), both active low. Returns the pads for the
 * game. *own: 0 not the menu's business, 1 the menu has the pads, 2 also: the game gets no interrupt. */
u32 menu_tick(u32 raw, u32 seen, u32 good, u32 parked, u32 *own)
{
    const u32 attract = !HUMANS && (MODE16 == 0 || MODE16 == 8u || (MODE16 == 0x18u && state == WANTED));   /* m1e: 0x18 after EXIT TO MENU */
    u32 e[2] = {0, 0}, p;
    *own = state == OPENING || state == UP ? 2u : state != CLOSED;
    if ((MODE16 && state != WANTED) || !STEP4) title = 0; else if (LEFT > 0xb0u) title = 1;   /* m1e: a wanted menu also opens on the title of mode 0x18 (EXIT TO MENU) or after a demo fight ended by START (mode still 8) */
    if (good) for (p = 0; p < 2u; p++) {
        const u16 held = (u16)~(seen >> 16u * p);
        e[p] = held & (u16)~prev[p]; prev[p] = held;
    }
    switch (state) {
    case CLOSED: case WANTED:
        if (!attract) { if (MODE16 != 0x18u && state == WANTED && !match_req) state = CLOSED; *own = 0; return raw; }
        *own = 1;
        if ((e[0] | e[1]) & 0x0800u) state = WANTED;       /* to the title first */
        if (state == WANTED && MODE16 == 0 && RAMB[0x2666] && !U(menu_title) && LEFT > 1u) LEFT = 1;   /* the picture that is up ends now, */
        if (state == WANTED && MODE16 == 8u && DEMO > 1u) DEMO = 1;                       /* or the demo fight */
        if (state == WANTED && title && LEFT <= STANDS) { state = OPENING; at = P_MAIN; idle = armed = 0; *own = 2; }
        return raw | 0x08000800u;                        /* the game does not see START here */
    case OPENING:
        if (!parked) armed = 0; else if (++armed > 4u) { armed = 0; state = UP; show(); menu_trace[0]++; }
        return 0xffffffffu;
    case UP:
        if (home_menu_ready()) {
            if (++idle > IDLE) leave(0);
            for (p = 0; p < 2u && state == UP; p++) if (e[p]) { idle = 0; step(p, e[p]); }
        }
        if (state == CLOSING) *own = 1;                 /* or the driver would freeze the game again */
        return 0xffffffffu;
    case CLOSING:
        if (!parked) { state = start ? STARTING : CLOSED; armed = 0; }
        return 0xffffffffu;
    case STARTING:                                      /* the game's own START on the pads that play, until all of them are in */
        p = start & ~HUMANS;
        if (!p || ++armed > 240u) { state = CLOSED; return 0xffffffffu; }
        return (armed & 15u) < 8u ? ~((p & 1u ? 0x0800u : 0) | (p & 2u ? 0x08000000u : 0)) : 0xffffffffu;
    }
    return 0xffffffffu;
}
