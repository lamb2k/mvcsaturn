/* HOME-03: the offer after a match and the shared match reset. Runs in the game's main task (0xa986), between two
 * mode dispatches, through the call that used to go to 0x8f54. Everything goes through the game's own functions and its own
 * mode words. The one loader state it writes is the arming of the fight start hold (mvc_ld_hold in rt.c, called twice). */
#include "home_vote.h"
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
typedef struct { u32 d[8], a[8]; } Cpu;
register Cpu *R __asm__("r14");
extern u8 RAMB[];
#define B(o) (*(volatile u8 *)(RAMB + (o)))
#define W(o) (*(volatile u16 *)(RAMB + (o)))
#define CALL(f) do { R->a[7] -= 4; W(R->a[7] & 0xffffu) = 0; W((R->a[7] + 2) & 0xffffu) = 0xa9ea; f(); R->a[7] += 4; } while (0)
extern void f_8f54(void), f_42c(void), f_24086(void), f_b5e8e(void), f_d405a(void), f_d3c30(void), f_248da(void),
    f_25dd6(void), f_25e7c(void), f_26010(void), f_261c6(void), f_2634a(void), f_9c4c(void);
u8 match_on = 1;                /* GAME OPTION: the menu after a versus match; 0 = original flow */
volatile u32 match_open;        /* 0 closed, 1 text up, 2 closed but the pads are not free yet */
volatile u32 match_raw = 0xffffffffu;
volatile u32 match_trace[8];    /* offers, rematch, team, stage, exit, go on, last kind, saves */
volatile u8 match_req;          /* MATCH_x from another HOME part (pause menu, training); taken at the next game update */
extern char *home_text(void);
extern u32 mvc_ld_hold(void);
extern void practice_tick(void), practice_start(void);
extern u8 practice_on;
extern u16 menu_start;           /* m2e: home_menu.c, the pads that started the game: the menu after a match only for VERSUS MODE, not after a challenger in ARCADE */
extern void menu_wanted(void);

/* The setup of the running match as the game had it when it entered fight phase 0: the input of its own initialization. */
static const struct { u16 at, n; } part[] = {
    {0x4080, 4},                /* ladder position and counters */
    {0x40a0, 24},               /* picks */
    {0x40c4, 4},                /* colours */
    {0x40d8, 6},                /* special partners and their flags */
    {0x4101, 1}, {0x4113, 1},   /* humans, stage */
    {0x411c, 1}, {0x4120, 1}, {0x4124, 1},
    {0x4150, 16}                /* beaten opponents */
};
#define SETUP 59u
static u8 setup[SETUP], setup_ok;
#define SAVED_HUMANS setup[38]
#define SAVED_STAGE setup[39]
static void copy(int back)
{
    u8 *s = setup; unsigned i, k;
    for (i = 0; i < sizeof part / sizeof part[0]; i++) for (k = 0; k < part[i].n; k++, s++) {
        volatile u8 *r = RAMB + part[i].at + k;
        if (back) *r = *s; else *s = *r;
    }
}
static void wait(u32 n) { R->d[0] = n; CALL(f_42c); }
static void mode(u32 m) { W(0x4104) = m; W(0x4106) = 0; W(0x4108) = 0; W(0x410a) = 0; }

#ifdef HOME_SCORE
static char *put(char *d, const char *s) { while (*s) *d++ = *s++; return d; }
/* Versus score. The game compares the hit points left of both teams when a match ends (0x1227a) and leaves the humans
 * byte at 1 (player 1 won), 2 (player 2 won) or 0 (equal, double KO too). Read once, when the menu comes up. CHANGE TEAM keeps the
 * score, EXIT TO MENU and a match with one human clear it. A finished set starts again with the next result. */
u8 score_goal;                  /* title option: no limit, first to 2, 3, 5 */
static u8 score[2], score_set, score_last;
static void score_clear(void) { score[0] = score[1] = score_set = 0; }
static void score_take(void)
{
    static const u8 goal[4] = {0, 2, 3, 5};
    const unsigned w = B(0x4101) & 3u;
    if (score_set) score_clear();
    score_last = w;
    if (!w || w == 3u) return;
    if (score[w - 1u] < 99u) score[w - 1u]++;
    if (score_goal && score[w - 1u] >= goal[score_goal & 3u]) score_set = w;
}
static char *two(char *d, unsigned n) { if (n > 9u) *d++ = '0' + n / 10u; *d++ = '0' + n % 10u; return d; }
static void score_text(char *d)
{
    if (score_set) { d = put(d, "P1 WINS THE SET "); d[-15] += score_set - 1u; d = two(d, score[score_set - 1u]); *d++ = '-'; d = two(d, score[2u - score_set]); }
    else {
        d = two(put(d, "P1 "), score[0]);
        d = two(put(d, score_last ? "  SCORE  P2 " : "  DRAW  P2 "), score[1]);
    }
    *d = 0;
}
#endif
#ifdef HOME_SEL_SOON
extern volatile u8 mvc_sel_soon;
#define SEL_SOON (*(volatile u8 *)((u32)&mvc_sel_soon | 0x20000000u))
#endif
#ifdef HOME_STATE
/* Each player has a state (block + 0x2b0): 6 plays, 8 counts down to continue, 10 and 12 are out. The loser of a match goes to 8;
 * that count ran on under the menu and over the next fight, and START in it sent both to the select screen. While HOME has the
 * match, its players play on. +3 is the active mark: without it 6 goes to 8 and the count starts from 9. */
static void play_on(void)
{
    unsigned i;
    for (i = 0; i < 2; i++) if (SAVED_HUMANS >> i & 1u) { B(0x3003 + i * 0x400u) = 1; B(0x32b0 + i * 0x400u) = 6; }
}
#endif
extern void f_1254(void);
#ifdef HOME_CUT_EARLY
extern void mvc_cut_early(void);
#endif
#ifdef HOME_LIST_CLEAR
extern void f_11c2(void);
#endif
/* The shared reset. stage: 0..8, or 255 for the stage of the match. */
void match_reset(u32 kind, u32 stage)
{
    static void (*const clear[])(void) = {f_248da, f_25dd6, f_25e7c, f_26010, f_261c6, f_2634a, f_9c4c,
#ifdef HOME_CUT_EARLY      /* f_1254 and before it the mark for the black (sat_gfx.c, MVC_CUT_EARLY) */
        mvc_cut_early
#else
        f_1254
#endif
#ifdef HOME_LIST_CLEAR      /* the arcade's own: empties both sprite lists, one field between them. The first list of the new fight could be handed over half written, and behind its first sprites stood the old fight's */
        , f_11c2
#endif
        };     /* f_1254: the fixed sprite lists, which the stage card empties before a fight in the arcade (0xba66); without it 3 HIT or FIRST ATTACK stay */
    unsigned i;
#ifdef HOME_LOOP_ASK      /* CHANGE TEAM stays in the fight's mode for 176 fields: a loop that ran out there asked for a rematch, and the fight came back in place of the select screen */
    { extern volatile u8 home_tape; home_tape = 0; match_req = 0; }
#endif
    match_trace[kind]++; match_trace[6] = kind;
    if (match_open) match_open = 2;
    B(0x4117) = 0;
#ifdef HOME_STATE
    play_on();
#endif
#ifdef HOME_SEL_SOON
    if (kind == MATCH_TEAM) SEL_SOON = 1;   /* the art lane's loader reads the select art during the fade */
#endif
    if (kind == MATCH_TEAM) {           /* the game's own way from a fight to the select screen (a player joins) */
        B(0x4101) = SAVED_HUMANS;
        B(0x32b2) = 0; B(0x36b2) = 0;   /* the mark that lets a winner keep the team */
        CALL(f_24086);
        return;
    }
    /* the same teardown, without its 176 frames of grey picture */
    B(0x4112) = 0;
    CALL(f_b5e8e);
    W(0xf640) = 0; W(0xf642) = 0; W(0xf644) = 0;
    B(0x4118) = 0; B(0x4119) = 0; B(0x411e) = 0;
    R->d[1] = 3; CALL(f_d405a);
    R->d[1] = 0x64; CALL(f_d3c30);
    for (i = 0; i < sizeof clear / sizeof clear[0]; i++) CALL(clear[i]);
    B(0x4056) = 0;
    if (kind == MATCH_EXIT) {           /* as after the game over screen */
#ifdef HOME_SCORE
        score_clear();
#endif
        W(0x4100) = 0; B(0x3003) = 0; B(0x3403) = 0; B(0x3803) = 0; B(0x3c03) = 0;
#ifdef HOME_STATE
        B(0x32b0) = 0; B(0x36b0) = 0;   /* nobody plays, as after power on */
#endif
        menu_wanted();                  /* the main menu comes up with the title */
        mode(0x18);
        return;
    }
#ifdef HOME_LIST_CLEAR
    wait(1);                            /* f_11c2 has waited the first field */
#else
    wait(2);                            /* the black picture is up and the last objects are gone */
#endif
    {
        u32 sr;
        __asm__ volatile ("stc sr,%0\n\tldc %1,sr" : "=&r"(sr) : "r"(0xf0) : "memory");
#ifdef HOME_RESET_CUT
        const u32 same = stage >= 9u || stage == B(0x4113);
#endif
#ifdef HOME_STAGE_KEEP      /* the chosen stage goes into the saved setup, so REMATCH, RESTART and the next picker keep it */
        if (stage < 9u) SAVED_STAGE = stage;
        copy(1);
#else
        copy(1);
        if (stage < 9u) B(0x4113) = stage;
#endif
        /* A normal match arms the fight start hold by passing the stage card. Show the loader's own hold function the same
         * two steps here, where nothing else can see them: the first fight frame then waits until every file, code group
         * and sound of this match is in. */
        W(0x4104) = 0xc; mvc_ld_hold();
        W(0x4104) = 4; mvc_ld_hold();
        mode(8);
        practice_start();
#ifdef HOME_RESET_CUT      /* the stage stays: black until the new fight stands whole (sat_gfx.c, MVC_RESET_CUT). With another stage NOW LOADING has to be seen; a replay loop (3) starts over every few seconds, there no black. The mark is the clock of the pictures (mvc_upd, MVC_UPD_CLOCK), which a tape does not set back; 0x448a is another count, with it the black ended after four pictures (n3) */
        { extern u32 mvc_rcut; extern volatile u8 home_tape; extern volatile u16 mvc_upd; 
#ifdef HOME_STAGE_CUT      /* another stage: the mark 0x20000 (sat_gfx.c, MVC_STAGE_CUT) */
          if (home_tape != 3u) *(volatile u32 *)((u32)&mvc_rcut | 0x20000000u) = (same ? 0x10000u : 0x20000u) | mvc_upd; }
#else
          if (same && home_tape != 3u) *(volatile u32 *)((u32)&mvc_rcut | 0x20000000u) = 0x10000u | mvc_upd; }
#endif
#endif
        __asm__ volatile ("ldc %0,sr" : : "r"(sr) : "memory");
    }
}

/* In place of the call to 0x1cc54 that both damage functions make with the damage in d5 and the fighter in a6. */
extern void f_1cc54(void);
extern u32 practice_damage(u32 d5, const volatile u16 *health);
void mvc_home_hit(void)
{
    R->d[5] = practice_damage(R->d[5], &W((R->a[6] + 0x270) & 0xffffu));
    f_1cc54();
}

static const char label[5][13] = {"REMATCH", "CHANGE TEAM", "CHANGE STAGE", "EXIT TO MENU", "CONTINUE"};
#ifndef HOME_SCORE
static char *put(char *d, const char *s) { while (*s) *d++ = *s++; return d; }
#endif
static void text(const match_votes *m, unsigned players, unsigned stage)
{
    char *t = home_text();
    unsigned r, p;
    const char *foot = "A CONFIRM  B BACK";
    *put(t, "MATCH OVER") = 0;
#ifdef HOME_SCORE
    if (players == 3u && !practice_on) score_text(t);
#endif
    for (r = 0; r < 4; r++) {
        char *d = t + 25 * (r + 1), *e;
        const char *l = label[players != 3u && r == 2 ? 4 : r];
        if (stage < 9u) { d[0] = 0; if (r == 1) { e = put(d, "< STAGE 1 >"); e[-3] = '1' + stage; *e = 0; } continue; }
        for (p = 0; p < 18; p++) d[p] = ' ';
        for (p = 0; p < 2; p++) if ((players >> p & 1) && m->cursor[p] == r) {
            d[p * 16] = p ? m->vote[p] ? '*' : '<' : '1';
            d[p * 16 + 1] = p ? '2' : m->vote[p] ? '*' : '>';
        }
        put(d + 3, l);
        d[18] = 0;
    }
    for (p = 0; p < 2; p++) if (m->vote[p] == MATCH_EXIT) foot = "EXIT: A YES  B NO";
    *put(t + 125, foot) = 0;
}
#ifdef HOME_STAGE_VOTE
/* The stage page, one field. p: what was held, the A that does not count yet, the fields it does not count. Gives the stage, 255 for back, 16 more for confirmed.
 * One player's A opens the page for both: what is held then has to be let go first, and the first A of the other player within 60 fields was meant for the item, not for the stage shown here. Own section: placed by the linker script in a gap. */
#ifdef __sh__
__attribute__((noinline, section(".stage_lw")))
#endif
static u32 stage_page(u32 *p, u32 held, u32 stage)
{
    u32 edge = held & ~p[0];
    p[0] = held;
    if (!p[2]) p[1] = 0; else p[2]--;
    if (edge & p[1]) { edge ^= p[1]; p[1] = 0; }
    edge |= edge >> 16;
    if (edge & MK_B) return 255;
    if (edge & MK_A) return stage + 16;
    if (edge & MK_R) return stage == 8 ? 0 : stage + 1;
    if (edge & MK_L) return stage ? stage - 1 : 8;
    return stage;
}
#endif
static void offer(void)
{
    static match_votes m;
    const unsigned players = SAVED_HUMANS;
#ifdef HOME_STAGE_VOTE
    unsigned kind = 0, stage = 255, i;
#else
    unsigned kind = 0, stage = 255, i, prev;
#endif
    u32 raw = match_raw, seen = 1;
#ifdef HOME_STAGE_VOTE
    u32 page[3];
#endif
    if (players != 3u && (B(0x4101) & players)) return;     /* one player and won: the ladder goes on */
    match_trace[0]++;
#ifdef HOME_SCORE
    if (players == 3u && !practice_on) score_take();
#endif
#ifdef HOME_STATE
    play_on();
#endif
    W(0x4104) = 8; W(0x4106) = 4;       /* the fight stays the fight for every loader while the menu is up */
    for (i = 0; i < sizeof m; i++) ((u8 *)&m)[i] = 0;
    m.prev[0] = ~raw; m.prev[1] = ~raw >> 16;
    for (;;) {
        u16 held[2];
        if (seen) text(&m, players, stage);
        match_open = 1;
        wait(1);
        raw = match_raw; held[0] = ~raw; held[1] = ~raw >> 16;
        seen = held[0] != m.prev[0] || held[1] != m.prev[1];
        if (stage > 8u) {
#ifdef HOME_MENU_SND
            { extern void home_snd(u32, u32); const match_votes o = m; kind = match_poll(&m, held, players);
              for (i = 0; i < 2; i++) if (m.vote[i] > o.vote[i] || m.sure[i] != o.sure[i]) home_snd(i, 1); else if (m.cursor[i] != o.cursor[i]) home_snd(i, 0); }
#else
            kind = match_poll(&m, held, players);
#endif
            if (!kind) continue;
            if (kind != MATCH_STAGE) break;
            if (players != 3u) {            /* CONTINUE: the game's own count, from 9 */
#ifdef HOME_STATE
                B(players == 1u ? 0x3003 : 0x3403) = 0;
#endif
                match_open = 2; match_trace[5]++; mode(0xc); return;
            }
            stage = SAVED_STAGE < 9u ? SAVED_STAGE : 0; seen = 1;
#ifdef HOME_STAGE_VOTE
            page[0] = ~raw; page[2] = 60;
            page[1] = m.vote[0] != MATCH_STAGE ? MK_A : m.vote[1] != MATCH_STAGE ? MK_A << 16 : 0;
#else
            prev = 0xffff;
#endif
        } else {
#ifdef HOME_STAGE_VOTE
            m.prev[0] = held[0]; m.prev[1] = held[1];
            stage = stage_page(page, ~raw, stage);
            if (stage == 255) m.vote[0] = m.vote[1] = 0;
            else if (stage > 15u) { stage -= 16u; break; }
#else
            unsigned any = held[0] | held[1], edge = any & ~prev;
            prev = any; m.prev[0] = held[0]; m.prev[1] = held[1];
            if (edge & MK_B) { stage = 255; m.vote[0] = m.vote[1] = 0; }
            else if (edge & MK_A) break;
            else if (edge & MK_R) stage = stage == 8 ? 0 : stage + 1;
            else if (edge & MK_L) stage = stage ? stage - 1 : 8;
#endif
        }
    }
    match_reset(kind, stage);
}
/* The pictures and demo fights of the attract program (f_cd8f4 calls these in place of the functions). They are left out while the main
 * menu waits for the title; the one that runs then is shortened by menu_tick. */
extern u32 menu_skip(void);
volatile u8 menu_title;         /* the program is in its title picture */
/* One body for all of them: 16 bytes for each program left out instead of 44 (low RAM) */
static __attribute__((noinline)) void skip(void (*f)(void)) { menu_title = 0; if (!menu_skip()) f(); }
#define SKIP(f) extern void f(void); void home_##f(void) { skip(f); }
#ifdef HOME_CART_GATE
/* The other pictures' bodies and skip lie in HOME's page of the cart (0x0245fd84, 632 bytes and their sum: build9m6l.py). Every pass of the attract
 * program begins with f_d0990 (0xcd9b4); f_d0568 runs before it when the program is entered again (0xcd99e: not after power on, the byte 0x26ec is 0
 * then) and at a pass's end. Both sum the page first, read from the cart, not from the cache. A page that is not as it was built stops the game with
 * the page "A PIECE OF THE GAME DID NOT LOAD". A cart that is missing or of another kind never comes this far: the loader stops with its own error. */
extern void sat_fatal(u32 code, u32 detail); extern void f_d0568(void), f_d0990(void);
static __attribute__((noinline, optimize("Os"))) void gate(void (*f)(void))
{
    const volatile u32 *p = (const volatile u32 *)0x2245fd84u; u32 s = 0x484d454eu, i = 158u;      /* as home_cart_ok (home_moves.c), which gcc keeps for the tables alone */
    do s = (s << 1 | s >> 31) + *p++; while (--i);
    if (s != *p) sat_fatal(0xe9u, 0x0245fd84u);
    *(volatile u8 *)0xfffffe92u = 0x11;     /* purge: what runs is read from the cart that was summed */
    skip(f);
}
void home_f_d0568(void) { gate(f_d0568); }
void home_f_d0990(void) { gate(f_d0990); }
#else
SKIP(f_d0568) SKIP(f_d0990)
#endif
SKIP(f_d0bee) SKIP(f_d0da2) SKIP(f_cf3ac) SKIP(f_cec2e) SKIP(f_cfcb4) SKIP(f_cdc34) SKIP(f_ce91e) SKIP(f_ce624) SKIP(f_cf9c0) SKIP(f_cf5dc) SKIP(f_cdc42) SKIP(f_d0376) SKIP(f_cf7c4) SKIP(f_cefe6) SKIP(f_cdedc)
extern void f_d003a(void);
/* START in a demo. The demo behind the second title (0xcdedc) counts its 600 updates in d1, not in 0xf974 as the others do, so menu_tick cannot
 * shorten it: here, in place of its wait (0xcdfca), the count ends with the update under way once the menu is wanted. */
extern void f_42c(void);
#ifdef HOME_DEMO_START     /* in low RAM: it runs in every update of that demo fight */
void home_demo_wait(void) { if (menu_skip()) R->d[1] = 0; f_42c(); }
#endif
#ifdef HOME_ADV_SKIP
/* The two pages before the first pass's title (0xd0ffe, 0xd118c PARENTAL ADVISORY) also stand on that way: left out on the way to the menu, but only
 * once the second one has been shown since power on. */
extern void f_d0ffe(void), f_d118c(void);
static u8 advised;
__attribute__((noinline, optimize("Os"), section(".menu_text"))) void home_f_d0ffe(void) { if (!(menu_skip() && advised)) f_d0ffe(); }
__attribute__((noinline, optimize("Os"), section(".menu_text"))) void home_f_d118c(void) { if (menu_skip() && advised) return; f_d118c(); advised = 1; }
#endif
extern void f_cd8e4(void), f_1254(void), f_46ac(void), f_45fa(void); extern u32 title_ready(void);
/* What the pictures left out would have done, as the game's f_d0da2: its step words cleared, game mode 0 (the background file is chosen by it), the lists
 * emptied (f_1254: the fixed sprites; PARENTAL ADVISORY leaves its text there). Then the title waits, black, until its files are in: the menu holds
 * the game and with it all loading. In .hwtail: low RAM has no room. */
#define TITLESEC __attribute__((noinline, section(".hwtail"), optimize("Os")))
#define TITLEPLACE __attribute__((noinline, section(".title_in"), optimize("Os")))      /* GAPMAP place 17: 0x06012f00, at most 0xfc */
extern volatile u8 black; extern u32 art_at; extern void title_black(u32 whole);
TITLEPLACE static void run(void (*f)(void)) { CALL(f); }      /* pays for title_field, title_go and title_art */
TITLEPLACE void title_in(void)
{
    u32 n = 300;
    menu_title = 2;
    run(f_cd8e4);
    W(0x4104) = 0; W(0x4106) = 0; W(0x4108) = 0; W(0x410a) = 0;
    run(f_1254); run(f_46ac); run(f_45fa);
    do { R->d[0] = 1; run(f_42c); } while (--n && !title_ready());
    art_at = 0; black = 255; title_black(0);
}
/* From the end of title_in's wait to the first whole picture of the title the program sets its maps, registers and colours step by step with the layers on:
 * black until then, by the VDP2 colour offset (nothing else uses it; the crash page clears it itself). home_irq calls title_black once in each field. The first call is made here at once: the program then works for up to 7 fields in which home_irq does not come by.
 * It ends with BLACK_END, when the title or game mode 0 is left, or after 60 fields: black counts them down. One place sets and clears the registers. */
#define BLACK_END (B(0x266a) == 4u && W(0x266e) <= 0xa6u)      /* title step 4, its countdown: the last wrong picture stands at 0xac, the first good one at 0xa9 (PASS-P.txt, m3v11-td1) */
volatile u8 black;
__attribute__((noinline, section(".hometail"), optimize("Os"))) void title_black(u32 whole)
{
    volatile u32 *const r = (volatile u32 *)0x25f80110u;
    u32 k = black - 1u;
    if (!menu_title || W(0x4104) || (whole && (BLACK_END))) k = 0;
    black = k;
    r[1] = 0x01010101u; r[2] = 0x01010000u;     /* offset A: -255 for red, green and blue; offset B not used */
    r[0] = k ? 0x007f0000u : 0;                 /* the layers, the back screen and the sprites, or none */
}
/* The picture under the cover has to have the title's common art (MX31; title_art, sat_gfx.c), which can come after title_in's 300 fields: the cover ends
 * only when a picture BEGUN after that is on the screen (art_at: its serial; +1 may have been begun before), or the menu's own page (up), at the latest after 254 fields.
 * Art that is in when the title begins costs nothing. title_field, home_unity.c, is called by home_irq once in each field. */
extern u32 title_art(void);
u32 art_at;
void home_f_d003a(void) { const u32 t = menu_skip(); if (t) CALL(title_in); menu_title = 1; f_d003a(); menu_title = 0; }
/* Between the pads and the game (rt.c iq_deliver calls home_pads before and after each game interrupt; PASS-P.txt). Every pad state that a real
 * field brings is queued once, in its order (home_push, from home_irq). Each game update is shown the next one: words 0x444c and 0x444e, and behind
 * them, +6, those of the update before, from which the game makes its new-press mark. While an update runs, or has been woken and not begun,
 * the words stay as it has them. A wait for the disc keeps all interrupts off: home_wait, called from that wait (sat_gfx_unstick), reads the pads there.
 * 0x4450 (starts, coins) is not queued, it only stays as it is while the update runs. */
#ifdef HOME_KEYQ64
#define KEYQ 64u
#define PSAT __attribute__((section(".data.keyq")))      /* 128 bytes more: behind HOME's code, in its own room in front of its data (GAPMAP place 3) */
#else
#define KEYQ 32u
#define PSAT
#endif
#define PADTEXT __attribute__((section(".padtext"), optimize("Os"))) 
extern u32 home_in, home_out, sat_pad_raw; extern volatile u32 home_freeze;
extern u32 keys_pads(u32); extern void tape_show(void);
u16 home_held;                  /* interrupts held back in a row */
volatile u16 mvc_upd;               /* updates that have ended, 16 bits (0x448a counts interrupts): written by mvc_home_tick only, starts at 0, never set back (a practice state does not hold it) */
static struct pads { u32 was[3]; struct side { u16 last, cur; u8 n, h; u16 q[KEYQ]; } p[2]; u8 upd, k, hold; volatile u8 end;
#ifdef HOME_KEY_DROP
    u8 fight;       /* the last update that ended was one of a fight (mvc_home_tick only) */
#endif
} ps PSAT;     /* end: updates that have ended (written by mvc_home_tick only); upd: end at the last pop; k: 1 when an update was under way or woken at that pop */
PADTEXT void home_push(u32 raw)
{
    static const u8 bit[11] = {9, 8, 10,
#ifdef HOME_PAD_PASS
                                   11,
#else
                                   3,
#endif
                                   4, 5, 6, 12, 13, 14, 15};       /* pad bit of game bit 10 (kick 3) down to 0 (right); 7 is none */
    struct side *p = ps.p;
    const u8 *b;
    u32 w;
    raw = ~raw;
    do {
        for (w = 0, b = bit; b != bit + 11; b++) w = w << 1 | (raw >> *b & 1u);
#ifdef HOME_PAD_PASS
        w &= 0x7ffu;                    /* bit 7: START */
#else
        w &= 0x77fu;
#endif
        if (w != p->last) {
#ifdef HOME_KEY_FOLD      /* full: the newest state is replaced, but its buttons and START stay in it until there is room, so no press goes; directions follow the pad (never left and right together) */
            if (p->n == KEYQ) { p->n--; w |= p->last & 0x7f0u; }
            p->last = w;
#else
            p->last = w;
            if (p->n == KEYQ) p->n--;
#endif
            p->q[(p->h + p->n++) & (KEYQ - 1u)] = w;
        }
        raw >>= 16;
    } while (p++ == ps.p);
}
extern void home_poll(void), sat_pad_pl_vbl(void); u8 home_seen, home_read;
PADTEXT void home_wait(void)
{
    u32 r = home_in, m = W(0x4104);
    if (!(*(volatile u16 *)0x25f80004u & 8u)) { home_seen = home_read = 0; return; }      /* once in each field, as it begins; a read of an earlier field is no reason for the interrupt to leave its own out */
    if (home_seen) return;
    home_seen = home_read = 1;      /* the vblank interrupt that waits for the end of this wait does not read again (sat_pad_tick) */
    sat_pad_raw = r;                /* a poll that brings nothing leaves the last word as it came in */
    home_poll();
    sat_pad_pl_vbl();               /* a poll that took the late read starts none; the timer that would start the next cannot come in a wait: start it here */
    home_in = sat_pad_raw; sat_pad_raw = home_out;
    if (practice_on || match_open || home_freeze || !B(0x4100)) return;
    if (m == 8u) { if (keys_pads(r) != home_out) return; r = keys_pads(home_in); }
    else { if (m != 4u || r != home_out) return; r = home_in; }     /* something else has the pads: nothing is put in */
    home_push(home_out = r);
}
#ifdef HOME_PAD_PASS
/* The next queued word of both sides into the game's words, START with it (0x4450, bit 0 player 1, bit 1 player 2). Interrupts are off. */
__attribute__((section(".eerow_h"), optimize("Os"), noinline)) void pads_next(void)
{
    struct side *p = ps.p; u16 *c = (u16 *)(RAMB + 0x444c); u32 s = B(0x4450) >> 2, w;
    do {
        if (p->n) { p->n--; p->cur = p->q[p->h++ & (KEYQ - 1u)]; }
        w = p->cur; *c++ = w & 0x77fu;
        s = s << 1;
        if (w & 0x80u) s |= 1u;          /* player 1 first: turned round below */
    } while (p++ == ps.p);
    B(0x4450) = (s & ~3u) | (s >> 1 & 1u) | (s << 1 & 2u);
}
#ifndef NOFRESH
volatile u8 home_new __attribute__((section(".padrow_d"))) = 0;     /* high RAM, beside home_pass. 1: the words came with an interrupt and no pass has begun since; 2: an interrupt was held back in the pass under way */
#endif
/* A pass over the tasks begins (rt.c). Outside fights: if an interrupt was held back in the last pass, that pass has had the words; the pass that begins
 * now runs without an interrupt between them, so it gets the next ones, and "before" becomes what was. So a press is new for one pass only. */
__attribute__((section(".padrow"), optimize("Os"), noinline)) void home_pass(void)
{
    u32 sr, k; u16 *l = (u16 *)(RAMB + 0x444c);
#ifndef NOFRESH
    if (!home_new) return;              /* most passes: one byte of high RAM */
#endif
    __asm__ volatile ("stc sr,%0\n\tldc %1,sr" : "=&r"(sr) : "r"(0xf0) : "memory");
#ifndef NOFRESH
    k = home_new; home_new = 0;         /* read again: an interrupt may have come. New words (1): this pass is the first to have them, whatever was held back before it */
#else
    k = home_held ? 2u : 0u;
#endif
    if (k == 2u && *(u32 *)(RAMB + 0x4104) != 0x80004u && !B(0xf9b0)) {
        home_held = 0; l[3] = l[0]; l[4] = l[1]; l[5] = l[2];
        pads_next();
    }
    __asm__ volatile ("ldc %0,sr" : : "r"(sr) : "memory");
}
#ifdef HOME_KEY_DROP
/* What still waits is thrown away and the pads' present state counts as held: the game's word and the one before it both become it, so nothing is a
 * new press. When a fight has ended (mvc_home_tick, at the end of the update that left it; at = the mode word) and when the pause closes (home_boundary,
 * at = KEYS_PAUSE; its interrupt has just queued the present state). Not in menus or the select: there the queue carries taps over the loads. */
#define KEYS_PAUSE 0xffffffffu
__attribute__((section(".key_end"), optimize("Os"), noinline)) void keys_end(u32 at)
{
    struct pads *s = &ps; struct side *p; u32 sr, k = 3; u16 *l;
    if (at == 0x80004u) { s->fight = 1; return; }
    if (!s->fight) return;
    if (at != KEYS_PAUSE) s->fight = 0;
    else if (practice_on) return;       /* a tape has its own words */
    if (B(0xf9b0)) return;              /* a demo has the pads, and home_pads empties the queue */
    __asm__ volatile ("stc sr,%0\n\tldc %1,sr" : "=&r"(sr) : "r"(0xf0) : "memory");
    p = s->p; __asm__ ("" : "+r"(p));      /* one address for both sides */
    p[0].n = p[1].n = 0; p[0].cur = p[0].last; p[1].cur = p[1].last;
    pads_next();
    l = (u16 *)(RAMB + 0x444c); __asm__ ("" : "+r"(l));     /* gcc takes RAMB for bytes and would copy bytes */
    do { l[3] = *l; l++; } while (--k);
    __asm__ volatile ("ldc %0,sr" : : "r"(sr) : "memory");
}
#endif
#define HOLD_MAX 60u
#else
#define HOLD_MAX 10u
#endif
PADTEXT void home_pads(int task)      /* before the interrupt the task under way (below 0 none), behind it 99 */
{
    struct pads *s = &ps;
    struct side *p = s->p;
    u32 *l = (u32 *)(RAMB + 0x444c), *a = s->was, *b = l, k, demo = B(0xf9b0);        /* a recorded demo has the pads */
    if (task != 99) {
        /* The words stay until one whole update has had them: begun after the pop, and ended. ps.end counts update ends (m2gc; before: 0x4488, which the
         * game also moves twice in one update; 0x448a counts interrupts). With an update under way or woken at the pop its end does not count. Outside
         * fights: while an update is under way or woken, 10 interrupts at most, then they pass freely: START and the pads are never kept for long. */
        const u32 fight = l[-210] == 0x80004u, w = task >= 0 || B(0) >= 4u;
        a = l; b = s->was;
        k = fight ? (u8)(s->end - s->upd) <= s->k : w;
        if (!k) home_held = 0;
        s->hold = k && (fight || home_held < HOLD_MAX) && !demo;      /* in a fight no limit: the queue waits for an update (h10x) */
#if defined(HOME_PAD_PASS) && !defined(NOFRESH)
        if (s->hold) { home_held++; home_new |= 2u; }
#else
        if (s->hold) home_held++;
#endif
        else { s->upd = s->end; s->k = w; }
    } else if (!s->hold) {
        u16 *c = (u16 *)l;
#ifdef HOME_PAD_PASS
        if (demo) do { p->n = 0; p->cur = p->last; } while (p++ == s->p); else { pads_next();
#ifndef NOFRESH
            home_new = 1;
#endif
        }
        (void)c;
#else
        do {
            if (demo) { p->n = 0; p->cur = p->last; }
            else {
                if (p->n) { p->n--; p->cur = p->q[p->h++ & (KEYQ - 1u)]; }
                *c++ = p->cur;
            }
        } while (p++ == s->p);
#endif
        tape_show();                    /* practice playback: the taped side's word, by the update that begins now */
        return;
    }
    k = 3;
    do *b++ = *a++; while (--k);
}
void mvc_home_tick(void)
{
    u32 at, k;
    CALL(f_8f54);
    at = *(volatile u32 *)((u32)RAMB + 0x4104);
    if (at == 0x80004u) practice_tick();     /* the tape reads the words this update had, so before the count */
#ifdef HOME_KEY_DROP
    keys_end(at);
#endif
    mvc_upd++;                               /* the picture code and rt.c (sel_picks) count game time by it */
    __asm__ volatile ("nop\n\tnop");         /* the size stays, so no HOME address moves */
    ps.end++;                                /* the only writer; home_pads lets the next pads in by it */
#ifdef HOME_SEL_SOON
    if (at >> 16 != 8u || !(at & 0xffffu)) SEL_SOON = 0;
#endif
    if (at == 0x80000u) {
        setup_ok = B(0x4100) && (B(0x4101) & 3);
        if (setup_ok) { copy(0); __asm__ volatile ("nop\n\tnop\n\tnop\n\tnop"); }   /* m2e: the saves count (match_trace[7], diagnostic, read by no test) left out and 8 bytes of nops, so mvc_home_tick keeps its size with menu_start's test and no HOME address moves */
#ifdef HOME_SCORE
        if ((B(0x4101) & 3u) != 3u) score_clear();
#endif
        return;
    }
    k = match_req;
    if (k) { match_req = 0; if (setup_ok) match_reset(k, 255); return; }
    if (at == 0xc0000u && setup_ok && (practice_on || (match_on && menu_start == 3u)))   /* m2e: VERSUS MODE started the game (both pads; a challenger in ARCADE does not count) */ offer();
}

/* Choice of the helper: the roulette's own step (0xb7526) calls this in place of 0x1eda. Untouched, the wheel is the arcade's: its step
 * runs, nothing else is written, the random draws and the object bytes stay the arcade's. Once a player presses UP or DOWN on a wheel
 * that still runs (and holds no button code), that wheel is theirs: it stands still, UP and DOWN turn it (held: repeat), a button takes
 * the helper, and after 15 s (or when the select screen's countdown ends) the one shown is taken. Object bytes used: +96 helper 0-19, +97 parity (even after the step: move on),
 * +78 fields left, +101 a button held since the fighter was picked (the arcade's hold codes). Our state lives outside game RAM. */
extern void f_1eda(void);
static struct helper_side { u8 on, rep; u16 left; } helper_s[2];
void mvc_home_helper(void)
{
    volatile u8 *o; unsigned p, h, e, d; struct helper_side *s;
    f_1eda();
    o = RAMB + (R->a[6] & 0xffffu); p = o[2] ? 2u : 0; s = &helper_s[p >> 1];
    if (o[97] == 0xffu) s->on = 0;                       /* a new wheel: the arcade's until a press */
    if (o[101]) return;
    h = W(0x444c + p); e = h & ~W(0x4452 + p);
    if (!s->on) {
        if (!(e & 12u) || o[78] <= 1u) return;           /* nothing pressed, or the wheel stops this field: the arcade's */
        s->on = 1; s->left = 900; s->rep = 0;
    }
    o[78] = 0x28;
    if (B(0x4193 + 24u * p) < 8u) B(0x4193 + 24u * p) = 8;   /* m1d: the side's own wheel deadline (0x4193, P2 0x41c3) would end a held wheel before it writes the helper (Practice: helper 0) */
    if (o[97] != 0xffu) {
        o[97] = 0; d = 0;
        if (e & 12u) { d = 1; s->rep = 18; }
        else if (h & 12u && !--s->rep) { d = 1; s->rep = 6; }
        if (d) { o[97] = 1; if (h & 8u) { d = o[96] + 18u; o[96] = d > 19u ? d - 20u : d; } }   /* UP: one back, DOWN: one on */
    }
    if (!--s->left || B(0x416e) < 2u) o[78] = 1;      /* 15 s, or the select screen's own countdown (0x416e) at its last second: the one shown is taken */
}
