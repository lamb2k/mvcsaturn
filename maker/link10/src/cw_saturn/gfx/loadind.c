#include "rt/sat_rt.h"
#include "loadind.h"

static const u8 texture[] = {
#include "loading_texture.inc"
};
#ifndef SAT_READOUT
#include "boot_label.h"
void loadind_boot_resume(void)
{
    boot_label_draw(texture, 16);
}

void loadind_boot_finish(void)
{
    volatile u16 *names = (volatile u16 *)0x25e1e000u;
    volatile u16 *cells = (volatile u16 *)0x25e00000u;
    volatile u16 *palette = (volatile u16 *)0x25f00000u;
    unsigned i;
    for (i = 0; i < 11; i++) names[13 * 64 + 16 + i] = 0;
    for (i = 0; i < 11 * 16; i++) cells[128 * 16 + i] = 0;
    for (i = 0; i < 16; i++) palette[i] = 0;
}
#endif
volatile u8 sat_loadind_on = 1;
volatile u32 sat_loadind_frames;
static volatile u16 *last_end;
static u16 saved_link;
static int visible;  /* whether the most recently submitted frozen list contains the label */

/* Slave publishes the plot number before CLEAN_SUBMITTED. Master waits for
   the corresponding frame change before allowing the first fight tick. */
enum { NEVER_DRAWN, NEEDS_CLEAN, CLEAN_SUBMITTED };
static u32 plot_state, clean_plot;
volatile u32 sat_loadind_closing, sat_loadind_timeouts;
static unsigned release_fields;
#define LOADIND_RELEASE_LIMIT 60u

#if defined(SAT_SOUND) && defined(SAT_LOADIND_EARLY_CLEAN)
extern volatile u32 sat_loadind_audio_tail;
volatile u8 sat_loadind_early_clean = 1; /* same-image comparison switch */
#define AUDIO_TAIL() (sat_loadind_early_clean && UNCACHED(sat_loadind_audio_tail))
#else
#define AUDIO_TAIL() 0
#endif

void loadind_init(SatVdp1 *v, unsigned sprite_bank)
{
    volatile u16 *dst = (volatile u16 *)(v->vram + LOADIND_TEXTURE);
    volatile u16 *cmd = (volatile u16 *)(v->vram + LOADIND_LIST);
    unsigned i, pen;
    for (i = 0; i < sizeof(texture) - 32; i += 2)
        *dst++ = ((u16)texture[i] << 8) | texture[i + 1];
    dst = (volatile u16 *)(v->vram + LOADIND_LIST + 64);
    /* The game uses indexed sprite colour. Each sprite palette has fifteen
       visible pens (1..15). Use the unused zero entry of separate banks for
       our lookup colours without changing any game pen or sprite priority. */
    for (pen = 0; pen < 16; pen++, i += 2) {
        unsigned entry = (sprite_bank + pen) * 16;
        ((volatile u16 *)0x25f00000u)[entry] = ((u16)texture[i] << 8) | texture[i + 1];
        *dst++ = pen ? (0xe000u | entry) : 0;
    }
    for (i = 0; i < 16; i++) cmd[i] = 0;
    cmd[2] = 0x0088; /* 4bpp colour lookup, end-code disabled */
    cmd[3] = (LOADIND_LIST + 64) >> 3;
    cmd[4] = LOADIND_TEXTURE >> 3;
    cmd[5] = (11 << 8) | 8;
    cmd[6] = 248;
    cmd[7] = 200;
    cmd[16] = SAT_V1_END_CODE;
}

static void mark_clean_plot(SatVdp1 *v)
{
    if (UNCACHED(plot_state) == NEEDS_CLEAN) {
        UNCACHED(clean_plot) = UNCACHED(v->started);
        UNCACHED(plot_state) = CLEAN_SUBMITTED;
    }
}

void loadind_record(SatVdp1 *v, volatile u8 *end)
{
    /* sat_v1_plot has retired the previous list. Undo our jump before
       handing that table back to the game's command builder. */
    if (visible) {
        last_end[0] = SAT_V1_END_CODE;
        last_end[1] = saved_link;
    }
    last_end = (volatile u16 *)end;
    visible = 0;
    mark_clean_plot(v);
}

void loadind_idle(SatVdp1 *v)
{
    u32 frames = UNCACHED(sat_loadind_frames);
    int show = !UNCACHED(sat_loadind_closing) && !AUDIO_TAIL() && sat_loadind_on &&
               frames >= 60 && ((frames - 60) / 32 % 2 == 0);
    u32 previous;
    if (!last_end || show == visible || UNCACHED(v->started) != UNCACHED(v->shown)) return;
    previous = UNCACHED(plot_state);
    if (show) {
        /* Claim the plot before checking the hold again. A concurrent release
           either sees our claim or prevents the label from being submitted. */
        UNCACHED(plot_state) = NEEDS_CLEAN;
        if (UNCACHED(sat_loadind_closing) || AUDIO_TAIL() || UNCACHED(sat_loadind_frames) < 60) {
            UNCACHED(plot_state) = previous;
            return;
        }
        saved_link = last_end[1];
        last_end[1] = LOADIND_LIST >> 3;
        last_end[0] = 0x5000; /* skip this command and jump to the label */
    } else {
        last_end[0] = SAT_V1_END_CODE;
        last_end[1] = saved_link;
    }
    v->cur ^= 1;
    if (sat_v1_plot(v)) {
        visible = show;
        if (!show) mark_clean_plot(v);
    } else {
        v->cur ^= 1;
        last_end[1] = visible ? LOADIND_LIST >> 3 : saved_link;
        last_end[0] = visible ? 0x5000 : SAT_V1_END_CODE;
        UNCACHED(plot_state) = previous;
    }
}

/* Master, once per real vblank from the first field when the loader is ready.
   shown is the frame-change request. The new buffer is visible the following
   field, when since has advanced. A later clean plot also satisfies this. */
int loadind_release(SatVdp1 *v)
{
    u32 state, clean, shown;
    UNCACHED(sat_loadind_closing) = 1;
    state = UNCACHED(plot_state);
    if (state != NEVER_DRAWN) {
        clean = UNCACHED(clean_plot);
        shown = UNCACHED(v->shown);
        if (state == NEEDS_CLEAN || (s32)(shown - clean) < 0 ||
            (shown == clean && !UNCACHED(v->since))) {
            if (release_fields < LOADIND_RELEASE_LIMIT) {
                release_fields++;
                UNCACHED(sat_loadind_frames)++;
                return 0;
            }
            sat_loadind_timeouts++;
        }
    }
    UNCACHED(sat_loadind_frames) = 0;
    UNCACHED(sat_loadind_closing) = 0;
    release_fields = 0;
    return 1;
}
