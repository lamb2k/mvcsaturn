/* HOME-02. Check a stopped take at the last parked boundary before Play Once.
 * Only the measured two-human, period-six path. Keep the original input
 * queue, slot, gameplay and setup checks. Never wait for a match while parked.
 * Discard this record with its slot on exit, replacement or changed settings. */
#ifndef MVC_TAKE_CLOCK_H
#define MVC_TAKE_CLOCK_H
#include "return_slot.h"

typedef struct {
    uint32_t serial;
    uint16_t updates, deliveries, active, timer, seed, speed;
} mvc_take_clock;
_Static_assert(sizeof(mvc_take_clock) == 16, "take timing outside the slot");

/* Supply the 11ef2 counters, first P1 read's post-decode counter, and
 * FF4118/FF411E from the last completed 604607c visit. Other values come
 * from the parked game immediately before routing. Require a single opening,
 * no counter wrap within this observation and an empty input queue. */
static inline int mvc_take_measure(mvc_take_clock *out, uint32_t serial,
    unsigned initial_tick, unsigned initial_irq, unsigned first_read,
    unsigned tick, unsigned irq, unsigned timer, unsigned seed, unsigned speed,
    unsigned extra, unsigned queued)
{
    if (!out) return 0;
    *out = (mvc_take_clock){0};
    if (!serial || queued || tick > UINT16_MAX || tick <= initial_tick ||
        irq > UINT16_MAX || first_read <= initial_irq || first_read > irq ||
        !timer || timer > 0x9928u || seed >= 0x8000u ||
        speed < 0x600u || speed > 0x606u || extra > UINT16_MAX ||
        (extra >> 8) != (speed == 0x606u ? 255u : 0u)) return 0;
    *out = (mvc_take_clock){serial, (uint16_t)(tick - initial_tick),
        (uint16_t)(irq - initial_irq), (uint16_t)(irq - first_read),
        (uint16_t)timer, (uint16_t)seed, (uint16_t)speed};
    return 1;
}

/* Call after mvc_take_open and before changing routes. A failed timing
 * check revokes eligibility even when the stored count and setup match.
 * Success does not consume the take or establish whole-fight determinism. */
static inline int mvc_take_release_ok(mvc_take *take,
    const mvc_take_clock *record, const mvc_take_clock *play,
    uint32_t serial, unsigned owner, unsigned schema, unsigned side, unsigned count)
{
    if (!take) return 0;
    if (record && play && mvc_take_ready(take, serial, owner, schema, side, count) &&
        record->serial == take->serial && play->serial == serial &&
        record->updates == play->updates && record->deliveries == play->deliveries &&
        record->active == play->active && record->timer == play->timer &&
        record->seed == play->seed && record->speed == play->speed) return 1;
    *take = (mvc_take){0};
    return 0;
}
#endif
