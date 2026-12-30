#ifndef MVC_HOME_OPTIONS_H
#define MVC_HOME_OPTIONS_H

#include "home_bridge.h"

/* HOME-08 menu state. Keep one instance for a boot, outside gameplay.
 * Only the applied option is persistent. The storage callback owns the
 * record separately from controller settings. */
typedef struct {
    MVC_selection_state selection;
    uint16_t session;
    uint8_t applied, draft, editing;
    uint8_t storage_result;
    uint8_t blocked_axes[MVC_controls_PORTS]; /* four direction bits per port */
    uint8_t armed;
    uint8_t wait_release, pending_menu, held_start;
    uint16_t frozen_held[MVC_controls_PORTS];
    uint8_t pending_pause;
} MVC_home_options;

_Static_assert(sizeof(MVC_home_options) <= 128u, "HOME menu state budget");

/* Payload for ONE existing SAT_IRQQ slot, with no independent queue indices.
 * Use the historical SAT_PAD2 numeric layout (P1 low, P2 high) at capture.
 * Store bytes explicitly so a five-byte stride needs no unaligned word reads.
 * Presence bits 0/1 come from the same poll as the active-low pad words. */
typedef struct {
    uint8_t raw[4];
    uint8_t connected;
} MVC_home_sample;

_Static_assert(sizeof(MVC_home_sample) == 5u, "HOME sample budget");

/* Both return 1 on success. On failure the destination is unchanged.
 * Capture at (iq_h + iq_n) & 3 before incrementing iq_n. Copy the oldest
 * payload at iq_h & 3 under the same critical section as iq_cur_raw before
 * retiring that slot. Unpack exactly once at publication. Initialize input
 * policy at delivery (menu, Start and credit mode are not physical inputs).
 * Never feed both the real poll and the deferred copy into HOME-04. */
int mvc_options_capture(MVC_home_sample *slot, uint32_t raw, uint8_t connected);
int mvc_options_unpack(const MVC_home_sample *slot, mvc_controls_input *input);

/* Returns MVC_secrets_* codes. Storage errors still leave usable options.
 * Open the menu only after leaving the previous scene. Use menu edges,
 * never the raw held inputs, to change, confirm or cancel a choice. */
int mvc_options_boot(MVC_home_options *menu, const MVC_secrets_storage *storage);
int mvc_options_open(MVC_home_options *menu);
int mvc_options_choose(MVC_home_options *menu, uint8_t option);
int mvc_options_cancel(MVC_home_options *menu);
int mvc_options_commit(MVC_home_options *menu, const MVC_secrets_storage *storage);
const char *mvc_options_choice(const MVC_home_options *menu);
const char *mvc_options_status(const MVC_home_options *menu);

/* Re-enter for each mode or policy change. Supply fresh build capabilities.
 * The menu owns selection.session. Feed HOME-06 only after a successful begin.
 * With Original, a shared practice pad uses direct regular picks unless
 * USE_ARCADE is requested. Other paths retain native code selection. */
MVC_selection_status mvc_options_select(MVC_home_options *menu,
    const MVC_selection_config *build, const MVC_secrets_config *policy,
    uint8_t mode);

/* One raw sample per menu poll, including loading. Supply explicit port
 * presence, since a released pad and a missing one can both read 0xffff.
 * This call owns the poll and forces menu mode. At START pass ownership
 * to mvc_options_start_play, retaining the same HOME-04 state.
 * On RUN_ARCADE return input ownership to the original selector. */
MVC_selection_status mvc_options_poll(MVC_home_options *menu,
    mvc_controls_state *controls, const mvc_controls_input *sample,
    MVC_selection_intent *intent);

/* Once after a successful START, under the queue lock, count every older
 * admitted sample still awaiting consumption. Include a pre-polled sample
 * awaiting enqueue during forced delivery. Exclude the consumed current
 * sample. At a boundary between IRQs this count is simply iq_n (0..4).
 * Keep the FIFO intact. Later admissions never extend this prefix. */
MVC_selection_status mvc_options_start_play(MVC_home_options *menu,
    uint32_t unpublished);

/* Call once per unpacked sample in FIFO order after start_play. Withhold
 * the old menu prefix (deliver=0, no game update or menu command). Publish
 * only deliver=1 samples. A first connected reading after absence cannot
 * prove a new edge, so wait for connected neutral on that port alone.
 * Keep using this adapter during play to cover late reconnects. */
MVC_selection_status mvc_options_play_sample(MVC_home_options *menu,
    mvc_controls_state *controls, const mvc_controls_input *sample,
    mvc_controls_output *out);

/* For a pausable match use this instead of play_sample from START onward.
 * Initialize HOME-05 with mvc_pause_init(..., NULL) before draining the
 * prefix. The adapter owns held Start suppression at this boundary.
 * Use one call per FIFO delivery or paused poll, never both for one sample.
 * Rejected samples do not change the prefix, controls or pause state. */
MVC_pause_status mvc_options_pause_sample(MVC_home_options *menu,
    MVC_pause_state *pause, mvc_controls_state *controls,
    const mvc_controls_input *sample, uint8_t safe, uint8_t openers,
    MVC_pause_decision *decision, mvc_controls_output *out);

/* Deferred variant. Under the queue lock supply remaining admitted samples
 * after popping this one, plus 1 only for a forced pre-poll not yet enqueued.
 * Snapshot their sum at FREEZE and on entry to RELEASE. Later admissions
 * do not extend the prefix. Pre-freeze inputs cannot navigate. The last
 * pre-release sample may resume only when safe and physically neutral.
 * The caller must stop admitting gameplay interrupts while frozen and
 * provide each later service poll once, after any older FIFO deliveries. */
MVC_pause_status mvc_options_pause_queued(MVC_home_options *menu,
    MVC_pause_state *pause, mvc_controls_state *controls,
    const mvc_controls_input *sample, uint8_t safe, uint8_t openers,
    uint32_t queued, uint8_t prepolled,
    MVC_pause_decision *decision, mvc_controls_output *out);

/* Temporary, zero-initialized, only during a two-player rematch release.
 * After initialization succeeds, bind the release and latched score tokens
 * once under the queue lock. Count every undelivered sample including a
 * forced pre-poll not yet enqueued. Stop admitting gameplay IRQs, continue
 * service polls and drain the FIFO first. Do not refresh the old prefix. */
typedef struct {
    uint32_t score_token;
    uint16_t release_token;
    uint8_t remaining;
} MVC_rematch_guard;
_Static_assert(sizeof(MVC_rematch_guard) <= 8u, "rematch guard budget");

mvc_reset_result mvc_options_rematch_begin(MVC_rematch_guard *guard,
    const mvc_reset_session *reset, const mvc_scoring_state *score,
    uint16_t release_token, uint32_t score_token, uint32_t queued, uint8_t prepolled);

/* Own each unpacked sample exclusively. Count queued AFTER the pop. Even
 * the final old neutral cannot release. A fresh connected neutral with no
 * pending input is the barrier. OK resets history and publishes next_token.
 * Start normal play on the NEXT sample, with a fresh pause instance.
 * RESOURCES_MISSING returns to LOAD. Begin again on the new RELEASE token.
 * A late callback must use its own captured guard, never a newer one. */
mvc_reset_result mvc_options_rematch_sample(MVC_rematch_guard *guard,
    mvc_reset_session *reset, mvc_scoring_state *score, MVC_home_options *menu,
    mvc_controls_state *controls, const mvc_controls_input *sample,
    uint32_t queued, uint8_t prepolled, const mvc_reset_manifest *manifest,
    const mvc_reset_residency *residency, uint32_t *next_token);

#endif
