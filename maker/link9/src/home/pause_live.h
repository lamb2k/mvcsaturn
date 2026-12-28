#ifndef MVC_PAUSE_LIVE_H
#define MVC_PAUSE_LIVE_H
#include "home_modes.h"
#include "home_bridge.h"

/* Master only. The driver owns all service timing and the 0..4 older game
 * interrupts. Never write the queue during DRAIN. The driver drains old
 * entries as usual and supplies safe only at a quiet task boundary. */
enum mvc_live_result {
    MVC_LIVE_ERROR, MVC_LIVE_PLAY, MVC_LIVE_DRAIN, MVC_LIVE_HOLD, MVC_LIVE_DRAW
};

typedef struct {
    MVC_home_classic pad;
    MVC_home_pause_gate gate;
    MVC_pause_state state;
    MVC_pause_moves_view moves;
    MVC_pause_text text;
    /* The command tables are immutable. Snapshot the owner's lookup key. */
    uint8_t key[14];
    uint8_t clean, wait, plotted, timeouts;
    uint32_t request;  /* nonzero until an actual plot is bound */
} MVC_pause_live;

typedef struct {
    uint32_t raw;            /* poll_finish, P1 low */
    uint32_t started, shown; /* VDP1 serials after vblank service */
    uint32_t since; /* fields since most recent FBCR change */
    uint8_t connected, openers;
    uint8_t older;           /* pending game IRQ count before this poll */
    uint8_t safe;            /* caller verifies actual boundary, no loader or IRQ */
} MVC_live_sample;

int mvc_live_init(MVC_pause_live *live, const uint16_t held[2]);
/* Master: called once per fresh response, never on a busy or stale reply.
 * Use out only for PLAY. DRAW publishes live->text and live->request to
 * the slave once, using the driver's uncached handshake. Page data is
 * immutable until mvc_live_ack. While paused, prohibit independent loader
 * blink plots. If clean is set, rebuild only the native list and its END.
 * Even on abort, the slave must relinquish ownership before ack. No options, practice or rematch yet. */
enum mvc_live_result mvc_live_poll(MVC_pause_live *live, const MVC_live_sample *s,
                                    const MVC_pause_moves_request *context, uint16_t out[2]);

/* Serialized on master before poll. A failed plot can be retried on a
 * rebuilt native list. After 60 fresh polls without a picture, abandon the page when the slave\n * returns ownership. An unrenderable page must release without taking
 * another command. No game samples queued during the pause. */
enum mvc_plot_result { MVC_PLOT_RETRY, MVC_PLOT_OK, MVC_PLOT_REFUSED };
enum mvc_live_result mvc_live_ack(MVC_pause_live *live, uint32_t generation,
                                   enum mvc_plot_result result, uint32_t started);

/* Slave only. At native END, after ownership checks. Caller still has to
 * register the returned END with the loader and plot the bank. The bank
 * pointer is table-local. The palette pointer starts at bank 95. */
int mvc_live_draw(volatile uint16_t *bank, uint32_t bytes, uint32_t base, uint32_t count,
                  uint32_t flags, uint32_t *memo, volatile uint16_t *palette,
                  const MVC_pause_mono *font, const MVC_pause_text *text,
                  MVC_mode_pause_spans *patch);
#endif
