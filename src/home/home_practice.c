/* HOME-02 step 1: practice. A normal two player match that one pad sets up: the game itself sees a second player join,
 * pick and fight, and that player's pad word comes from here. No game code, loader or file is changed. */
#include "home_match.h"
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
extern u8 RAMB[];
#define B(o) (*(volatile u8 *)(RAMB + (o)))
#define W(o) (*(volatile u16 *)(RAMB + (o)))
u8 practice_on;                          /* title panel; 0 = original game */
static u8 full_health = 1, full_meter = 1, dummy = 1;
static u8 owner, turn = 255, quiet;      /* who set the match up; who picks now; wait for a release */
static u16 clock;

/* HOME-02 step 2: one recording slot. A recording and its playback both start from the shared match reset, with the same
 * random seed, the same update counters and an empty interrupt queue. While one runs, home_irq lets the game have exactly
 * one interrupt for each update, so entry n of the slot always meets update n. */
enum { TAPE_OFF, TAPE_RECORD, TAPE_PLAY, TAPE_LOOP };
#define SLOT 256u
extern u32 sat_iq_n;
extern volatile u8 match_req;
static u16 slot_n[SLOT];
#define slot_pad ((u16 *)0x06012c00)        /* 512 bytes of the high block (lane-speed/BLOCK-20K.txt), master only; written before it is read: entries below `used` */
#if 2u * SLOT > 0x300u
#error "only 0x06012c00 to 0x06012eff belongs to HOME"
#endif
static u16 used, at_run, left;           /* runs recorded; next run to play and the updates covered up to it */
u8 home_tape;                            /* what runs now */
static u8 tape_next, act;                /* what the next reset starts; line 4 of the page */
volatile u32 tape_trace[2];              /* updates since the reset, running sum of both teams' position, health and pose */

/* In the reset, interrupts masked, next to the mode words of the new fight. */
void practice_start(void)
{
    unsigned i;
    home_tape = practice_on ? tape_next : TAPE_OFF;
    tape_next = TAPE_OFF;
    if (!home_tape) return;
    if (home_tape == TAPE_RECORD) used = 0;
    at_run = left = 0;
    sat_iq_n = 0;
    W(0x4494) = 0x1234; W(0x4496) = 0x5678;                 /* both random words; zero means: start over */
    W(0x4488) = 0; W(0x448a) = 0;                           /* updates and interrupts */
    for (i = 0x3000; i < 0x4000; i += 0x400) W(i + 0xe) = W(i + 0x12) = 0;   /* the game leaves the old part of a pixel in both positions */
    tape_trace[0] = tape_trace[1] = 0;
}
/* For each pad word that enters the game's interrupt queue. raw: what the pads give, low half player 1.
 * m2k: the tape holds what the opponent's side was shown in each game update (practice_tick records it), not what each field brought:
 * a recording made while the game stalls (art loads) then replays exactly. Playing, the interrupt puts in the word of the update after
 * the one under way (0x448a counts the updates as each begins; 0x4488 runs ahead of them); home_push queues changes only, so one change at most waits for each update. */
static inline u32 raw_of(u32 w)
{
    static const u8 bit[11] __attribute__((section(".hometail_r"))) = {9, 8, 10, 3, 4, 5, 6, 12, 13, 14, 15};      /* as home_push */
    u32 r = 0, i;
    for (i = 0; i < 11u; i++) if (w >> (10u - i) & 1u) r |= 1u << bit[i];
    return ~r & 0xffffu;
}
u32 practice_tape(u32 raw)
{
    u16 mine = owner ? raw >> 16 : raw, other = owner ? raw : raw >> 16;
    if (RAMB[0x4105] != 8u) { home_tape = TAPE_OFF; return raw; }
    if (home_tape == TAPE_RECORD) { other = mine; mine = 0xffffu; __asm__ volatile ("nop\n\tnop\n\tnop\n\tnop\n\tnop\n\tnop"); }      /* the pad plays the opponent; m2k: 12 bytes so home_irq keeps its size */
    else {
        const u16 u = W(0x448a);      /* updates since the reset, counted as each begins (as tape_trace[0], which counts later in the update) */
        while (u >= left) {          /* left: updates covered by the runs up to at_run */
            if (at_run == used) {
#ifdef HOME_LOOP_ASK      /* the end of a loop never replaces what the player has just picked in the pause menu */
                if (home_tape == TAPE_LOOP && !match_req) { tape_next = TAPE_LOOP; match_req = MATCH_REMATCH; }
#else
                if (home_tape == TAPE_LOOP) { tape_next = TAPE_LOOP; match_req = MATCH_REMATCH; }
#endif
                home_tape = TAPE_OFF;
                break;
            }
            left += slot_n[at_run++];
        }
        other = home_tape ? raw_of(slot_pad[at_run - 1u]) : 0xffffu;
    }
    return owner ? (u32)mine << 16 | other : (u32)other << 16 | mine;
}
/* Playing: the taped word of the update that the game interrupt just given begins (home_pads calls this behind the interrupt; 0x448a counts it already).
 * Behind a wait up to two interrupts stand in the queue, and practice_tape, at the vblank, cannot tell which update each will feed: a change at the
 * second one came an update late. The queue of home_push holds changes only, so another index there would bring it an update early. */
__attribute__((noinline, section(".hometail"), optimize("Os"))) void tape_show(void);
void tape_show(void)
{
    u16 u = W(0x448a);
    if (home_tape < TAPE_PLAY) return;
    if (u) u--;
    while (u >= left && at_run != used) left += slot_n[at_run++];
    W(0x444c + 2u * (owner ^ 1u)) = u < left ? slot_pad[at_run - 1u] : 0u;      /* behind the last run: nothing pressed, until practice_tape ends the tape */
}
/* The game's damage functions call this just before they take d5 from the health of fighter a6. */
u32 practice_damage(u32 d5, const volatile u16 *health)
{
    return practice_on && full_health && (u16)d5 >= *health && *health ? *health - 1u : d5;
}
u8 home_caps(void) { return practice_on ? 15 : 14; }

/* Practice settings page. edge: menu word. Returns nonzero when the page changed. */
static u8 line;                          /* 0 to 3 */
int practice_edit(unsigned edge)
{
    u8 *const v[3] = {&full_health, &full_meter, &dummy};
    const u8 n = line == 2 ? 5 : 2;
    if (edge & 8u) line = (line - 1) & 3;
    else if (edge & 4u) line = (line + 1) & 3;
    else if (line == 3) {
        if (edge & 0x20u) {
            if (home_tape) { home_tape = TAPE_OFF; return 1; }
            if (act && !used) return 0;
            tape_next = act + 1;
            return 2;                    /* the caller asks for the reset */
        }
        if (edge & 1u) act = act == 2 ? 0 : act + 1;
        else if (edge & 2u) act = act ? act - 1 : 2;
        else return 0;
    }
    else if (edge & 0x21u) *v[line] = *v[line] + 1 == n ? 0 : *v[line] + 1;
    else if (edge & 2u) *v[line] = (*v[line] ? *v[line] : n) - 1;
    else return 0;
    return 1;
}
static void put(char *d, const char *s) { while ((*d++ = *s++)) ; }
void practice_text(char *t)
{
    static const char name[4][8] = {"HEALTH", "METER", "DUMMY", "REPLAY"};
    static const char limit[2][10] = {"NORMAL", "UNLIMITED"}, move[5][10] = {"SECOND PAD", "STANDS", "CROUCHES", "JUMPS", "BLOCKS"},
        tape[4][10] = {"RECORD", "PLAY ONCE", "PLAY LOOP", "STOP"};
    unsigned i;
    put(t, "PRACTICE SETTINGS");
    for (i = 0; i < 4; i++) {
        char *d = t + 25 * (i + 1); unsigned k;
        for (k = 0; k < 20; k++) d[k] = ' ';
        d[20] = 0;
        if (line == i) d[0] = '>';
        for (k = 0; name[i][k]; k++) d[k + 2] = name[i][k];
        { const char *s = i == 3 ? (home_tape ? tape[3] : act && !used ? "EMPTY" : tape[act]) : i == 2 ? move[dummy] : limit[i ? full_meter : full_health]; for (k = 0; k < 10 && s[k]; k++) d[k + 10] = s[k]; }
    }
    put(t + 125, line == 3 ? "A START STOP  B BACK" : "LEFT RIGHT SET  B BACK");
}

/* Once per pad sample outside the pause menu. raw: both pads, active low, player 1 in the low half. */
u32 practice_pads(u32 raw)
{
    const u32 at = *(volatile u32 *)(RAMB + 0x4104), humans = B(0x4101) & 3u;
    u32 mine, other = 0xffffu;
    if (!practice_on) return raw;
    clock++;
    if (at >> 16 == 4u) {
        u32 next;
        if (!humans) return raw;
        if (humans != 3u) { owner = humans >> 1; turn = owner; quiet = 0; }
        mine = owner ? raw >> 16 : raw & 0xffffu;
        if (humans != 3u) {              /* Start on the free pad: the game's own join */
            if (B(0x4180 + 0x30 * owner) && (clock & 31u) < 6u) other = 0xf7ffu;
        } else {
            {   /* a side picks (state below 4) or turns its helper wheel (state 5): the owner's pad goes there */
                const u32 so = B(0x4180 + 0x30 * owner), st = B(0x4180 + 0x30 * (owner ^ 1u));
                next = so < 4u || so == 5u ? owner : st < 4u || st == 5u ? owner ^ 1u : 2u;
            }
            if (next != turn) { turn = next; quiet = 1; }
            if (quiet) { if (mine != 0xffffu) mine = 0xffffu; else quiet = 0; }
            if (turn != owner) { other = mine; if (turn < 2u) mine = 0xffffu; }
        }
    } else if (at >> 16 == 8u && humans == 3u && dummy) {
        const u8 *me = RAMB + W(owner ? 0x40d2 : 0x40ca), *it = RAMB + W(owner ? 0x40ca : 0x40d2);
        mine = owner ? raw >> 16 : raw & 0xffffu;
        if (dummy == 2) other = 0xdfffu;
        else if (dummy == 3) { if ((clock & 63u) < 8u) other = 0xefffu; }
        else if (dummy == 4) {           /* hold away; low unless the attacker is off the ground */
            const short mx = *(const volatile short *)(me + 0xc), ix = *(const volatile short *)(it + 0xc);
            other = ix < mx ? 0xbfffu : 0x7fffu;
            if (*(const volatile u16 *)(me + 0x10) == *(const volatile u16 *)(me + 0x2c4)) other &= 0xdfffu;
        }
    } else return raw;
    return owner ? mine << 16 | other : other << 16 | mine;
}
/* m2k: the start of each game update of practice (as before: the mark, the update count), then, recording, one run-length entry for
 * the word this update was shown for the opponent. Behind all other HOME code (in its slack), so no HOME address moves. */
__attribute__((noinline, section(".hometail"), optimize("Os"))) static void tick_tape(void)
{
    u16 *const n = slot_n + used;
    u16 w;
    B(0x4008) = 0x99;
    tape_trace[0]++;
    if (home_tape != TAPE_RECORD) return;
    w = W(0x444c + 2u * (owner ^ 1u));
    if (used && slot_pad[used - 1u] == w && n[-1] != 0xffffu) n[-1]++;
    else if (used == SLOT) home_tape = TAPE_OFF;
    else { slot_pad[used] = w; *n = 1; used++; }
}
/* Once per game update, main task. */
void practice_tick(void)
{
    static const u16 actor[4] = {0x3000, 0x3400, 0x3800, 0x3c00};
    unsigned i;
    if (!practice_on || (B(0x4101) & 3u) != 3u) return;
    tick_tape();      /* m2k: the mark, the count and the recording */
    __asm__ volatile ("nop\n\tnop");      /* m2k: practice_tick keeps its size */
    for (i = 0; i < 4; i++) {
        const u16 a = actor[i];
        tape_trace[1] = (tape_trace[1] << 5 | tape_trace[1] >> 27) ^ ((u32)W(a + 0xc) << 16 | W(a + 0x10)) ^ ((u32)W(a + 0x270) << 8 | B(a + 5));
    }
    for (i = 0; i < 4; i++) {
        const u16 a = actor[i];
        if (full_health && W(a + 0x270)) { W(a + 0x270) = 0x90; W(a + 0x27a) = 0x90; }
        if (full_meter) { B(a + 0x273) = 0; B(a + 0x274) = 3; }
    }
}
