#ifndef MVC_HOME_BRIDGE_H
#define MVC_HOME_BRIDGE_H
#include "home_controls.h"
#include "home_pause.h"
#include "home_reset.h"
#include "home_scoring.h"
#include "home_secrets.h"
#include "home_selection.h"
#include "home_training.h"

/* HOST adapters. No direct pad, storage, scheduler or game memory access. */
/* One fresh peripheral INTBACK response, copied from OREG(0) onward with
 * register stride removed. Pass the exact payload length, not the capacity.
 * Only two direct ports (F0 absent or F1 02 high low) are supported.
 * Decode before a forced drain, then pass both outputs to mvc_options_capture
 * together. On busy, continuation or malformed input neither output changes.
 * Do not enqueue stale data or synthesize a release on failure. */
int mvc_home_smpc_decode(uint8_t sf, uint8_t sr, const uint8_t *oreg,
                         size_t length, uint32_t *raw, uint8_t *connected);

/* Fresh poll ownership. The decoder above checks a payload, not its age.
 * Live input must come through finish. Keep one zero-initialized instance
 * for the boot, owned by the only code that writes SMPC commands. Serialize
 * all calls. Never clear it later, that would drop a held pad.
 *
 * Once per vblank, under the SMPC lock:
 * 1. Read SF. If idle copy SR and OREG(0..7) before any SMPC write.
 *    length = 0, then twice: length += oreg[length] == 0xf1 ? 4 : 1.
 * 2. If a token is outstanding call finish. Pass raw and connected to
 *    mvc_options_capture only on OK. Otherwise queue nothing.
 * 3. On BUSY write nothing and retry the same token next vblank.
 * 4. With SF idle and SR & 0x20, break with IREG0 = 0x40, SF = 1. Do not
 *    call begin for a break. Poll again on a later vblank.
 * 5. Otherwise call begin. Only on a nonzero token write IREG0 = 0,
 *    IREG1 = 0x0a, IREG2 = 0xf0, SF = 1, then COMREG = 0x10.
 * Before a break or any other SMPC command interrupts an outstanding
 * INTBACK, cancel its token. begin still waits for SF to go idle.
 *
 * A port counts as connected from its first neutral reading after boot or
 * reconnect. Until then it reads FFFF and absent, so a held Start makes no
 * edge. The other port is unaffected. The mask is the one to queue. */
typedef struct {
    uint32_t token;
    uint8_t owner; /* 0 when nothing is pending */
    uint8_t ready; /* physical ports seen neutral since connecting */
} MVC_home_poll;
_Static_assert(sizeof(MVC_home_poll) <= 8u, "poll owner budget");

typedef enum {
    MVC_HOME_POLL_OK,       /* published once, ownership ended */
    MVC_HOME_POLL_BUSY,     /* SF set, still pending */
    MVC_HOME_POLL_STALE,    /* not this owner's pending token, nothing changed */
    MVC_HOME_POLL_REJECTED, /* bad SR or payload, ownership ended */
    MVC_HOME_POLL_ARGUMENT  /* null pointer, nothing changed */
} MVC_home_poll_result;

/* owner is any nonzero caller ID. Returns a nonzero token, or 0 if a poll is
 * pending, SF is busy or an argument is invalid. */
uint32_t mvc_home_poll_begin(MVC_home_poll *poll, uint8_t owner, uint8_t sf);
/* Returns 1 only if this exact poll was pending. Its reply is then stale. */
int mvc_home_poll_cancel(MVC_home_poll *poll, uint8_t owner, uint32_t token);
/* raw and connected change only on OK. */
MVC_home_poll_result mvc_home_poll_finish(MVC_home_poll *poll, uint8_t owner,
    uint32_t token, uint8_t sf, uint8_t sr, const uint8_t *oreg, size_t length,
    uint32_t *raw, uint8_t *connected);
int mvc_home_roster(uint32_t roster_bits, uint32_t *selection_bits);
/* Use a fresh build mask at each selection. USE_ARCADE requests original
 * codes unless the effective option offers qualified direct choices.
 * With USE_ARCADE clear, Original gives a regular-only direct grid. */
MVC_selection_status mvc_home_select_begin(
    MVC_selection_state *state, const MVC_selection_config *build,
    const MVC_secrets_config *policy, uint8_t option, uint8_t mode,
    const MVC_selection_setup *previous, uint16_t *dropped);
/* Apply the loaded selection to a valid, fresh mode setup. Keys 1..4
 * carry the four confirmation buttons in team order. Existing keys must
 * be higher. Unknown buttons need native observation before reset.
 * If VS may reorder two copies of one fighter with different buttons,
 * the final order is ambiguous. Reject the reset until it is known.
 * Failure leaves the caller's setup unchanged. */
mvc_reset_result mvc_home_selected_setup(const MVC_selection_state *state,
    uint32_t token, mvc_reset_setup *setup);
/* Explicit Change Team handoff, SELECT_TEAM only. Retain reset_token from
 * INTENT_SELECT_TEAM and selection_token from this selection's START.
 * selection_session is the ID the live offer expects, see below.
 * fresh is a new mode setup without keys 1..4, never the session's own
 * setup. Build it after START: health, partner uses and positions belong to
 * the loaded picks, every other setting to the previous match. eligible sees
 * the finished candidate and must check those pick values. They cannot be
 * derived here. Only OK changes the session. fresh and selection never change.
 *
 * Begin the selection with the previous seed and stage, or submit refuses
 * with SCOPE. A previous match without keys 1..4 is also SCOPE.
 *
 * A zero or different selection_session is STALE before eligible runs, so an
 * older STARTED copy with its own token is refused. Neither state records
 * which offer opened a selection. The adapter must:
 * - begin after entering SELECT_TEAM, in the same selection object, with a
 *   unique nonzero config.session,
 * - once begin succeeds, bind that ID to the active reset token in its own
 *   record of the offer. A later begin in the same offer replaces it,
 * - pass the ID from that record on completion. Never take it from the
 *   callback, its token or selection->config, which would always match,
 * - on cancel or exit revoke the ID by setting the record to zero,
 * - retire all callbacks and copies before either 16-bit counter reuses a
 *   value. Session IDs and reset tokens count separately and need not match. */
mvc_reset_result mvc_home_change_team(mvc_reset_session *reset, uint16_t reset_token,
    const MVC_selection_state *selection, uint16_t selection_session,
    uint32_t selection_token, const mvc_reset_setup *fresh,
    mvc_reset_eligible_fn eligible, void *context);
/* Bindings are indexed by physical port, even with swapped routing. */
int mvc_home_prompts(const mvc_controls_settings *settings, uint8_t port,
                     uint8_t credit_play, MVC_pause_bindings *out);
/* One side's fighters, read by the caller in host endian at one safe boundary.
 * Arrays are in slot order: 0 = P1 first ff3000, 1 = P2 first ff3400,
 * 2 = P1 second ff3800, 3 = P2 second ff3c00. Addresses are 24-bit, with a top
 * byte of 00 or ff (sign extended). */
typedef struct {
    uint32_t point, waiting; /* this side's on-point and waiting pointers */
    uint8_t actor_id[4];     /* real IDs, hidden ones included */
    uint8_t variant[4], form[4]; /* catalog keys, 0 = base */
    uint8_t facing[4];       /* MVC_pause_facing */
    uint8_t known;           /* bit per slot: its variant, form and facing were
                              * established, zeros included. Never assume it. */
} MVC_home_point_snapshot;
_Static_assert(sizeof(MVC_home_point_snapshot) <= 28u, "point snapshot budget");

/* side is the stable team, 0 or 1, never the pad. Writes that side's point and
 * facing, for the same index of a moves request, only on OK. ERR_CONTEXT means
 * the pointers are not exactly this side's two slots, or the point slot has an
 * unsupported ID or unknown context. The waiting slot's data is not judged.
 * On any error pass no live request to render. An old one still matches the
 * old view. */
MVC_pause_status mvc_home_point(uint8_t side, const MVC_home_point_snapshot *snapshot,
    MVC_pause_point *point, uint8_t *facing);
/* mvc_home_point straight from work RAM. ram is all 64 KiB in guest (big
 * endian) byte order, offset 0 = ff0000, frozen at a safe boundary for the call.
 * Any alignment. Only the mode word, this side's two pointers and the four
 * actor IDs are read, and the pointers are compared, never followed.
 *
 * captured holds the caller's keys in slot order: the actor_id seen when that
 * slot's variant, form and facing were established, and the known bits. Its
 * point and waiting are ignored. A slot whose ID in RAM is no longer the
 * captured one counts as unknown. As above only the point slot decides.
 *
 * The ID cannot reveal a new form, variant or facing, or the same fighter in a
 * later match. Refresh all three before each call, and clear known whenever a
 * fight starts or a key stops being certain. Never set it for unread zeros.
 *
 * ERR_ARGUMENT: null, bad side, size below 64 KiB or bad facing. ERR_STATE: the
 * game is not in a fight. ERR_CONTEXT: pointers, ID or keys as above. Outputs
 * change only on OK. */
MVC_pause_status mvc_home_point_ram(uint8_t side, const uint8_t *ram, size_t size,
    const MVC_home_point_snapshot *captured, MVC_pause_point *point, uint8_t *facing);
/* On LOAD_MOVES supply the current point and facing by logical side.
 * The catalog and shared rows must outlive the view. Bindings and profile
 * come from the physical owner, not the supplied snapshot. Discard the
 * view on closing the list or changing any of its inputs. */
MVC_pause_status mvc_home_moves_open(MVC_pause_state *pause,
    const mvc_controls_state *controls, const MVC_pause_moves_request *snapshot,
    MVC_pause_moves_view *view);
/* Refresh logical point and facing, plus current physical bindings, on each render. */
MVC_pause_status mvc_home_moves_render(const MVC_pause_state *pause,
    const mvc_controls_state *controls, const MVC_pause_moves_view *view,
    const MVC_pause_moves_request *live, MVC_pause_text *text);
/* Match-local adapter. Initialize pause with held physical menu words at
 * gameplay entry. Pass each admitted play sample or paused poll once,
 * including the first game update. The caller owns safe-boundary and
 * hotplug checks, with stable routing across pause. Openers and owner
 * use physical ports. Game words and edges use routed sides. HOME-05
 * owns Start, including unclaimed_start. Publish only game->deliver. */
MVC_pause_status mvc_home_pause_step(MVC_pause_state *pause,
    mvc_controls_state *controls, const mvc_controls_input *sample,
    uint8_t safe, uint8_t openers, MVC_pause_decision *decision,
    mvc_controls_output *game);
/* Optional after a successful pause step (including the queued adapter),
 * before changing routes or publishing. Use the same controls, decision
 * and game result. Eligible bits are logical sides, explicitly zero for
 * no joining. Consume all physical claims once, even ineligible ones.
 * Return the newly pulsed sides. A repeat returns zero and leaves the
 * first result intact. Publish game only once via mvc_controls_to_cps2.
 * As with pause_step, the caller must suppress held Start on hotplug. */
uint8_t mvc_home_join(const mvc_controls_state *controls, uint8_t eligible,
    MVC_pause_decision *decision, mvc_controls_output *game);
int mvc_home_navigation(uint8_t reset_action, uint8_t *scoring_action);

/* Holds paused input until the page it acts on is on screen. Zero one instance
 * at boot and keep it. The caller owns the plots, both VDP1 serials, the queue
 * lock, the freeze and all routing. The gate only says whether a sample may
 * reach the pause poll. It never changes one and never sees game history.
 *
 * Use it from FREEZE until GAME. Serialize all calls.
 * 1. On FREEZE, and after any poll or training change that alters the drawn text
 *    (screen, highlight, move page, Practice row or status), open the new move
 *    list if any. Then call request with the current v->started, before the next
 *    sample. Every page but RELEASE needs this, HANDOFF refusals included.
 * 2. Build and plot. Only if sat_v1_plot returned 1, read v->started and call
 *    bind. On 0 call nothing, samples stay held. Retry under the same generation.
 * 3. Once per field call shown with the generation from step 1 and the current
 *    v->shown. A loader blink has a later serial and counts. Under the queue lock
 *    count samples not yet passed to sample, plus a forced pre-poll (0..5).
 * 4. Pop each sample once and call sample. On 1 give that same sample to the
 *    pause poll. On 0 drop it for the pause, with no neutral in its place. Pad
 *    service goes on, and an active practice_release still gets every sample.
 * 5. On entering RELEASE call leave instead of request, with the same count as
 *    in step 3. RELEASE takes no commands, so its text needs no acknowledgement
 *    and a failed plot cannot block Resume. The gate closes itself.
 * The gate owns the old queue. Pass queued = 0 and prepolled = 0 to
 * mvc_options_pause_queued and deferred = 0 to the practice pause calls, or they
 * would also discard fresh samples.
 *
 * A page that cannot be drawn at all (a refused table build) never takes input.
 * Either request a replacement, or give the pause up:
 * - call leave and keep the game frozen,
 * - call sample with the real safe flag until it returns 1,
 * - then mvc_pause_init the pause with held = NULL, unfreeze, and give it that
 *   same neutral sample. It is delivered as the first game input. There is no
 *   INTENT_RESUME on this path.
 * When navigation retires the pause in HANDOFF, stop calling the gate. The next
 * request replaces whatever is left. Late bind and shown calls are refused.
 * Zero the gate again only if the VDP1 serials restart, after retiring every
 * callback that still holds a generation. */
typedef struct {
    uint32_t generation; /* of the last request, never 0 after the first */
    uint32_t serial;     /* started at request, then the bound plot */
    uint8_t phase, remaining, connected;
} MVC_home_pause_gate;
_Static_assert(sizeof(MVC_home_pause_gate) <= 12u, "pause gate budget");

/* Returns the new nonzero generation, replacing any earlier page. 0 on error. */
uint32_t mvc_home_pause_gate_request(MVC_home_pause_gate *gate, uint32_t started);
/* The next three return 1, or 0 with nothing changed. bind takes one plot per
 * request, strictly newer than its started. Serials compare modulo 2^32, so
 * zero is an ordinary value. */
int mvc_home_pause_gate_bind(MVC_home_pause_gate *gate, uint32_t generation,
    uint32_t serial);
int mvc_home_pause_gate_shown(MVC_home_pause_gate *gate, uint32_t generation,
    uint32_t shown, uint32_t unpublished);
/* Once per RELEASE or abandoned page. Refused if closed or already leaving. */
int mvc_home_pause_gate_leave(MVC_home_pause_gate *gate, uint32_t unpublished);
/* 1 = pass this sample on, 0 = hold it. After the old queue, the first sample
 * with every connected pad released opens the gate and is passed itself, so
 * HOME-05 forgets the old buttons. A pad that returns with a button down closes
 * it until the next such sample. No pads at all never opens it.
 * safe only matters after leave. Pass 1 on RELEASE, where HOME-05 checks safety.
 * A closed gate passes everything. Invalid arguments hold and change nothing. */
int mvc_home_pause_gate_sample(MVC_home_pause_gate *gate,
    const mvc_controls_input *sample, uint8_t safe);

typedef enum {
    MVC_HOME_PAUSE_ERROR,     /* refused, gate and pause unchanged */
    MVC_HOME_PAUSE_GATED,     /* old or held sample dropped, pause unchanged */
    MVC_HOME_PAUSE_CONSUMED,  /* HOME-05 took it, run no game update */
    MVC_HOME_PAUSE_DELIVERED  /* run one update with decision->game */
} MVC_home_pause_result;

/* gate_sample and mvc_pause_poll in one call, for a game without HOME-04
 * routing or options. (mvc_home_pause_step is the routed form.) Call once per
 * published poll in FIFO order, in play and in pause. Never repeat a sample.
 * raw and connected come from mvc_home_poll_finish. game holds the two logical
 * MVC_PAUSE_GAME words, always in the same order, outside decision. Convert
 * native kick bits first. safe is 0 or 1 and always the real boundary.
 *
 * Publish decision->game only on DELIVERED, and advance any edge history from
 * those words alone. While a pause waits for a safe boundary they repeat the last
 * approved words, not this sample's. unclaimed_start is by port, for one update.
 * On GATED and ERROR decision withholds and reports the current screen.
 *
 * The caller still follows the gate steps above. CONSUMED with a FREEZE or any
 * changed page needs request, or leave on RELEASE, before the next sample. ERROR
 * reports a menu without a request, and a RELEASE or GAME screen whose gate was
 * requested but never told to leave. Changes between two menu pages cannot be
 * detected here. After HANDOFF stop calling until the pause is replaced.
 * To give up a page that cannot be drawn, call leave, then mvc_pause_init with
 * held = NULL, and stay frozen until this returns DELIVERED. */
MVC_home_pause_result mvc_home_pause_gated_step(MVC_home_pause_gate *gate,
    MVC_pause_state *pause, uint32_t raw, uint8_t connected, const uint16_t game[2],
    uint8_t safe, uint8_t openers, MVC_pause_decision *decision);

/* Fixed Classic pads, XYZ punches and ABC kicks as in saturn/rt/pad.c, for a
 * game that still takes one active-low Saturn word per interrupt.
 * game: the MVC_PAUSE_GAME word of one raw pad word. Start, L, R and bits 0..2
 * have no place in it. raw: the inverse, with all of those released. Bits
 * outside MVC_PAUSE_GAME_MASK are ignored. */
uint16_t mvc_home_classic_game(uint16_t raw);
uint16_t mvc_home_classic_raw(uint16_t game);

/* Start, L, R and bits 0..2 that were down while a pause was pending, by port.
 * Caller-owned. Zero it whenever the pause is initialized. */
typedef struct {
    uint16_t blocked[2];
} MVC_home_classic;
_Static_assert(sizeof(MVC_home_classic) == 4u, "classic state budget");

/* gated_step for those pads, with the same arguments, results and duties. Only
 * DELIVERED writes out, one word per physical port, ready for map_pad. A caller
 * with one pad passes 0xffff and absent for port 2 and uses out[0] only. On any
 * other result out and classic are unchanged. Publish nothing and run no update.
 *
 * In play out is the sample itself, and neutral for an absent port. While a pause
 * is pending it is the last approved directions and attacks alone, even if the
 * pad is unplugged. If that pause is dropped, a Start or coin still down stays
 * hidden until let go, so the game never sees a late or second press.
 * The Resume sample is neutral in every bit. */
MVC_home_pause_result mvc_home_classic_step(MVC_home_classic *classic,
    MVC_home_pause_gate *gate, MVC_pause_state *pause, uint32_t raw, uint8_t connected,
    uint8_t safe, uint8_t openers, MVC_pause_decision *decision, uint16_t out[2]);

/* Versus only. Serialize both transitions with verdict callbacks. Capture
 * setup and both match IDs at match start. Pass the one-shot pause decision
 * before teardown. A refused confirmed request returns to the pause menu.
 * On success retire the terminal pause instance and follow HOME-03 intents. */
mvc_reset_result mvc_home_restart(MVC_pause_state *pause, MVC_pause_decision *decision,
    mvc_reset_session *reset, mvc_scoring_state *score,
    const mvc_reset_setup *captured, uint32_t serial, uint32_t score_token);
/* Supply the current HOLD_FOR_RELEASE token and the abandoned score token.
 * Only OK publishes a new score token. RESOURCES_MISSING returns to LOAD.
 * Retain the original token on each outstanding callback. */
mvc_reset_result mvc_home_restart_release(mvc_reset_session *reset,
    mvc_scoring_state *score, uint16_t release_token, uint32_t score_token,
    const uint16_t held[2], uint32_t deferred, const mvc_reset_manifest *manifest,
    const mvc_reset_residency *residency, uint32_t *next_token);

/* Borrowed only while the post-match menu is active. Owner fields are
 * physical port masks. A command belongs to exactly one screen. */
typedef struct {
    uint8_t wait_release, remaining, armed, screen;
    uint8_t command, owner, reset_owner;
} MVC_home_offer_input;
_Static_assert(sizeof(MVC_home_offer_input) <= 8u, "offer input budget");

/* Serialized versus verdict. On OK retire the match's pause instance and
 * retain input until leaving OFFER. Only publish result->intents on OK.
 * Fighter KOs return WAITING. */
mvc_reset_result mvc_home_verdict(mvc_reset_session *reset, mvc_scoring_state *score,
    uint32_t serial, uint32_t score_token, uint8_t event, uint8_t winner,
    const uint16_t held[2], MVC_home_offer_input *input, mvc_scoring_result *result);

enum {
    MVC_HOME_VOTE, MVC_HOME_CONTINUE, MVC_HOME_NEW_SET,
    MVC_HOME_RESET_SCORE, MVC_HOME_CONFIRM_RESET, MVC_HOME_CANCEL_RESET
};
/* Feed normal HOME-03 votes only via VOTE. Terminal result actions are
 * one-shot menu choices supplied on release after both pads and queue
 * drain. deferred counts old-screen inputs including the current stale
 * sample and any forced pre-poll. A fresh neutral sample rearms voting.
 * Never reuse a confirming press as a rematch vote. */
mvc_reset_result mvc_home_offer(mvc_reset_session *reset, mvc_scoring_state *score,
    uint32_t serial, uint32_t score_token, uint8_t action,
    const uint16_t held[2], uint32_t deferred, MVC_home_offer_input *input,
    mvc_scoring_result *result);
/* Physical input path instead of supplying explicit actions to offer.
 * Begin once under the queue lock on verdict OK. Then unpack each FIFO
 * sample once and deliver it here only. Count remaining slots after pop
 * plus a forced pre-poll not yet queued. Snapshot only on screen changes.
 * A continues, then A starts a set or B requests Reset. A fresh A from
 * the requester confirms. Either B cancels. Commit on neutral release.
 * The open set uses both HOME-03 voters, independently by physical port. */
mvc_reset_result mvc_home_offer_begin(MVC_home_offer_input *input,
    uint32_t queued, uint8_t prepolled);
mvc_reset_result mvc_home_offer_sample(mvc_reset_session *reset, mvc_scoring_state *score,
    uint32_t serial, uint32_t score_token, const mvc_controls_input *sample,
    uint32_t queued, uint8_t prepolled, MVC_home_offer_input *input,
    mvc_scoring_result *result);
mvc_reset_result mvc_home_rematch_release(mvc_reset_session *reset,
    mvc_scoring_state *score, uint16_t release_token, uint32_t score_token,
    const uint16_t held[2], uint32_t deferred, const mvc_reset_manifest *manifest,
    const mvc_reset_residency *residency, uint32_t *next_token);

/* Initial point first, base forms only. settings_id must identify every
 * additional setting including the reset settings vector. */
int mvc_home_practice(const mvc_reset_setup *setup, uint32_t content_id,
                      uint32_t settings_id, const uint16_t versions[2],
                      mvc_training_setup *out);

/* Practice only. Initialize once per configured owner. Map the owner's
 * physical port exclusively to training.player and unmap the peer.
 * Neither team accepts CPU input. Keep bindings and routes fixed through
 * a restore. The caller owns setup identity, teardown and initialization. */
typedef struct {
    uint32_t training;
    mvc_training_sample live; /* guarded retry: held is the interrupted epoch */
    uint16_t release;
    uint8_t owner, player, pending, remaining, continuing, disconnected;
} MVC_practice_step;
_Static_assert(sizeof(MVC_practice_step) <= 16u, "practice retry budget");

mvc_training_status mvc_home_practice_bind(MVC_practice_step *step,
    const mvc_training *t, const mvc_controls_state *controls, uint8_t owner);
/* Bind each new RELEASE under the queue lock. Count all old samples plus
 * the forced pre-poll. Stop admitting gameplay and service that FIFO first.
 * A new manual intent supersedes an automatic retry. Serialize callbacks
 * and pass their original pair of tokens, including after a resource miss.
 * Both calls check shared setup fields. The caller still owns settings_id
 * and profile versions, which have no independent equivalent in reset.
 *
 * After a failed automatic restore call mvc_training_retry_restore (the practice
 * menu does this on RETRY RESTORE), then begin with the new training token, even if the reset release token is unchanged.
 * Recount the queue. No gameplay poll is needed in between, and one that does
 * happen changes nothing. This needs a sample held by the delivery guard and
 * its original epoch, otherwise STALE. If Stop overtook a full-slot restore,
 * begin admits the restore but the sample stays dropped, so call
 * delivery_begin after release. Steps using practice_input and practice_retry
 * cannot prove a changed token. There begin stays STALE, so call Stop while
 * BLOCKED instead of retry_restore. One step belongs to one training object. */
mvc_reset_result mvc_home_practice_begin(MVC_practice_step *step, const mvc_training *t,
    const mvc_reset_session *reset, uint32_t training, uint16_t release,
    uint32_t queued, uint8_t prepolled);
/* Supply the same routed controls as bind and one unfiltered service
 * sample per delivery. The adapter alone steps HOME-04 on a successful
 * manual release, using the connected owner's fresh neutral. That step
 * updates history only. Do not publish it or pass it to HOME-02.
 * Automatic loop and full-slot restores keep the interrupted history.
 * Retry their pending gameplay sample exactly once after release. */
mvc_reset_result mvc_home_practice_release(MVC_practice_step *step, mvc_training *t,
    mvc_reset_session *reset, uint32_t training, uint16_t release,
    mvc_controls_state *controls, const mvc_controls_input *service,
    uint32_t queued, uint8_t prepolled,
    const mvc_reset_manifest *manifest, const mvc_reset_residency *resident);
/* One accepted game input at a time. On automatic WAIT retain the same
 * update and call retry with the interrupted token after release. Never
 * step the pad again for it. Publish both sides once on OK and deliver. */
mvc_training_status mvc_home_practice_input(MVC_practice_step *step, mvc_training *t,
    mvc_controls_state *controls, const mvc_controls_input *in,
    uint8_t consumed, mvc_training_output *out);
/* Pausable alternative for RELEASE and consuming GAME/PENDING samples.
 * Keep the original pause through Practice Settings and the restore.
 * Bind token to the requested training intent. While restoring, deliver
 * all service samples exclusively to practice_release. Its successful
 * neutral is never reused. On RELEASE, deferred includes a current stale
 * copy plus every outstanding input including a forced pre-poll. Only a
 * fresh safe neutral approved for consumption supplies the Resume tick.
 * For subsequent game ticks call once per consumed sample. Route other
 * screens through their own poll. Publish only out->deliver. On automatic
 * WAIT use practice_retry as above, never map an approved sample twice. */
mvc_training_status mvc_home_practice_pause_input(MVC_practice_step *step,
    mvc_training *t, uint32_t token, MVC_pause_state *pause, mvc_controls_state *controls,
    const mvc_controls_input *in, uint8_t safe, uint8_t consumed, uint32_t deferred,
    MVC_pause_decision *decision, mvc_training_output *out);
mvc_training_status mvc_home_practice_retry(MVC_practice_step *step, mvc_training *t,
    uint32_t token, mvc_training_output *out);

/* Exactly-once forms of the three calls above, for the game adapter. Use
 * only these in a session. Keep one mvc_training_delivery, zeroed with
 * mvc_training_init. It owns the interrupted sample. The step only marks
 * that a retry is due, and practice_retry refuses such a step.
 *
 * Runtime hook, at the one place the game takes its input words:
 * 1. Keep a serial of the next consumption. Never derive it from a frame
 *    count, a displayed field or a poll count.
 * 2. After practice_release returns OK for configure, record, stop or play
 *    (or a stop that overtook a full slot), call delivery_begin with that
 *    serial. Never after an automatic restore. It refuses with ERR_STATE.
 * 3. When the game is about to consume, pass the serial and consumed = 1.
 *    On OK with out->deliver replace both sides' words, CPU included, let
 *    the game take them once, then add one to the serial.
 * 4. EVENT_REPEAT means this serial was already delivered. Leave the words.
 * 5. Any other result holds the update and keeps the serial. Never fall
 *    through to CPU or raw pad words.
 * 6. On polls where the game takes no input (hitstop, Hyper freeze, skipped
 *    update) pass consumed = 0. Keep the last published words in place and
 *    keep CPU input masked on both sides.
 * 7. On WAIT service the restore, then call again with the same serial. The
 *    pad passed then is ignored, so one press cannot count twice. If that
 *    restore fails, see practice_begin. The serial stays the same.
 * A repeated, stale or skipped serial returns before controls or pause move. */
mvc_training_status mvc_home_practice_delivery_begin(MVC_practice_step *step,
    const mvc_training *t, mvc_training_delivery *delivery,
    mvc_controls_state *controls, uint32_t next_consumption);
mvc_training_status mvc_home_practice_deliver(MVC_practice_step *step, mvc_training *t,
    mvc_training_delivery *delivery, mvc_controls_state *controls,
    const mvc_controls_input *in, uint32_t consumption, uint8_t consumed,
    mvc_training_output *out);
/* token is the current training token, also when retrying after WAIT. Act on
 * decision->intent even with WAIT. A Resume can land on the loop boundary,
 * and its neutral is then delivered by the retry.
 * If an automatic restore ends with a menu screen or HANDOFF still up, or with
 * another pause owner, the due serial gives ERR_STATE and stays pending. Keep
 * polling the menu. Once Resume reaches RELEASE the same serial delivers the
 * interrupted sample once, and the next one the Resume neutral. practice_deliver
 * and practice_retry cannot see the pause, so never call them while it is up. */
mvc_training_status mvc_home_practice_pause_deliver(MVC_practice_step *step,
    mvc_training *t, mvc_training_delivery *delivery, uint32_t token,
    MVC_pause_state *pause, mvc_controls_state *controls,
    const mvc_controls_input *in, uint32_t consumption, uint8_t safe,
    uint8_t consumed, uint32_t deferred,
    MVC_pause_decision *decision, mvc_training_output *out);

/* Classic fighter words <-> HOME-02 samples, where the fighter code takes its
 * input. Active high: directions 0..3 and punches 4..6 as in the logical word,
 * kicks in bits 8..10 instead of 7..9. Bit 7 and 11..15 are never valid.
 *
 * These are pure conversions. They do not read raw arcade ports or pads, decide
 * when the game consumes input, write game memory or hardware, or keep the CPU
 * out. The hook owns all of that, including which side is which player.
 * pressed is carried as given. It may hold a tap that is absent from held. */
#define MVC_HOME_FIGHTER_MASK 0x077fu
typedef struct {
    uint16_t held, pressed;
} MVC_home_fighter;

/* Returns 1 and the logical sample, or 0 with sample unchanged on any bit
 * outside the mask. Never mask the words first to make them pass. For hooks
 * that call mvc_training_deliver themselves. practice_deliver maps pads. */
int mvc_home_fighter_import(MVC_home_fighter words, mvc_training_sample *sample);
/* Call with the status and output of one mvc_training_deliver, practice_deliver
 * or practice_pause_deliver call. fighter is indexed by stable side 0 and 1,
 * like out->player, never by port. Returns 1 with both sides replaced, or 0
 * with neither changed. 0 covers every status but OK, deliver other than 1, a
 * repeat, unknown or conflicting events, and a bad index or sample on either
 * side. On 0 publish nothing, neither raw nor CPU words. A repeat keeps the
 * words already taken. Anything else holds the update at the same serial.
 * This cannot recognize a saved copy of an older OK output. Convert each
 * output once, right after its call, and publish both sides together. */
int mvc_home_fighter_export(mvc_training_status status, const mvc_training_output *out,
                            MVC_home_fighter fighter[2]);

/* Last paired publication. One per delivery guard. Zero it with the guard and
 * at no other time. Read only outside the bridge. */
typedef struct {
    uint32_t consumption;
    uint16_t epoch; /* zero: nothing published yet */
} MVC_home_publication;
_Static_assert(sizeof(MVC_home_publication) <= 8u, "publication state budget");

/* fighter_export for a guarded delivery, once per consumption. Use it instead
 * of fighter_export, right after the deliver call it reports:
 * - d is that call's guard, after the call. status and out are its results.
 * - consumption is the serial passed to that call, before adding one.
 * - epoch is the training object's current epoch, read now. Never copy it from
 *   the guard, that would always match.
 * - ready has bit 0 and 1 for stable sides 0 and 1. Set a bit only once that
 *   side can take its words now and every CPU writer to them is shut out until
 *   the game has. Only exactly 3 is accepted.
 * Returns 1 with both sides replaced, or 0 with fighter and last unchanged. 0
 * covers everything fighter_export refuses, an unbound guard or other epoch, an
 * interrupted sample still due, any serial but the one just delivered, and one
 * already published.
 *
 * Within an epoch publications must be consecutive. If only ready was missing,
 * hold the update and call again with the same output and serial before the next
 * deliver. A delivery that was never published leaves a gap. Every later one is
 * then refused until a manual restore and delivery_begin start a new epoch. A
 * gap before the first publication of an epoch cannot be seen here.
 *
 * The caller owns the serial, and must prove that one event takes both sides'
 * words. This neither finds that event nor assumes it exists. A field or input
 * decode count is not a serial: two reads can share either one, and the second
 * is then refused as a repeat. An older output passed with the current serial
 * cannot be recognized. Nor can mvc_training_end, so publish nothing after it. */
int mvc_home_fighter_publish(MVC_home_publication *last, const mvc_training_delivery *d,
    uint32_t consumption, uint16_t epoch, uint8_t ready, mvc_training_status status,
    const mvc_training_output *out, MVC_home_fighter fighter[2]);

/* Optional pause poll while training is RESTORING or BLOCKED, including the
 * first load. It never delivers, so there is no game output to publish.
 * Initialize pause with the held menu words before the first load.
 * Once per admitted sample, in FIFO order, call it when the screen is GAME,
 * PENDING or RELEASE, then pass the same sample to practice_release if a
 * RELEASE is bound. Keep other screens on their usual polls.
 * A fresh Start in GAME opens the menu at the next safe poll. Resume, B or
 * Start in the menu still moves to RELEASE, which holds for as long as the
 * restore is outstanding. A fresh Start there reopens the menu at the same row.
 * token is the current training token. A stale token or wrong owner gives
 * ERR_CONTEXT, a finished restore or other screen ERR_STATE. Neither changes
 * anything. After success use practice_pause_deliver (or pause_input). */
MVC_pause_status mvc_home_practice_restore_poll(const MVC_practice_step *step,
    const mvc_training *t, uint32_t token, MVC_pause_state *pause,
    const mvc_controls_state *controls, const mvc_controls_input *in, uint8_t safe,
    MVC_pause_decision *decision);

/* Zero-initialize for each pause. Use instead of pause_step on MENU and
 * PRACTICE only, after old gameplay inputs drain. This owns that poll
 * and consumes practice menu_edges. It never steps live game history.
 * B/Start back and the other screens remain HOME-05's responsibility.
 * On RESTORING service the outstanding training intent through the normal
 * restore protocol before gameplay. Never replay the confirming sample.
 *
 * On BLOCKED the four actions give way to RETRY RESTORE. A fresh A after
 * neutral calls mvc_training_retry_restore here, so do not call it as well.
 * Watch t->token or get_intent for the new request, then use practice_begin
 * with that token. The pause stays open and the interrupted sample stays due.
 * Report a failure with restore_complete(token, 0), or the row cannot appear.
 * ERR_STATE on that A means the step cannot resume this restore and nothing
 * was requested. That is an automatic restore through the unguarded calls, or
 * a step that belongs to other work. There use Stop or exit instead. */
typedef struct {
    uint32_t token;
    uint8_t owner, row, loop, armed;
} MVC_practice_menu;
_Static_assert(sizeof(MVC_practice_menu) <= 16u, "practice menu budget");
MVC_pause_status mvc_home_practice_menu_poll(MVC_practice_menu *menu, mvc_training *t,
    const MVC_practice_step *step, MVC_pause_state *pause, mvc_controls_state *controls,
    const mvc_controls_input *in, uint8_t safe, MVC_pause_decision *decision);
MVC_pause_status mvc_home_practice_menu_render(const MVC_practice_menu *menu,
    const mvc_training *t, const MVC_pause_state *pause, MVC_pause_text *text);
#endif
