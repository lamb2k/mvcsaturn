#ifndef MVC_HOME_MODES_H
#define MVC_HOME_MODES_H

#include "home_options.h"

/* Front end only. First entry and a requested title follow the fade.
 * Passive re-entry waits for Start. The actual title, hold and service clocks
 * belong to the caller. No game input is published from this interface. */
enum {
    MVC_MODES_CLOSED, MVC_MODES_TITLE, MVC_MODES_LIST, MVC_MODES_OPTIONS,
    MVC_MODES_GAME, MVC_MODES_BUTTONS, MVC_MODES_RELEASE, MVC_MODES_SELECT
};
enum {
    MVC_MODES_NONE, MVC_MODES_HOLD_TITLE, MVC_MODES_ATTRACT,
    MVC_MODES_BEGIN_SELECT, MVC_MODES_BINDINGS_CHANGED, MVC_MODES_REQUEST_TITLE
};
typedef struct {
    uint16_t fields;
    uint8_t screen, owner, cursor, parent, set_mode;
    uint8_t first, armed, remaining, port, mode, draft_set, message;
    uint8_t practice_arcade, draft_arcade; /* session choice, Original only */
    uint8_t frame_gate, attract;
    uint32_t frame_serial, generation;
} MVC_home_modes;
_Static_assert(sizeof(MVC_home_modes) <= 32u, "title menu budget");

/* Initialize once per boot with the old FIFO prefix (0..5, including
 * the forced pre-poll). Boot HOME-08 and HOME-04 separately. */
int mvc_modes_init(MVC_home_modes *state, uint8_t first_title, uint32_t unpublished);

/* At the next title after attract or play, keep the session preferences.
 * The caller retains the controls, applied secrets and score separately.
 * Accept only a closed selector. Drain the old queue before claiming a pad. */
int mvc_modes_return(MVC_home_modes *state, uint32_t unpublished);

/* Only after confirming that attract has actually left the title. Enter
 * from the idle ATTRACT exit or a passive TITLE, never from gameplay.
 * Resume mvc_modes_poll for the demo. Continue servicing the demo and
 * mask Start from the game. A fresh Start requests a return exactly once.
 * Capture generation on REQUEST_TITLE. Keep polling through the request.
 * Reply with that generation only on actual title entry (1) or refusal
 * (0). Passive title entry without a request uses mvc_modes_return.
 * For each boundary count old undelivered samples including a forced
 * pre-poll, as at boot. After the idle ATTRACT event the caller owns
 * the queue. Under the queue lock resnapshot the remaining prefix at
 * demo or passive title entry, excluding samples already retired.
 * During selector-owned phases retire samples only via mvc_modes_poll.
 * No callbacks may outlive a boot. */
int mvc_modes_attract_begin(MVC_home_modes *state, uint32_t unpublished);
int mvc_modes_title_reply(MVC_home_modes *state, uint32_t generation,
    uint8_t entered, uint32_t unpublished);

/* Optional delayed presentation. Before another poll, bind every changed
 * page, highlight or value that is not immediately visible, including
 * PRESS START, RELEASE and a refused selection. Use increasing nonzero serials for
 * this title. Capture state->generation with the serial at submission.
 * Supply this original pair at acknowledgement of the actual
 * plot. A retry of the same plot keeps its serial. A replacement gets
 * a new one. Continue polling while waiting. Loss of owner or a required
 * versus pad invalidates the pending view. After each poll check
 * mvc_modes_needs_frame and bind a replacement even for identical text.
 *
 * Only acknowledge the matching displayed picture, never plot completion
 * alone. Under the queue lock count all undelivered pre-ack samples
 * including a forced pre-poll (0..5). Both calls return 0 on refusal
 * without changing state. Immediate presenters omit both calls. */
int mvc_modes_needs_frame(const MVC_home_modes *state);
int mvc_modes_wait_frame(MVC_home_modes *state, uint32_t serial);
int mvc_modes_frame_shown(MVC_home_modes *state, uint32_t generation,
    uint32_t serial, uint32_t unpublished);

/* One unpacked physical sample exclusively. field = 1 once per displayed
 * field, 0 for any other deliveries. unpublished counts older admitted
 * inputs still behind this sample, including a forced pre-poll. On a page
 * change those inputs cannot act on the new page. Consume each event once.
 * B, Start and Exit keep Game Option edits. Storage may be NULL. Button
 * edits are session changes and CHANGED never asks for a write. Only
 * mvc_modes_save_controls stores them. Stop polling after ATTRACT or BEGIN_SELECT. */
int mvc_modes_poll(MVC_home_modes *state, MVC_home_options *options,
    mvc_controls_state *controls, const mvc_controls_input *sample,
    uint8_t field, uint32_t unpublished, const MVC_secrets_storage *storage,
    uint8_t *event);

/* Optional. Stores the active settings of BOTH ports, on an explicit save
 * request and only on MVC_MODES_BUTTONS. Nothing here calls it and no button
 * is reserved for it. Adapter order for a delivered sample:
 *  1. mvc_modes_poll, so an edit or exit in that sample applies first.
 *  2. This call, for a fresh request made on the displayed page. It blocks for
 *     the storage callbacks, which must not poll the selector. Never call it
 *     from an interrupt. Leave samples admitted meanwhile in the queue.
 *  3. On 1 render and present again before the next poll, even for a repeated
 *     result. With delayed presentation bind a new serial, as after any change.
 *     A plot still pending is invalidated and mvc_modes_needs_frame reports it.
 *
 * Returns 0 for a NULL state, controls or status, or any other page. Nothing
 * is read, written or changed, including *status. Returns 1 with the
 * mvc_controls_save result in *status. SAVED and UNCHANGED show SAVED. All
 * others, including absent storage (INVALID), show NOT SAVED  SESSION ONLY. That
 * line stays through cursor and player changes until the next edit or exit.
 * The session keeps its settings in every case. A failed verification may
 * have left a record behind, so take details from *status.
 *
 * NEWER and AMBIGUOUS records are never replaced from here. */
int mvc_modes_save_controls(MVC_home_modes *state, const mvc_controls_state *controls,
    const mvc_controls_storage *storage, mvc_controls_store_status *status);

/* BEGIN_SELECT requests selection only. Supply fresh build and policy data.
 * On success continue with mvc_options_poll. A refusal restores the list.
 * Versus uses both ports and the existing score. A requested set change
 * that would discard points is refused here. Resolve it via HOME-07.
 * Practice drives both picks from the owner. Arcade leaves native setup
 * policy to the caller. Never synthesize Start, a verdict or a resource. */
MVC_selection_status mvc_modes_select(MVC_home_modes *state, MVC_home_options *options,
    const MVC_selection_config *build, const MVC_secrets_config *policy,
    mvc_scoring_state *score);
MVC_pause_status mvc_modes_render(const MVC_home_modes *state,
    const MVC_home_options *options, const mvc_controls_state *controls,
    MVC_pause_text *text);

/* Call only at a verified gameplay entry, with HOME-08's queued adapter
 * responsible for suppression of held inputs. Supply only available hooks.
 * HOME-05 owns pause polling, including safe freeze and confirmation.
 * Use mvc_home_practice_menu_poll on Practice's MENU and PRACTICE screens. */
MVC_pause_status mvc_modes_pause_init(MVC_pause_state *pause, uint8_t mode,
    uint8_t available);
/* Pass the live training state and routed controls on every practice call.
 * While it is RESTORING or BLOCKED, RELEASE shows the load state and the owner's
 * Start, the menu footer says Resume waits, and an open Move List is withheld.
 * That Start works only through mvc_home_practice_restore_poll, with its step
 * bound to this owner. Render again when training changes, even without input.
 * Any other context, including NULL training or controls, keeps the usual text. */
MVC_pause_status mvc_modes_pause_render(const MVC_pause_state *pause,
    const mvc_controls_state *controls, const MVC_pause_moves_view *moves,
    const MVC_pause_moves_request *live, const MVC_practice_menu *practice,
    const mvc_training *training, MVC_pause_text *text);

/* Placement in 8-dot cells for a 352 x 224 picture. One command per
 * nonempty row. Pass MVC_MODES_PAUSE_VIEW for HOME-05 text. No line enters
 * the loading label at x 248..335, y 200..207. A notice too wide to stop
 * short of it uses row 24 instead of 25, so read the row from the frame. */
#define MVC_MODES_PAUSE_VIEW 8u
typedef struct {
    uint8_t column, row, highlighted;
} MVC_mode_line;
enum { MVC_MODE_PLAIN, MVC_MODE_TITLE_LIST, MVC_MODE_OPTION_HALO, MVC_MODE_PAUSE_PANEL };
typedef struct {
    MVC_mode_line lines[MVC_PAUSE_TEXT_ROWS];
    uint16_t texture_bytes; /* packed 4bpp, width 8 * row length, height 8 or 16 */
    uint8_t style, hide_native_prompt, hide_title_sprites, header_rows;
} MVC_mode_frame;
_Static_assert(sizeof(MVC_mode_frame) <= 24u, "selector layout budget");
/* Apply the frame even with no text. hide_native_prompt (0 or 1) asks the
 * game adapter to drop only the native PRESS START object through fade,
 * prompt and handoff. Identify it by title phase and object. Never crop
 * title rows, the logo shares them. Keep animating until
 * MVC_MODES_HOLD_TITLE. CLOSED clears the mask. An option heading uses two
 * cell rows in one texture. Failure leaves frame intact. */
MVC_pause_status mvc_modes_layout(uint8_t screen, const MVC_pause_text *text,
    MVC_mode_frame *frame);

/* Caller-owned, nonoverlapping buffers. Glyphs are 8x8 packed 4bpp,
 * ASCII '!' through '_', high nibble first. A blank glyph is missing.
 * Spaces are implicit. Output is one scanline-major texture per nonempty
 * line in text order. Pen 0 is clear and 15 is the background effect.
 * Publish text, layout and pixels together only on success.
 *
 * Build test_modes.c with MVC_MODES_GLYPHS and MVC_MODES_FONT_EXPORT to write
 * the project's 5x7 glyphs as exactly this struct, 2,016 bytes, to a new file.
 * An existing path is refused and left alone. Link them read-only as
 * MVC_mode_font data, any alignment, no decoding. The source has no
 * ! " # $ & ' ; ? @ [ \ ] or ^. Text with one of these is refused with
 * MVC_PAUSE_ERR_MISSING, so keep them out of move names. */
typedef struct {
    uint8_t glyph['_' - '!' + 1][32];
} MVC_mode_font;
MVC_pause_status mvc_modes_raster(uint8_t screen, const MVC_pause_text *text,
    const MVC_mode_font *font, uint8_t *pixels, size_t capacity, MVC_mode_frame *frame);
/* Palette role for each cell. Large letters are yellow. Heading digits
 * and punctuation use the ordinary palette on the lower row. */
int mvc_modes_accent(const MVC_mode_frame *frame, unsigned row, char ch);

/* HOST proof for a scratch copy of one back table. Never pass live VRAM.
 * Existing commands are counted AFTER clip, local coordinates and clear.
 * Inputs and outputs must be disjoint. Require fresh ownership and palette
 * checks for each call. Require MvC's NEXT clear polygon at 0x40 or
 * this list's own ASSIGN (never for MVC_MODES_PAUSE_VIEW, see
 * mvc_modes_table_end). Rebuild on any change of title generation.
 * Failure leaves table, memo and frame untouched. Text over 4096 bytes
 * returns ERR_ARGUMENT. The loading indicator owns MVC_MODE_LOADER to the
 * end of BOTH tables at all times. This call never reads or writes it.
 * A scratch copy published over a live table must skip those 512 bytes. */
#define MVC_MODE_TABLE_BYTES 0x8000u
#define MVC_MODE_TAIL 0x6e00u
#define MVC_MODE_LOADER 0x7e00u
#define MVC_MODE_MEMO 512u
typedef struct {
    uint8_t *table;
    uint32_t *memo;
    uint16_t base, commands;
    uint8_t back_ready, bank95_free, readout;
} MVC_mode_target;
/* Source font pens 0/1/2 = transparent/ink/trim. Output bank 95 roles
 * 0/1/2/3/4 = transparent/white/yellow/dark/trim. No palette writes. */
MVC_pause_status mvc_modes_table(uint8_t screen, const MVC_pause_text *text,
    const MVC_mode_font *font, const MVC_mode_target *target, MVC_mode_frame *frame);

/* Same build, plus the byte offset of the new END from the table start. The
 * live address is vram + target->base + *end, never a scratch pointer. Any
 * failure, including a NULL end, leaves *end and everything above untouched.
 *
 * The first menu command reuses the native END. The loading indicator writes
 * a jump over whichever END it was last given, so for every page and CLOSED:
 *  1. Build. Publish a scratch copy without its last 512 bytes.
 *  2. Call sat_v1_plot. On 0 register nothing. The indicator still owns the
 *     END of the previous bank. Retry the plot or rebuild this bank.
 *  3. On 1 save v->started for mvc_modes_wait_frame, then call loadind_record
 *     once with the live address, in place of the native registration. Do it
 *     before loadind_idle and before building the other bank. It also puts
 *     back the END and link of the list just retired.
 *  4. Only then allow loadind_idle. Each blink plots the same list under a
 *     new serial. Treat the saved serial as shown once v->shown has reached
 *     or passed it, and acknowledge with the saved one.
 *
 * MVC_MODES_PAUSE_VIEW draws mvc_modes_pause_render text over a paused fight.
 * It follows the steps above, with these differences:
 *  - Rebuild the frozen gameplay list in this bank before EVERY call. Only its
 *    plain clear (NEXT, link 0) and its END at target->commands are accepted.
 *    An ASSIGN, an old menu, a label jump or a wrong count is ERR_STATE. A
 *    second call on the same list is refused too.
 *  - On success copy only [0x60 + commands * 32, *end + 2) and texture_bytes
 *    from MVC_MODE_TAIL into that same back table. Nothing else has changed.
 *  - Blank text (GAME and PENDING) adds nothing and needs no font or bank 95.
 *  - mvc_modes_wait_frame does not cover the pause. The caller must track the
 *    displayed serial and hold back menu input until the new page is shown.
 *  - 128 cells fit. A longer page is ERR_ARGUMENT and over 870 sprites with six
 *    rows is ERR_STATE. The native list then remains valid, without a menu. */
MVC_pause_status mvc_modes_table_end(uint8_t screen, const MVC_pause_text *text,
    const MVC_mode_font *font, const MVC_mode_target *target, MVC_mode_frame *frame,
    uint16_t *end);

/* HOME-05 pause menu without a scratch table. Same checks, bytes and status as
 * mvc_modes_table_end with MVC_MODES_PAUSE_VIEW, but from values the caller
 * read out of the back bank, into two pieces the caller copies there.
 *
 * Fill every field for each call, after the native list and its END are
 * complete and before any plot. Read the words uncached, big-endian, and only
 * if base + 0x60 + commands * 32 is inside the bank. */
typedef struct {
    uint16_t base;        /* bank offset in VDP1 VRAM, 0 or MVC_MODE_TABLE_BYTES */
    uint16_t commands;    /* native sprites after clip, local coordinates, clear */
    uint16_t control;     /* word at base + 0x40, must be 4 (clear, NEXT) */
    uint16_t link;        /* word at base + 0x42, must be 0 */
    uint16_t native_end;  /* word at base + 0x60 + commands * 32, must be 0x8000 */
    uint8_t back_ready, bank95_free, readout; /* as in MVC_mode_target */
} MVC_mode_pause_list;

#define MVC_MODE_PATCH_TEXTURE (MVC_MODE_LOADER - MVC_MODE_TAIL)
#define MVC_MODE_PATCH_COMMANDS (MVC_PAUSE_TEXT_ROWS * 32u + 2u)
/* Offsets are from the start of the bank. Bytes past frame.texture_bytes and
 * command_bytes are not written, so copy exactly those lengths. */
typedef struct {
    uint8_t texture[MVC_MODE_PATCH_TEXTURE];   /* to MVC_MODE_TAIL */
    uint8_t commands[MVC_MODE_PATCH_COMMANDS]; /* to command_offset */
    uint16_t command_offset, command_bytes;    /* text rows, then the END word */
    uint16_t end;                              /* new END */
    /* This bank's entries to invalidate. memo_first + memo_count never exceeds
     * MVC_MODE_MEMO. From 512 sprites up the span is empty and starts there, so
     * memo_first is not the sprite count. */
    uint16_t memo_first, memo_count;
    MVC_mode_frame frame;
} MVC_mode_pause_patch;
_Static_assert(sizeof(MVC_mode_pause_patch) <= 4352u, "pause patch budget");

/* Pure. No VRAM, memo or palette access and nothing kept between calls. patch
 * must not overlap any input. It is too large for the stack. On any refusal it
 * is untouched. font may be NULL and bank 95 busy only for blank text.
 *
 * Per picture while paused, for the bank about to be plotted:
 *  1. Retire the old list: rebuild the frozen native list with its plain clear
 *     and END. Read the fields above from it.
 *  2. Call this. On refusal plot that native list as it is and register its
 *     own END (base + 0x60 + commands * 32). Skip step 3.
 *  3. On success, with the bank still owned and not plotted since step 1:
 *      a. memo[memo_first .. memo_first + memo_count) = 0xffffffff, in the
 *         memo of this bank. The count can be 0.
 *      b. Copy texture to base + MVC_MODE_TAIL.
 *      c. Copy commands[2 .. command_bytes) to base + command_offset + 2.
 *      d. Copy commands[0 .. 2) to base + command_offset. This replaces the
 *         native END, so a commit abandoned earlier still ends there.
 *  4. Plot and register vram + base + end, by the steps at mvc_modes_table_end.
 *     If the plot is refused retry the plot alone. A second patch on the same
 *     list is ERR_STATE until step 1 is repeated.
 * The caller tracks the displayed serial and holds menu input until then. */
MVC_pause_status mvc_modes_pause_patch(const MVC_mode_pause_list *list,
    const MVC_pause_text *text, const MVC_mode_font *font, MVC_mode_pause_patch *patch);

/* Steps 2 and 3 above on the live back bank. bank is the uncached start of that
 * bank, capacity its size in bytes (at least MVC_MODE_TABLE_BYTES) and base its
 * offset in VDP1 VRAM, 0 or MVC_MODE_TABLE_BYTES. bank and base must name the
 * same bank, which cannot be checked here. memo is that bank's MVC_MODE_MEMO
 * entries. count is the native sprite count, as in MVC_mode_pause_list.
 *
 * The caller owns the idle bank for the whole call and handles the palette, the
 * plot and the END registration. Only the clear control and link words and the
 * END at count are read, and only once the flags grant the bank. All stores to
 * it are 16 bits wide. The END is replaced last.
 *
 * On MVC_PAUSE_OK the new END is at bank offset patch->end. On any refusal the
 * bank, memo and patch are untouched and the END stays at 0x60 + count * 32. Do
 * not read patch->end then, it may be from an earlier call. After a success with
 * text, repeat step 1 before the next call. count must be exact: an old END left
 * past the end of a shorter list looks like a native one. */
enum {
    MVC_MODE_COMMIT_IDLE = 1,    /* back_ready */
    MVC_MODE_COMMIT_BANK95 = 2,  /* bank95_free, needed only with text */
    MVC_MODE_COMMIT_READOUT = 4, /* readout active, always refused */
    MVC_MODE_COMMIT_FLAGS = 7
};
MVC_pause_status mvc_modes_pause_commit(volatile uint16_t *bank, uint32_t capacity,
    uint32_t base, uint32_t count, uint32_t flags, uint32_t *memo,
    const MVC_mode_font *font, const MVC_pause_text *text, MVC_mode_pause_patch *patch);

/* What a direct commit wrote. Offsets are from the start of the bank, the
 * texture starts at MVC_MODE_TAIL and memo_first is as in the patch. */
typedef struct {
    uint16_t end; /* new END, register vram + base + end */
    uint16_t texture_bytes;
    uint16_t command_offset, command_bytes; /* text rows, then the END word */
    uint16_t memo_first, memo_count;
} MVC_mode_pause_spans;
_Static_assert(sizeof(MVC_mode_pause_spans) <= 16u, "pause spans budget");

/* mvc_modes_pause_commit without its 4 KiB patch: the same contract, checks,
 * status, bank words and memo entries, drawn from text and font straight into
 * the bank. Use one or the other for a list, never both.
 *
 * Nothing is written before the last check. Then come the memo, the texture and
 * commands with the new END, and last the word at the native END. On refusal
 * bank, memo and spans are untouched, so do not read spans. No argument may
 * overlap another. text and font must not change during the call. */
#include "mono_font.h"
MVC_pause_status mvc_modes_pause_commit_direct(volatile uint16_t *bank, uint32_t capacity,
    uint32_t base, uint32_t count, uint32_t flags, uint32_t *memo,
    const MVC_pause_mono *font, const MVC_pause_text *text, MVC_mode_pause_spans *spans);

#endif
