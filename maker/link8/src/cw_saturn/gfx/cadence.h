/* Cadence controller (lane cadence, 2026-11-17): picture rate "60, steady 30 when busy".
   Owner decision 11-17: 60 pictures a second in quiet moments, an even 30 (every picture shown exactly 2 vblanks) in busy fights, so motion never stutters. Game speed is always the full arcade tick:
   the game state runs every vblank in both modes, only the number of states the slave draws changes. Fighter art stays full size and lossless.
   Pure integer code with no hardware access. The same file is built into the console runtime (saturn/gfx/sat_gfx.c, master side, at the hand-off) and into the model (tools/decodeahead/dsim.c), so the
   model runs the controller that runs on the console.

   Time unit: FRT ticks of the slave (phi / 128; one 60 Hz frame is CAD_F ticks). The model feeds the same numbers from its cycle counts.
   Rules (parameters in Cad, defaults below; the reasons are in docs/notes/RUNTIME.md section 44):
   - 60 mode: every vblank hands a picture to the slave if it is idle; a vblank at which it is still busy is a miss (a dropped picture: the last picture stays up one more vblank, the motion stutters).
     DOWN: p_down misses within the last p_win vblanks switch to 30.
   - 30 mode: a hand-off at most every second vblank (at least 2 vblanks after the last one) and the frame change is held until 2 vblanks after the last change, so every picture is shown for exactly 2
     vblanks when the slave finishes in time (2 frames of build time instead of 1). A slot at which the slave is still busy is a late picture (30 miss).
     The vblank after a hand-off carries the game's next state: its object list is known, and the slave's idle time before the next hand-off decodes its missing tiles ahead (sat_gfx.c, prefetch).
     UP: the slave reports the work of each picture (build time plus the prefetch that followed it, and the decode part of it). The cost that picture would have had in 60 mode is estimated as
     work - dec/2 (half of the decode of two states, the whole fixed work of one). After `need` pictures in a row at or under p_up_thr percent of a frame, go to 60.
   - Hysteresis: a switch down within p_prob vblanks of the last switch up doubles `need` (up to p_need_max); a 60 stretch longer than p_prob vblanks puts `need` back to p_need. */
#ifndef CADENCE_H
#define CADENCE_H
#include <stdint.h>

#define CAD_F 3729u            /* FRT ticks (phi/128 at 28.64 MHz) in one 60 Hz frame (477,273 cycles) */
#ifndef CAD_DOWN
#define CAD_DOWN 3             /* misses within the window that switch to 30 */
#endif
#ifndef CAD_WIN
#define CAD_WIN 32             /* window in vblanks, at most 32 */
#endif
#ifndef CAD_UP_PICS
#define CAD_UP_PICS 60         /* clean 30 mode pictures (2 seconds) before the first try at 60 */
#endif
#ifndef CAD_UP_THR
#define CAD_UP_THR 100         /* percent of a frame the estimated 60 mode cost of a picture must stay under */
#endif
#ifndef CAD_UP_PEN
#define CAD_UP_PEN 1000        /* a picture too dear for 60 takes this many pictures off the clean count (1000: start again) */
#endif
#ifndef CAD_PROB
#define CAD_PROB 600           /* vblanks (10 seconds): a drop back to 30 sooner than this after a switch up doubles the wait */
#endif
#ifndef CAD_NEED_MAX
#define CAD_NEED_MAX 480       /* 16 seconds of clean 30 mode pictures at most */
#endif

typedef struct Cad {
    /* parameters */
    uint32_t p_down, p_win, p_up_pics, p_up_thr, p_up_pen, p_prob, p_need_max;
    /* state */
    uint32_t mode;             /* 0 = 60, 1 = steady 30 */
    uint32_t hist;             /* bit 0 = this vblank missed, bit 1 the one before ... (60 mode) */
    uint32_t nmiss;            /* ones among the last p_win bits of hist */
    uint32_t last_hand;        /* vblank number of the last hand-off */
    uint32_t clean, need;      /* 30 mode: consecutive pictures cheap enough for 60; pictures needed */
    uint32_t vb_mode;          /* vblanks since the last mode switch */
    uint32_t sw_prev;          /* the last switch was up (to 60), so a quick return is a failed try */
    /* counters (cumulative) */
    uint32_t to30, to60, miss60, miss30, hands60, hands30;
} Cad;

static inline void cad_init(Cad *c)
{
    c->p_down = CAD_DOWN; c->p_win = CAD_WIN; c->p_up_pics = CAD_UP_PICS; c->p_up_thr = CAD_UP_THR; c->p_up_pen = CAD_UP_PEN; c->p_prob = CAD_PROB; c->p_need_max = CAD_NEED_MAX;
    c->mode = 0; c->hist = 0; c->nmiss = 0; c->last_hand = 0; c->clean = 0; c->need = c->p_up_pics; c->vb_mode = 0xffff; c->sw_prev = 0;
    c->to30 = c->to60 = c->miss60 = c->miss30 = c->hands60 = c->hands30 = 0;
}
/* a vblank at which a picture may be handed over: every one in 60 mode, from the 2nd after the last hand-off in 30 mode */
static inline int cad_slot(const Cad *c, uint32_t vb) { return c->mode == 0 || (uint32_t)(vb - c->last_hand) >= 2u; }
/* the vblank after a hand-off in 30 mode: the odd state, whose tiles can be decoded ahead */
static inline int cad_odd(const Cad *c, uint32_t vb) { return c->mode == 1 && (uint32_t)(vb - c->last_hand) == 1u; }
/* minimum vblanks between two frame changes for the mode in force */
static inline uint32_t cad_hold(const Cad *c) { return c->mode ? 2u : 1u; }

/* The slave finished a picture. work = ticks of the build plus the prefetch that followed it, dec = ticks of tile decoding inside that. Called at the next slot, before cad_flip. */
static inline void cad_report(Cad *c, uint32_t work, uint32_t dec)
{
    if (c->mode == 1) {
        uint32_t e60 = work > dec / 2u ? work - dec / 2u : 0u;
        if (e60 * 100u <= c->p_up_thr * CAD_F) {
            if (++c->clean >= c->need) { c->mode = 1u ^ 1u; c->vb_mode = 0; c->hist = 0; c->nmiss = 0; c->clean = 0; c->to60++; c->sw_prev = 1; }
        } else c->clean = c->clean > c->p_up_pen ? c->clean - c->p_up_pen : 0u;
    }
}
/* One game vblank, at the hand-off point. slave_idle: the last picture is finished and shown. Returns 1 when this vblank hands a picture over. */
static inline int cad_flip(Cad *c, uint32_t vb, int slave_idle)
{
    int slot = cad_slot(c, vb), miss = slot && !slave_idle;
    if (c->vb_mode < 0xffffu) c->vb_mode++;
    if (c->mode == 0) {
        uint32_t old = (c->hist >> (c->p_win - 1u)) & 1u;
        c->hist = (c->hist << 1) | (uint32_t)miss;
        c->nmiss = c->nmiss + (uint32_t)miss - old;
        if (miss) c->miss60++;
        if (c->nmiss >= c->p_down) {
            if (c->sw_prev && c->vb_mode < c->p_prob) { c->need = c->need * 2u; if (c->need > c->p_need_max) c->need = c->p_need_max; }
            else c->need = c->p_up_pics;
            c->mode = 1; c->vb_mode = 0; c->clean = 0; c->hist = 0; c->nmiss = 0; c->to30++; c->sw_prev = 0;
            return 0;
        }
    } else if (miss) c->miss30++;
    if (slot && slave_idle) { c->last_hand = vb; if (c->mode) c->hands30++; else c->hands60++; return 1; }
    return 0;
}
#endif
