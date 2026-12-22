/* Optional builds. MVC_MODES_GLYPHS is the quoted include path of the project's
 * 5x7 table, for example "saturn/gfx/glyphs.inc", and adds the source font
 * tests. MVC_MODES_FONT_EXPORT also accepts one argument, a new file that gets
 * the packed MVC_mode_font after every test has passed. Without an argument
 * nothing is written. The runner has to check the file side, in a scratch folder:
 *  - New path: exit 0 and exactly 2,016 bytes.
 *  - Same path again, and a path holding other bytes: exit 1, file unchanged. */
#if defined(MVC_MODES_FONT_EXPORT) && !defined(MVC_MODES_GLYPHS)
#error "MVC_MODES_FONT_EXPORT needs MVC_MODES_GLYPHS"
#endif
#if defined(MVC_MODES_FONT_EXPORT) && defined(_MSC_VER) && !defined(_CRT_SECURE_NO_WARNINGS)
#define _CRT_SECURE_NO_WARNINGS /* fopen */
#endif
#include "home_modes.h"
#ifdef _MSC_VER
#pragma warning(push)
#pragma warning(disable:4312) /* sat_hw.h uses 32-bit Saturn addresses */
#endif
#include "sat_vdp1.h"
#ifdef _MSC_VER
#pragma warning(pop)
#endif
#ifdef NDEBUG
#error "test_modes requires assertions enabled"
#endif
#include <assert.h>
#include <stdio.h>
#include <string.h>
#ifdef MVC_MODES_GLYPHS
#define glyphs source_glyphs /* the fixtures below have a font of that name */
#include MVC_MODES_GLYPHS
#undef glyphs
#undef NGLYPH
#undef G
#endif

/* Physical Saturn button bits, inverted only at capture. */
enum { UP = 0x1000, DOWN = 0x2000, LEFT = 0x4000, RIGHT = 0x8000,
       START = 0x0800, A = 0x0400, C = 0x0200, B = 0x0100, Z = 0x0010 };

typedef struct {
    MVC_home_modes s;
    MVC_home_options options;
    mvc_controls_state controls;
    mvc_controls_input sample;
    mvc_scoring_state score;
    MVC_selection_config build;
    MVC_secrets_config policy;
    MVC_pause_text text;
    uint8_t port;
} Fixture;

static void setup(Fixture *f, uint8_t port)
{
    mvc_controls_settings defaults;
    memset(f, 0, sizeof *f);
    f->port = port;
    mvc_controls_defaults(&defaults);
    assert(mvc_controls_init(&f->controls, &defaults) == MVC_controls_OK);
    assert(mvc_options_boot(&f->options, NULL) == MVC_secrets_ERR_STORAGE);
    assert(mvc_modes_init(&f->s, 0, 0));
    assert(mvc_scoring_init(&f->score, MVC_SCORING_MODE_LOCAL).status == MVC_SCORING_OK);
    mvc_secrets_default_config(&f->policy);
    f->build.fighter_mask = MVC_selection_ALL_FIGHTERS;
    f->build.partner_mask = MVC_selection_NAMED_PARTNERS;
    f->build.confirm_mask = MVC_selection_BUTTON4;
    f->build.cancel_mask = MVC_selection_BUTTON5;
    f->build.pad[1] = 1;
    f->build.seed = 123;
}

static unsigned word(const uint8_t *p) { return (p[0] << 8) | p[1]; }

/* The label command in reference/loadind.c: 248,200 and 11 cells by 8 dots.
 * Kept in dots and apart from the layout constants. Edges may touch. */
static int hits_label(unsigned x, unsigned y, unsigned w, unsigned h)
{
    return x < 248u + 88u && x + w > 248u && y < 200u + 8u && y + h > 200u;
}

static void table_check(uint8_t screen, const MVC_pause_text *text,
                        const MVC_mode_frame *expected, unsigned base, uint16_t k)
{
    static uint8_t memory[0x10002];
    static MVC_mode_font font;
    uint32_t memo[512];
    uint8_t *table = memory + 1 + base, *cmd = table + 96 + 32 * k;
    unsigned offset = 0x6e00, n = k;
    MVC_mode_frame frame;
    MVC_mode_target t = {table, memo, (uint16_t)base, k, 1, 1, 0};
    memset(memory, 0xab, sizeof memory);
    memcpy(table + 0x40, "\0\4\0\0", 4);
    memset(memo, 0, sizeof memo);
    memset(&font, 0x12, sizeof font);
    assert(mvc_modes_table(screen, text, &font, &t, &frame) == MVC_PAUSE_OK);
    assert(frame.texture_bytes == expected->texture_bytes && frame.style == expected->style);
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        unsigned w = (unsigned)strlen(text->row[i]), h = !i && frame.header_rows ? 16u : 8u;
        if (!w) continue;
        assert(!word(cmd) && !word(cmd + 2));
        assert(word(cmd + 4) == 0x880 && word(cmd + 6) == 0xe5f0);
        assert(word(cmd + 8) * 8 == base + offset && word(cmd + 10) == (w << 8 | h));
        assert(word(cmd + 12) == expected->lines[i].column * 8u);
        assert(word(cmd + 14) == expected->lines[i].row * 8u);
        assert(!hits_label(word(cmd + 12), word(cmd + 14),
                           (word(cmd + 10) >> 8) * 8u, word(cmd + 10) & 255u));
        for (unsigned j = 16; j < 32; ++j) assert(!cmd[j]);
        for (unsigned x = 0; x < w; ++x) {
            char ch = text->row[i][x];
            int yellow = h == 16u ? ch >= 'A' && ch <= 'Z' : text->row[i][0] == '>';
            unsigned first = offset + x * 4;
            if (ch == ' ' || (!x && ch == '>')) assert(!table[first]);
            else {
                if (h == 16u && !yellow) {
                    assert(!table[first]);
                    first += 32 * w;
                }
                assert(table[first] == (yellow ? 0x24 : 0x14));
            }
        }
        offset += w * h * 4;
        cmd += 32;
        ++n;
    }
    assert(word(cmd) == 0x8000 && offset == 0x6e00u + expected->texture_bytes);
    assert(offset <= 0x7e00u); /* the byte checks below cover both loader tails */
    for (unsigned i = 0; i < 512; ++i)
        assert(memo[i] == (i >= k && i <= n ? 0xffffffffu : 0));
    for (uint8_t *p = memory; p < table + 64; ++p) assert(*p == 0xab);
    assert(word(table + 64) == (expected->hide_title_sprites ? 0x1004u : 4u));
    assert(word(table + 66) * 8u == (expected->hide_title_sprites ? base + 96 + 32u * k : 0));
    for (uint8_t *p = table + 68; p < table + 96 + 32 * k; ++p) assert(*p == 0xab);
    for (uint8_t *p = cmd + 2; p < table + 0x6e00; ++p) assert(*p == 0xab);
    for (uint8_t *p = table + offset; p < memory + sizeof memory; ++p) assert(*p == 0xab);
}

static void placement(uint8_t screen, const MVC_pause_text *text, int print)
{
    MVC_mode_frame frame;
    unsigned last = 0, used = 0, cells = 0;
    int option = screen == MVC_MODES_OPTIONS || screen == MVC_MODES_GAME ||
                 screen == MVC_MODES_BUTTONS;
    int list = screen == MVC_MODES_LIST || screen == MVC_MODES_RELEASE || screen == MVC_MODES_SELECT;
    memset(&frame, 0xff, sizeof frame);
    assert(mvc_modes_layout(screen, text, &frame) == MVC_PAUSE_OK);
    assert(frame.hide_native_prompt == (option || list || screen == MVC_MODES_TITLE));
    assert(frame.hide_title_sprites == option && frame.header_rows == (option ? 2 : 0));
    assert(frame.style == (option ? MVC_MODE_OPTION_HALO : list ? MVC_MODE_TITLE_LIST :
           screen == MVC_MODES_PAUSE_VIEW && mvc_pause_text_commands(text) ?
           MVC_MODE_PAUSE_PANEL : MVC_MODE_PLAIN));
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        const MVC_mode_line *p = &frame.lines[i];
        size_t n = strlen(text->row[i]);
        if (!n) {
            assert(!p->row && !p->column && !p->highlighted);
            continue;
        }
        assert(p->row > last && p->row >= 2 && p->row <= 25);
        assert(p->column >= 2 && p->column + n <= 42);
        cells += (unsigned)n * (option && !i ? 2u : 1u);
        assert(p->highlighted == (text->row[i][0] == '>'));
        if (screen == MVC_MODES_LIST && i < 5) assert(p->row == 19u + i);
        if (option && i < 5) assert(p->row == (!i ? 3u : 5u + i * 2u));
        /* Notices stay on row 25 unless that would cover the label. */
        if (i == 5 && screen != MVC_MODES_PAUSE_VIEW)
            assert(p->row == (hits_label(p->column * 8u, 200, (unsigned)n * 8u, 8) ? 24u : 25u));
        assert(!hits_label(p->column * 8u, p->row * 8u, (unsigned)n * 8u,
                           option && !i ? 16u : 8u));
        if (i && i < 5u && (screen == MVC_MODES_LIST || screen == MVC_MODES_OPTIONS))
            assert(p->column + 2u == (44u - (n - 2u)) / 2u);
        if (i && i < 5u && (screen == MVC_MODES_GAME || screen == MVC_MODES_BUTTONS))
            assert(n > 14u ? p->column + 14u == 23u : p->column + n == 21u);
        if (screen == MVC_MODES_GAME && i >= 1 && i <= 3) {
            assert(p->column + 14 == 23 && p->row == 5u + i * 2u);
            assert(text->row[i][12] == ' ' && text->row[i][13] == ' ');
        }
        if (print) printf("CELL %u %u %u %u\n", i, (unsigned)p->column,
                          (unsigned)p->row, (unsigned)p->highlighted);
        last = p->row;
        ++used;
    }
    assert(used == mvc_pause_text_commands(text) && used <= 6);
    assert(frame.texture_bytes == cells * 32u);
    assert(frame.texture_bytes <= (screen == MVC_MODES_PAUSE_VIEW ? 4608 : 4096));
    if (screen != MVC_MODES_PAUSE_VIEW) {
        table_check(screen, text, &frame, 0, 509);
        table_check(screen, text, &frame, 0x8000, 870);
    }
    if (print) printf("FRAME %u %u %u %u %u\n", (unsigned)frame.style,
        (unsigned)frame.hide_native_prompt, (unsigned)frame.hide_title_sprites,
        (unsigned)frame.header_rows, (unsigned)frame.texture_bytes);
}

static void render(Fixture *f)
{
    assert(mvc_modes_render(&f->s, &f->options, &f->controls, &f->text) == MVC_PAUSE_OK);
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i)
        assert(memchr(f->text.row[i], 0, MVC_PAUSE_TEXT_COLUMNS + 1u));
    placement(f->s.screen, &f->text, 0);
}

static void show(Fixture *f, const char *name)
{
    if (f->port != 0u) return;
    printf("VIEW %s\n", name);
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) puts(f->text.row[i]);
    placement(!strcmp(name, "PAUSE") ? MVC_MODES_PAUSE_VIEW : f->s.screen, &f->text, 1);
}

static uint8_t step(Fixture *f, unsigned key, unsigned peer, unsigned connected,
                    uint8_t field, uint32_t pending)
{
    uint8_t event;
    f->sample.raw[f->port] = (uint16_t)~key;
    f->sample.raw[f->port ^ 1u] = (uint16_t)~peer;
    f->sample.connected = (uint8_t)connected;
    assert(mvc_modes_poll(&f->s, &f->options, &f->controls, &f->sample,
                          field, pending, NULL, &event));
    render(f);
    return event;
}

static uint8_t tap(Fixture *f, unsigned key)
{
    uint8_t event = step(f, key, 0, 3, 1, 0);
    uint8_t release = step(f, 0, 0, 3, 1, 0);
    assert(!release || !event);
    return event ? event : release;
}

static void open_list(Fixture *f)
{
    step(f, START, 0, 3, 1, 0);
    assert(!mvc_pause_text_commands(&f->text));
    step(f, 0, 0, 3, 1, 0);
    /* Early Start must neither claim the title nor replay after fade. */
    for (unsigned i = 2; i < 152; ++i)
        assert(!step(f, 0, START, 3, 1, 0));
    assert(f->s.screen == MVC_MODES_TITLE && f->s.owner == MVC_PAUSE_NO_OWNER);
    assert(!strcmp(f->text.row[2], "PRESS START"));
    assert(!step(f, 0, 0, 3, 0, 0));
    assert(tap(f, START) == MVC_MODES_HOLD_TITLE);
    assert(f->s.owner == f->port && f->s.screen == MVC_MODES_LIST);
}

static void title_prompt(uint8_t port)
{
    Fixture f, fresh;
    setup(&f, port);
    for (unsigned i = 0; i < 149u; ++i) {
        assert(!step(&f, 0, 0, 3, 1, 0));
        assert(!mvc_pause_text_commands(&f.text));
    }
    fresh = f;
    assert(!step(&fresh, 0, 0, 3, 1, 0));
    assert(step(&fresh, START, 0, 3, 1, 0) == MVC_MODES_HOLD_TITLE);
    assert(fresh.s.owner == port && fresh.s.screen == MVC_MODES_LIST);

    /* A Start from the fade stays consumed even as the prompt appears. */
    assert(!step(&f, START, 0, 3, 1, 0));
    assert(!step(&f, START, 0, 3, 0, 0));
    assert(f.s.fields == 150u && !mvc_pause_text_commands(&f.text));
    assert(!step(&f, START, 0, 3, 1, 0));
    assert(f.s.fields == 151u && f.s.owner == MVC_PAUSE_NO_OWNER);
    assert(mvc_pause_text_commands(&f.text) == 1 && !strcmp(f.text.row[2], "PRESS START"));
    assert(mvc_modes_wait_frame(&f.s, 7));
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(!step(&f, START, 0, 3, 1, 0));
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(mvc_modes_frame_shown(&f.s, f.s.generation, 7, 1));
    assert(!step(&f, START, 0, 3, 0, 0)); /* queued before display */
    assert(!step(&f, START, 0, 3, 1, 0));
    assert(f.s.owner == MVC_PAUSE_NO_OWNER && !strcmp(f.text.row[2], "PRESS START"));
    assert(!step(&f, 0, 0, 3, 0, 0));
    assert(step(&f, START, 0, 3, 0, 0) == MVC_MODES_HOLD_TITLE);
    assert(!step(&f, START, 0, 3, 1, 0));
    assert(f.s.owner == port && f.s.screen == MVC_MODES_LIST);
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(!step(&f, A, 0, 3, 1, 0));
    assert(f.s.screen == MVC_MODES_RELEASE && !strcmp(f.text.row[2], "RELEASE ALL BUTTONS"));
    assert(step(&f, 0, 0, 3, 1, 0) == MVC_MODES_BEGIN_SELECT);
    assert(f.s.screen == MVC_MODES_SELECT && !mvc_pause_text_commands(&f.text));
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, NULL) == MVC_selection_OK);
    render(&f);
    assert(f.s.screen == MVC_MODES_CLOSED && !mvc_pause_text_commands(&f.text));
}

static void delayed_menu(uint8_t port)
{
    Fixture f, immediate;
    unsigned own = 1u << port;
    setup(&f, port);
    open_list(&f);
    /* Losing the owner can leave the same pixels in both tables.
     * A presenter that skips unchanged text still needs a new serial. */
    MVC_pause_text old = f.text;
    assert(mvc_modes_wait_frame(&f.s, 39) && !mvc_modes_needs_frame(&f.s));
    assert(!step(&f, 0, 0, 3u ^ own, 1, 0));
    assert(!memcmp(&old, &f.text, sizeof old) && mvc_modes_needs_frame(&f.s));
    assert(!mvc_modes_frame_shown(&f.s, f.s.generation, 39, 0));
    assert(mvc_modes_wait_frame(&f.s, 40) && !mvc_modes_needs_frame(&f.s));
    assert(mvc_modes_frame_shown(&f.s, f.s.generation, 40, 0));
    assert(!step(&f, 0, A, 3, 1, 0) && f.s.owner == MVC_PAUSE_NO_OWNER);
    assert(!step(&f, 0, 0, 3, 1, 0));
    /* A new highlight on the same screen. With immediate presentation
     * this A would already open Option Mode. */
    assert(!step(&f, UP, 0, 3, 1, 0) && f.s.cursor == 3);
    immediate = f;
    assert(!step(&immediate, A, 0, 3, 1, 0));
    assert(immediate.s.screen == MVC_MODES_OPTIONS);
    assert(mvc_modes_wait_frame(&f.s, 41));
    assert(!step(&f, A, 0, 3, 1, 0));
    assert(f.s.screen == MVC_MODES_LIST && !f.s.fields);
    assert(mvc_modes_wait_frame(&f.s, 42)); /* abandoned plot */
    assert(!mvc_modes_frame_shown(&f.s, f.s.generation, 41, 0));
    assert(!mvc_modes_frame_shown(&f.s, f.s.generation, 42, 6));
    assert(!step(&f, DOWN, A, 3, 1, 0));
    assert(f.s.cursor == 3 && !f.s.fields);
    assert(mvc_modes_frame_shown(&f.s, f.s.generation, 42, 5));
    assert(!mvc_modes_frame_shown(&f.s, f.s.generation, 42, 0));
    for (unsigned i = 0; i < 5u; ++i) {
        assert(!step(&f, i & 1u ? 0 : C, START, 3, 0, 4u - i));
        assert(f.s.screen == MVC_MODES_LIST && f.s.cursor == 3);
    }
    /* Last pre-ack C remains held. Only a fresh C can enter. */
    assert(!step(&f, C, 0, 3, 1, 0) && f.s.screen == MVC_MODES_LIST);
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(!step(&f, C, 0, 3, 1, 2) && f.s.screen == MVC_MODES_OPTIONS);
    assert(mvc_modes_wait_frame(&f.s, 43));
    assert(!mvc_modes_frame_shown(&f.s, f.s.generation, 43, 1)); /* cannot drop old queue */
    assert(!step(&f, A, 0, 3, 0, 1));
    assert(!step(&f, 0, 0, 3u ^ own, 0, 0));
    assert(!f.s.armed && f.s.owner == MVC_PAUSE_NO_OWNER && f.s.screen == MVC_MODES_LIST);
    assert(!mvc_modes_frame_shown(&f.s, f.s.generation, 43, 0));
    assert(!mvc_modes_wait_frame(&f.s, 43));
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(!step(&f, START, A, 3, 1, 0) && f.s.owner == MVC_PAUSE_NO_OWNER);
    assert(mvc_modes_wait_frame(&f.s, 44) && mvc_modes_frame_shown(&f.s, f.s.generation, 44, 0));
    assert(!step(&f, A, START, 3, 1, 0) && f.s.owner == MVC_PAUSE_NO_OWNER);
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(!tap(&f, DOWN) && f.s.owner == port && !f.s.cursor);
    assert(!step(&f, A, 0, 3, 1, 0) && f.s.screen == MVC_MODES_RELEASE);
    assert(mvc_modes_wait_frame(&f.s, 45));
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(mvc_modes_frame_shown(&f.s, f.s.generation, 45, 1));
    assert(!step(&f, 0, 0, 3, 0, 0)); /* stale neutral */
    assert(!step(&f, 0, Z, 3, 1, 0));
    assert(step(&f, 0, 0, 3, 1, 0) == MVC_MODES_BEGIN_SELECT);

    setup(&f, port);
    open_list(&f);
    assert(!tap(&f, DOWN) && f.s.cursor == 1);
    assert(!step(&f, A, 0, 3, 1, 0) && f.s.screen == MVC_MODES_RELEASE);
    assert(mvc_modes_wait_frame(&f.s, 1) && mvc_modes_frame_shown(&f.s, f.s.generation, 1, 2));
    assert(!step(&f, 0, 0, own, 0, 1));
    assert(f.s.screen == MVC_MODES_LIST && f.s.owner == port && !(f.s.armed & ~own));
    assert(!step(&f, 0, 0, 3, 0, 0));
    assert(!step(&f, A, 0, 3, 1, 0) && f.s.screen == MVC_MODES_LIST);
    assert(mvc_modes_wait_frame(&f.s, 2) && mvc_modes_frame_shown(&f.s, f.s.generation, 2, 0));
    assert(!step(&f, A, 0, 3, 1, 0) && f.s.screen == MVC_MODES_LIST);
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(tap(&f, A) == MVC_MODES_BEGIN_SELECT);
}

static void attract(void)
{
    Fixture f;
    setup(&f, 0);
    assert(mvc_modes_init(&f.s, 1, 0));
    for (unsigned i = 0; i < 150u; ++i)
        assert(step(&f, 0, 0, 3, 1, 0) == MVC_MODES_NONE);
    assert(step(&f, 0, 0, 3, 0, 0) == MVC_MODES_NONE);
    assert(step(&f, 0, 0, 3, 1, 0) == MVC_MODES_HOLD_TITLE);
    assert(f.s.owner == MVC_PAUSE_NO_OWNER);
    step(&f, DOWN, UP, 3, 1, 0);
    assert(f.s.owner == 0 && f.s.cursor == 1);
    for (unsigned i = 0; i < 1799u; ++i)
        assert(step(&f, 0, 0, 3, 1, 0) == MVC_MODES_NONE);
    assert(step(&f, 0, 0, 3, 1, 0) == MVC_MODES_ATTRACT);
    assert(!mvc_pause_text_commands(&f.text));
}

static void reject_return(MVC_home_modes *s, uint32_t unpublished)
{
    MVC_home_modes before;
    memcpy(&before, s, sizeof before);
    assert(mvc_modes_return(s, unpublished) == 0);
    assert(!memcmp(&before, s, sizeof before));
}

static void idle_handoff(uint8_t port)
{
    Fixture f;
    for (unsigned demo = 0; demo < 2u; ++demo) {
        setup(&f, port);
        open_list(&f);
        f.s.fields = 1799;
        assert(step(&f, 0, 0, 3, 1, 2) == MVC_MODES_ATTRACT);
        assert(f.s.remaining == 2);
        /* The caller retired both old slots before confirming entry. */
        assert(demo ? mvc_modes_attract_begin(&f.s, 0) : mvc_modes_return(&f.s, 0));
        assert(!f.s.remaining && !f.s.armed);
        for (unsigned i = 0; i < 151u; ++i)
            assert(!step(&f, START, 0, 3, 1, 0));
        assert(!step(&f, 0, 0, 3, 1, 0));
        assert(step(&f, START, 0, 3, 1, 0) ==
               (demo ? MVC_MODES_REQUEST_TITLE : MVC_MODES_HOLD_TITLE));
    }
}

static void off_title(uint8_t port)
{
    Fixture f;
    uint32_t initial, request, retry;
    unsigned peer = 1u << (port ^ 1u);
    setup(&f, port);
    open_list(&f);
    initial = f.s.generation;
    assert(mvc_modes_wait_frame(&f.s, 7));
    assert(mvc_modes_frame_shown(&f.s, initial, 7, 0));
    f.s.practice_arcade = 1;
    f.s.set_mode = MVC_SCORING_MODE_FIRST_TO_5;
    f.s.fields = 1799;
    assert(step(&f, 0, 0, 3, 1, 5) == MVC_MODES_ATTRACT);
    assert(mvc_modes_attract_begin(&f.s, 5));
    reject_return(&f.s, 4); /* the selector owns these five now */
    assert(!mvc_modes_attract_begin(&f.s, 5));
    for (unsigned i = 0; i < 5; ++i)
        assert(!step(&f, i == 1 ? START : 0, 0, 3, 0, 4u - i));
    assert(!step(&f, START, 0, 3, 1, 0));
    assert(!step(&f, 0, 0, peer, 1, 0));
    assert(!step(&f, START, 0, 3, 1, 0)); /* held on reconnect */
    assert(!step(&f, 0, A, 3, 1, 0));
    assert(step(&f, START, 0, 3, 1, 0) == MVC_MODES_REQUEST_TITLE);
    request = f.s.generation;
    assert(!step(&f, START, START, 3, 1, 0));
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(!step(&f, START, 0, 3, 1, 0)); /* request still outstanding */
    reject_return(&f.s, 0);
    assert(!mvc_modes_title_reply(&f.s, initial, 1, 0));
    assert(!mvc_modes_title_reply(&f.s, request, 1, 6));
    assert(mvc_modes_title_reply(&f.s, request, 0, 0)); /* restart refused */
    assert(!step(&f, START, 0, 3, 1, 0));
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(step(&f, START, START, 3, 1, 0) == MVC_MODES_REQUEST_TITLE);
    retry = f.s.generation;
    assert(!mvc_modes_title_reply(&f.s, request, 1, 0));
    assert(f.s.screen == MVC_MODES_CLOSED && !mvc_pause_text_commands(&f.text));
    assert(!f.controls.start_prev && !f.controls.side_prev[0] && !f.controls.side_prev[1]);
    assert(mvc_modes_title_reply(&f.s, retry, 1, 2));
    assert(!mvc_modes_title_reply(&f.s, retry, 1, 2));
    assert(f.s.screen == MVC_MODES_TITLE && f.s.first && !f.s.fields);
    assert(f.s.practice_arcade && f.s.set_mode == MVC_SCORING_MODE_FIRST_TO_5);
    assert(!step(&f, 0, START, 3, 0, 1));
    assert(!step(&f, START, START, 3, 0, 0));
    for (unsigned i = 0; i < 150u; ++i)
        assert(!step(&f, START, 0, 3, 1, 0));
    assert(f.s.fields == 150 && !mvc_pause_text_commands(&f.text));
    assert(step(&f, START, 0, 3, 1, 0) == MVC_MODES_HOLD_TITLE);
    assert(f.s.owner == MVC_PAUSE_NO_OWNER && !f.s.cursor);
    assert(mvc_modes_wait_frame(&f.s, 7)); /* same serial, different title */
    assert(!mvc_modes_frame_shown(&f.s, initial, 7, 0));
    assert(!step(&f, START, A, 3, 1, 0));
    assert(f.s.owner == MVC_PAUSE_NO_OWNER);
    assert(mvc_modes_frame_shown(&f.s, f.s.generation, 7, 0));
    assert(!step(&f, START, 0, 3, 1, 0) && f.s.owner == MVC_PAUSE_NO_OWNER);
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(!tap(&f, DOWN) && f.s.owner == port && f.s.cursor == 1);

    /* A passive title may itself expire without a press. */
    setup(&f, port);
    assert(mvc_modes_attract_begin(&f.s, 0));
    assert(!step(&f, 0, 0, 3, 1, 0));
    assert(mvc_modes_return(&f.s, 0));
    assert(!f.s.first && f.s.screen == MVC_MODES_TITLE);
    open_list(&f);
    assert(tap(&f, A) == MVC_MODES_BEGIN_SELECT);
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, NULL) == MVC_selection_OK);
    assert(!mvc_modes_attract_begin(&f.s, 0)); /* game owns Start */
    uint8_t event;
    assert(!mvc_modes_poll(&f.s, &f.options, &f.controls, &f.sample, 1, 0, NULL, &event));
    assert(event == MVC_MODES_NONE);
}

static void attract_return(uint8_t port)
{
    Fixture f;
    setup(&f, port);
    open_list(&f);
    tap(&f, UP);
    tap(&f, A);
    assert(!strcmp(f.text.row[0], "OPTION MODE") && f.s.parent == 3);
    tap(&f, A);
    assert(!strcmp(f.text.row[0], "GAME OPTION"));
    tap(&f, DOWN);
    tap(&f, RIGHT);
    tap(&f, RIGHT);
    assert(!strcmp(f.text.row[2], "> VERSUS SET  FIRST TO 3"));
    tap(&f, DOWN);
    assert(strstr(f.text.row[3], "PRACTICE  DIRECT"));
    tap(&f, RIGHT);
    assert(strstr(f.text.row[3], "PRACTICE  ARCADE"));
    reject_return(&f.s, 0); /* cannot abandon the open edit */
    tap(&f, START);
    assert(f.s.screen == MVC_MODES_OPTIONS && !f.options.editing);
    assert(!strcmp(f.text.row[1], "> GAME OPTION"));
    assert(f.s.practice_arcade && f.s.set_mode == MVC_SCORING_MODE_FIRST_TO_3);
    assert(!step(&f, B, 0, 3, 1, 0));
    assert(f.s.screen == MVC_MODES_LIST && f.s.cursor == 3 && f.s.owner == port);
    assert(!strcmp(f.text.row[4], "> OPTION MODE"));
    reject_return(&f.s, 2);
    for (unsigned i = 0; i < 1799u; ++i)
        assert(!step(&f, 0, 0, 3, 1, 0));
    assert(!step(&f, 0, 0, 3, 0, 0) && f.s.screen == MVC_MODES_LIST);
    assert(step(&f, 0, 0, 3, 1, 5) == MVC_MODES_ATTRACT);
    assert(f.s.screen == MVC_MODES_CLOSED && !mvc_pause_text_commands(&f.text));
    reject_return(&f.s, 6);
    assert(mvc_modes_return(&f.s, 5) == 1);
    assert(!mvc_modes_attract_begin(&f.s, 4) && f.s.remaining == 5);
    assert(f.s.screen == MVC_MODES_TITLE && f.s.owner == MVC_PAUSE_NO_OWNER);
    assert(!f.s.first && !f.s.cursor && !f.s.parent && !f.s.armed && !f.s.fields);
    assert(f.s.practice_arcade && f.s.set_mode == MVC_SCORING_MODE_FIRST_TO_3);
    render(&f);
    assert(!mvc_pause_text_commands(&f.text));
    reject_return(&f.s, 0);
    /* The final stale neutral cannot arm either pad for a held Start. */
    for (unsigned i = 0; i < 5; ++i) {
        assert(!step(&f, i == 1 ? START : 0, i == 3 ? START : 0, 3, 0, 4u - i));
        assert(f.s.remaining == 4u - i && !f.s.armed && f.s.owner == MVC_PAUSE_NO_OWNER);
    }
    assert(!step(&f, START, START, 3, 1, 0));
    for (unsigned i = 0; i < 151u; ++i)
        assert(!step(&f, 0, 0, 3, 1, 0)); /* no first-title auto-open */
    assert(!strcmp(f.text.row[2], "PRESS START") && f.s.owner == MVC_PAUSE_NO_OWNER);
    f.port ^= 1u; /* the other physical port now owns the same session */
    assert(tap(&f, START) == MVC_MODES_HOLD_TITLE);
    assert(f.s.screen == MVC_MODES_LIST && f.s.owner == f.port && !f.s.cursor);
    assert(!strcmp(f.text.row[1], "> ARCADE MODE") && mvc_pause_text_commands(&f.text) == 4);
    tap(&f, UP);
    tap(&f, A);
    tap(&f, A);
    assert(!strcmp(f.text.row[2], "  VERSUS SET  FIRST TO 3"));
    assert(strstr(f.text.row[3], "PRACTICE  ARCADE"));
    tap(&f, B);
    tap(&f, B);
    assert(!strcmp(f.text.row[4], "> OPTION MODE"));
}

/* Pin AvP's list navigation and parent handoff independently of the
 * settings tests. MvC exposes only its own supported modes and pages. */
static void selector_paths(uint8_t port)
{
    static const unsigned confirm[] = { A, C, START };
    static const char *const modes[] = {
        "ARCADE MODE", "VERSUS MODE", "PRACTICE MODE", "OPTION MODE"
    };
    static const char *const options[] = { "GAME OPTION", "BUTTON CONFIG.", "EXIT" };
    for (unsigned k = 0; k < 3u; ++k) {
        Fixture f;
        setup(&f, port);
        open_list(&f);
        for (unsigned page = 0; page < 2u; ++page) {
            unsigned count = page ? 3u : 4u;
            const char *const *labels = page ? options : modes;
            for (unsigned selected = 0; selected < count; ++selected) {
                assert(f.s.screen == (page ? MVC_MODES_OPTIONS : MVC_MODES_LIST));
                assert(f.s.owner == port && f.s.cursor == selected);
                assert(!strcmp(f.text.row[0], page ? "OPTION MODE" : ""));
                for (unsigned i = 0; i < count; ++i) {
                    const char *row = f.text.row[i + 1u];
                    assert(row[0] == (i == selected ? '>' : ' ') && row[1] == ' ');
                    assert(!strcmp(row + 2, labels[i]));
                }
                assert(!tap(&f, DOWN));
            }
            assert(!f.s.cursor);
            if (!page) {
                assert(!tap(&f, UP) && f.s.cursor == 3);
                assert(!tap(&f, confirm[k]));
            }
        }
        /* Use explicit Exit on both subpages and Option Mode itself. */
        for (unsigned i = 0; i < 2u; ++i) {
            assert(!tap(&f, confirm[k]));
            assert(f.s.screen == (i ? MVC_MODES_BUTTONS : MVC_MODES_GAME));
            assert(!tap(&f, UP) && !strcmp(f.text.row[4], "> EXIT"));
            assert(!tap(&f, confirm[k]));
            assert(f.s.screen == MVC_MODES_OPTIONS && f.s.cursor == i);
            assert(!tap(&f, DOWN));
        }
        assert(!tap(&f, confirm[k]));
        assert(f.s.screen == MVC_MODES_LIST && f.s.cursor == 3 && f.s.owner == port);
        assert(!strcmp(f.text.row[4], "> OPTION MODE"));
    }
}

static void settings(uint8_t port)
{
    Fixture f;
    setup(&f, port);
    open_list(&f);
    show(&f, "LIST");
    assert(mvc_pause_text_commands(&f.text) == 4);
    step(&f, UP, A, 3, 1, 0);
    step(&f, UP, 0, 3, 1, 0);
    assert(f.s.cursor == 3 && f.s.screen == MVC_MODES_LIST);
    tap(&f, B);
    assert(f.s.cursor == 3);
    tap(&f, C);
    assert(f.s.screen == MVC_MODES_OPTIONS);
    show(&f, "OPTIONS");
    tap(&f, A);
    show(&f, "GAME");
    assert(!strcmp(f.text.row[2], "  VERSUS SET  LOCAL"));
    tap(&f, LEFT);
    assert(f.options.draft == MVC_secrets_ALWAYS);
    tap(&f, B);
    assert(f.options.applied && !f.options.editing && !f.s.cursor);
    assert(strstr(f.text.row[5], "NOT SAVED"));
    tap(&f, START);
    assert(f.options.draft == MVC_secrets_ALWAYS);
    tap(&f, DOWN);
    tap(&f, RIGHT);
    assert(!strcmp(f.text.row[2], "> VERSUS SET  FIRST TO 2"));
    tap(&f, START);
    assert(f.s.set_mode == MVC_SCORING_MODE_FIRST_TO_2);
    assert(f.options.applied && !f.options.editing);
    tap(&f, DOWN);
    tap(&f, START);
    show(&f, "BUTTONS");
    tap(&f, RIGHT);
    tap(&f, DOWN);
    assert(tap(&f, LEFT) == MVC_MODES_BINDINGS_CHANGED);
    assert(strstr(f.text.row[5], "SESSION ONLY"));
    assert(f.controls.active.port[port ^ 1u].action[MVC_controls_BTN_C] == MVC_controls_ACT_LP);
    assert(f.controls.active.port[port].action[MVC_controls_BTN_C] == MVC_controls_ACT_HK);
    tap(&f, UP);
    tap(&f, UP);
    assert(f.s.cursor == 8 && strstr(f.text.row[4], "> EXIT"));
    tap(&f, UP);
    assert(tap(&f, A) == MVC_MODES_BINDINGS_CHANGED);
    assert(f.controls.active.port[port ^ 1u].action[MVC_controls_BTN_C] == MVC_controls_ACT_HK);
    tap(&f, B);
    assert(f.s.screen == MVC_MODES_OPTIONS && f.s.cursor == 1);
    tap(&f, B);
    assert(f.s.screen == MVC_MODES_LIST && f.s.cursor == 3);
    tap(&f, DOWN);
    tap(&f, DOWN);
    assert(tap(&f, START) == MVC_MODES_BEGIN_SELECT);
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, &f.score) == MVC_selection_OK);
    assert(f.score.mode == MVC_SCORING_MODE_FIRST_TO_2 && !f.score.match_serial);
    assert(f.options.selection.config.pad[1] == 1);
}

/* Synthetic two-slot controls storage. No backup hardware is modelled. */
enum { BACKUP_GOOD, BACKUP_FULL, BACKUP_BROKEN, BACKUP_DAMAGED, BACKUP_UNREADABLE };
typedef struct {
    uint8_t data[2][MVC_controls_RECORD_MAX];
    size_t size[2];
    unsigned reads, writes, mode;
} Backup;

static mvc_controls_io_result backup_read(void *user, uint8_t slot, uint8_t *data,
                                          size_t capacity, size_t *size)
{
    Backup *b = user;
    assert(slot < 2u);
    ++b->reads;
    if (b->mode == BACKUP_UNREADABLE) return MVC_controls_IO_ERROR;
    if (!b->size[slot]) return MVC_controls_IO_MISSING;
    *size = b->size[slot];
    memcpy(data, b->data[slot], *size < capacity ? *size : capacity);
    return MVC_controls_IO_OK;
}

static mvc_controls_io_result backup_write(void *user, uint8_t slot, const uint8_t *data,
                                           size_t size)
{
    Backup *b = user;
    assert(slot < 2u && size <= sizeof b->data[slot]);
    ++b->writes;
    if (b->mode == BACKUP_FULL) return MVC_controls_IO_FULL;
    if (b->mode == BACKUP_BROKEN) return MVC_controls_IO_ERROR;
    memcpy(b->data[slot], data, size);
    b->size[slot] = size;
    if (b->mode == BACKUP_DAMAGED) b->data[slot][10] ^= 1u; /* reports success */
    return MVC_controls_IO_OK;
}

#define FOOTER_IDLE "< > CHANGE  START EXIT"
#define FOOTER_SESSION "SESSION ONLY  START EXIT"
#define FOOTER_SAVED "SAVED  START EXIT"
#define FOOTER_UNSAVED "NOT SAVED  SESSION ONLY"

static void footer(const Fixture *f, const char *want)
{
    assert(f->s.screen == MVC_MODES_BUTTONS && !strcmp(f->text.row[5], want));
}

/* Nothing but the notice and a pending picture may change. */
static void save_page(Fixture *f, const mvc_controls_storage *storage,
                      mvc_controls_store_status want)
{
    Fixture before;
    mvc_controls_store_status status = MVC_controls_STORE_OK;
    memcpy(&before, f, sizeof before);
    assert(mvc_modes_save_controls(&f->s, &f->controls, storage, &status) == 1);
    assert(status == want && mvc_modes_needs_frame(&f->s) == (before.s.frame_gate != 0));
    before.s.message = f->s.message;
    before.s.frame_gate = f->s.frame_gate;
    assert(!memcmp(&before, f, sizeof before));
    render(f);
    footer(f, want == MVC_controls_STORE_SAVED || want == MVC_controls_STORE_UNCHANGED ?
           FOOTER_SAVED : FOOTER_UNSAVED);
}

static void no_save(Fixture *f, const mvc_controls_storage *storage, uint8_t screen)
{
    Fixture before;
    const Backup *b = storage->user;
    mvc_controls_store_status status = MVC_controls_STORE_OK;
    assert(f->s.screen == screen);
    memcpy(&before, f, sizeof before);
    assert(!mvc_modes_save_controls(&f->s, &f->controls, storage, &status));
    assert(status == MVC_controls_STORE_OK && !memcmp(&before, f, sizeof before));
    assert(!b->reads && !b->writes);
}

static void reload(const mvc_controls_storage *storage, mvc_controls_store_status want,
                   const mvc_controls_settings *expected)
{
    mvc_controls_settings loaded;
    mvc_controls_state booted;
    assert(mvc_controls_load(storage, &loaded) == want);
    assert(mvc_controls_init(&booted, &loaded) == MVC_controls_OK);
    assert(!memcmp(&booted.active, expected, sizeof *expected));
}

static void open_buttons(Fixture *f, uint8_t port)
{
    setup(f, port);
    open_list(f);
    tap(f, UP);
    tap(f, A);
    tap(f, DOWN);
    tap(f, A);
    assert(f->s.port == port && !f->s.cursor);
    footer(f, FOOTER_IDLE);
}

static void saved_controls(uint8_t port)
{
    static const unsigned exits[] = {START, B, A};
    const unsigned peer = port ^ 1u;
    Fixture f;
    Backup b = {0};
    mvc_controls_storage storage = {NULL, backup_read, backup_write};
    mvc_controls_settings kept;
    const mvc_controls_port *map = f.controls.active.port;
    storage.user = &b;
    open_buttons(&f, port);
    /* A different edit on each port. Neither one writes. */
    tap(&f, DOWN);
    assert(tap(&f, RIGHT) == MVC_MODES_BINDINGS_CHANGED);
    footer(&f, FOOTER_SESSION);
    tap(&f, UP);
    footer(&f, FOOTER_IDLE);
    tap(&f, RIGHT);
    tap(&f, DOWN);
    assert(f.s.port == peer && tap(&f, LEFT) == MVC_MODES_BINDINGS_CHANGED);
    assert(map[port].action[MVC_controls_BTN_Y] == MVC_controls_ACT_LP);
    assert(map[peer].action[MVC_controls_BTN_C] == MVC_controls_ACT_LP);
    assert(!b.reads && !b.writes);
    save_page(&f, &storage, MVC_controls_STORE_SAVED);
    kept = f.controls.active;
    reload(&storage, MVC_controls_STORE_OK, &kept);
    save_page(&f, &storage, MVC_controls_STORE_UNCHANGED);
    assert(b.writes == 1);

    /* Looking around, including the other player, is not an edit. */
    tap(&f, UP);
    footer(&f, FOOTER_SAVED);
    tap(&f, RIGHT);
    assert(f.s.port == port);
    footer(&f, FOOTER_SAVED);
    tap(&f, DOWN);
    footer(&f, FOOTER_SAVED);
    assert(step(&f, RIGHT, 0, 3, 1, 0) == MVC_MODES_BINDINGS_CHANGED);
    footer(&f, FOOTER_SESSION);
    assert(b.writes == 1 && map[port].action[MVC_controls_BTN_Z] == MVC_controls_ACT_LP);
    reload(&storage, MVC_controls_STORE_OK, &kept);

    /* Save with Right still down. It must not become a second edit. */
    b.mode = BACKUP_FULL;
    save_page(&f, &storage, MVC_controls_STORE_FULL);
    assert(!step(&f, RIGHT, 0, 3, 1, 0) && !step(&f, 0, 0, 3, 1, 0));
    assert(map[port].action[MVC_controls_BTN_Z] == MVC_controls_ACT_LP);
    tap(&f, DOWN);
    footer(&f, FOOTER_UNSAVED);
    reload(&storage, MVC_controls_STORE_OK, &kept);
    assert(tap(&f, RIGHT) == MVC_MODES_BINDINGS_CHANGED);
    footer(&f, FOOTER_SESSION);
    b.mode = BACKUP_BROKEN;
    save_page(&f, &storage, MVC_controls_STORE_WRITE_FAILED);
    reload(&storage, MVC_controls_STORE_OK, &kept);
    b.mode = BACKUP_DAMAGED;
    save_page(&f, &storage, MVC_controls_STORE_VERIFY_FAILED);
    reload(&storage, MVC_controls_STORE_RECOVERED, &kept);
    b.mode = BACKUP_GOOD;
    save_page(&f, &storage, MVC_controls_STORE_SAVED);
    reload(&storage, MVC_controls_STORE_OK, &f.controls.active);
    b.mode = BACKUP_UNREADABLE;
    save_page(&f, &storage, MVC_controls_STORE_READ_FAILED);
    assert(b.writes == 5);

    /* Defaults on this port is an edit too. The peer keeps its map. */
    b.mode = BACKUP_GOOD;
    save_page(&f, &storage, MVC_controls_STORE_UNCHANGED);
    for (unsigned i = 0; i < 5u; ++i) tap(&f, DOWN);
    footer(&f, FOOTER_SAVED);
    assert(f.s.cursor == 7 && tap(&f, A) == MVC_MODES_BINDINGS_CHANGED);
    footer(&f, FOOTER_SESSION);
    assert(b.writes == 5);
    save_page(&f, &storage, MVC_controls_STORE_SAVED);
    assert(b.writes == 6 && map[port].action[MVC_controls_BTN_X] == MVC_controls_ACT_LP);
    assert(!memcmp(&map[peer], &kept.port[peer], sizeof map[peer]));
    reload(&storage, MVC_controls_STORE_OK, &f.controls.active);

    /* Absent storage, then each way out. The notice must not come back. */
    storage.write = NULL;
    b.reads = 0;
    save_page(&f, &storage, MVC_controls_STORE_INVALID);
    assert(!b.reads && b.writes == 6);
    for (unsigned i = 0; i < 3u; ++i) {
        save_page(&f, NULL, MVC_controls_STORE_INVALID);
        if (i == 2u) {
            tap(&f, UP);
            assert(f.s.cursor == 8);
            footer(&f, FOOTER_UNSAVED);
        }
        tap(&f, exits[i]);
        assert(f.s.screen == MVC_MODES_OPTIONS && f.s.cursor == 1);
        assert(!strcmp(f.text.row[5], "A/C/START OK  B BACK"));
        tap(&f, A);
        assert(!f.s.cursor);
        footer(&f, FOOTER_IDLE);
    }
    save_page(&f, NULL, MVC_controls_STORE_INVALID);
    assert(!step(&f, 0, 0, 1u << peer, 1, 0));
    assert(f.s.screen == MVC_MODES_LIST && !f.text.row[5][0]);
}

/* A later format beside a good copy, in either slot, then two good copies
 * that cannot be ordered. Every byte stays. */
static void protected_controls(uint8_t port)
{
    for (unsigned trial = 0; trial < 3u; ++trial) {
        Fixture f;
        Backup b = {0}, before;
        mvc_controls_storage storage = {NULL, backup_read, backup_write};
        mvc_controls_settings first, second;
        storage.user = &b;
        open_buttons(&f, port);
        first = second = f.controls.active;
        assert(mvc_controls_swap(&second, port, MVC_controls_BTN_X, MVC_controls_BTN_Z, 0)
               == MVC_controls_OK);
        b.size[0] = mvc_controls_encode(&first, 7, b.data[0], sizeof b.data[0]);
        b.size[1] = mvc_controls_encode(&second, 7, b.data[1], sizeof b.data[1]);
        assert(b.size[0] == MVC_controls_RECORD_SIZE && b.size[1] == b.size[0]);
        if (trial < 2u) {
            uint8_t *record = b.data[trial];
            const size_t body = MVC_controls_RECORD_SIZE - 4u;
            uint32_t crc;
            record[4] = MVC_controls_RECORD_VERSION + 1u;
            crc = mvc_controls_crc32(record, body);
            for (unsigned i = 0; i < 4u; ++i)
                record[body + i] = (uint8_t)(crc >> (24u - 8u * i));
        }
        tap(&f, DOWN);
        assert(tap(&f, RIGHT) == MVC_MODES_BINDINGS_CHANGED);
        memcpy(&before, &b, sizeof before);
        for (unsigned i = 0; i < 2u; ++i) /* asking again grants nothing */
            save_page(&f, &storage, trial < 2u ? MVC_controls_STORE_NEWER
                                              : MVC_controls_STORE_AMBIGUOUS);
        assert(!b.writes && !memcmp(b.data, before.data, sizeof b.data));
        assert(!memcmp(b.size, before.size, sizeof b.size));
    }
}

static void save_guards(uint8_t port)
{
    Fixture f;
    Backup b = {0};
    mvc_controls_storage storage = {NULL, backup_read, backup_write};
    mvc_controls_store_status status = MVC_controls_STORE_OK;
    storage.user = &b;
    setup(&f, port);
    no_save(&f, &storage, MVC_MODES_TITLE);
    open_list(&f);
    no_save(&f, &storage, MVC_MODES_LIST);
    tap(&f, UP);
    tap(&f, A);
    no_save(&f, &storage, MVC_MODES_OPTIONS);
    tap(&f, A);
    tap(&f, RIGHT);
    assert(f.options.draft != f.options.applied); /* an open Secrets edit survives */
    no_save(&f, &storage, MVC_MODES_GAME);
    tap(&f, RIGHT);
    tap(&f, B);
    tap(&f, B);
    tap(&f, DOWN);
    assert(!step(&f, A, 0, 3, 1, 0));
    no_save(&f, &storage, MVC_MODES_RELEASE);
    assert(step(&f, 0, 0, 3, 1, 0) == MVC_MODES_BEGIN_SELECT);
    no_save(&f, &storage, MVC_MODES_SELECT);
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, NULL) == MVC_selection_OK);
    no_save(&f, &storage, MVC_MODES_CLOSED);

    open_buttons(&f, port);
    assert(!mvc_modes_save_controls(NULL, &f.controls, &storage, &status));
    assert(!mvc_modes_save_controls(&f.s, NULL, &storage, &status));
    assert(!mvc_modes_save_controls(&f.s, &f.controls, &storage, NULL));
    assert(status == MVC_controls_STORE_OK && !f.s.message && !b.reads && !b.writes);

    /* A plot submitted before the save shows the old notice. */
    tap(&f, DOWN);
    assert(mvc_modes_wait_frame(&f.s, 5));
    save_page(&f, &storage, MVC_controls_STORE_SAVED);
    assert(!mvc_modes_frame_shown(&f.s, f.s.generation, 5, 0));
    assert(!step(&f, RIGHT, 0, 3, 1, 0) && !step(&f, 0, 0, 3, 1, 0));
    assert(mvc_modes_wait_frame(&f.s, 6) && !mvc_modes_needs_frame(&f.s));
    assert(mvc_modes_frame_shown(&f.s, f.s.generation, 6, 2));
    /* Save again while two older samples still have to drain. */
    save_page(&f, &storage, MVC_controls_STORE_UNCHANGED);
    assert(!step(&f, RIGHT, 0, 3, 0, 1) && !step(&f, 0, 0, 3, 0, 0));
    assert(!f.s.remaining && mvc_modes_needs_frame(&f.s));
    assert(!step(&f, RIGHT, 0, 3, 1, 0) && !step(&f, 0, 0, 3, 1, 0));
    footer(&f, FOOTER_SAVED);
    assert(mvc_modes_wait_frame(&f.s, 7));
    assert(mvc_modes_frame_shown(&f.s, f.s.generation, 7, 0));
    assert(tap(&f, RIGHT) == MVC_MODES_BINDINGS_CHANGED);
    footer(&f, FOOTER_SESSION);
    assert(b.writes == 1);
}

static void queues(uint8_t port)
{
    Fixture f;
    MVC_selection_intent intent;
    unsigned own = 1u << port;
    setup(&f, port);
    assert(mvc_modes_init(&f.s, 0, 1));
    step(&f, START, 0, 3, 1, 0);
    open_list(&f);
    tap(&f, DOWN);
    step(&f, C, 0, own, 1, 0);
    assert(strstr(f.text.row[5], "BOTH PADS"));
    step(&f, 0, 0, 3, 1, 0);
    step(&f, A, 0, 3, 1, 2);
    assert(f.s.screen == MVC_MODES_RELEASE);
    step(&f, 0, 0, 3u ^ own, 0, 1);
    assert(f.s.screen == MVC_MODES_LIST && f.s.owner == MVC_PAUSE_NO_OWNER);
    step(&f, 0, 0, 3, 0, 0);
    step(&f, A, 0, 3, 1, 0); /* connected, held on first fresh reading */
    assert(f.s.screen == MVC_MODES_LIST);
    step(&f, 0, 0, 3, 1, 0);
    tap(&f, DOWN);
    step(&f, C, 0, 3, 1, 2);
    assert(!step(&f, 0, 0, 3, 0, 1));
    assert(!step(&f, 0, 0, 3, 0, 0)); /* last stale neutral cannot release */
    assert(!step(&f, 0, Z, 3, 1, 0));
    assert(!step(&f, 0, 0, 3, 1, 1));
    assert(step(&f, 0, 0, 3, 1, 0) == MVC_MODES_BEGIN_SELECT);
    assert(f.s.mode == MVC_secrets_PRACTICE && !mvc_pause_text_commands(&f.text));
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, NULL) == MVC_selection_OK);
    assert(f.options.selection.config.pad[0] == port && f.options.selection.config.pad[1] == port);
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, NULL) == MVC_selection_BAD_PHASE);
    /* A shared practice pad can select regulars with the default settings. */
    assert(mvc_options_poll(&f.options, &f.controls, &f.sample, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_NONE);
    assert(f.options.selection.phase == MVC_selection_PHASE_DIRECT);
    assert(mvc_selection_direct_fighters(&f.options.selection.config) ==
           MVC_selection_NORMAL_FIGHTERS);
    /* Preserve access to cursor codes via the explicit native path. */
    f.build.flags = MVC_selection_USE_ARCADE;
    f.build.pad[0] = f.build.pad[1] = port;
    assert(mvc_options_select(&f.options, &f.build, &f.policy, MVC_secrets_PRACTICE)
           == MVC_selection_OK);
    assert(mvc_options_poll(&f.options, &f.controls, &f.sample, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_RUN_ARCADE);
    assert(!f.controls.side_prev[0] && !f.controls.side_prev[1]);
}

enum { NO_BUTTONS, KNOWN_BUTTONS, FIXED_PAIR, SAME_BUTTON, AMBIGUOUS_PAIR };

static void practice_choice(uint8_t port, unsigned scenario)
{
    Fixture f;
    MVC_selection_intent intent;
    setup(&f, port);
    open_list(&f);
    tap(&f, UP);
    tap(&f, START);
    for (unsigned pass = 0; pass < 3; ++pass) {
        tap(&f, A);
        assert(f.s.screen == MVC_MODES_GAME && !f.s.cursor);
        if (pass) tap(&f, RIGHT);
        tap(&f, DOWN);
        tap(&f, DOWN);
        assert(strstr(f.text.row[3], pass == 2 ? "PRACTICE  ARCADE" : "PRACTICE  DIRECT"));
        if (pass != 2) tap(&f, RIGHT);
        if (pass == 1) {
            assert(strstr(f.text.row[3], "DIRECT"));
            assert(strstr(f.text.row[5], "REQUIRES DIRECT"));
        } else assert(strstr(f.text.row[3], "PRACTICE  ARCADE"));
        tap(&f, DOWN);
        assert(!strcmp(f.text.row[4], "> EXIT"));
        tap(&f, pass == 2 ? C : B);
        assert(f.s.practice_arcade && f.options.applied == (pass == 1));
    }
    tap(&f, B);
    tap(&f, UP);
    assert(tap(&f, A) == MVC_MODES_BEGIN_SELECT);
    assert(f.s.mode == MVC_secrets_PRACTICE);
    if (scenario >= FIXED_PAIR) f.build.flags |= MVC_selection_ALLOW_SAME_FIGHTER;
    if (scenario != FIXED_PAIR) f.build.flags |= MVC_selection_ALLOW_VS_SWAP;
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, NULL) == MVC_selection_OK);
    assert(mvc_options_poll(&f.options, &f.controls, &f.sample, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_RUN_ARCADE);

    /* Native fighter IDs do not tell us which button confirmed each pick.
     * A successful load alone cannot authorize a repeatable reset. */
    uint16_t picks[] = {0x12, 0x14, 0x0c, 0x0e};
    const uint16_t partners[] = {8, 0};
    MVC_selection_observed obs = {0};
    mvc_reset_setup reset = {0};
    uint8_t attacks[4] = {5, 0, 1, 4};
    int observed = scenario != NO_BUTTONS;
    if (scenario >= FIXED_PAIR) picks[2u * port + 1u] = picks[2u * port];
    if (scenario == SAME_BUTTON) attacks[2u * port + 1u] = attacks[2u * port];
    uint32_t token = intent.token;
    assert(token);
    if (observed)
        assert(mvc_selection_import_confirmed(&f.options.selection, token, picks, partners,
                                               attacks, &intent) == MVC_selection_OK);
    else
        assert(mvc_selection_import_arcade(&f.options.selection, picks, partners, &intent)
               == MVC_selection_OK);
    assert(intent.token == token);
    assert(intent.kind == MVC_selection_INTENT_COMMIT);
    obs.token = intent.token;
    obs.stage = 8;
    obs.resident = MVC_selection_ALL_RESOURCES;
    memcpy(obs.fighters, intent.setup.fighters, sizeof obs.fighters);
    memcpy(obs.partner, intent.setup.partner, sizeof obs.partner);
    assert(mvc_selection_report_load(&f.options.selection, &obs, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_START);
    assert(mvc_selection_started(&f.options.selection, intent.token));
    reset.speed = 2;
    reset.profiles[0] = 8;
    reset.profiles[1] = 11;
    for (unsigned i = 0; i < 4u; ++i) {
        assert(intent.setup.buttons[i / 2u][i % 2u] ==
               (observed ? attacks[i] : MVC_selection_BUTTON_UNKNOWN));
        reset.facing[i] = i < 2u ? 1 : -1;
    }
    assert(mvc_reset_setup_validate(&reset) == MVC_reset_OK);
    if (observed && scenario != AMBIGUOUS_PAIR) {
        assert(mvc_home_selected_setup(&f.options.selection, intent.token, &reset)
               == MVC_reset_OK);
        assert(reset.setting_count == 4u);
        for (unsigned i = 0; i < 4u; ++i)
            assert(reset.settings[i].key == i + 1u && reset.settings[i].value == attacks[i]);
    } else {
        unsigned char before[sizeof reset];
        memcpy(before, &reset, sizeof reset);
        assert(mvc_home_selected_setup(&f.options.selection, intent.token, &reset)
               == MVC_reset_BAD_SETUP);
        assert(!memcmp(before, &reset, sizeof reset));
    }
}

static void refusal(void)
{
    Fixture f;
    uint32_t token;
    MVC_selection_intent intent;
    setup(&f, 1);
    open_list(&f);
    tap(&f, DOWN);
    assert(mvc_scoring_match_begin(&f.score, MVC_SCORING_CONTEXT_VERSUS,
        &token).status == MVC_SCORING_OK);
    assert(mvc_scoring_match_report(&f.score, token, MVC_SCORING_EVENT_TEAM_KO,
        1).status == MVC_SCORING_AWARDED);
    f.s.set_mode = MVC_SCORING_MODE_FIRST_TO_3;
    assert(tap(&f, A) == MVC_MODES_BEGIN_SELECT);
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, &f.score)
           == MVC_selection_BAD_PHASE);
    assert(f.score.wins[1] == 1 && !f.score.pending && !f.options.session);
    tap(&f, UP);
    assert(tap(&f, A) == MVC_MODES_BEGIN_SELECT);
    f.build.reserved = 1;
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, NULL)
           == MVC_selection_BAD_CONFIG);
    assert(f.s.screen == MVC_MODES_LIST);
    render(&f);
    assert(strstr(f.text.row[5], "UNAVAILABLE"));
    f.build.reserved = 0;
    assert(tap(&f, C) == MVC_MODES_BEGIN_SELECT);
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, NULL) == MVC_selection_OK);
    assert(mvc_options_poll(&f.options, &f.controls, &f.sample, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_RUN_ARCADE);
}

static void paused(uint8_t port)
{
    MVC_pause_state pause;
    MVC_pause_decision d;
    mvc_controls_output game;
    Fixture f;
    setup(&f, port);
    assert(mvc_modes_pause_init(&pause, MVC_secrets_ARCADE, MVC_PAUSE_CAP_MASK) == MVC_PAUSE_OK);
    assert(mvc_pause_item_count(&pause) == 4);
    assert(mvc_modes_pause_init(&pause, MVC_secrets_VERSUS, MVC_PAUSE_CAP_MASK) == MVC_PAUSE_OK);
    assert(mvc_pause_item_at(&pause, 3) == MVC_PAUSE_ITEM_RESTART);
    assert(mvc_modes_pause_init(&pause, MVC_secrets_PRACTICE, MVC_PAUSE_CAP_MASK) == MVC_PAUSE_OK);
    assert(mvc_pause_item_at(&pause, 3) == MVC_PAUSE_ITEM_PRACTICE);
    f.sample.connected = 3;
    f.sample.raw[port] = (uint16_t)~START;
    f.sample.raw[port ^ 1u] = UINT16_MAX;
    assert(mvc_home_pause_step(&pause, &f.controls, &f.sample, 1, 3, &d, &game) == MVC_PAUSE_OK);
    assert(!game.deliver && d.intent == MVC_PAUSE_INTENT_FREEZE && d.owner == port);
    assert(mvc_modes_pause_render(&pause, &f.controls, NULL, NULL, NULL, NULL, &f.text) == MVC_PAUSE_OK);
    show(&f, "PAUSE");
    f.sample.raw[port] = (uint16_t)~B;
    assert(mvc_home_pause_step(&pause, &f.controls, &f.sample, 1, 3, &d, &game) == MVC_PAUSE_OK);
    assert(!game.deliver && d.screen == MVC_PAUSE_SCREEN_RELEASE);
    f.sample.raw[port] = UINT16_MAX;
    assert(mvc_home_pause_step(&pause, &f.controls, &f.sample, 1, 3, &d, &game) == MVC_PAUSE_OK);
    assert(game.deliver && !game.held[port] && d.intent == MVC_PAUSE_INTENT_RESUME);
    assert(mvc_modes_pause_render(&pause, &f.controls, NULL, NULL, NULL, NULL, &f.text) == MVC_PAUSE_OK);
    assert(!mvc_pause_text_commands(&f.text));
    placement(MVC_MODES_PAUSE_VIEW, &f.text, 0);
}

static MVC_selection_intent pick(Fixture *f, unsigned key, unsigned peer)
{
    MVC_selection_intent intent;
    f->sample.raw[f->port] = (uint16_t)~key;
    f->sample.raw[f->port ^ 1u] = (uint16_t)~peer;
    assert(mvc_options_poll(&f->options, &f->controls, &f->sample, &intent)
           == MVC_selection_OK);
    return intent;
}

static void move_pick(Fixture *f, unsigned direction)
{
    assert(pick(f, direction, 0).kind == MVC_selection_INTENT_NONE);
    assert(pick(f, 0, 0).kind == MVC_selection_INTENT_NONE);
}

typedef struct {
    mvc_reset_manifest manifest;
    mvc_reset_session reset;
    mvc_training training;
    MVC_practice_step step;
    uint16_t recorded_attack;
} Practice;

static uint8_t selected_setup(void *context, const mvc_reset_setup *setup)
{
    const MVC_selection_setup *selected = context;
    if (setup->setting_count != 5 || setup->settings[4].key != 10 ||
        setup->settings[4].value != 9) return 0;
    for (unsigned i = 0; i < 4; ++i)
        if (setup->settings[i].key != i + 1u ||
            setup->settings[i].value != selected->buttons[i / 2u][i % 2u]) return 0;
    return (uint8_t)(!memcmp(setup->teams, selected->fighters, sizeof setup->teams) &&
        !memcmp(setup->partners, selected->partner, sizeof setup->partners) &&
        setup->stage == selected->stage && setup->seed == selected->seed);
}

static void refused_setup(const MVC_selection_state *state, uint32_t token,
                          mvc_reset_setup *setup, mvc_reset_result expected)
{
    unsigned char before[sizeof *setup];
    memcpy(before, setup, sizeof before);
    assert(mvc_home_selected_setup(state, token, setup) == expected);
    assert(!memcmp(before, setup, sizeof before));
}

/* HOME-06 supplies identity. The rest is synthetic host setup, including
 * the profile IDs, resources and observed HOME-03 initialization. */
static void configure_practice(Practice *p, Fixture *f, MVC_selection_intent *start)
{
    const uint16_t versions[2] = {1, 1};
    MVC_selection_setup *selected = &start->setup;
    MVC_selection_state check = f->options.selection;
    uint32_t id = 17;
    mvc_reset_setup *s = &p->manifest.setup;
    mvc_training_setup initial;
    p->manifest.build_id = 42;
    s->speed = 2;
    s->timer = 99;
    /* Synthetic profile for the owner routed to team zero. */
    s->profiles[0] = p->recorded_attack == MVC_controls_MP ? 9u : 8u;
    s->profiles[1] = 11;
    for (unsigned i = 0; i < 4; ++i) {
        s->health[i] = 144;
        s->facing[i] = (int8_t)(i < 2 ? 1 : -1);
    }
    refused_setup(&check, start->token - 1u, s, MVC_reset_STALE);
    check.setup.buttons[1][1] = MVC_selection_BUTTON_UNKNOWN;
    refused_setup(&check, start->token, s, MVC_reset_BAD_SETUP);
    check = f->options.selection;
    check.setup.stage = MVC_selection_STAGE_AUTO;
    assert(!mvc_selection_started(&check, start->token));
    check = f->options.selection;
    s->setting_count = 5;
    for (unsigned i = 0; i < 5; ++i) s->settings[i].key = (uint16_t)(10u + i);
    refused_setup(&check, start->token, s, MVC_reset_CAPACITY);
    memset(s->settings, 0, sizeof s->settings);
    s->setting_count = 1;
    s->settings[0].key = 4;
    s->settings[0].value = 9;
    refused_setup(&check, start->token, s, MVC_reset_BAD_SETUP);
    s->settings[0].key = 10;
    assert(mvc_home_selected_setup(&f->options.selection, start->token, s) == MVC_reset_OK);
    assert(selected_setup(selected, s));
    refused_setup(&check, start->token, s, MVC_reset_BAD_SETUP);
    /* Fixture id 17 covers fixed options including key 10. */
    for (unsigned i = 0; i < 4; ++i) id = (id << 3) | s->settings[i].value;
    assert(mvc_home_practice(s, p->manifest.build_id, id, versions, &initial));
    assert(mvc_training_init(&p->training) == MVC_TRAINING_OK);
    assert(mvc_training_configure(&p->training, &initial, 0) == MVC_TRAINING_OK);
    assert(mvc_home_practice_bind(&p->step, &p->training, &f->controls, f->s.owner)
           == MVC_TRAINING_OK);
    assert(mvc_reset_session_init(&p->reset) == MVC_reset_OK);
    assert(mvc_reset_start(&p->reset, s, selected_setup, selected) == MVC_reset_OK);
}

static void restore_practice(Practice *p, Fixture *f, MVC_selection_setup *selected,
                             uint8_t reason)
{
    static const mvc_reset_resource assets[] = {
        {1, 2, MVC_reset_RESOURCE_LOGIC}, {2, 3, MVC_reset_RESOURCE_ART},
        {3, 4, MVC_reset_RESOURCE_AUDIO}
    };
    mvc_reset_residency resident = {42, assets, 2};
    mvc_reset_session *r = &p->reset;
    mvc_training *t = &p->training;
    mvc_training_intent request;
    mvc_reset_plan_result plan;
    mvc_reset_start_state observed;
    mvc_controls_input service = {0};
    uint32_t mismatch, serial = r->match_serial;
    uint16_t release;
    assert(mvc_training_get_intent(t, &request) == MVC_TRAINING_OK);
    assert(request.kind == MVC_TRAINING_INTENT_RESTORE_SETUP && request.reason == reason);
    assert(request.setup->stage == selected->stage && request.setup->seed == selected->seed);
    assert(request.setup->bindings_id[0] == (p->recorded_attack == MVC_controls_MP ? 9u : 8u));
    assert(request.setup->bindings_id[1] == 11u);
    for (unsigned side = 0; side < 2; ++side) {
        assert(request.setup->partner[side] == selected->partner[side]);
        for (unsigned slot = 0; slot < 2; ++slot)
            assert(request.setup->fighter[side][slot] == selected->fighters[side][slot]);
    }
    if (reason != MVC_TRAINING_REASON_CONFIGURE) {
        mvc_reset_manifest different = p->manifest;
        different.setup.teams[1][0] = selected->fighters[1][1];
        different.setup.teams[1][1] = selected->fighters[1][0];
        assert(mvc_reset_restart(r, serial) == MVC_reset_OK);
        assert(mvc_reset_service_load(r, r->token, &p->manifest, &resident, NULL, 0, &plan)
               == MVC_reset_BAD_PHASE); /* cannot skip teardown */
        assert(mvc_reset_complete_teardown(r, r->token) == MVC_reset_OK);
        assert(mvc_reset_service_load(r, r->token, &different, &resident, NULL, 0, &plan)
               == MVC_reset_SETUP_CHANGED);
    }
    assert(selected_setup(selected, &r->setup));
    p->manifest.required = assets;
    p->manifest.required_count = 3;
    assert(mvc_reset_service_load(r, r->token, &p->manifest, &resident, NULL, 0, &plan)
           == MVC_reset_RESOURCES_MISSING);
    assert(plan.missing == 1 && r->phase == MVC_reset_PHASE_LOAD);
    resident.count = 3;
    assert(mvc_reset_service_load(r, r->token, &p->manifest, &resident, NULL, 0, &plan)
           == MVC_reset_OK);
    assert(mvc_reset_restore(&p->manifest.setup, &observed) == MVC_reset_OK);
    assert(mvc_reset_complete_initialize(r, r->token, &observed, &mismatch) == MVC_reset_OK);
    release = r->token;
    for (unsigned i = 0; i < 7; ++i) {
        mvc_reset_session other = *r;
        unsigned char before[sizeof p->step];
        memcpy(before, &p->step, sizeof before);
        switch (i) {
        case 0: other.setup.seed ^= 1u; break;
        case 1: other.setup.stage ^= 1u; break;
        case 2: other.setup.teams[1][0] = r->setup.teams[1][1];
                other.setup.teams[1][1] = r->setup.teams[1][0]; break;
        case 3: other.setup.facing[3] = 1; break;
        case 4: other.setup.profiles[0] ^= 1u; break;
        case 5: other.setup.positions[2][1] = -1; break;
        default: ++other.setup.uses[1]; break;
        }
        assert(mvc_home_practice_begin(&p->step, t, &other, request.token, release, 0, 0)
               == MVC_reset_SETUP_CHANGED);
        assert(!memcmp(before, &p->step, sizeof before));
    }
    assert(mvc_home_practice_begin(&p->step, t, r, request.token, release, 0, 0) == MVC_reset_OK);
    service.connected = 3;
    service.raw[0] = service.raw[1] = MVC_controls_PAD_NEUTRAL;
    {
        mvc_reset_session other = *r;
        mvc_reset_manifest wrong = p->manifest;
        ++other.setup.meter[0];
        wrong.setup = other.setup;
        assert(mvc_home_practice_release(&p->step, t, &other, request.token, release,
            &f->controls, &service, 0, 0, &wrong, &resident) == MVC_reset_SETUP_CHANGED);
        assert(other.phase == MVC_reset_PHASE_RELEASE && t->mode == MVC_TRAINING_MODE_RESTORING);
    }
    assert(mvc_home_practice_release(&p->step, t, r, request.token - 1u, release,
        &f->controls, &service, 0, 0, &p->manifest, &resident) == MVC_reset_STALE);
    assert(mvc_home_practice_release(&p->step, t, r, request.token, (uint16_t)(release - 1u),
        &f->controls, &service, 0, 0, &p->manifest, &resident) == MVC_reset_STALE);
    service.raw[f->port] ^= A;
    assert(mvc_home_practice_release(&p->step, t, r, request.token, release,
        &f->controls, &service, 0, 0, &p->manifest, &resident) == MVC_reset_WAITING);
    assert(t->mode == MVC_TRAINING_MODE_RESTORING && r->match_serial == serial);
    service.raw[f->port] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_home_practice_release(&p->step, t, r, request.token, release,
        &f->controls, &service, 0, 0, &p->manifest, &resident) == MVC_reset_OK);
    assert(r->phase == MVC_reset_PHASE_PLAY && r->match_serial != serial);
    if (reason == MVC_TRAINING_REASON_CONFIGURE || reason == MVC_TRAINING_REASON_RECORD)
        assert(!mvc_training_count(t));
    else assert(mvc_training_count(t) == 3);
}

static void record_from_pause(Practice *p, Fixture *f, MVC_selection_setup *selected,
                              MVC_pause_state *pause)
{
    const unsigned keys[] = {UP, A, A, 0, A, 0, DOWN, 0, A, B, START};
    MVC_practice_menu menu = {0};
    MVC_pause_decision d;
    mvc_training *t = &p->training;
    mvc_training_output out;
    mvc_training_sample saved;
    uint32_t old = t->token;
    for (unsigned i = 0; i < sizeof keys / sizeof keys[0]; ++i) {
        f->sample.raw[f->port] = (uint16_t)~keys[i];
        f->sample.raw[f->port ^ 1u] = i == 7 ? (UINT16_MAX ^ A) : UINT16_MAX;
        assert(mvc_home_practice_menu_poll(&menu, t, &p->step, pause, &f->controls,
            &f->sample, 1, &d) == MVC_PAUSE_OK);
        assert(d.service && !d.deliver && !d.menu_edges && d.owner == f->port);
        assert(t->mode == (i < 4 ? MVC_TRAINING_MODE_LIVE :
                           i < 8 ? MVC_TRAINING_MODE_OPPONENT : MVC_TRAINING_MODE_RESTORING));
        if (i == 1 || i == 6 || i == 8) {
            assert(mvc_modes_pause_render(pause, &f->controls, NULL, NULL, &menu, t, &f->text)
                   == MVC_PAUSE_OK);
            placement(MVC_MODES_PAUSE_VIEW, &f->text, 0);
            if (i == 1) assert(!strcmp(f->text.row[1], "> CONTROL OPPONENT"));
            else assert(!strcmp(f->text.row[2], i == 6 ? "> RECORD" : "> RESTORING"));
        }
    }
    assert(t->token != old && pause->screen == MVC_PAUSE_SCREEN_RELEASE);
    f->sample.raw[f->port] = MVC_controls_PAD_NEUTRAL;
    assert(mvc_home_practice_pause_input(&p->step, t, t->token, pause, &f->controls,
        &f->sample, 1, 1, 0, &d, &out) == MVC_TRAINING_WAIT);
    assert(!out.deliver && !d.deliver && !mvc_training_count(t));
    restore_practice(p, f, selected, MVC_TRAINING_REASON_RECORD);
    assert(t->mode == MVC_TRAINING_MODE_RECORD && pause->owner == f->port);
    assert(mvc_home_practice_pause_input(&p->step, t, old, pause, &f->controls,
        &f->sample, 1, 1, 0, &d, &out) == MVC_TRAINING_ERR_STALE);
    assert(!out.deliver && pause->screen == MVC_PAUSE_SCREEN_RELEASE);
    /* New polls only: deferred neutral, unconsumed neutral, safe resume,
     * unconsumed Z, then two consumed samples of the same held attack. */
    for (unsigned i = 0; i < 6; ++i) {
        f->sample.raw[f->port] = i < 3 ? UINT16_MAX : (UINT16_MAX ^ Z);
        assert(mvc_home_practice_pause_input(&p->step, t, t->token, pause, &f->controls,
            &f->sample, 1, (uint8_t)(i != 1 && i != 3), i == 0, &d, &out) == MVC_TRAINING_OK);
        assert(d.service && d.deliver == out.deliver);
        if (i < 2 || i == 3) {
            assert(!out.deliver && mvc_training_count(t) == (i == 3 ? 1u : 0u));
            continue;
        }
        assert(out.deliver && pause->screen == MVC_PAUSE_SCREEN_GAME);
        assert((d.intent == MVC_PAUSE_INTENT_RESUME) == (i == 2));
        assert(out.sample_index == (i == 2 ? 0u : i - 3u));
        assert(!out.player[0].held && !out.player[0].edge);
        assert(mvc_training_get_sample(t, out.sample_index, &saved) == MVC_TRAINING_OK);
        assert(saved.held == (i == 2 ? 0u : p->recorded_attack));
        assert(saved.edge == (i == 4 ? p->recorded_attack : 0u));
        assert(out.player[1].held == saved.held && out.player[1].edge == saved.edge);
    }
    assert(mvc_training_count(t) == 3 && !t->player && p->step.owner == f->port);
}

/* Keep the original pause and slot. Stop and Play are separate player
 * requests, each with its own safe freeze, restore and consumed resume. */
static void playback_request(Practice *p, Fixture *f, MVC_selection_setup *selected,
                             MVC_pause_state *pause, uint8_t target)
{
    const int stop = target == MVC_TRAINING_MODE_LIVE;
    const unsigned keys[] = {UP, A, 0, UP, 0, stop ? UP :
        target == MVC_TRAINING_MODE_LOOP ? RIGHT : 0, 0, A, A, B, START};
    MVC_practice_menu menu = {0};
    MVC_pause_decision d;
    mvc_training_output out;
    mvc_training *t = &p->training;
    uint32_t token = t->token;
    assert(t->mode == (stop ? MVC_TRAINING_MODE_RECORD : MVC_TRAINING_MODE_LIVE));
    f->sample.raw[f->port] = UINT16_MAX ^ START;
    f->sample.raw[f->port ^ 1u] = UINT16_MAX;
    assert(mvc_home_practice_pause_input(&p->step, t, token, pause, &f->controls,
        &f->sample, 1, 1, 0, &d, &out) == MVC_TRAINING_OK);
    assert(d.intent == MVC_PAUSE_INTENT_FREEZE && d.owner == f->port && !out.deliver);
    for (unsigned i = 0; i < sizeof keys / sizeof keys[0]; ++i) {
        f->sample.raw[f->port] = (uint16_t)~keys[i];
        f->sample.raw[f->port ^ 1u] = i == 6 ? (UINT16_MAX ^ A) : UINT16_MAX;
        assert(mvc_home_practice_menu_poll(&menu, t, &p->step, pause, &f->controls,
            &f->sample, 1, &d) == MVC_PAUSE_OK);
        assert(d.service && !d.deliver && !d.menu_edges && d.owner == f->port);
        if (i == 6) {
            assert(mvc_modes_pause_render(pause, &f->controls, NULL, NULL, &menu, t, &f->text)
                   == MVC_PAUSE_OK);
            placement(MVC_MODES_PAUSE_VIEW, &f->text, 0);
            if (stop) assert(!strcmp(f->text.row[3], "> STOP"));
            else assert(!strcmp(f->text.row[4], target == MVC_TRAINING_MODE_LOOP ?
                                "> PLAY LOOP < >" : "> PLAY ONCE < >"));
        }
        if (i == 7) {
            assert(t->token != token && t->next_mode == target);
            token = t->token;
        }
        assert(t->token == token && mvc_training_count(t) == 3);
    }
    assert(pause->screen == MVC_PAUSE_SCREEN_RELEASE && t->mode == MVC_TRAINING_MODE_RESTORING);
    restore_practice(p, f, selected, stop ? MVC_TRAINING_REASON_STOP : MVC_TRAINING_REASON_PLAY);
    assert(t->mode == target && !t->cursor && pause->owner == f->port);
    /* Held confirm, unsafe neutral, skipped update and only then resume. */
    for (unsigned i = 0; i < 4; ++i) {
        f->sample.raw[f->port] = i ? UINT16_MAX : (UINT16_MAX ^ A);
        assert(mvc_home_practice_pause_input(&p->step, t, token, pause, &f->controls,
            &f->sample, (uint8_t)(i != 1), (uint8_t)(i != 2), 0, &d, &out) == MVC_TRAINING_OK);
        if (i < 3) assert(!out.deliver && !t->cursor && d.screen == MVC_PAUSE_SCREEN_RELEASE);
    }
    assert(d.intent == MVC_PAUSE_INTENT_RESUME && out.deliver && !out.events);
    assert(!out.player[0].held && !out.player[1].held && !out.player[0].edge && !out.player[1].edge);
    assert(out.sample_index == (stop ? MVC_TRAINING_NO_INDEX : 0u));
    assert(!t->player && p->step.owner == f->port && mvc_training_count(t) == 3);
}

static void playback_attacks(Practice *p, Fixture *f, MVC_pause_state *pause, int once)
{
    MVC_pause_decision d;
    mvc_training_output out;
    mvc_training *t = &p->training;
    assert(t->cursor == 1 && t->mode == (once ? MVC_TRAINING_MODE_ONCE : MVC_TRAINING_MODE_LOOP));
    f->sample.raw[f->port] = UINT16_MAX ^ A; /* owner LK, opponent recorded Z */
    for (unsigned i = 0; i <= 2; ++i) {
        assert(mvc_home_practice_pause_input(&p->step, t, t->token, pause, &f->controls,
            &f->sample, 1, (uint8_t)(i != 0), 0, &d, &out) == MVC_TRAINING_OK);
        if (!i) {
            assert(!out.deliver && t->cursor == 1);
            continue;
        }
        assert(out.deliver && out.sample_index == i && d.screen == MVC_PAUSE_SCREEN_GAME);
        assert(out.player[0].held == MVC_controls_LK && out.player[1].held == p->recorded_attack);
        assert(out.player[0].edge == (i == 1 ? MVC_controls_LK : 0u));
        assert(out.player[1].edge == (i == 1 ? p->recorded_attack : 0u));
        assert(out.events == (once && i == 2 ? MVC_TRAINING_EVENT_PLAYBACK_ENDED : 0u));
    }
    assert(t->mode == (once ? MVC_TRAINING_MODE_LIVE : MVC_TRAINING_MODE_LOOP));
}

static void playback_from_record(Practice *p, Fixture *f, MVC_selection_setup *selected,
                                 MVC_pause_state *pause)
{
    MVC_pause_decision d;
    mvc_training_output out;
    mvc_training *t = &p->training;
    uint32_t old;
    playback_request(p, f, selected, pause, MVC_TRAINING_MODE_LIVE);
    playback_request(p, f, selected, pause, MVC_TRAINING_MODE_ONCE);
    playback_attacks(p, f, pause, 1);
    playback_request(p, f, selected, pause, MVC_TRAINING_MODE_LOOP);
    playback_attacks(p, f, pause, 0);
    /* A new physical B reaches the loop boundary. Only retry may publish
     * that interrupted input, paired with the next take's neutral sample. */
    old = t->token;
    f->sample.raw[f->port] = UINT16_MAX ^ B;
    assert(mvc_home_practice_pause_input(&p->step, t, old, pause, &f->controls,
        &f->sample, 1, 1, 0, &d, &out) == MVC_TRAINING_WAIT);
    assert(!out.deliver && p->step.pending && t->cursor == 3 && t->token != old);
    assert(mvc_home_practice_retry(&p->step, t, t->token, &out) == MVC_TRAINING_WAIT);
    restore_practice(p, f, selected, MVC_TRAINING_REASON_LOOP);
    assert(mvc_home_practice_retry(&p->step, t, old, &out) == MVC_TRAINING_ERR_STALE);
    assert(!out.deliver && !t->cursor);
    assert(mvc_home_practice_retry(&p->step, t, t->token, &out) == MVC_TRAINING_OK);
    assert(out.deliver && !out.sample_index && !out.player[1].held && !out.player[1].edge);
    assert(out.player[0].held == MVC_controls_MK && out.player[0].edge == MVC_controls_MK);
    assert(mvc_home_practice_retry(&p->step, t, t->token, &out) == MVC_TRAINING_ERR_STALE);
    assert(!out.deliver && !p->step.pending && t->cursor == 1);
    playback_attacks(p, f, pause, 0);
    assert(mvc_training_count(t) == 3 && !t->player && p->step.owner == f->port);
}

static void direct_practice(uint8_t port, int always, int qualified, int remap)
{
    const int roll = always && qualified;
    uint8_t teams[2][2] = {{0x12, 0x14}, {0x0c, 0x0e}};
    const uint8_t buttons[2][2] = {{3, 3}, {3, 3}};
    const unsigned keys[] = {A | START, 0, Z, START, START};
    Fixture f;
    Practice practice = {0};
    mvc_controls_settings bindings;
    MVC_selection_view view;
    MVC_selection_intent intent = {0};
    MVC_selection_observed obs = {0};
    MVC_pause_state pause;
    MVC_pause_decision d;
    mvc_controls_output game;
    uint32_t token;
    setup(&f, port);
    /* Synthetic Practice qualifications only: Roll, helpers 0/2, stage 8. */
    f.policy.supported_modes = 1u << MVC_secrets_PRACTICE;
    if (qualified)
        f.policy.qualified[MVC_secrets_PRACTICE] = UINT32_C(1) << MVC_secrets_REGULAR_COUNT;
    f.build.partner_mask = 5;
    f.build.stage_mask = 1u << 8;
    open_list(&f);
    tap(&f, UP);
    bindings = f.controls.active;
    practice.recorded_attack = remap ? MVC_controls_MP : MVC_controls_HP;
    if (remap) {
        tap(&f, C);
        tap(&f, DOWN);
        tap(&f, A);
        assert(f.s.screen == MVC_MODES_BUTTONS && f.s.port == port);
        for (unsigned i = 0; i < 3u; ++i) tap(&f, DOWN);
        assert(strstr(f.text.row[4], "HP  Z"));
        assert(tap(&f, LEFT) == MVC_MODES_BINDINGS_CHANGED);
        assert(strstr(f.text.row[4], "HP  Y") && strstr(f.text.row[3], "MP  Z"));
        bindings.port[port].action[MVC_controls_BTN_Z] = MVC_controls_ACT_MP;
        bindings.port[port].action[MVC_controls_BTN_Y] = MVC_controls_ACT_HP;
        assert(!memcmp(&bindings, &f.controls.active, sizeof bindings));
        tap(&f, START);
        tap(&f, B);
        assert(f.s.screen == MVC_MODES_LIST && f.s.cursor == 3);
    }
    if (always) {
        tap(&f, A);
        tap(&f, A);
        tap(&f, RIGHT);
        tap(&f, START);
        assert(f.options.applied == MVC_secrets_ALWAYS && strstr(f.text.row[5], "NOT SAVED"));
        tap(&f, B);
    }
    tap(&f, UP);
    assert(!strcmp(f.text.row[3], "> PRACTICE MODE"));
    assert(tap(&f, A) == MVC_MODES_BEGIN_SELECT);
    assert(f.s.mode == MVC_secrets_PRACTICE && f.s.owner == port);
    if (remap) {
        MVC_selection_config bad = f.build;
        bad.reserved = 1;
        assert(mvc_modes_select(&f.s, &f.options, &bad, &f.policy, NULL) == MVC_selection_BAD_CONFIG);
        assert(f.s.screen == MVC_MODES_LIST && f.s.cursor == 2 && f.s.owner == port);
        assert(f.options.applied == (always ? MVC_secrets_ALWAYS : MVC_secrets_ORIGINAL));
        assert(!memcmp(&bindings, &f.controls.active, sizeof bindings));
        assert(tap(&f, C) == MVC_MODES_BEGIN_SELECT);
    }
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, NULL) == MVC_selection_OK);
    assert(f.s.screen == MVC_MODES_CLOSED && f.options.selection.phase == MVC_selection_PHASE_DIRECT);
    assert(f.options.selection.config.pad[0] == port && f.options.selection.config.pad[1] == port);
    assert(mvc_selection_set_stage(&f.options.selection, 8) == MVC_selection_OK);
    assert(!pick(&f, A, 0).changed); /* until neutral */
    assert(!pick(&f, 0, 0).changed);
    assert(mvc_selection_can_pick(&f.options.selection, 0, MVC_secrets_ROLL) == roll);
    if (roll) {
        teams[0][0] = MVC_secrets_ROLL;
        move_pick(&f, LEFT);
        move_pick(&f, UP);
        move_pick(&f, UP);
    }
    for (uint8_t side = 0; side < 2; ++side) {
        assert(!pick(&f, 0, A).changed); /* peer cannot choose either team */
        assert(!pick(&f, 0, 0).changed);
        for (unsigned k = MVC_selection_STEP_FIRST; k <= MVC_selection_STEP_PARTNER; ++k) {
            assert(mvc_selection_get_view(&f.options.selection, side, &view) == MVC_selection_OK);
            assert(view.active && view.step == k);
            if ((!side && k == MVC_selection_STEP_PARTNER) ||
                (side && k == MVC_selection_STEP_ORDER)) move_pick(&f, RIGHT);
            intent = pick(&f, A, 0);
            if (side && k == MVC_selection_STEP_PARTNER) break;
            assert(intent.kind == MVC_selection_INTENT_NONE && intent.changed);
            assert(!pick(&f, A, 0).changed); /* also through the side switch */
            assert(!pick(&f, 0, 0).changed);
        }
    }
    assert(intent.kind == MVC_selection_INTENT_COMMIT && intent.token);
    token = intent.token;
    memcpy(obs.fighters, teams, sizeof teams);
    obs.partner[0] = 2;
    obs.stage = 8;
    obs.resident = MVC_selection_ALL_RESOURCES;
    assert(mvc_selection_report_load(&f.options.selection, &obs, &intent) == MVC_selection_STALE);
    obs.token = token;
    obs.resident ^= MVC_selection_RESOURCE(0, 1);
    assert(mvc_selection_report_load(&f.options.selection, &obs, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_NONE && intent.missing == MVC_selection_RESOURCE(0, 1));
    assert(mvc_options_start_play(&f.options, 0) == MVC_selection_BAD_PHASE);
    refused_setup(&f.options.selection, token, &practice.manifest.setup, MVC_reset_BAD_PHASE);
    obs.resident = MVC_selection_ALL_RESOURCES;
    assert(mvc_selection_report_load(&f.options.selection, &obs, &intent) == MVC_selection_OK);
    assert(intent.kind == MVC_selection_INTENT_START && intent.token == token);
    assert(!memcmp(intent.setup.fighters, teams, sizeof teams));
    assert(!memcmp(intent.setup.buttons, buttons, sizeof buttons));
    assert(intent.setup.partner[0] == 2 && !intent.setup.partner[1] && intent.setup.stage == 8);

    /* Caller policy: only the title owner drives the first team in live play. */
    assert(mvc_controls_set_route(&f.controls, port ? MVC_controls_NO_SIDE : 0,
                                  port ? 0 : MVC_controls_NO_SIDE) == MVC_controls_OK);
    assert(mvc_modes_pause_init(&pause, f.s.mode, MVC_PAUSE_CAP_PRACTICE) == MVC_PAUSE_OK);
    assert(!memcmp(&bindings, &f.controls.active, sizeof bindings));
    assert(mvc_options_start_play(&f.options, 1) == MVC_selection_OK);
    for (unsigned i = 0; i < sizeof keys / sizeof keys[0]; ++i) {
        f.sample.raw[port] = (uint16_t)~keys[i];
        f.sample.raw[port ^ 1u] = i == 2 ? (UINT16_MAX ^ A) : UINT16_MAX;
        assert(mvc_options_pause_sample(&f.options, &pause, &f.controls, &f.sample,
            (uint8_t)(i != 3), (uint8_t)(1u << port), &d, &game) == MVC_PAUSE_OK);
        assert(d.service && d.deliver == game.deliver && !game.held[1]);
        if (i == 0) {
            assert(!game.deliver && d.screen == MVC_PAUSE_SCREEN_GAME);
            configure_practice(&practice, &f, &intent);
            restore_practice(&practice, &f, &intent.setup, MVC_TRAINING_REASON_CONFIGURE);
        }
        if (game.deliver) {
            /* HOME-08 already mapped this LIVE sample. Never step HOME-04 twice. */
            mvc_training_sample live = {game.held[0], game.pressed[0]};
            mvc_training_output out;
            assert(mvc_training_consume(&practice.training, live, 1, &out) == MVC_TRAINING_OK);
            assert(out.deliver && out.player[0].held == live.held && !out.player[1].held);
            assert(out.player[0].edge == live.edge && !mvc_training_count(&practice.training));
        }
        if (i == 1) assert(game.deliver && !game.held[0] && !game.start_held);
        if (i == 2) assert(game.deliver && game.pressed[0] == practice.recorded_attack);
        if (i == 3) assert(game.deliver && d.screen == MVC_PAUSE_SCREEN_PENDING && d.owner == port);
        if (i == 4) assert(!game.deliver && d.intent == MVC_PAUSE_INTENT_FREEZE && d.owner == port);
    }
    assert(mvc_modes_pause_render(&pause, &f.controls, NULL, NULL, NULL, NULL, &f.text) == MVC_PAUSE_OK);
    assert(!strcmp(f.text.row[4], "  PRACTICE SETTINGS"));
    placement(MVC_MODES_PAUSE_VIEW, &f.text, 0);
    record_from_pause(&practice, &f, &intent.setup, &pause);
    playback_from_record(&practice, &f, &intent.setup, &pause);
    assert(f.options.applied == (always ? MVC_secrets_ALWAYS : MVC_secrets_ORIGINAL));
    assert(!memcmp(&f.controls.active, &bindings, sizeof bindings));
    assert(!f.controls.route[port] && f.controls.route[port ^ 1u] == MVC_controls_NO_SIDE);
    assert(!f.score.match_serial);
}

enum { ORIGINAL_OPTION, UNQUALIFIED_SECRET, QUALIFIED_SECRET, SECRET_CASES };

/* Two picks, order and partner per side. Versus alternates the pads and
 * leaves the other pad's last button down. Practice uses one pad in turn. */
static MVC_selection_intent direct_teams(Fixture *f, const unsigned keys[2][2],
                                         uint8_t expected, unsigned held[2])
{
    const int versus = f->s.mode == MVC_secrets_VERSUS;
    const uint8_t port = f->port;
    MVC_selection_intent intent = {0};
    MVC_selection_view view;
    for (unsigned n = 0; n < 8u; ++n) {
        const uint8_t side = (uint8_t)(versus ? (n & 1u) ^ port : n >> 2);
        const unsigned k = versus ? n >> 1 : n & 3u, pad = versus ? side : port;
        const unsigned changed = versus ? 1u << side : 3u;
        unsigned moves = 0;
        held[pad] = 0;
        assert(!pick(f, held[port], held[port ^ 1u]).changed);
        if (side == port) {
            /* The same inputs reach Roll, or Gambit while Roll is locked. */
            if (k == MVC_selection_STEP_FIRST) moves = side ? 5u : 3u;
            if (k == MVC_selection_STEP_ORDER) moves = 1;
        } else if (k == MVC_selection_STEP_PARTNER) moves = 1;
        for (unsigned i = 0; i < moves; ++i) {
            held[pad] = k ? RIGHT : i ? UP : LEFT;
            intent = pick(f, held[port], held[port ^ 1u]);
            assert(intent.kind == MVC_selection_INTENT_NONE && intent.changed == changed);
            held[pad] = 0;
            assert(!pick(f, held[port], held[port ^ 1u]).changed);
        }
        assert(mvc_selection_get_view(&f->options.selection, side, &view) == MVC_selection_OK);
        assert(view.active && view.step == k);
        if (side == port && !k) assert(view.fighter == expected);
        held[pad] = k < 2u ? keys[side][k] : A;
        intent = pick(f, held[port], held[port ^ 1u]);
        if (n == 7u) break;
        assert(intent.kind == MVC_selection_INTENT_NONE && intent.changed == changed);
        assert(!pick(f, held[port], held[port ^ 1u]).changed);
    }
    return intent;
}

/* Original Versus select. The game supplies the picks and, interleaved by
 * side, the attack that confirmed each one. */
static MVC_selection_intent native_teams(Fixture *f, uint32_t token,
    uint8_t team[2][2], uint8_t button[2][2], const uint8_t partner[2])
{
    MVC_selection_state *s = &f->options.selection;
    MVC_selection_intent intent;
    uint16_t picks[4], roulette[2];
    for (unsigned i = 0; i < 4u; ++i) picks[i] = team[i / 2u][i % 2u];
    for (unsigned i = 0; i < 2u; ++i) roulette[i] = (uint16_t)(partner[i] * 4u);
    assert(mvc_selection_capture_begin(s, token, 100) == MVC_selection_OK);
    for (unsigned n = 0; n < 4u; ++n) {
        MVC_selection_confirmation seen = {0};
        const unsigned side = (n & 1u) ^ f->port, slot = n >> 1;
        assert(mvc_selection_import_captured(s, token, picks, roulette, &intent)
               == MVC_selection_BAD_INPUT); /* a confirmation is still missing */
        seen.token = token;
        seen.before = seen.after = 101u + n;
        seen.fighter = team[side][slot];
        seen.attacks = (uint16_t)(MVC_selection_BUTTON1 << button[side][slot]);
        seen.player = (uint8_t)side;
        seen.pick = (uint8_t)slot;
        assert(mvc_selection_capture_observe(s, &seen) == MVC_selection_OK);
    }
    assert(mvc_selection_import_captured(s, token, picks, roulette, &intent) == MVC_selection_OK);
    assert(intent.token == token);
    return intent;
}

/* HOME-08 choice through HOME-06 loading to the HOME-03 setup. Only Roll is
 * qualified, synthetically, and residency and generations are simulated.
 * port owns the menu and names the side that reaches for the secret. */
static void verified_load(uint8_t port, uint8_t mode, unsigned scenario)
{
    static const struct {
        uint8_t before, after, resident, status;
        uint8_t missing; /* 1 or 2: which partner lacks art, 0: full mask */
        uint8_t both;    /* order seen by this read: both sides swapped, or only port */
    } reads[] = {
        {2, 2, 1, MVC_selection_STALE, 0, 1}, /* full mask of the previous load */
        {2, 3, 2, MVC_selection_STALE, 0, 1}, /* loader moved during the read */
        {2, 3, 3, MVC_selection_STALE, 0, 1},
        {0, 0, 0, MVC_selection_STALE, 0, 1},
        {2, 2, 2, MVC_selection_OK, 1, 1},
        {3, 3, 2, MVC_selection_STALE, 0, 0}, /* older mask completes the hole */
        {3, 3, 3, MVC_selection_OK, 2, 0},    /* with the last OK read, a full union */
        {4, 4, 3, MVC_selection_STALE, 0, 1},
        {4, 4, 4, MVC_selection_OK, 0, 1}
    };
    const unsigned last = (unsigned)(sizeof reads / sizeof reads[0]) - 1u;
    const unsigned keys[2][2] = {{A, Z}, {C, MVC_controls_PAD_X}};
    const int secret = scenario == QUALIFIED_SECRET;
    const int direct = secret || mode == MVC_secrets_PRACTICE;
    uint8_t team[2][2] = {{0x12, 0x14}, {0x0e, 0x0c}};
    uint8_t button[2][2] = {{3, 2}, {5, 0}}; /* A, Z, C, X as attack indices */
    uint8_t partner[2] = {0, 0};
    unsigned held[2] = {0, 0}, order = 0;
    unsigned char saved[sizeof(MVC_selection_state)];
    Fixture f;
    MVC_selection_state *s = &f.options.selection;
    MVC_selection_intent intent;
    MVC_selection_observed obs = {0};
    mvc_reset_setup reset = {0};
    uint32_t token;
    setup(&f, port);
    team[port][0] = (uint8_t)(secret ? MVC_secrets_ROLL : 0x0a);
    partner[port ^ 1u] = 2;
    f.policy.supported_modes = (1u << MVC_secrets_VERSUS) | (1u << MVC_secrets_PRACTICE);
    /* Qualification in the other mode must not leak into this one. */
    f.policy.qualified[scenario == UNQUALIFIED_SECRET ? mode ^ 1u : mode] =
        UINT32_C(1) << MVC_secrets_REGULAR_COUNT;
    f.build.partner_mask = 5;
    f.build.stage_mask = 1u << 8;
    f.build.confirm_mask = MVC_selection_ATTACKS ^ MVC_selection_BUTTON5;
    f.build.flags = MVC_selection_ALLOW_VS_SWAP;
    open_list(&f);
    tap(&f, UP);
    if (scenario != ORIGINAL_OPTION) {
        tap(&f, A);
        tap(&f, A);
        tap(&f, RIGHT);
        tap(&f, START);
        tap(&f, B);
    }
    assert(f.options.applied == (scenario == ORIGINAL_OPTION ? MVC_secrets_ORIGINAL
                                                             : MVC_secrets_ALWAYS));
    tap(&f, UP);
    if (mode == MVC_secrets_VERSUS) tap(&f, UP);
    assert(tap(&f, A) == MVC_MODES_BEGIN_SELECT && f.s.mode == mode);
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, &f.score) == MVC_selection_OK);
    assert(s->phase == (direct ? MVC_selection_PHASE_DIRECT : MVC_selection_PHASE_ARCADE));
    assert(mvc_selection_set_stage(s, 8) == MVC_selection_OK);
    assert(mvc_selection_can_pick(s, port, MVC_secrets_ROLL) == secret);

    held[port] = A; /* down on the first selection sample */
    intent = pick(&f, held[port], held[port ^ 1u]);
    assert(!intent.changed);
    if (direct) {
        assert(intent.kind == MVC_selection_INTENT_NONE);
        const uint8_t first = team[port][0], attack = button[port][0];
        intent = direct_teams(&f, keys, first, held);
        team[port][0] = team[port][1]; /* this side chose reverse order */
        team[port][1] = first;
        button[port][0] = button[port][1];
        button[port][1] = attack;
    } else {
        assert(intent.kind == MVC_selection_INTENT_RUN_ARCADE);
        intent = native_teams(&f, intent.token, team, button, partner);
    }
    assert(intent.kind == MVC_selection_INTENT_COMMIT && intent.token);
    assert(!memcmp(intent.setup.fighters, team, sizeof team));
    assert(!memcmp(intent.setup.buttons, button, sizeof button));
    assert(!memcmp(intent.setup.partner, partner, sizeof partner));
    token = intent.token;

    reset.speed = 2;
    reset.profiles[0] = 8;
    reset.profiles[1] = 11;
    for (unsigned i = 0; i < 4u; ++i) reset.facing[i] = (int8_t)(i < 2u ? 1 : -1);
    assert(mvc_reset_setup_validate(&reset) == MVC_reset_OK);
    obs.token = token; /* every read names the current commit */
    obs.stage = 8;
    memcpy(obs.partner, partner, sizeof partner);
    for (unsigned n = 0; n <= last; ++n) {
        const unsigned swapped = reads[n].both ? 3u : 1u << port;
        const uint32_t hole = !reads[n].missing ? 0 :
            MVC_selection_RESOURCE(4u + (port ^ (reads[n].missing - 1u)), 1);
        for (unsigned i = 0; i < 4u; ++i)
            obs.fighters[i / 2u][i % 2u] = team[i / 2u][(i ^ (swapped >> (i / 2u))) & 1u];
        obs.resident = MVC_selection_ALL_RESOURCES ^ hole;
        memcpy(saved, s, sizeof saved);
        memset(&intent, 0xff, sizeof intent);
        assert(mvc_selection_report_load_verified(s, &obs, reads[n].before, reads[n].after,
            reads[n].resident, &intent) == (MVC_selection_status)reads[n].status);
        if (reads[n].status == MVC_selection_OK) {
            assert(intent.missing == hole && intent.changed == (order ^ swapped));
            order = swapped;
        } else {
            assert(!memcmp(saved, s, sizeof saved)); /* not even the order */
            assert(!intent.missing && !intent.changed);
        }
        if (n == last) break;
        assert(intent.kind == MVC_selection_INTENT_NONE && !intent.token);
        assert(s->phase == MVC_selection_PHASE_LOADING && !mvc_selection_started(s, token));
        assert(mvc_options_start_play(&f.options, 0) == MVC_selection_BAD_PHASE);
        refused_setup(s, token, &reset, MVC_reset_BAD_PHASE);
        intent = pick(&f, held[port], held[port ^ 1u]); /* last confirm stays down */
        assert(intent.kind == MVC_selection_INTENT_NONE && !intent.changed);
    }
    assert(intent.kind == MVC_selection_INTENT_START && intent.token == token);

    /* A repeat of the accepted read cannot start twice or disturb the setup. */
    memcpy(saved, s, sizeof saved);
    assert(mvc_selection_report_load_verified(s, &obs, 4, 4, 4, &intent) == MVC_selection_BAD_PHASE);
    assert(intent.kind == MVC_selection_INTENT_NONE && !memcmp(saved, s, sizeof saved));
    refused_setup(s, token - 1u, &reset, MVC_reset_STALE);
    assert(mvc_home_selected_setup(s, token, &reset) == MVC_reset_OK);
    assert(reset.setting_count == 4u && reset.stage == 8 && reset.seed == 123u);
    assert(!memcmp(reset.partners, partner, sizeof partner));
    for (unsigned i = 0; i < 4u; ++i) {
        const unsigned side = i / 2u, slot = (i & 1u) ^ 1u; /* both sides ended swapped */
        assert(reset.teams[side][i & 1u] == team[side][slot]);
        assert(reset.settings[i].key == i + 1u && reset.settings[i].value == button[side][slot]);
        assert(mvc_secrets_is_secret(reset.teams[side][i & 1u]) ==
               (secret && reset.teams[side][i & 1u] == MVC_secrets_ROLL));
    }

    /* The held confirm is no attack. Release, then one fresh press is. */
    assert(mvc_options_start_play(&f.options, 0) == MVC_selection_OK);
    for (unsigned i = 0; i < 3u; ++i) {
        const unsigned attack = i == 2u ? MVC_controls_HP : 0u;
        mvc_controls_output game;
        f.sample.raw[port] = (uint16_t)~(i == 2u ? (unsigned)Z : i ? 0u : held[port]);
        f.sample.raw[port ^ 1u] = (uint16_t)~(i ? 0u : held[port ^ 1u]);
        assert(mvc_options_play_sample(&f.options, &f.controls, &f.sample, &game)
               == MVC_selection_OK);
        assert(game.deliver && game.held[port] == attack && game.pressed[port] == attack);
        assert(!game.held[port ^ 1u] && !game.start_held);
    }
}

static void raster(void)
{
    MVC_mode_frame frame, previous;
    MVC_mode_font font = {0};
    MVC_pause_text text = {{{0}}};
    uint8_t data[4609], backup[4609];
    font.glyph['A'-'!'][0] = 0x23;
    font.glyph['A'-'!'][15] = 0x04;
    font.glyph['A'-'!'][31] = 0x06;
    font.glyph['2'-'!'][0] = 0x50;
    memcpy(text.row[0], "A2 ", 4);
    memcpy(text.row[1], "> A", 4);
    memset(data, 0xdb, sizeof data);
    assert(mvc_modes_raster(MVC_MODES_OPTIONS, &text, &font, data, 288, &frame) == MVC_PAUSE_OK);
    assert(frame.texture_bytes == 288 && data[288] == 0xdb);
    assert(mvc_modes_accent(&frame, 0, 'A') && !mvc_modes_accent(&frame, 0, '2'));
    assert(mvc_modes_accent(&frame, 1, 'A'));
    /* Distinct adjacent pens survive, extend once, then halo once. */
    assert(data[0] == 0x23 && data[1] == 0x3f && !data[2]);
    assert(!memcmp(data, data + 12, 12) && data[24] == 0xff && !data[36]);
    assert(data[7*12+3] == 0xf4 && !data[7*12+4] && !data[8*12+3]);
    assert(data[8*12+4] == 0x5f && data[9*12+4] == 0xff && !data[10*12+4]);
    assert(data[15*12+3] == 0xf6 && data[192] == 0 && data[193] == 0);
    assert(text.row[1][0] == '>' && data[192+8] == 0x23);
    for (unsigned y = 0; y < 16; ++y) {
        assert(!memcmp(data + y*12+8, "\0\0\0", 4));
        if (y < 8) assert(!memcmp(data + y*12+4, "\0\0\0", 4));
    }
    previous = frame;
    memcpy(backup, data, sizeof data);
    assert(mvc_modes_raster(MVC_MODES_OPTIONS, &text, &font, data, 287, &frame) == MVC_PAUSE_ERR_ARGUMENT);
    text.row[5][0] = 'Z';
    assert(mvc_modes_raster(MVC_MODES_OPTIONS, &text, &font, data, sizeof data, &frame) == MVC_PAUSE_ERR_MISSING);
    assert(!memcmp(backup, data, sizeof data) && !memcmp(&previous, &frame, sizeof frame));
    text.row[5][0] = text.row[0][0] = 0;
    assert(mvc_modes_raster(MVC_MODES_LIST, &text, &font, data, 96, &frame) == MVC_PAUSE_OK);
    assert(!data[0] && !data[1] && data[8] == 0x23 && !data[9] && data[95] == 6);
    assert(mvc_modes_accent(&frame, 1, 'A'));
    text.row[1][0] = ' ';
    assert(mvc_modes_raster(MVC_MODES_LIST, &text, &font, backup, 96, &frame) == MVC_PAUSE_OK);
    assert(!mvc_modes_accent(&frame, 1, 'A') && !memcmp(data, backup, 96));
    text.row[1][0] = '>';
    assert(mvc_modes_raster(MVC_MODES_PAUSE_VIEW, &text, &font, data, 96, &frame) == MVC_PAUSE_ERR_MISSING);
    font.glyph['>'-'!'][0] = 0x07;
    assert(mvc_modes_raster(MVC_MODES_PAUSE_VIEW, &text, &font, data, 96, &frame) == MVC_PAUSE_OK);
    assert(data[0] == 0xf7);
    text.row[1][0] = ' ';
    assert(mvc_modes_raster(MVC_MODES_PAUSE_VIEW, &text, &font, data, 96, &frame) == MVC_PAUSE_OK);
    assert(data[0] == 0xff && data[8] == 0x23 && data[9] == 0xff && data[95] == 0xf6);
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i)
        memset(text.row[i], 'A', MVC_PAUSE_TEXT_COLUMNS);
    data[4608] = 0xbd;
    assert(mvc_modes_raster(MVC_MODES_PAUSE_VIEW, &text, &font, data, 4608, &frame) == MVC_PAUSE_OK);
    assert(frame.texture_bytes == 4608 && data[4607] == 0xf6 && data[4608] == 0xbd);
    memset(&text, 0, sizeof text);
    assert(mvc_modes_raster(MVC_MODES_CLOSED, &text, NULL, NULL, 0, &frame) == MVC_PAUSE_OK);
    assert(!frame.texture_bytes && !frame.hide_native_prompt && !frame.hide_title_sprites);
}

/* Exact edge, then one cell more. The old row 25 geometry must fail there. */
static void label_edges(void)
{
    static const uint8_t screens[] = {
        MVC_MODES_LIST, MVC_MODES_OPTIONS, MVC_MODES_GAME, MVC_MODES_BUTTONS
    };
    assert(!hits_label(240, 200, 8, 8) && hits_label(241, 200, 8, 8));
    assert(!hits_label(336, 200, 8, 8) && hits_label(335, 200, 8, 8));
    assert(!hits_label(248, 192, 8, 8) && hits_label(248, 193, 8, 8));
    assert(!hits_label(248, 208, 8, 8) && hits_label(248, 207, 8, 8));
    for (unsigned k = 0; k < sizeof screens; ++k) {
        MVC_pause_text text = {{{0}}};
        MVC_mode_frame frame;
        /* 19 cells from column 12 end on dot 248. */
        memset(text.row[5], 'A', 19);
        placement(screens[k], &text, 0);
        assert(mvc_modes_layout(screens[k], &text, &frame) == MVC_PAUSE_OK);
        assert(frame.lines[5].column == 12 && frame.lines[5].row == 25);
        assert(!hits_label(12 * 8, 25 * 8, 19 * 8, 8));
        /* 20 cells start in the same column and cover its first cell. */
        text.row[5][19] = 'A';
        placement(screens[k], &text, 0);
        assert(mvc_modes_layout(screens[k], &text, &frame) == MVC_PAUSE_OK);
        assert(frame.lines[5].column == 12 && frame.lines[5].row == 24);
        assert(hits_label(12 * 8, 25 * 8, 20 * 8, 8));
        /* Row 24 ends on dot 200. One dot lower fails. */
        assert(!hits_label(12 * 8, 24 * 8, 20 * 8, 8));
        assert(hits_label(12 * 8, 24 * 8 + 1, 20 * 8, 8));
    }
}

/* Literal rows for every notice render() can produce. Returns its bit. */
enum { NOTICE_COUNT = 13 };
static unsigned notice(const Fixture *f)
{
    static const struct { const char *text; uint8_t row; } notices[NOTICE_COUNT] = {
        {"A/C/START OK  B BACK", 24}, {"CONNECT BOTH PADS", 25},
        {"SELECTION UNAVAILABLE", 24}, {"SECRETS SAVED", 25},
        {"SECRETS NOT SAVED", 25}, {"SESSION ONLY", 25},
        {"CHECK CURRENT SET", 25}, {"ALWAYS REQUIRES DIRECT", 24},
        {"B/START KEEP AND EXIT", 24}, {"SESSION ONLY  START EXIT", 24},
        {"< > CHANGE  START EXIT", 24}, {"SAVED  START EXIT", 25},
        {"NOT SAVED  SESSION ONLY", 24}
    };
    MVC_mode_frame frame;
    unsigned i, x;
    if (!f->text.row[5][0]) return 0;
    for (i = 0; i < NOTICE_COUNT && strcmp(f->text.row[5], notices[i].text); ++i) {}
    assert(i < NOTICE_COUNT);
    assert(mvc_modes_layout(f->s.screen, &f->text, &frame) == MVC_PAUSE_OK);
    assert(frame.lines[5].row == notices[i].row);
    /* Negative control. Each moved notice did cover the label on row 25. */
    x = frame.lines[5].column * 8u;
    assert(hits_label(x, 25 * 8, (unsigned)strlen(notices[i].text) * 8u, 8) ==
           (notices[i].row == 24));
    return 1u << i;
}

/* Every page the selector can show. render() checks size, placement and
 * the packed commands in both tables. */
static void real_layouts(uint8_t port)
{
    Fixture f;
    unsigned seen = 0;
    setup(&f, port);
    f.s.fields = 151;
    render(&f);
    assert(!strcmp(f.text.row[2], "PRESS START"));
    f.s.owner = port;
    for (unsigned n = 0; n < 49u; ++n) {
        unsigned row = n % 7u;
        f.s.message = (uint8_t)(n / 7u);
        f.s.screen = (uint8_t)(row < 4u ? MVC_MODES_LIST : MVC_MODES_OPTIONS);
        f.s.cursor = (uint8_t)(row < 4u ? row : row - 4u);
        render(&f);
        seen |= notice(&f);
    }
    f.s.message = 0;
    f.s.screen = MVC_MODES_GAME;
    for (unsigned n = 0; n < 64u; ++n) {
        f.s.cursor = (uint8_t)(n & 3u);
        f.options.draft = (uint8_t)((n >> 2) & 1u);
        f.s.draft_arcade = (uint8_t)((n >> 3) & 1u);
        f.s.draft_set = (uint8_t)(n >> 4);
        render(&f);
        seen |= notice(&f);
    }
    f.s.screen = MVC_MODES_BUTTONS;
    for (unsigned n = 0; n < 72u; ++n) {
        static const uint8_t messages[] = {0, 5, 3, 4}; /* session, saved, not saved */
        f.s.cursor = (uint8_t)(n % 9u);
        f.s.port = (uint8_t)((n / 9u) & 1u);
        f.s.message = messages[n / 18u];
        render(&f);
        seen |= notice(&f);
    }
    assert(seen == (1u << NOTICE_COUNT) - 1u);
    f.s.message = f.s.cursor = 0;
    f.s.screen = MVC_MODES_RELEASE;
    render(&f);
    assert(!notice(&f));
}

/* The last direct commit, on copies with a guard at each end. */
enum { BANK_WORDS = (int)(MVC_MODE_TABLE_BYTES / 2u) };
static uint16_t direct_bank[BANK_WORDS + 2];
static uint32_t direct_memo[MVC_MODE_MEMO + 2u];
static MVC_mode_pause_spans direct_spans;

/* Against the staged commit's results. patch is NULL after a refusal. */
static int direct_matches(const uint16_t *bank, const uint32_t *memo,
                          const MVC_mode_pause_patch *patch)
{
    const MVC_mode_pause_spans *s = &direct_spans;
    const uint8_t *raw = (const uint8_t *)s;
    if (direct_bank[0] != 0xd00d || direct_bank[BANK_WORDS + 1] != 0xd00d ||
        direct_memo[0] != 0x5e5e5e5eu || direct_memo[MVC_MODE_MEMO + 1u] != 0x5e5e5e5eu) return 0;
    if (bank && memcmp(direct_bank + 1, bank, MVC_MODE_TABLE_BYTES)) return 0;
    if (memo && memcmp(direct_memo + 1, memo, MVC_MODE_MEMO * sizeof *memo)) return 0;
    if (patch)
        return s->end == patch->end && s->texture_bytes == patch->frame.texture_bytes &&
               s->command_offset == patch->command_offset &&
               s->command_bytes == patch->command_bytes &&
               s->memo_first == patch->memo_first && s->memo_count == patch->memo_count;
    for (size_t i = 0; i < sizeof *s; ++i)
        if (raw[i] != 0xa5) return 0;
    return 1;
}

/* In place of mvc_modes_pause_commit, whose results the caller checks. The
 * direct commit gets equal copies first and has to agree on everything. A bank
 * must have all its words behind it, whatever capacity says. */
static MVC_pause_status commit_both(volatile uint16_t *bank, uint32_t capacity, uint32_t base,
    uint32_t count, uint32_t flags, uint32_t *memo, const MVC_mode_font *font,
    const MVC_pause_text *text, MVC_mode_pause_patch *patch)
{
    const uintptr_t at = (uintptr_t)bank, odd = at & 1u;
    const uint16_t *words = bank ? (const uint16_t *)(at - odd) : NULL;
    volatile uint16_t *copy =
        bank ? (volatile uint16_t *)((uintptr_t)(direct_bank + 1) + odd) : NULL;
    MVC_pause_status got, want;
    direct_bank[0] = direct_bank[BANK_WORDS + 1] = 0xd00d;
    direct_memo[0] = direct_memo[MVC_MODE_MEMO + 1u] = 0x5e5e5e5eu;
    if (words) memcpy(direct_bank + 1, words, MVC_MODE_TABLE_BYTES);
    if (memo) memcpy(direct_memo + 1, memo, MVC_MODE_MEMO * sizeof *memo);
    memset(&direct_spans, 0xa5, sizeof direct_spans);
    got = mvc_modes_pause_commit_direct(copy, capacity, base, count, flags,
        memo ? direct_memo + 1 : NULL, font, text, patch ? &direct_spans : NULL);
    want = mvc_modes_pause_commit(bank, capacity, base, count, flags, memo, font, text, patch);
    assert(got == want);
    assert(direct_matches(words, memo, want == MVC_PAUSE_OK ? patch : NULL));
    return want;
}

#ifdef MVC_MODES_GLYPHS
static void font_page(const MVC_pause_text *text);
#endif

static void pause_page(Fixture *f, const MVC_pause_state *pause,
    const mvc_controls_state *controls, const MVC_pause_moves_view *view,
    const MVC_pause_moves_request *live, const MVC_practice_menu *menu,
    const mvc_training *training)
{
    assert(mvc_modes_pause_render(pause, controls, view, live, menu, training, &f->text)
           == MVC_PAUSE_OK);
    assert(mvc_pause_text_commands(&f->text));
    placement(MVC_MODES_PAUSE_VIEW, &f->text, 0);
#ifdef MVC_MODES_GLYPHS
    font_page(&f->text);
#endif
}

#ifdef MVC_MODES_GLYPHS
/* The project's 5x7 glyphs as the packed font, dots at x 1..5 and y 0..6. */
enum {
    FONT_CODES = '_' - '!' + 1,
    FONT_SOURCE = (int)(sizeof source_glyphs / sizeof source_glyphs[0]),
    FONT_SPRITES = 500,
    FONT_END = (96 + FONT_SPRITES * 32) / 2,
    FONT_WORDS = (int)(MVC_MODE_TABLE_BYTES / 2u)
};
enum { FONT_GOOD, FONT_BAD_CODE, FONT_DUPLICATE, FONT_BAD_ROW, FONT_BLANK };
_Static_assert(sizeof(MVC_mode_font) == 2016u && FONT_CODES == 63, "packed font size");
static MVC_mode_font source_font;
static uint16_t font_vram[2][FONT_WORDS];

/* Pen 1 only, high nibble first. Codes without a source glyph stay zero, which
 * the raster reports as missing. A refusal leaves out alone. */
static int font_pack(const Glyph *source, size_t count, MVC_mode_font *out)
{
    MVC_mode_font next = {{{0}}};
    uint8_t used[FONT_CODES] = {0};
    for (size_t i = 0; i < count; ++i) {
        const Glyph *g = &source[i];
        unsigned slot, ink = 0;
        if (g->c < '!' || g->c > '_') return FONT_BAD_CODE;
        slot = (unsigned)(g->c - '!');
        if (used[slot]) return FONT_DUPLICATE;
        used[slot] = 1;
        for (unsigned y = 0; y < 7u; ++y) {
            const char *row = g->r[y];
            if (!row || strlen(row) != 5u || strspn(row, "01") != 5u) return FONT_BAD_ROW;
            for (unsigned x = 1; x <= 5u; ++x) {
                if (row[x - 1u] != '1') continue;
                next.glyph[slot][y * 4u + x / 2u] |= (uint8_t)(x & 1u ? 0x01 : 0x10);
                ink = 1;
            }
        }
        if (!ink) return FONT_BLANK;
    }
    *out = next;
    return FONT_GOOD;
}

/* The checks read the source strings again, never the packed bytes. */
static const Glyph *font_glyph(char ch)
{
    for (unsigned i = 0; i < FONT_SOURCE; ++i)
        if (source_glyphs[i].c == ch) return &source_glyphs[i];
    return NULL;
}

static unsigned font_dot(const Glyph *g, unsigned x, unsigned y)
{
    return g && y < 7u && x >= 1u && x <= 5u && g->r[y][x - 1u] == '1';
}

static int font_matches(const MVC_mode_font *font)
{
    for (unsigned i = 0; i < FONT_CODES; ++i) {
        const Glyph *g = font_glyph((char)('!' + i));
        for (unsigned n = 0; n < 64u; ++n)
            if (((font->glyph[i][n / 2u] >> (n & 1u ? 0 : 4)) & 15u) != font_dot(g, n & 7u, n / 8u))
                return 0;
    }
    return 1;
}

/* First code the source lacks, or 0. */
static char font_missing(const MVC_pause_text *text)
{
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i)
        for (const char *p = text->row[i]; *p; ++p)
            if (*p != ' ' && !font_glyph(*p)) return *p;
    return 0;
}

/* Through the live commit, on a fresh 500 sprite list in one of two banks. */
static MVC_pause_status font_commit(const MVC_mode_font *font, const MVC_pause_text *text,
                                    unsigned side)
{
    static uint16_t native[2][FONT_WORDS];
    static uint32_t memo[MVC_MODE_MEMO];
    static MVC_mode_pause_patch patch;
    uint16_t *bank = font_vram[side];
    MVC_pause_status status;
    memset(font_vram, 0xab, sizeof font_vram);
    bank[32] = 4;
    bank[33] = 0;
    bank[FONT_END] = SAT_V1_END_CODE;
    memcpy(native, font_vram, sizeof native);
    status = commit_both(bank, MVC_MODE_TABLE_BYTES, side * MVC_MODE_TABLE_BYTES,
        FONT_SPRITES, MVC_MODE_COMMIT_IDLE | MVC_MODE_COMMIT_BANK95, memo, font, text, &patch);
    assert(!memcmp(font_vram[side ^ 1u], native[side ^ 1u], sizeof native[0]));
    if (status != MVC_PAUSE_OK) assert(!memcmp(bank, native[side], sizeof native[0]));
    return status;
}

/* Every dot of the committed rows against the source: ink is white or, on the
 * selected row, yellow. All else is the dark panel. */
static int font_drawn(const MVC_pause_text *text, unsigned side)
{
    const uint16_t *bank = font_vram[side], *cmd = bank + FONT_END;
    unsigned at = MVC_MODE_TAIL;
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        const char *line = text->row[i];
        const unsigned w = (unsigned)strlen(line);
        if (!w) continue;
        if (cmd[4] * 8u != side * MVC_MODE_TABLE_BYTES + at || cmd[5] != (w << 8 | 8u)) return 0;
        for (unsigned n = 0; n < w * 64u; ++n) {
            unsigned x = n % (w * 8u), y = n / (w * 8u);
            unsigned pen = (bank[(at + n / 2u) / 2u] >> (12u - 4u * (n & 3u))) & 15u;
            unsigned want = !font_dot(font_glyph(line[x / 8u]), x & 7u, y) ? 3u :
                            line[0] == '>' ? 2u : 1u;
            if (pen != want) return 0;
        }
        at += w * 32u;
        cmd += 16;
    }
    return *cmd == SAT_V1_END_CODE;
}

/* Called for every page that pause_page renders. */
static void font_page(const MVC_pause_text *text)
{
    const char missing = font_missing(text);
    if (missing) fprintf(stderr, "source font lacks 0x%02x '%c'\n", (unsigned)missing, missing);
    assert(!missing);
    for (unsigned side = 0; side < 2u; ++side) {
        assert(font_commit(&source_font, text, side) == MVC_PAUSE_OK);
        assert(font_drawn(text, side));
    }
}

static void font_source(void)
{
    static const int expected[] = {
        FONT_BAD_CODE, FONT_BAD_CODE, FONT_BAD_CODE, FONT_DUPLICATE, FONT_BAD_ROW,
        FONT_BAD_ROW, FONT_BAD_ROW, FONT_BAD_ROW, FONT_BAD_ROW, FONT_BLANK
    };
    /* Made-up dots. The literal bytes fix the nibble order and the margins. */
    static const Glyph pattern = {
        'A', {"10000", "01000", "00100", "00010", "00001", "11111", "10011"}
    };
    static const uint8_t packed[32] = {
        0x01, 0, 0, 0, 0, 0x10, 0, 0, 0, 0x01, 0, 0, 0, 0, 0x10, 0,
        0, 0, 0x01, 0, 0x01, 0x11, 0x11, 0, 0x01, 0, 0x11, 0
    };
    const unsigned last = FONT_SOURCE - 1u;
    Glyph list[FONT_SOURCE];
    MVC_mode_font bad, kept;
    MVC_pause_text text = {{{0}}};
    unsigned r = 0, available = 0;

    assert(font_pack(source_glyphs, FONT_SOURCE, &source_font) == FONT_GOOD);
    assert(font_matches(&source_font));
    assert(font_pack(&pattern, 1, &bad) == FONT_GOOD);
    for (unsigned i = 0; i < sizeof bad.glyph; ++i)
        assert(bad.glyph[i / 32u][i % 32u] == (i / 32u == 'A' - '!' ? packed[i % 32u] : 0));

    memset(&bad, 0xa5, sizeof bad);
    memcpy(&kept, &bad, sizeof kept);
    for (unsigned trial = 0; trial < sizeof expected / sizeof expected[0]; ++trial) {
        memcpy(list, source_glyphs, sizeof list);
        switch (trial) {
        case 0: list[0].c = ' '; break; /* implicit, never a slot */
        case 1: list[0].c = 'a'; break;
        case 2: list[last].c = '_' + 1; break;
        case 3: list[last].c = list[0].c; break;
        case 4: list[last].r[6] = NULL; break;
        case 5: list[last].r[6] = "0111"; break;
        case 6: list[last].r[6] = "011100"; break;
        case 7: list[last].r[6] = "01 10"; break;
        case 8: list[last].r[6] = "01210"; break;
        default:
            for (unsigned y = 0; y < 7u; ++y) list[last].r[y] = "00000";
            break;
        }
        assert(font_pack(list, FONT_SOURCE, &bad) == expected[trial]);
        assert(!memcmp(&bad, &kept, sizeof bad));
    }

    /* Each code alone. Only those in the source draw, the rest refuse. */
    for (unsigned i = 0; i < FONT_CODES; ++i) {
        const char ch = (char)('!' + i);
        const int have = font_glyph(ch) != NULL;
        text.row[2][0] = ch;
        assert(font_missing(&text) == (have ? 0 : ch));
        for (unsigned side = 0; side < 2u; ++side) {
            assert(font_commit(&source_font, &text, side) ==
                   (have ? MVC_PAUSE_OK : MVC_PAUSE_ERR_MISSING));
            assert(!have || font_drawn(&text, side));
        }
        available += (unsigned)have;
    }
    assert(available == FONT_SOURCE);

    /* Damaged fonts. The commit cannot see wrong dots, so the checks must. */
    memcpy(text.row[2], "> RESUME", sizeof "> RESUME");
    while (source_glyphs[r].c != 'R') assert(++r < FONT_SOURCE);
    for (unsigned side = 0; side < 2u; ++side) {
        memcpy(list, source_glyphs, sizeof list);
        list[r] = list[last];
        assert(font_pack(list, last, &bad) == FONT_GOOD && !font_matches(&bad));
        assert(font_commit(&bad, &text, side) == MVC_PAUSE_ERR_MISSING);

        for (unsigned i = 0; i < sizeof bad.glyph; ++i) {
            unsigned pair = source_font.glyph[i / 32u][i % 32u];
            bad.glyph[i / 32u][i % 32u] = (uint8_t)(pair << 4 | pair >> 4);
        }
        assert(!font_matches(&bad));
        assert(font_commit(&bad, &text, side) == MVC_PAUSE_OK && !font_drawn(&text, side));

        bad = source_font;
        bad.glyph['R' - '!'][31] = 0x01; /* a dot outside the 5x7 box */
        assert(!font_matches(&bad));
        assert(font_commit(&bad, &text, side) == MVC_PAUSE_OK && !font_drawn(&text, side));
        bad.glyph['R' - '!'][31] = 0x03;
        assert(font_commit(&bad, &text, side) == MVC_PAUSE_ERR_TEXT);
    }
}

/* Literal rows, so the page checks in pause_page are known to have seen the
 * default buttons, both team commands, every command token and Quit. */
static void font_menus(uint8_t port)
{
    static const uint8_t directions[] = {
        MVC_PAUSE_TOKEN_UP, MVC_PAUSE_TOKEN_DOWN, MVC_PAUSE_TOKEN_FORWARD, MVC_PAUSE_TOKEN_BACK,
        MVC_PAUSE_TOKEN_UP_FORWARD, MVC_PAUSE_TOKEN_UP_BACK,
        MVC_PAUSE_TOKEN_DOWN_FORWARD, MVC_PAUSE_TOKEN_DOWN_BACK
    };
    static const uint8_t attacks[] = {
        MVC_PAUSE_TOKEN_ANY_PUNCH, MVC_PAUSE_TOKEN_THEN, MVC_PAUSE_TOKEN_ANY_KICK,
        MVC_PAUSE_TOKEN_OR, MVC_PAUSE_TOKEN_RELEASE, MVC_PAUSE_TOKEN_LP
    };
    static const MVC_pause_move moves[] = {
        {"A", directions, (uint8_t)sizeof directions, MVC_PAUSE_KIND_HYPER,
         MVC_PAUSE_NEEDS_AIR | MVC_PAUSE_NEEDS_CHARGE | MVC_PAUSE_NEEDS_PARTNER, 9},
        {"B", attacks, (uint8_t)sizeof attacks, MVC_PAUSE_KIND_LAUNCHER, MVC_PAUSE_NEEDS_GROUND, 0}
    };
    static const char *const facing[] = {
        "UPDNFWBKUFUBDFDB", "UPDNRTLFURULDRDL", "UPDNLFRTULURDLDR"
    };
    Fixture f;
    MVC_pause_state pause;
    MVC_pause_move_set set = {{0x12, 0, 0}, MVC_PAUSE_PROFILE_CLASSIC, 2, moves};
    MVC_pause_moves_request live = {0};
    MVC_pause_moves_view view;
    const Glyph *r = font_glyph('R');
    setup(&f, port);
    assert(mvc_modes_pause_init(&pause, MVC_secrets_PRACTICE, MVC_PAUSE_CAP_MASK) == MVC_PAUSE_OK);
    pause.owner = port;

    /* One scanline by hand: dots 1 and 3 of the yellow R in RESUME. */
    pause.screen = MVC_PAUSE_SCREEN_MENU;
    pause_page(&f, &pause, &f.controls, NULL, NULL, NULL, NULL);
    assert(strlen(f.text.row[0]) == 13u && !strcmp(f.text.row[1], "> RESUME"));
    assert(r && !strcmp(r->r[4], "10100"));
    for (unsigned side = 0; side < 2u; ++side) {
        const uint16_t *dots = font_vram[side] + (MVC_MODE_TAIL + 13u * 32u + (4u * 8u + 2u) * 4u) / 2u;
        assert(font_commit(&source_font, &f.text, side) == MVC_PAUSE_OK);
        assert(dots[0] == 0x3232 && dots[1] == 0x3333);
    }

    pause.screen = MVC_PAUSE_SCREEN_CONTROLS;
    pause_page(&f, &pause, &f.controls, NULL, NULL, NULL, NULL);
    assert(!strcmp(f.text.row[1], "LP X    LK A") && !strcmp(f.text.row[2], "MP Y    MK B"));
    assert(!strcmp(f.text.row[3], "HP Z    HK C"));
    pause.index = (uint8_t)(mvc_pause_item_count(&pause) - 1u);
    pause.screen = MVC_PAUSE_SCREEN_CONFIRM;
    pause_page(&f, &pause, &f.controls, NULL, NULL, NULL, NULL);
    assert(!strcmp(f.text.row[2], "MAIN MENU") && !strcmp(f.text.row[5], "A YES  B NO"));

    live.point[port].fighter = 0x12;
    live.sets = &set;
    live.set_count = 1;
    live.shared = mvc_pause_classic_shared;
    live.shared_count = MVC_PAUSE_CLASSIC_SHARED_COUNT;
    pause.screen = MVC_PAUSE_SCREEN_MOVES;
    for (unsigned i = 0; i < 3u; ++i) {
        live.facing[port] = (uint8_t)i;
        if (i) { /* the two buttons that are free by default */
            f.controls.active.port[port].action[MVC_controls_BTN_L] = MVC_controls_ACT_TAG;
            f.controls.active.port[port].action[MVC_controls_BTN_R] = MVC_controls_ACT_PARTNER;
        }
        assert(mvc_home_moves_open(&pause, &f.controls, &live, &view) == MVC_PAUSE_OK);
        assert(pause.pages == 2);
        pause_page(&f, &pause, &f.controls, &view, &live, NULL, NULL);
        assert(!strcmp(f.text.row[1], "A HYP AIR CHG PTN LV9") && !strcmp(f.text.row[2], facing[i]));
        assert(!strcmp(f.text.row[3], "B LCH GND") && !strcmp(f.text.row[4], "X/Y/Z,A/B/C/REL X"));
        assert(!strcmp(f.text.row[5], "LEFT/RIGHT PAGE  B BACK"));
        pause.page = 1;
        pause_page(&f, &pause, &f.controls, &view, &live, NULL, NULL);
        assert(!strcmp(f.text.row[1], "TAG OUT TEAM") && !strcmp(f.text.row[3], "PARTNER ASSIST TEAM"));
        assert(!strcmp(f.text.row[2], i ? "HOLD Z+C OR HOLD L" : "HOLD Z+C"));
        assert(!strcmp(f.text.row[4], i ? "Y+B OR R" : "Y+B"));
    }
}

#ifdef MVC_MODES_FONT_EXPORT
/* Exactly the 2,016 bytes of MVC_mode_font, read back. C11 "x" creates the file
 * or fails, so an existing one is never opened for writing. Nothing is ever
 * removed. A failed write leaves its partial file and says so. */
static int font_export(const char *path)
{
    uint8_t check[sizeof source_font + 1u];
    FILE *file = fopen(path, "wbx");
    int ok;
    if (!file) {
        fprintf(stderr, "cannot create %s, it must not exist yet\n", path);
        return 1;
    }
    ok = fwrite(&source_font, 1, sizeof source_font, file) == sizeof source_font;
    if (fclose(file)) ok = 0;
    file = ok ? fopen(path, "rb") : NULL;
    ok = file && fread(check, 1, sizeof check, file) == sizeof source_font &&
         !memcmp(check, &source_font, sizeof source_font);
    if (file) (void)fclose(file);
    if (!ok) fprintf(stderr, "write or check failed, %s may be partial, do not use it\n", path);
    return !ok;
}
#endif
#endif

/* Every pause page and notice. The move rows are HOME-05's shared ones and
 * the practice states are set directly, for their text only. */
static void pause_layouts(uint8_t port)
{
    static const uint8_t modes[] = {
        MVC_secrets_ARCADE, MVC_secrets_VERSUS, MVC_secrets_PRACTICE
    };
    Fixture f;
    MVC_pause_state pause;
    MVC_pause_move_set set = {{0x12, 0, 0}, MVC_PAUSE_PROFILE_CLASSIC,
                              MVC_PAUSE_CLASSIC_SHARED_COUNT, mvc_pause_classic_shared};
    MVC_pause_moves_request live = {0};
    MVC_pause_moves_view view;
    MVC_practice_menu menu = {0};
    mvc_training training;
    setup(&f, port);
    for (unsigned m = 0; m < sizeof modes; ++m) {
        assert(mvc_modes_pause_init(&pause, modes[m], MVC_PAUSE_CAP_MASK) == MVC_PAUSE_OK);
        pause.owner = port;
        pause.screen = MVC_PAUSE_SCREEN_MENU;
        for (unsigned i = 0, count = mvc_pause_item_count(&pause); i < count; ++i) {
            pause.index = (uint8_t)i;
            for (unsigned screen = MVC_PAUSE_SCREEN_MENU; screen < MVC_PAUSE_SCREEN_COUNT; ++screen) {
                if (screen == MVC_PAUSE_SCREEN_PRACTICE) continue;
                pause.screen = (uint8_t)screen;
                pause_page(&f, &pause, &f.controls, NULL, NULL, NULL, NULL);
                pause_page(&f, &pause, NULL, NULL, NULL, NULL, NULL); /* NOT AVAILABLE */
            }
        }
    }

    live.point[port].fighter = 0x12;
    live.sets = &set;
    live.set_count = 1;
    live.shared = mvc_pause_classic_shared;
    live.shared_count = MVC_PAUSE_CLASSIC_SHARED_COUNT;
    pause.screen = MVC_PAUSE_SCREEN_MOVES;
    assert(mvc_home_moves_open(&pause, &f.controls, &live, &view) == MVC_PAUSE_OK);
    assert(pause.pages == 2);
    for (pause.page = 0; pause.page < 2u; ++pause.page) {
        pause_page(&f, &pause, &f.controls, &view, &live, NULL, NULL);
        assert(!strcmp(f.text.row[5], "LEFT/RIGHT PAGE  B BACK"));
    }
    pause.page = pause.pages = 0;

    pause.screen = MVC_PAUSE_SCREEN_PRACTICE;
    assert(mvc_training_init(&training) == MVC_TRAINING_OK);
    training.token = menu.token = 1;
    menu.owner = port;
    for (unsigned n = 0; n < 8u * 4u * 2u * 2u; ++n) {
        training.mode = (uint8_t)(n & 7u); /* OFF to BLOCKED */
        menu.row = (uint8_t)((n >> 3) & 3u);
        menu.loop = (uint8_t)((n >> 5) & 1u);
        training.slot[3] = (uint8_t)(n >> 6); /* empty or one sample */
        pause_page(&f, &pause, &f.controls, NULL, NULL, &menu, &training);
    }
}

/* Raster at the selector's texture offset. Only the reported bytes may
 * change, so the 512 loader bytes after the 4,096 stay as they were. */
static void restore_raster(const MVC_pause_text *text)
{
    static uint8_t table[0x8000];
    static MVC_mode_font font;
    MVC_mode_frame frame, before;
    unsigned bytes;
    memset(&font, 0x12, sizeof font);
    assert(mvc_modes_layout(MVC_MODES_PAUSE_VIEW, text, &frame) == MVC_PAUSE_OK);
    bytes = frame.texture_bytes;
    assert(bytes && bytes <= MVC_MODE_LOADER - MVC_MODE_TAIL);
    memcpy(&before, &frame, sizeof frame);
    memset(table, 0xab, sizeof table);
    assert(mvc_modes_raster(MVC_MODES_PAUSE_VIEW, text, &font, table + MVC_MODE_TAIL,
                            bytes - 1u, &frame) == MVC_PAUSE_ERR_ARGUMENT);
    memset(font.glyph['S'-'!'], 0, 32);
    assert(mvc_modes_raster(MVC_MODES_PAUSE_VIEW, text, &font, table + MVC_MODE_TAIL,
                            bytes, &frame) == MVC_PAUSE_ERR_MISSING);
    assert(!memcmp(&before, &frame, sizeof frame));
    for (unsigned i = 0; i < sizeof table; ++i) assert(table[i] == 0xab);
    memset(font.glyph['S'-'!'], 0x12, 32);
    assert(mvc_modes_raster(MVC_MODES_PAUSE_VIEW, text, &font, table + MVC_MODE_TAIL,
                            bytes, &frame) == MVC_PAUSE_OK);
    for (unsigned i = 0; i < sizeof table; ++i)
        assert((table[i] == 0xab) == (i < MVC_MODE_TAIL || i >= MVC_MODE_TAIL + bytes));
}

enum { PROMPT_USUAL, PROMPT_LOADING, PROMPT_FAILED };

/* RELEASE or MENU. The usual text must match HOME-05's own byte for byte. */
static void restore_text(Fixture *f, const MVC_pause_state *pause,
    const mvc_controls_state *controls, const mvc_training *t, int prompt)
{
    MVC_pause_text want;
    assert(mvc_pause_render(pause, NULL, NULL, &want) == MVC_PAUSE_OK);
    if (prompt && pause->screen == MVC_PAUSE_SCREEN_MENU) {
        const char *hint = prompt == PROMPT_LOADING ? "A SELECT  RESUME WAITS" :
            mvc_pause_item_at(pause, pause->index) == MVC_PAUSE_ITEM_PRACTICE ?
            "A SELECT  RETRY INSIDE" : "RETRY LOAD IN SETTINGS";
        memset(want.row[5], 0, sizeof want.row[5]);
        memcpy(want.row[5], hint, 22);
    } else if (prompt) {
        static const MVC_pause_text loading = {{
            "LOADING PRACTICE", "", "RELEASE ALL BUTTONS", "P1 START OPENS MENU"
        }}, failed = {{
            "LOAD FAILED", "", "CANNOT RESUME", "P1 START OPENS MENU",
            "RETRY LOAD IN", "PRACTICE SETTINGS"
        }};
        want = prompt == PROMPT_FAILED ? failed : loading;
        want.row[3][1] = (char)('1' + pause->owner);
    }
    pause_page(f, pause, controls, NULL, NULL, NULL, t);
    assert(!memcmp(&want, &f->text, sizeof want));
    if (prompt) restore_raster(&f->text);
}

/* One sample through the poll that owns the screen. Nothing reaches play. */
static void restore_sample(Fixture *f, const MVC_practice_step *step, const mvc_training *t,
    MVC_pause_state *pause, unsigned key, unsigned peer, uint8_t screen)
{
    MVC_pause_decision d;
    mvc_controls_output game;
    f->sample.raw[f->port] = (uint16_t)~key;
    f->sample.raw[f->port ^ 1u] = (uint16_t)~peer;
    if (pause->screen == MVC_PAUSE_SCREEN_MENU)
        assert(mvc_home_pause_step(pause, &f->controls, &f->sample, 1,
            (uint8_t)(1u << f->port), &d, &game) == MVC_PAUSE_OK);
    else
        assert(mvc_home_practice_restore_poll(step, t, t->token, pause, &f->controls,
            &f->sample, 1, &d) == MVC_PAUSE_OK);
    assert(!d.deliver && d.intent != MVC_PAUSE_INTENT_RESUME);
    assert(pause->screen == screen && d.screen == screen);
}

static void restore_moves(Fixture *f, const mvc_training *t, uint8_t side, int hidden)
{
    MVC_pause_move_set set = {{0x12, 0, 0}, MVC_PAUSE_PROFILE_CLASSIC,
                              MVC_PAUSE_CLASSIC_SHARED_COUNT, mvc_pause_classic_shared};
    MVC_pause_moves_request live = {0};
    MVC_pause_moves_view view;
    MVC_pause_state pause;
    live.point[side].fighter = 0x12;
    live.sets = &set;
    live.set_count = 1;
    live.shared = mvc_pause_classic_shared;
    live.shared_count = MVC_PAUSE_CLASSIC_SHARED_COUNT;
    for (unsigned practice = 0; practice < 2u; ++practice) {
        const int blank = practice && hidden;
        assert(mvc_modes_pause_init(&pause, (uint8_t)(practice ? MVC_secrets_PRACTICE :
            MVC_secrets_VERSUS), MVC_PAUSE_CAP_MASK) == MVC_PAUSE_OK);
        pause.owner = f->port;
        pause.screen = MVC_PAUSE_SCREEN_MOVES;
        assert(mvc_home_moves_open(&pause, &f->controls, &live, &view) == MVC_PAUSE_OK);
        pause_page(f, &pause, &f->controls, &view, &live, NULL, t);
        assert(!strcmp(f->text.row[5], blank ? "B BACK" : "LEFT/RIGHT PAGE  B BACK"));
        assert((strcmp(f->text.row[2], "NOT AVAILABLE") == 0) == blank);
    }
}

static void route_sample(Fixture *f, const MVC_practice_step *step, mvc_training *t,
    MVC_pause_state *pause, MVC_practice_menu *menu, unsigned key, unsigned peer, uint8_t screen)
{
    const int entering = pause->screen == MVC_PAUSE_SCREEN_MENU;
    MVC_pause_decision d;
    f->sample.raw[f->port] = (uint16_t)~key;
    f->sample.raw[f->port ^ 1u] = (uint16_t)~peer;
    assert(mvc_home_practice_menu_poll(menu, t, step, pause, &f->controls,
        &f->sample, 1, &d) == MVC_PAUSE_OK);
    assert(!d.deliver && d.owner == f->port && pause->screen == screen && d.screen == screen);
    assert(d.intent == (entering && key == A && screen == MVC_PAUSE_SCREEN_PRACTICE ?
                        MVC_PAUSE_INTENT_OPEN_PRACTICE : MVC_PAUSE_INTENT_NONE));
}

/* Follow the failed-load hints from RELEASE to Practice Settings. Use the real
 * bridge button and verify the updated render before backing out.
 * Starts and ends on RELEASE, blocked, with every button up. */
static void retry_route(Fixture *f, MVC_practice_step *step, mvc_training *t,
                        MVC_pause_state *pause)
{
    static const unsigned keys[] = {0, DOWN, 0, DOWN, 0, DOWN, 0};
    static mvc_training bad;
    const uint8_t absent = (uint8_t)(3u ^ (1u << f->port));
    MVC_practice_menu menu = {0};
    MVC_pause_state other;
    mvc_controls_state routes;
    MVC_pause_text direct;
    uint32_t old = t->token;

    /* An absent pad cannot follow the hint, nor can Start held on return. */
    f->sample.connected = absent;
    restore_sample(f, step, t, pause, START, 0, MVC_PAUSE_SCREEN_RELEASE);
    restore_text(f, pause, &f->controls, t, PROMPT_FAILED);
    f->sample.connected = 3;
    restore_sample(f, step, t, pause, START, 0, MVC_PAUSE_SCREEN_RELEASE);
    restore_sample(f, step, t, pause, 0, 0, MVC_PAUSE_SCREEN_RELEASE);
    restore_text(f, pause, &f->controls, t, PROMPT_FAILED);
    assert(mvc_pause_text_commands(&f->text) == 5);
    restore_sample(f, step, t, pause, START, 0, MVC_PAUSE_SCREEN_MENU);
    for (unsigned i = 0; i < sizeof keys / sizeof keys[0]; ++i) {
        route_sample(f, step, t, pause, &menu, keys[i], i == 4 ? A : 0, MVC_PAUSE_SCREEN_MENU);
        assert(pause->index == (i + 1u) / 2u);
        restore_text(f, pause, &f->controls, t, PROMPT_FAILED);
    }
    f->sample.connected = absent;
    route_sample(f, step, t, pause, &menu, 0, A, MVC_PAUSE_SCREEN_MENU);
    restore_text(f, pause, &f->controls, t, PROMPT_FAILED);
    f->sample.connected = 3;
    route_sample(f, step, t, pause, &menu, 0, 0, MVC_PAUSE_SCREEN_MENU);

    /* The row named by the hint is visible from every cursor position. */
    other = *pause;
    for (other.index = 0; other.index < mvc_pause_item_count(pause); ++other.index) {
        unsigned found = 0;
        restore_text(f, &other, &f->controls, t, PROMPT_FAILED);
        for (unsigned i = 1; i < 5u; ++i)
            found += strcmp(f->text.row[i] + 2, "PRACTICE SETTINGS") == 0;
        assert(found == 1u);
    }

    /* No hint on the menu either where Practice Settings would refuse. */
    restore_text(f, pause, NULL, t, PROMPT_USUAL);
    restore_text(f, pause, &f->controls, NULL, PROMPT_USUAL);
    for (unsigned p = 0; p < 2u; ++p) {
        routes = f->controls;
        routes.route[p] = (uint8_t)(t->player ^ 1u);
        restore_text(f, pause, &routes, t, PROMPT_USUAL);
    }
    other = *pause;
    other.owner ^= 1u;
    restore_text(f, &other, &f->controls, t, PROMPT_USUAL);
    bad = *t;
    bad.player ^= 1u;
    restore_text(f, pause, &f->controls, &bad, PROMPT_USUAL);
    bad = *t;
    bad.token = 0;
    restore_text(f, pause, &f->controls, &bad, PROMPT_USUAL);

    /* The page it opens is drawn by the bridge alone. */
    route_sample(f, step, t, pause, &menu, A, 0, MVC_PAUSE_SCREEN_PRACTICE);
    assert(menu.token == t->token && menu.owner == f->port);
    pause_page(f, pause, &f->controls, NULL, NULL, &menu, t);
    assert(mvc_home_practice_menu_render(&menu, t, pause, &direct) == MVC_PAUSE_OK);
    assert(!memcmp(&direct, &f->text, sizeof direct));

    /* The text follows retrying, success and a second failure at once. */
    assert(!strcmp(f->text.row[1], "> RETRY RESTORE"));
    route_sample(f, step, t, pause, &menu, A, 0, MVC_PAUSE_SCREEN_PRACTICE);
    assert(t->token == old && !menu.armed);
    route_sample(f, step, t, pause, &menu, 0, 0, MVC_PAUSE_SCREEN_PRACTICE);
    route_sample(f, step, t, pause, &menu, A, 0, MVC_PAUSE_SCREEN_PRACTICE);
    assert(t->mode == MVC_TRAINING_MODE_RESTORING && t->token != old && menu.token == t->token);
    pause_page(f, pause, &f->controls, NULL, NULL, &menu, t);
    assert(!strcmp(f->text.row[1], "> RESTORING"));
    assert(mvc_home_practice_bind(step, t, &f->controls, f->port) == MVC_TRAINING_OK);
    route_sample(f, step, t, pause, &menu, B, 0, MVC_PAUSE_SCREEN_MENU);
    restore_text(f, pause, &f->controls, t, PROMPT_LOADING);
    bad = *t;
    assert(mvc_training_restore_complete(&bad, bad.token, 1) == MVC_TRAINING_OK);
    restore_text(f, pause, &f->controls, &bad, PROMPT_USUAL);
    assert(mvc_training_restore_complete(t, old, 0) == MVC_TRAINING_ERR_STALE);
    restore_text(f, pause, &f->controls, t, PROMPT_LOADING);
    assert(mvc_training_restore_complete(t, t->token, 0) == MVC_TRAINING_OK);
    restore_text(f, pause, &f->controls, t, PROMPT_FAILED);
    route_sample(f, step, t, pause, &menu, 0, 0, MVC_PAUSE_SCREEN_MENU);
    route_sample(f, step, t, pause, &menu, B, 0, MVC_PAUSE_SCREEN_RELEASE);
    restore_text(f, pause, &f->controls, t, PROMPT_FAILED);
    restore_sample(f, step, t, pause, 0, 0, MVC_PAUSE_SCREEN_RELEASE);
}

/* Either pad on either team. The load fails twice, then succeeds. */
static void restore_prompt(uint8_t port, uint8_t side)
{
    static const uint8_t others[] = {MVC_secrets_ARCADE, MVC_secrets_VERSUS};
    static const uint8_t screens[] = {
        MVC_PAUSE_SCREEN_CONTROLS, MVC_PAUSE_SCREEN_CONFIRM, MVC_PAUSE_SCREEN_HANDOFF
    };
    static mvc_training t, bad;
    Fixture f;
    MVC_practice_step step = {0};
    mvc_training_setup start = {0};
    mvc_controls_state routes;
    MVC_pause_state pause, other;
    MVC_pause_decision d;
    MVC_pause_text plain;
    mvc_training_output out;
    uint32_t old;
    setup(&f, port);
    f.sample.connected = 3;
    for (unsigned i = 0; i < 2u; ++i) {
        start.profile_version[i] = 1;
        start.facing[i][0] = start.facing[i][1] = (int8_t)(i ? -1 : 1);
    }
    assert(mvc_controls_set_route(&f.controls, (uint8_t)(port ? MVC_controls_NO_SIDE : side),
        (uint8_t)(port ? side : MVC_controls_NO_SIDE)) == MVC_controls_OK);
    assert(mvc_training_init(&t) == MVC_TRAINING_OK);
    assert(mvc_training_configure(&t, &start, side) == MVC_TRAINING_OK);
    assert(mvc_home_practice_bind(&step, &t, &f.controls, port) == MVC_TRAINING_OK);
    assert(mvc_modes_pause_init(&pause, MVC_secrets_PRACTICE, MVC_PAUSE_CAP_MASK) == MVC_PAUSE_OK);

    for (int failed = 0; failed <= 1; ++failed) {
        const int prompt = failed ? PROMPT_FAILED : PROMPT_LOADING;
        if (!failed) {
            restore_sample(&f, &step, &t, &pause, 0, 0, MVC_PAUSE_SCREEN_GAME);
            assert(mvc_modes_pause_render(&pause, &f.controls, NULL, NULL, NULL, &t, &f.text)
                   == MVC_PAUSE_OK && !mvc_pause_text_commands(&f.text));
        } else {
            assert(mvc_training_restore_complete(&t, t.token, 0) == MVC_TRAINING_OK);
            restore_text(&f, &pause, &f.controls, &t, prompt); /* no input needed */
        }
        restore_sample(&f, &step, &t, &pause, START, 0, MVC_PAUSE_SCREEN_MENU);
        restore_text(&f, &pause, &f.controls, &t, prompt);
        restore_sample(&f, &step, &t, &pause, 0, 0, MVC_PAUSE_SCREEN_MENU);
        restore_sample(&f, &step, &t, &pause, B, 0, MVC_PAUSE_SCREEN_RELEASE);
        restore_text(&f, &pause, &f.controls, &t, prompt);
        restore_sample(&f, &step, &t, &pause, 0, START, MVC_PAUSE_SCREEN_RELEASE);
        restore_sample(&f, &step, &t, &pause, 0, 0, MVC_PAUSE_SCREEN_RELEASE);
        restore_text(&f, &pause, &f.controls, &t, prompt);
        /* Do what the prompt says, then leave with Start still down. */
        restore_sample(&f, &step, &t, &pause, START, 0, MVC_PAUSE_SCREEN_MENU);
        restore_sample(&f, &step, &t, &pause, 0, 0, MVC_PAUSE_SCREEN_MENU);
        restore_sample(&f, &step, &t, &pause, START, 0, MVC_PAUSE_SCREEN_RELEASE);
        restore_sample(&f, &step, &t, &pause, START, 0, MVC_PAUSE_SCREEN_RELEASE);
        restore_sample(&f, &step, &t, &pause, 0, 0, MVC_PAUSE_SCREEN_RELEASE);
        restore_moves(&f, &t, side, 1);

        /* Contexts where restore_poll would refuse that Start. */
        restore_text(&f, &pause, NULL, &t, PROMPT_USUAL);
        restore_text(&f, &pause, &f.controls, NULL, PROMPT_USUAL);
        routes = f.controls;
        routes.route[port] = (uint8_t)(side ^ 1u);
        restore_text(&f, &pause, &routes, &t, PROMPT_USUAL);
        routes = f.controls;
        routes.route[port ^ 1u] = (uint8_t)(side ^ 1u);
        restore_text(&f, &pause, &routes, &t, PROMPT_USUAL);
        other = pause;
        other.owner ^= 1u;
        restore_text(&f, &other, &f.controls, &t, PROMPT_USUAL);
        bad = t;
        bad.token = 0;
        restore_text(&f, &pause, &f.controls, &bad, PROMPT_USUAL);
        bad = t;
        for (bad.mode = 0; bad.mode < MVC_TRAINING_MODE_RESTORING; ++bad.mode)
            restore_text(&f, &pause, &f.controls, &bad, PROMPT_USUAL);
        /* Leftover training must not reach another mode's pause. */
        for (unsigned i = 0; i < sizeof others; ++i) {
            assert(mvc_modes_pause_init(&other, others[i], MVC_PAUSE_CAP_MASK) == MVC_PAUSE_OK);
            other.owner = port;
            other.screen = MVC_PAUSE_SCREEN_RELEASE;
            restore_text(&f, &other, &f.controls, &t, PROMPT_USUAL);
            other.screen = MVC_PAUSE_SCREEN_MENU;
            restore_text(&f, &other, &f.controls, &t, PROMPT_USUAL);
        }
        other = pause;
        for (unsigned i = 0; i < sizeof screens; ++i) {
            other.screen = screens[i];
            pause_page(&f, &other, &f.controls, NULL, NULL, NULL, NULL);
            plain = f.text;
            pause_page(&f, &other, &f.controls, NULL, NULL, NULL, &t);
            assert(!memcmp(&plain, &f.text, sizeof plain));
        }
    }

    retry_route(&f, &step, &t, &pause);
    old = t.token;
    assert(mvc_training_retry_restore(&t) == MVC_TRAINING_OK && t.token != old);
    assert(mvc_home_practice_bind(&step, &t, &f.controls, port) == MVC_TRAINING_OK);
    assert(mvc_training_restore_complete(&t, old, 1) == MVC_TRAINING_ERR_STALE);
    restore_text(&f, &pause, &f.controls, &t, PROMPT_LOADING);
    assert(mvc_training_restore_complete(&t, t.token, 1) == MVC_TRAINING_OK);
    restore_text(&f, &pause, &f.controls, &t, PROMPT_USUAL);
    restore_moves(&f, &t, side, 0);
    assert(mvc_home_practice_restore_poll(&step, &t, t.token, &pause, &f.controls,
        &f.sample, 1, &d) == MVC_PAUSE_ERR_STATE);
    assert(mvc_home_practice_pause_input(&step, &t, t.token, &pause, &f.controls,
        &f.sample, 1, 1, 0, &d, &out) == MVC_TRAINING_OK);
    assert(out.deliver && d.intent == MVC_PAUSE_INTENT_RESUME);
    assert(!out.player[side].held && pause.screen == MVC_PAUSE_SCREEN_GAME);
    assert(mvc_modes_pause_render(&pause, &f.controls, NULL, NULL, NULL, &t, &f.text)
           == MVC_PAUSE_OK && !mvc_pause_text_commands(&f.text));
}

static void loader_boundary(unsigned side)
{
    static uint8_t tables[0x10000], saved[0x10000], scratch[0x8000];
    static MVC_mode_font font;
    static const MVC_pause_status expected[] = {
        MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_ARGUMENT,
        MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE,
        MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_TEXT, MVC_PAUSE_ERR_MISSING,
        MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_ERR_TEXT, MVC_PAUSE_ERR_STATE
    };
    const unsigned base = side * 0x8000u, other = 0x8000u - base;
    uint8_t *t = tables + base;
    uint32_t memo[512], memo_saved[512];
    MVC_pause_text full = {{{0}}}, over, blank = {{{0}}};
    MVC_mode_frame frame = {0}, before;
    MVC_mode_target target = {t, memo, (uint16_t)base, 500, 1, 1, 0};
    memset(tables, 0xab, sizeof tables);
    memset(tables + 0x7e00, 0x5a, 512);
    memset(tables + 0xfe00, 0xa5, 512);
    memcpy(t + 0x40, "\0\4\0\0", 4);
    memset(memo, 0x37, sizeof memo);
    memset(&font, 0x12, sizeof font);
    memset(font.glyph['Z'-'!'], 0, 32);
    /* 12 double cells, four rows of 24 and one of 8 are exactly 128. */
    memset(full.row[0], 'A', 12);
    for (unsigned i = 1; i < 6; ++i) {
        memset(full.row[i], 'A', i < 5u ? 24 : 8);
        full.row[i][0] = full.row[i][1] = ' ';
    }
    over = full;
    over.row[5][8] = 'A';

    /* Negative control. The old 4608-byte capacity admits this text and
     * its last cell lands in the loader. */
    memcpy(scratch, t, sizeof scratch);
    assert(mvc_modes_raster(MVC_MODES_OPTIONS, &over, &font, scratch + 0x6e00,
                            4608, &frame) == MVC_PAUSE_OK);
    assert(frame.texture_bytes == 4128);
    assert(memcmp(scratch + 0x7e00, t + 0x7e00, 32));
    assert(!memcmp(scratch + 0x7e20, t + 0x7e20, 480));

    /* Reject on a title that has never shown the selector, then fit. */
    memcpy(saved, tables, sizeof saved);
    memcpy(memo_saved, memo, sizeof memo);
    memcpy(&before, &frame, sizeof frame);
    assert(mvc_modes_table(MVC_MODES_OPTIONS, &over, &font, &target, &frame) ==
           MVC_PAUSE_ERR_ARGUMENT);
    assert(!memcmp(saved, tables, sizeof saved) && !memcmp(memo_saved, memo, sizeof memo));
    assert(!memcmp(&before, &frame, sizeof frame));
    assert(mvc_modes_table(MVC_MODES_OPTIONS, &full, &font, &target, &frame) == MVC_PAUSE_OK);
    assert(frame.texture_bytes == 4096 && t[0x7dff] == 0x14);
    assert(word(t + 96 + 505 * 32 + 8) * 8u + 8u * 32u == base + 0x7e00u);
    assert(word(t + 96 + 506 * 32) == 0x8000);
    assert(!memcmp(tables + other, saved + other, 0x8000));
    assert(!memcmp(t + 0x7e00, saved + base + 0x7e00, 512));
    assert(!memcmp(t + 68, saved + base + 68, 28 + 500 * 32));
    for (unsigned i = 0; i < 512; ++i)
        assert(memo[i] == (i >= 500 && i <= 506 ? 0xffffffffu : 0x37373737u));

    /* Every refusal while this menu is in the table. */
    memcpy(saved, tables, sizeof saved);
    memcpy(memo_saved, memo, sizeof memo);
    memcpy(&before, &frame, sizeof frame);
    for (unsigned trial = 0; trial < sizeof expected / sizeof expected[0]; ++trial) {
        MVC_mode_target bad = target;
        MVC_pause_text text = full;
        const MVC_mode_font *glyph_source = &font;
        uint8_t page = MVC_MODES_OPTIONS;
        switch (trial) {
        case 0: text = over; break;
        case 1: bad.commands = 871; break;
        case 2: bad.base = 32; break;
        case 3: bad.readout = 1; break;
        case 4: bad.back_ready = 0; break;
        case 5: bad.bank95_free = 0; break;
        case 6: page = MVC_MODES_PAUSE_VIEW; break; /* ASSIGN hides the fight */
        case 7: font.glyph['_'-'!'][31] = 0x1f; break;
        case 8: text.row[5][7] = 'Z'; break; /* missing in the very last cell */
        case 9: glyph_source = NULL; break;
        case 10: text.row[5][7] = 'a'; break;
        default: bad.commands = 499; break; /* ASSIGN belongs to 500 */
        }
        assert(mvc_modes_table(page, &text, glyph_source, &bad, &frame) == expected[trial]);
        assert(!memcmp(saved, tables, sizeof saved));
        assert(!memcmp(memo_saved, memo, sizeof memo) && !memcmp(&before, &frame, sizeof frame));
        font.glyph['_'-'!'][31] = 0x12;
    }

    /* Close, let the indicator animate, then show the same page again. */
    target.bank95_free = 0;
    assert(mvc_modes_table(MVC_MODES_CLOSED, &blank, NULL, &target, &frame) == MVC_PAUSE_OK);
    assert(word(t + 64) == 4 && !word(t + 66) && word(t + 96 + 500 * 32) == 0x8000);
    assert(!memcmp(t + 0x6e00, saved + base + 0x6e00, 0x1200));
    assert(!memcmp(tables + other, saved + other, 0x8000));
    for (unsigned i = 0x7e00; i < 0x10000; i += 0x8000) {
        memset(tables + i, 0x77, 512);
        memset(saved + i, 0x77, 512);
    }
    target.bank95_free = 1;
    assert(mvc_modes_table(MVC_MODES_OPTIONS, &full, &font, &target, &frame) == MVC_PAUSE_OK);
    assert(!memcmp(saved, tables, sizeof saved) && !memcmp(&before, &frame, sizeof frame));
}

static void table_guards(void)
{
    static uint8_t table[0x8000], saved[0x8000];
    uint32_t memo[512] = {0};
    MVC_mode_frame frame = {0}, before;
    MVC_pause_text text = {{{0}}};
    MVC_mode_font font = {0};
    MVC_mode_target target = {table, memo, 0, 870, 1, 1, 0};
    for (unsigned i = 0; i < 6; ++i) memcpy(text.row[i], "  A", 4);
    font.glyph['A'-'!'][0] = 0x10;
    memset(table, 0xaa, sizeof table);
    memcpy(table + 0x40, "\0\4\0\0", 4);
    assert(mvc_modes_table(MVC_MODES_OPTIONS, &text, &font, &target, &frame) == MVC_PAUSE_OK);
    assert(word(table + 64) == 0x1004 && word(table + 66) * 8 == 0x6d20);
    assert(word(table + 96) == 0xaaaa && word(table + 0x6d1e) == 0xaaaa);
    assert(word(table + 0x6de0) == 0x8000 && table[0x6e08] == 0x22 && table[0x6e09] == 0x30);
    memcpy(saved, table, sizeof table);
    memcpy(&before, &frame, sizeof frame);
    for (int trial = 0; trial < 8; ++trial) {
        MVC_mode_target bad = target;
        uint8_t page = MVC_MODES_OPTIONS;
        bad.commands = 870;
        switch (trial) {
        case 0: bad.commands = 871; break;
        case 1: bad.base = 32; break;
        case 2: bad.readout = 1; break;
        case 3: bad.back_ready = 0; break;
        case 4: bad.bank95_free = 0; break;
        case 5: page = MVC_MODES_PAUSE_VIEW; break;
        case 6: font.glyph['A'-'!'][0] = 0xff; break;
        case 7: font.glyph['A'-'!'][0] = 0; break;
        }
        assert(mvc_modes_table(page, &text, &font, &bad, &frame) != MVC_PAUSE_OK);
        assert(!memcmp(table, saved, sizeof table) && !memcmp(&frame, &before, sizeof frame));
        for (unsigned j = 0; j < 512; ++j) assert(!memo[j]);
    }
    font.glyph['A'-'!'][0] = 0x10;
    memset(&text, 0, sizeof text);
    memcpy(text.row[1], "> A", 4);
    assert(mvc_modes_table(MVC_MODES_LIST, &text, &font, &target, &frame) == MVC_PAUSE_OK);
    assert(word(table + 64) == 4 && !word(table + 66));
    for (unsigned i = 96; i < 0x6d20; ++i) assert(table[i] == 0xaa);
    assert(word(table + 0x6d40) == 0x8000 && table[0x6e08] == 0x20);
    memset(&text, 0, sizeof text);
    target.bank95_free = 0;
    assert(mvc_modes_table(MVC_MODES_CLOSED, &text, NULL, &target, &frame) == MVC_PAUSE_OK);
    assert(word(table + 0x6d20) == 0x8000 && !frame.texture_bytes);
    table[64] = 0x10; /* stale ASSIGN to a different list */
    memcpy(saved, table, sizeof table);
    assert(mvc_modes_table(MVC_MODES_CLOSED, &text, NULL, &target, &frame) == MVC_PAUSE_ERR_STATE);
    assert(!memcmp(saved, table, sizeof table));
}

/* Run a held title against the kit's actual table switch and replot code.
 * Only the registers, timer, title payload and font are simulated here. */
static uint32_t plot_ticks(void)
{
    static uint32_t now;
    return now += 100u;
}

enum { LOGO_BYTES = 570 * 32, MENU_OFFSET = 96 + LOGO_BYTES };
static uint8_t ram[2 * MVC_MODE_TABLE_BYTES], frozen[sizeof ram];
static uint32_t cache[2][MVC_MODE_MEMO];
static MVC_mode_font glyphs;

/* Conservative handoff for this fixture. CEF alone satisfies wait_end,
 * even while the previous plot is waiting for the frame change. Never
 * retarget the global jump or acquire the old plot's bank in that gap. */
static uint8_t back_ready(SatVdp1 *v, unsigned side)
{
    return (uint8_t)(v->sync && v->cur == side && sat_v1_wait_end(v) &&
        v->shown == v->started && !(v->regs[SAT_VDP1_EDSR / 2] & SAT_EDSR_CEF));
}

/* sat_gfx.c draw, no readout. The native writer overwrites only the first
 * 16 bytes of a sprite. Above the 512-entry memo it always writes all four
 * words. Old text pixels in the unused half need not be cleared. */
static void native_list(SatVdp1 *v, unsigned count)
{
    volatile uint8_t *p = sat_v1_clear(sat_v1_cmd(v), 352, 224);
    for (unsigned i = 0; i < count; ++i, p += SAT_V1_CMD_BYTES) {
        unsigned src = (0x10000u + i * 128u) >> 3;
        p[0] = p[1] = p[2] = p[3] = 0;
        p[4] = 8; p[5] = 0x80; p[6] = 0xe6; p[7] = 0;
        p[8] = (uint8_t)(src >> 8); p[9] = (uint8_t)src;
        p[10] = 2; p[11] = 16;
        p[12] = p[14] = 0;
        p[13] = (uint8_t)i; p[15] = (uint8_t)(i % 224u);
    }
    sat_v1_end(v, p);
}

static void tail_reuse(void)
{
    static uint8_t vram[0x80000];
    SatVdp1 v;
    uint16_t regs[32] = {0};
    MVC_pause_text full = {{{0}}}, blank = {{{0}}};
    MVC_mode_frame frame = {0};
    memset(vram, 0xab, sizeof vram);
    memset(glyphs.glyph, 0x12, sizeof glyphs.glyph);
    memset(full.row[0], 'A', 12); /* 2 rows of 12, 4 of 24 and 8 cells */
    for (unsigned i = 1; i < 6; ++i) {
        memset(full.row[i], 'A', i < 5u ? 24 : 8);
        full.row[i][0] = full.row[i][1] = ' ';
    }
    sat_v1_init(&v, vram, regs, SAT_V1_TABLE_A, SAT_V1_TABLE_B, 352, 224, plot_ticks);
    assert(!back_ready(&v, 0));
    sat_v1_vblank(&v);
    for (unsigned pass = 0; pass < 6; ++pass) {
        unsigned side = pass & 1u, base = side * MVC_MODE_TABLE_BYTES;
        uint8_t *t = vram + base;
        MVC_mode_target target = {t, cache[side], (uint16_t)base, 870, back_ready(&v, side), 1, 0};
        assert(target.back_ready && !back_ready(&v, side ^ 1u));
        assert(sat_v1_cmd(&v) == t + 64);
        memset(t + 0x7e00, (int)(0x50u + pass), 512); /* live loading indicator */
        memcpy(frozen, vram, sizeof frozen);
        if (pass == 2 || pass == 3) {
            /* Retire the ASSIGN and old text commands before native reuse. */
            assert(word(t + 64) == 0x1004);
            assert(mvc_modes_table(MVC_MODES_CLOSED, &blank, NULL, &target, &frame) == MVC_PAUSE_OK);
            assert(word(t + 64) == 4 && !word(t + 66) && word(t + 0x6d20) == SAT_V1_END_CODE);
            assert(!memcmp(t + MVC_MODE_TAIL, frozen + base + MVC_MODE_TAIL, 4608));
            native_list(&v, 1000);
            for (unsigned i = 877; i < 1000; ++i) {
                uint8_t *p = t + 96 + i * 32;
                assert(!word(p) && !word(p + 2) && word(p + 4) == 0x880 && word(p + 6) == 0xe600);
                assert(word(p + 8) * 8u == 0x10000u + i * 128u && word(p + 10) == 0x210);
                assert(word(p + 12) == (uint8_t)i && word(p + 14) == i % 224u);
            }
            assert(word(t + 96 + 1000 * 32) == SAT_V1_END_CODE);
            /* Adding a selector now would destroy native sprites 877..999. */
            target.commands = 1000;
            memcpy(frozen + base, t, MVC_MODE_TABLE_BYTES);
            assert(mvc_modes_table(MVC_MODES_OPTIONS, &full, &glyphs, &target, &frame) ==
                   MVC_PAUSE_ERR_STATE);
            assert(!memcmp(frozen + base, t, MVC_MODE_TABLE_BYTES));
        } else {
            native_list(&v, 870);
            assert(mvc_modes_table(MVC_MODES_OPTIONS, &full, &glyphs, &target, &frame) == MVC_PAUSE_OK);
            assert(frame.texture_bytes == 4096 && word(t + 0x6de0) == SAT_V1_END_CODE);
            assert(word(t + 0x6dc8) * 8u + 8u * 32u == base + 0x7e00u);
            assert(t[0x7dff] == 0x14);
        }
        for (unsigned i = 0x7e00; i < 0x8000; ++i) assert(t[i] == 0x50u + pass);
        unsigned other = v.table[side ^ 1u];
        assert(!memcmp(vram + other, frozen + other, MVC_MODE_TABLE_BYTES));
        assert(sat_v1_plot(&v));
        memcpy(frozen, vram, sizeof frozen);
        regs[SAT_VDP1_EDSR / 2] = SAT_EDSR_CEF;
        assert(sat_v1_wait_end(&v) && v.started != v.shown);
        assert(!back_ready(&v, v.cur)); /* wait_end alone would admit this */
        target.back_ready = back_ready(&v, side);
        target.commands = 870;
        assert(mvc_modes_table(MVC_MODES_CLOSED, &blank, NULL, &target, &frame) == MVC_PAUSE_ERR_STATE);
        sat_v1_vblank(&v);
        assert(v.started == v.shown && !back_ready(&v, v.cur));
        assert(!memcmp(frozen, vram, sizeof frozen));
        regs[SAT_VDP1_EDSR / 2] = 0;
    }
    for (unsigned i = 0x10000; i < sizeof vram; ++i) assert(vram[i] == 0xab);
}

static void present_pair(Fixture *f, SatVdp1 *v, unsigned screen)
{
    render(f);
    assert(f->s.screen == screen);
    for (unsigned side = 0; side < 2; ++side) {
        unsigned base = side * MVC_MODE_TABLE_BYTES;
        uint8_t *t = ram + base;
        unsigned options = screen >= MVC_MODES_OPTIONS && screen <= MVC_MODES_BUTTONS;
        unsigned serial = v->started;
        uint32_t generation = f->s.generation;
        MVC_mode_target target = {t, cache[side], (uint16_t)base, 570, 0, 1, 0};
        MVC_mode_frame frame;
        assert(v->cur == side && v->shown == serial && v->sync);
        assert(sat_v1_cmd(v) == t + 64);
        target.back_ready = back_ready(v, side);
        memcpy(frozen, ram, sizeof ram);
        assert(mvc_modes_table(f->s.screen, &f->text, &glyphs, &target, &frame) == MVC_PAUSE_OK);
        assert(frame.hide_title_sprites == options);
        assert(frame.hide_native_prompt == (screen != MVC_MODES_CLOSED));
        for (unsigned i = 0x7e00; i < 0x8000; ++i) assert(t[i] == 0x60u + side);
        assert(word(t + 64) == (options ? 0x1004u : 4u));
        assert(word(t + 66) * 8u == (options ? base + MENU_OFFSET : 0u));
        assert(!memcmp(t + 68, frozen + base + 68, MENU_OFFSET - 68));
        assert(!memcmp(ram + v->table[side ^ 1u], frozen + v->table[side ^ 1u], MVC_MODE_TABLE_BYTES));
        unsigned rows = mvc_pause_text_commands(&f->text);
        assert(word(t + MENU_OFFSET + 32 * rows) == SAT_V1_END_CODE);
        if (screen == MVC_MODES_CLOSED || screen == MVC_MODES_SELECT ||
            (screen == MVC_MODES_TITLE && f->s.fields <= 150u)) assert(!rows);
        assert(sat_v1_plot(v) && v->started == serial + 1u && v->shown == serial);
        assert(word(ram) == 0x1009 && word(ram + 2) * 8u == base + 32u);
        memcpy(frozen, ram, sizeof ram);
        if (screen == MVC_MODES_OPTIONS) {
            /* Neither an unfinished plot nor its one retry gives ownership. */
            unsigned retries = v->replots;
            assert(mvc_modes_wait_frame(&f->s, v->started));
            sat_v1_vblank(v);
            assert(v->held && v->shown == serial);
            assert(!mvc_modes_frame_shown(&f->s, generation, v->shown, 0));
            assert(!step(f, A, 0, 3, 1, 0) && !f->options.editing);
            assert(!sat_v1_wait_end(v) && !sat_v1_wait_end(v));
            assert(v->replots == retries + 1u && v->started == serial + 1u);
            assert(!step(f, DOWN, A, 3, 1, 0) && !f->s.cursor);
        } else if (serial) {
            /* Ended but held for two fields. Acknowledgement must wait. */
            sat_v1_vblank_ended(v, 1);
            assert(v->shown == serial);
        }
        sat_v1_vblank_ended(v, 1);
        assert(v->shown == serial + 1u && !memcmp(frozen, ram, sizeof ram));
        if (screen == MVC_MODES_OPTIONS) {
            assert(mvc_modes_frame_shown(&f->s, generation, v->shown, 0));
            assert(!step(f, DOWN, 0, 3, 1, 0) && !f->s.cursor);
            assert(!step(f, 0, 0, 3, 1, 0) && f->s.screen == screen);
        }
    }
}

static void title_restore(uint8_t port, int accept)
{
    Fixture f;
    SatVdp1 v;
    uint16_t regs[32] = {0};
    setup(&f, port);
    memset(ram, 0, sizeof ram);
    memset(glyphs.glyph, 0x12, sizeof glyphs.glyph);
    sat_v1_init(&v, ram, regs, 0, MVC_MODE_TABLE_BYTES, 352, 224, plot_ticks);
    v.wait_max = 1000;
    sat_v1_vblank(&v);
    for (unsigned side = 0; side < 2; ++side) {
        volatile uint8_t *p = sat_v1_clear(ram + v.table[side] + 64, 352, 224);
        for (unsigned j = 0; j < LOGO_BYTES; j += 32)
            p[j + 7] = (uint8_t)(side + 1);
        sat_v1_end(&v, p + LOGO_BYTES);
        memset(ram + side * 0x8000u + 0x7e00, (int)(0x60u + side), 512);
    }
    open_list(&f);
    sat_v1_set_hold(&v, 2);
    present_pair(&f, &v, MVC_MODES_LIST);
    tap(&f, UP);
    tap(&f, C);
    present_pair(&f, &v, MVC_MODES_OPTIONS);
    tap(&f, A);
    present_pair(&f, &v, MVC_MODES_GAME);
    tap(&f, B);
    tap(&f, DOWN);
    tap(&f, START);
    present_pair(&f, &v, MVC_MODES_BUTTONS);
    tap(&f, B);
    tap(&f, B);
    assert(f.s.cursor == 3);
    present_pair(&f, &v, MVC_MODES_LIST);
    tap(&f, DOWN);
    assert(tap(&f, A) == MVC_MODES_BEGIN_SELECT);
    present_pair(&f, &v, MVC_MODES_SELECT);
    f.build.reserved = 1;
    assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, NULL) == MVC_selection_BAD_CONFIG);
    present_pair(&f, &v, MVC_MODES_LIST);
    if (accept) {
        f.build.reserved = 0;
        assert(tap(&f, A) == MVC_MODES_BEGIN_SELECT);
        assert(mvc_modes_select(&f.s, &f.options, &f.build, &f.policy, NULL) == MVC_selection_OK);
    } else {
        f.s.fields = 1799;
        assert(step(&f, 0, 0, 3, 1, 0) == MVC_MODES_ATTRACT);
    }
    present_pair(&f, &v, MVC_MODES_CLOSED);
    assert(mvc_modes_return(&f.s, 0));
    present_pair(&f, &v, MVC_MODES_TITLE);
    assert(v.replots == 2 && v.gated && v.shown == 18);
}

/* loadind_record and loadind_idle from reference/loadind.c, on byte-ordered
 * host memory. The release handshake (closing, audio tail, plot_state) is
 * not modelled. Plots go through the kit's own driver. */
typedef struct {
    uint8_t *last_end;
    unsigned saved_link, list, frames, visible;
} Indicator;

static SatVdp1 *refused;

/* While set, a plot finds a frame change pending and times out. */
static uint32_t refusal_ticks(void)
{
    if (refused) refused->started = refused->shown + 1u;
    return plot_ticks();
}

static void put_word(uint8_t *p, unsigned value)
{
    p[0] = (uint8_t)(value >> 8);
    p[1] = (uint8_t)value;
}

static void indicator_record(Indicator *d, uint8_t *end)
{
    if (d->visible) {
        put_word(d->last_end, SAT_V1_END_CODE);
        put_word(d->last_end + 2, d->saved_link);
    }
    d->last_end = end;
    d->visible = 0;
}

static void indicator_idle(Indicator *d, SatVdp1 *v)
{
    unsigned show = d->frames >= 60u && (d->frames - 60u) / 32u % 2u == 0u;
    if (!d->last_end || show == d->visible || v->started != v->shown) return;
    if (show) {
        d->saved_link = word(d->last_end + 2);
        put_word(d->last_end + 2, d->list >> 3);
        put_word(d->last_end, 0x5000u);
    } else {
        put_word(d->last_end, SAT_V1_END_CODE);
        put_word(d->last_end + 2, d->saved_link);
    }
    v->cur ^= 1u;
    if (sat_v1_plot(v)) d->visible = show;
    else {
        v->cur ^= 1u;
        put_word(d->last_end + 2, d->visible ? d->list >> 3 : d->saved_link);
        put_word(d->last_end, d->visible ? 0x5000u : SAT_V1_END_CODE);
    }
}

static void refuse_idle(Indicator *d, SatVdp1 *v, unsigned frames)
{
    d->frames = frames;
    refused = v;
    indicator_idle(d, v);
    refused = NULL;
    assert(v->started == v->shown + 1u); /* it did attempt the plot */
    v->started = v->shown;
}

/* Follow the submitted commands from the global jump. Count the sprites
 * drawn, apart from the label. */
static unsigned drawn(unsigned list, unsigned *label)
{
    unsigned at = 0, count = 0;
    *label = 0;
    for (unsigned guard = 0;; ++guard) {
        unsigned ctrl;
        assert(guard < 2000u && at <= sizeof ram - 32u);
        ctrl = word(ram + at);
        if (ctrl & 0x8000u) return count;
        assert(!(ctrl & 0x2000u));
        if (!(ctrl & 0x4000u)) {
            if (at == list) *label = 1;
            else if (!(ctrl & 15u)) ++count;
        }
        at = ctrl & 0x1000u ? word(ram + at + 2) * 8u : at + 32u;
    }
}

/* On, off, on. Only the recorded END and the global jump may change. */
static void blink(Indicator *d, SatVdp1 *v, unsigned sprites)
{
    unsigned at = (unsigned)(d->last_end - ram), link = word(d->last_end + 2), label;
    assert(!d->visible);
    for (unsigned pass = 0; pass < 3u; ++pass) {
        unsigned show = !(pass & 1u);
        uint32_t serial = v->started, cur = v->cur;
        memcpy(frozen, ram, sizeof ram);
        d->frames = 60u + pass * 32u;
        indicator_idle(d, v);
        assert(d->visible == show && v->cur == cur && v->started == serial + 1u);
        assert(word(ram + at) == (show ? 0x5000u : SAT_V1_END_CODE));
        assert(word(ram + at + 2) == (show ? d->list >> 3 : link));
        memcpy(frozen, ram, 4);
        memcpy(frozen + at, ram + at, 4);
        assert(!memcmp(frozen, ram, sizeof ram));
        assert(drawn(d->list, &label) == sprites && label == show);
        sat_v1_vblank_ended(v, 1);
    }
}

/* Native list in A, menu in B, then close both. loadind.h is not supplied
 * here, so run the label from either reserved tail. With stale set, the
 * caller registers the native END as the game does today. */
static void indicator_handoff(uint8_t page, unsigned count, unsigned list, int stale)
{
    static uint8_t before[sizeof ram];
    const unsigned rows = page == MVC_MODES_LIST ? 5u : 6u;
    const unsigned native_end = 96u + count * 32u;
    const unsigned natives = page == MVC_MODES_OPTIONS ? 0u : count; /* drawn behind the menu */
    uint8_t *a = ram, *b = ram + MVC_MODE_TABLE_BYTES;
    uint16_t regs[32] = {0}, end = 0xbeef;
    unsigned label;
    SatVdp1 v;
    Indicator d = {0};
    MVC_pause_text text = {{{0}}}, blank = {{{0}}};
    MVC_mode_frame frame = {0}, kept;
    MVC_mode_target target = {b, cache[1], MVC_MODE_TABLE_BYTES, (uint16_t)count, 0, 1, 0};
    memset(a, 0xab, MVC_MODE_LOADER);
    memset(b, 0xcd, MVC_MODE_LOADER);
    memset(a + MVC_MODE_LOADER, 0x5a, 512);
    memset(b + MVC_MODE_LOADER, 0xa5, 512);
    memset(ram + list, 0, 32);
    put_word(ram + list + 32, SAT_V1_END_CODE);
    memset(glyphs.glyph, 0x12, sizeof glyphs.glyph);
    for (unsigned i = 6u - rows; i < 6u; ++i) memcpy(text.row[i], "  A", 4);
    d.list = list;
    refused = NULL;
    sat_v1_init(&v, ram, regs, 0, MVC_MODE_TABLE_BYTES, 352, 224, refusal_ticks);
    v.wait_max = 1000;
    sat_v1_vblank(&v);

    native_list(&v, count);
    assert(sat_v1_plot(&v));
    indicator_record(&d, a + native_end);
    d.frames = 60;
    indicator_idle(&d, &v);
    assert(!d.visible && v.started == 1u); /* picture not shown yet */
    sat_v1_vblank_ended(&v, 1);
    blink(&d, &v, count); /* the label stays on in A during the handoff */

    native_list(&v, count);
    memcpy(before, ram, sizeof ram);
    memcpy(&kept, &frame, sizeof frame);
    assert(mvc_modes_table_end(page, &text, &glyphs, &target, &frame, &end) == MVC_PAUSE_ERR_STATE);
    target.back_ready = back_ready(&v, 1);
    target.commands = (uint16_t)(877u - rows);
    assert(mvc_modes_table_end(page, &text, &glyphs, &target, &frame, &end) == MVC_PAUSE_ERR_STATE);
    target.commands = (uint16_t)count;
    assert(mvc_modes_table_end(page, &text, &glyphs, &target, &frame, NULL) == MVC_PAUSE_ERR_ARGUMENT);
    memset(glyphs.glyph['A' - '!'], 0, 32);
    assert(mvc_modes_table_end(page, &text, &glyphs, &target, &frame, &end) == MVC_PAUSE_ERR_MISSING);
    memset(glyphs.glyph['A' - '!'], 0x12, 32);
    assert(end == 0xbeef && !memcmp(before, ram, sizeof ram) && !memcmp(&kept, &frame, sizeof frame));
    assert(mvc_modes_table_end(page, &text, &glyphs, &target, &frame, &end) == MVC_PAUSE_OK);
    assert(end == native_end + rows * 32u && end <= 0x6de0u);
    assert(word(b + end) == SAT_V1_END_CODE && word(b + end + 2) == 0xcdcd);
    assert(!word(b + native_end) && !word(b + native_end + 2)); /* now a menu row */
    assert(!memcmp(a, before, MVC_MODE_TABLE_BYTES));
    assert(!memcmp(b + MVC_MODE_LOADER, before + MVC_MODE_TABLE_BYTES + MVC_MODE_LOADER, 512));

    /* Refused plot, so nothing is registered. A keeps blinking and the
     * finished list in B waits untouched for the retry. */
    memcpy(before, ram, sizeof ram);
    refused = &v;
    assert(!sat_v1_plot(&v));
    refused = NULL;
    v.started = v.shown;
    assert(v.cur == 1u && d.visible && d.last_end == a + native_end);
    d.frames = 92;
    indicator_idle(&d, &v);
    assert(!d.visible && word(a + native_end) == SAT_V1_END_CODE && word(a + native_end + 2) == 0xabab);
    assert(drawn(list, &label) == count && !label);
    sat_v1_vblank_ended(&v, 1);
    d.frames = 124;
    indicator_idle(&d, &v);
    assert(d.visible && drawn(list, &label) == count && label);
    sat_v1_vblank_ended(&v, 1);
    assert(!memcmp(b, before + MVC_MODE_TABLE_BYTES, MVC_MODE_TABLE_BYTES));

    /* Plot, then register. Only the retired jump changes in A. */
    assert(sat_v1_plot(&v));
    indicator_record(&d, b + (stale ? native_end : end));
    put_word(before + native_end, SAT_V1_END_CODE);
    put_word(before + native_end + 2, 0xabab);
    assert(!memcmp(ram + 4, before + 4, sizeof ram - 4));
    assert(drawn(list, &label) == natives + rows && !label);
    sat_v1_vblank_ended(&v, 1);

    if (stale) {
        /* Negative control. The label eats the first row and skips the
         * rest. Hiding it leaves END there, so the menu stays gone. */
        d.frames = 60;
        indicator_idle(&d, &v);
        assert(d.visible && word(b + native_end) == 0x5000);
        assert(drawn(list, &label) == natives && label);
        sat_v1_vblank_ended(&v, 1);
        d.frames = 92;
        indicator_idle(&d, &v);
        assert(!d.visible && word(b + native_end) == SAT_V1_END_CODE);
        assert(drawn(list, &label) == natives && !label);
        assert(word(b + end) == SAT_V1_END_CODE && word(b + end + 2) == 0xcdcd);
        return;
    }

    blink(&d, &v, natives + rows);
    /* A refused hide keeps the jump. A refused show keeps END and link. */
    memcpy(before, ram, sizeof ram);
    refuse_idle(&d, &v, 92);
    assert(d.visible && !v.cur && !memcmp(before, ram, sizeof ram));
    d.frames = 92;
    indicator_idle(&d, &v);
    sat_v1_vblank_ended(&v, 1);
    memcpy(before, ram, sizeof ram);
    refuse_idle(&d, &v, 60);
    assert(!d.visible && !v.cur && !memcmp(before, ram, sizeof ram));
    assert(word(b + end) == SAT_V1_END_CODE && word(b + end + 2) == 0xcdcd);
    d.frames = 60;
    indicator_idle(&d, &v);
    assert(d.visible);
    sat_v1_vblank_ended(&v, 1);

    /* Close A while B shows the label, then retire the menu in B. */
    for (unsigned side = 0; side < 2u; ++side) {
        unsigned base = side * MVC_MODE_TABLE_BYTES, other = MVC_MODE_TABLE_BYTES - base;
        uint8_t *retired = d.last_end;
        target.table = ram + base;
        target.memo = cache[side];
        target.base = (uint16_t)base;
        target.bank95_free = 0;
        target.back_ready = back_ready(&v, side);
        memcpy(before, ram, sizeof ram);
        assert(mvc_modes_table_end(MVC_MODES_CLOSED, &blank, NULL, &target, &frame, &end) == MVC_PAUSE_OK);
        assert(end == native_end && word(ram + base + end) == SAT_V1_END_CODE);
        assert(!memcmp(ram + other, before + other, MVC_MODE_TABLE_BYTES));
        assert(d.visible && word(retired) == 0x5000);
        assert(sat_v1_plot(&v));
        indicator_record(&d, ram + base + end);
        assert(word(retired) == SAT_V1_END_CODE && word(retired + 2) == (side ? 0xababu : 0xcdcdu));
        assert(drawn(list, &label) == count && !label);
        sat_v1_vblank_ended(&v, 1);
        blink(&d, &v, count);
    }
    for (unsigned i = MVC_MODE_LOADER; i < sizeof ram; ++i) {
        if (i == MVC_MODE_TABLE_BYTES) i += MVC_MODE_LOADER;
        if (i < list || i >= list + 34u) assert(ram[i] == (i < MVC_MODE_TABLE_BYTES ? 0x5a : 0xa5));
    }
}

/* Each glyph row spells its ASCII code in pens 1 and 2, so any lost, cut or
 * swapped cell shows. table selects the bank 95 roles and the large heading. */
static void heading_cells(const uint8_t *p, const MVC_pause_text *text, int table)
{
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        const char *line = text->row[i];
        unsigned w = (unsigned)strlen(line), h = table && !i ? 16u : 8u;
        for (unsigned n = 0; n < w * h * 8u; ++n) {
            unsigned y = n / (w * 8u), x = n / 8u % w, q = n & 7u;
            unsigned ch = (uint8_t)line[x], bit = (ch >> q) & 1u, want;
            int letter = ch >= 'A' && ch <= 'Z';
            int yellow = h == 16u ? letter : line[0] == '>';
            if (ch == ' ' || (table && !x && ch == '>') || (h == 16u && !letter && y < 8u))
                want = table ? 0u : 15u;
            else want = !table ? 1u + bit : bit ? 4u : yellow ? 2u : 1u;
            assert(((p[n / 2u] >> (n & 1u ? 0 : 4)) & 15u) == want);
        }
        p += w * h * 4u;
    }
}

/* The pause view goes through the raster alone here, so only it takes a
 * capacity. pause_table and pause_refused cover its command table. */
static void heading_refused(uint8_t page, const MVC_pause_text *text,
    const MVC_mode_target *target, size_t capacity, MVC_pause_status want)
{
    MVC_mode_frame frame, before;
    uint16_t end = 0xbeef;
    memset(&frame, 0x5a, sizeof frame);
    memcpy(&before, &frame, sizeof frame);
    assert((page == MVC_MODES_PAUSE_VIEW ?
            mvc_modes_raster(page, text, &glyphs, target->table + MVC_MODE_TAIL, capacity, &frame) :
            mvc_modes_table_end(page, text, &glyphs, target, &frame, &end)) == want);
    assert(end == 0xbeef && !memcmp(&before, &frame, sizeof frame) && !memcmp(ram, frozen, sizeof ram));
    for (unsigned i = 0; i < MVC_MODE_MEMO; ++i) assert(target->memo[i] == 0x37373737u);
}

/* Dot x of every glyph row is pen 1 or 2 for bit x of the ASCII code. */
static void code_glyphs(void)
{
    for (unsigned i = 0; i < sizeof glyphs.glyph; ++i) {
        unsigned bits = ('!' + i / 32u) >> (i % 4u * 2u);
        glyphs.glyph[i / 32u][i % 32u] = (uint8_t)(0x11u + ((bits & 1u) << 4) + ((bits >> 1) & 1u));
    }
}

/* Draw one table from its commands alone. A native sprite is a solid 16 x 16
 * block with its own value, a text row is decoded from its texture. */
enum { PICTURE_WIDTH = 352, PICTURE_HEIGHT = 224 };
static void paint(const uint8_t *t, unsigned base, uint8_t *picture)
{
    memset(picture, 0, PICTURE_WIDTH * PICTURE_HEIGHT);
    assert(word(t + 64) == 4 && !word(t + 66));
    for (unsigned at = 96;; at += 32) {
        const uint8_t *c = t + at;
        unsigned src, w, h, x0, y0;
        int text;
        assert(at < MVC_MODE_TAIL);
        if (word(c) == SAT_V1_END_CODE) return;
        assert(!word(c) && !word(c + 2) && word(c + 4) == 0x880);
        text = word(c + 6) == 0xe5f0; /* color bank 95 */
        assert(text || word(c + 6) == 0xe600);
        src = word(c + 8) * 8u;
        w = (word(c + 10) >> 8) * 8u;
        h = word(c + 10) & 255u;
        x0 = word(c + 12);
        y0 = word(c + 14);
        if (text) assert(src >= base + MVC_MODE_TAIL && src + w * h / 2u <= base + MVC_MODE_LOADER);
        for (unsigned n = 0; n < w * h; ++n) {
            unsigned x = x0 + n % w, y = y0 + n / w, pen = 0x80u | (at >> 5 & 0x7fu);
            if (text) pen = (t[src - base + n / 2u] >> (n & 1u ? 0 : 4)) & 15u;
            if (pen && x < PICTURE_WIDTH && y < PICTURE_HEIGHT)
                picture[y * PICTURE_WIDTH + x] = (uint8_t)pen;
        }
    }
}

/* What the player should see, from the text and literal rows only. */
static void expect_text(uint8_t *picture, const MVC_pause_text *text)
{
    static const uint8_t rows[MVC_PAUSE_TEXT_ROWS] = {8, 11, 13, 15, 17, 20};
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        const char *line = text->row[i];
        unsigned len = (unsigned)strlen(line), w = len * 8u;
        uint8_t *at = picture + rows[i] * 8u * PICTURE_WIDTH + (44u - len) / 2u * 8u;
        for (unsigned n = 0; n < w * 8u; ++n) {
            unsigned x = n % w, ch = (uint8_t)line[x / 8u];
            at[n / w * PICTURE_WIDTH + x] = (uint8_t)(ch == ' ' ? 3u :
                (ch >> (x & 7u)) & 1u ? 4u : line[0] == '>' ? 2u : 1u);
        }
    }
}

/* Synthetic finished list of 500 sprites in one bank. Every refusal leaves
 * both banks, the memo, the frame and the END offset alone. */
static void pause_refused(const MVC_pause_text *page, unsigned side)
{
    static const MVC_pause_status expected[] = {
        MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE,
        MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE,
        MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_ERR_MISSING,
        MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_ERR_TEXT, MVC_PAUSE_ERR_TEXT, MVC_PAUSE_ERR_ARGUMENT,
        MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_ERR_ARGUMENT
    };
    static uint8_t before[sizeof ram];
    const unsigned base = side * MVC_MODE_TABLE_BYTES, native_end = 96u + 500u * 32u;
    uint8_t *t = ram + base;
    MVC_mode_target target = {t, cache[side], (uint16_t)base, 500, 1, 1, 0};
    MVC_mode_frame frame, kept;
    MVC_pause_text full;
    uint16_t end;
    memset(ram, 0xab, sizeof ram);
    memset(ram + MVC_MODE_LOADER, 0x5a, 512);
    memset(ram + MVC_MODE_TABLE_BYTES + MVC_MODE_LOADER, 0xa5, 512);
    memcpy(t + 64, "\0\4\0\0", 4);
    memset(t + 96, 0, 500u * 32u);
    put_word(t + native_end, SAT_V1_END_CODE);
    memcpy(frozen, ram, sizeof ram);
    memset(cache[side], 0x37, sizeof cache[side]);
    memset(&frame, 0x5a, sizeof frame);
    memcpy(&kept, &frame, sizeof frame);
    memset(&full, 0, sizeof full); /* exactly 128 cells */
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) memset(full.row[i], 'A', i < 5u ? 24 : 8);

    for (unsigned trial = 0; trial < sizeof expected / sizeof expected[0]; ++trial) {
        MVC_mode_target bad = target;
        MVC_pause_text text = *page;
        const MVC_mode_font *source = &glyphs;
        uint8_t screen = MVC_MODES_PAUSE_VIEW;
        uint16_t *out = &end;
        end = 0xbeef;
        code_glyphs();
        switch (trial) {
        case 0: bad.back_ready = 0; break;
        case 1: bad.readout = 1; break;
        case 2: bad.bank95_free = 0; break;
        case 3: /* one command over, with a proper END there */
            bad.commands = 871;
            put_word(t + 96 + 871 * 32, SAT_V1_END_CODE);
            break;
        case 4: bad.commands = 499; break;
        case 5: bad.commands = 501; break;
        case 6: /* the jump Option Mode would accept */
            put_word(t + 64, 0x1004u);
            put_word(t + 66, (base + native_end) >> 3);
            break;
        case 7: put_word(t + 66, (base + native_end) >> 3); break;
        case 8: put_word(t + native_end, 0x5000u); break; /* label jump */
        case 9: put_word(t + native_end, 0); break; /* old menu row */
        case 10: text = full; text.row[5][8] = 'A'; break;
        case 11: memset(glyphs.glyph['M' - '!'], 0, 32); break;
        case 12: source = NULL; break;
        case 13: glyphs.glyph['_' - '!'][31] = 0x13; break;
        case 14: text.row[5][0] = 'a'; break;
        case 15: bad.base = 32; break;
        case 16: out = NULL; break;
        default: screen = MVC_MODES_PAUSE_VIEW + 1u; break;
        }
        memcpy(before, ram, sizeof ram);
        assert(mvc_modes_table_end(screen, &text, source, &bad, &frame, out) == expected[trial]);
        assert(end == 0xbeef && !memcmp(before, ram, sizeof ram) && !memcmp(&kept, &frame, sizeof frame));
        for (unsigned i = 0; i < MVC_MODE_MEMO; ++i) assert(cache[side][i] == 0x37373737u);
        memcpy(ram, frozen, sizeof ram);
    }

    /* One cell less than trial 10 fits, up to the loader. A second call needs
     * a rebuilt list. */
    code_glyphs();
    assert(mvc_modes_table_end(MVC_MODES_PAUSE_VIEW, &full, &glyphs, &target, &frame, &end) == MVC_PAUSE_OK);
    assert(frame.texture_bytes == 4096 && end == native_end + 6u * 32u);
    assert(!memcmp(t + MVC_MODE_LOADER, frozen + base + MVC_MODE_LOADER, 512));
    memcpy(before, ram, sizeof ram);
    end = 0xbeef;
    assert(mvc_modes_table_end(MVC_MODES_PAUSE_VIEW, page, &glyphs, &target, &frame, &end) ==
           MVC_PAUSE_ERR_STATE);
    assert(end == 0xbeef && !memcmp(before, ram, sizeof ram));
}

static MVC_mode_pause_list observe(const uint8_t *t, unsigned base, unsigned count)
{
    MVC_mode_pause_list list = {0};
    list.base = (uint16_t)base;
    list.commands = (uint16_t)count;
    list.control = (uint16_t)word(t + 0x40);
    list.link = (uint16_t)word(t + 0x42);
    list.native_end = (uint16_t)word(t + 0x60 + count * 32u);
    list.back_ready = list.bank95_free = 1;
    return list;
}

/* The header's order. The native END stands until the final word. */
static void commit_patch(const MVC_mode_pause_patch *p, uint8_t *t, uint32_t *memo)
{
    uint8_t *cmd = t + p->command_offset;
    for (unsigned i = 0; i < p->memo_count; ++i) memo[p->memo_first + i] = 0xffffffffu;
    memcpy(t + 0x6e00, p->texture, p->frame.texture_bytes);
    memcpy(cmd + 2, p->commands + 2, p->command_bytes - 2u);
    assert(word(cmd) == SAT_V1_END_CODE);
    memcpy(cmd, p->commands, 2);
}

static void patch_untouched(const MVC_mode_pause_patch *patch)
{
    const uint8_t *p = (const uint8_t *)patch;
    for (size_t i = 0; i < sizeof *patch; ++i) assert(p[i] == 0xa5);
}

/* The live commit must turn before into after, word for word, with the table
 * writer's memo and the pure patch. A refusal passes three unchanged images.
 * Bank words are compared by value, as the SH-2 stores them. */
static void commit_same(const uint8_t *before, const uint8_t *after, const uint32_t *memo,
                        const MVC_mode_pause_patch *staged, MVC_pause_status want,
                        const MVC_pause_text *text, unsigned side, unsigned count)
{
    enum { WORDS = MVC_MODE_TABLE_BYTES / 2u };
    static uint16_t words[WORDS + 2u]; /* a guard at each end */
    static uint32_t entries[MVC_MODE_MEMO + 2u];
    static MVC_mode_pause_patch patch;
    const unsigned rows = mvc_pause_text_commands(text);
    const uint32_t flags = rows ? MVC_MODE_COMMIT_IDLE | MVC_MODE_COMMIT_BANK95
                                : MVC_MODE_COMMIT_IDLE;
    words[0] = words[WORDS + 1u] = 0xd00d;
    for (unsigned i = 0; i < WORDS; ++i) words[i + 1u] = (uint16_t)word(before + i * 2u);
    memset(entries, 0x37, sizeof entries);
    memset(&patch, 0xa5, sizeof patch);
    for (unsigned call = 0; call < 2u; ++call) {
        /* Again on the same list: refused once it holds a menu. */
        const MVC_pause_status expected =
            call && rows && want == MVC_PAUSE_OK ? MVC_PAUSE_ERR_STATE : want;
        assert(commit_both(words + 1, MVC_MODE_TABLE_BYTES, side * MVC_MODE_TABLE_BYTES,
            count, flags, entries + 1, rows ? &glyphs : NULL, text, &patch) == expected);
        for (unsigned i = 0; i < WORDS; ++i) assert(words[i + 1u] == word(after + i * 2u));
        assert(words[0] == 0xd00d && words[WORDS + 1u] == 0xd00d);
        assert(!memcmp(entries + 1, memo, MVC_MODE_MEMO * sizeof *memo));
        assert(entries[0] == 0x37373737u && entries[MVC_MODE_MEMO + 1u] == 0x37373737u);
        assert(!memcmp(&patch, staged, sizeof patch));
    }
}

/* Both banks in words, 500 sprites in one of them. Literal results only. */
static void commit_guards(unsigned side)
{
    enum { WORDS = MVC_MODE_TABLE_BYTES / 2u, END_WORD = (96u + 500u * 32u) / 2u,
           STATE_TRIALS = 16, TRIALS = 32 };
    static const uint8_t lines[MVC_PAUSE_TEXT_ROWS] = {8, 11, 13, 15, 17, 20};
    static uint16_t vram[2u * WORDS], native[2u * WORDS], want[2u * WORDS];
    static uint32_t memo[MVC_MODE_MEMO];
    static MVC_mode_pause_patch patch, kept;
    const uint32_t good = MVC_MODE_COMMIT_IDLE | MVC_MODE_COMMIT_BANK95;
    const uint32_t offset = side * MVC_MODE_TABLE_BYTES;
    uint16_t *t = vram + side * WORDS, *w = want + side * WORDS;
    MVC_pause_text full = {{{0}}}, blank = {{{0}}}; /* full is exactly 128 cells */
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) memset(full.row[i], 'A', i < 5u ? 24 : 8);
    memset(vram, 0xab, sizeof vram);
    for (unsigned i = MVC_MODE_LOADER / 2u; i < WORDS; ++i) {
        vram[i] = 0x5a5a;
        vram[WORDS + i] = 0xa5a5;
    }
    t[32] = 4;
    t[33] = 0;
    memset(t + 48, 0, 500u * 32u);
    t[END_WORD] = SAT_V1_END_CODE;
    memcpy(native, vram, sizeof native);
    memset(memo, 0x37, sizeof memo);
    memset(&patch, 0xa5, sizeof patch);

    for (unsigned trial = 0; trial < TRIALS; ++trial) {
        MVC_pause_status expected = trial < STATE_TRIALS ? MVC_PAUSE_ERR_STATE : MVC_PAUSE_ERR_ARGUMENT;
        volatile uint16_t *bank = t;
        uint32_t capacity = MVC_MODE_TABLE_BYTES, base = offset, count = 500, flags = good;
        uint32_t *entries = memo;
        MVC_pause_text text = full;
        const MVC_pause_text *source = &text;
        const MVC_mode_font *font = &glyphs;
        MVC_mode_pause_patch *out = &patch;
        code_glyphs();
        switch (trial) {
        case 0: flags = MVC_MODE_COMMIT_BANK95; break;
        case 1: flags = MVC_MODE_COMMIT_IDLE; break;
        case 2: flags |= MVC_MODE_COMMIT_READOUT; break;
        case 3: count = 499; break;
        case 4: count = 501; break;
        case 5: count = 871; t[48 + 871 * 16] = SAT_V1_END_CODE; break;
        case 6: count = 877; t[48 + 877 * 16] = SAT_V1_END_CODE; break;
        case 7: count = 0x10000u + 500u; break; /* 500 if cut to 16 bits */
        case 8: count = UINT32_MAX; break;
        case 9: /* the jump Option Mode would accept */
            t[32] = 0x1004;
            t[33] = (uint16_t)((offset + END_WORD * 2u) >> 3);
            break;
        case 10: t[32] = 0x0400; break; /* swapped bytes */
        case 11: t[33] = 1; break;
        case 12: t[END_WORD] = 0x5000; break; /* label jump */
        case 13: t[END_WORD] = 0; break; /* old menu row */
        case 14: t[END_WORD] = 0x0080; break; /* swapped bytes */
        case 15: t[END_WORD] = 0x8001; break;
        case 16: flags |= 8u; break;
        case 17: flags |= 0x100u; break;
        case 18: capacity = MVC_MODE_TABLE_BYTES - 2u; break;
        case 19: capacity = 0; break;
        case 20: base = 32; break;
        case 21: base = 0x10000u; break; /* 0 if cut to 16 bits */
        case 22: bank = NULL; break;
        case 23: bank = (volatile uint16_t *)((uintptr_t)t + 1u); break;
        case 24: entries = NULL; break;
        case 25: font = NULL; break;
        case 26: source = NULL; break;
        case 27: out = NULL; break;
        case 28: text.row[5][8] = 'A'; break; /* 129 cells reach the loader */
        case 29:
            glyphs.glyph['_' - '!'][31] = 0x13;
            expected = MVC_PAUSE_ERR_TEXT;
            break;
        case 30:
            text.row[5][7] = 'a';
            expected = MVC_PAUSE_ERR_TEXT;
            break;
        default: /* missing in the very last cell */
            text.row[5][7] = 'Z';
            memset(glyphs.glyph['Z' - '!'], 0, 32);
            expected = MVC_PAUSE_ERR_MISSING;
            break;
        }
        memcpy(want, vram, sizeof want);
        assert(commit_both(bank, capacity, base, count, flags, entries,
                           font, source, out) == expected);
        assert(!memcmp(want, vram, sizeof want));
        for (unsigned i = 0; i < MVC_MODE_MEMO; ++i) assert(memo[i] == 0x37373737u);
        patch_untouched(&patch);
        memcpy(vram, native, sizeof vram);
    }

    /* The whole of both banks. The texture ends where the loader begins. */
    code_glyphs();
    memcpy(want, native, sizeof want);
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        uint16_t *cmd = w + END_WORD + i * 16u;
        const unsigned cells = i < 5u ? 24u : 8u;
        memset(cmd, 0, 32);
        cmd[2] = 0x0880;
        cmd[3] = 0xe5f0;
        cmd[4] = (uint16_t)((offset + 0x6e00u + i * 768u) >> 3);
        cmd[5] = (uint16_t)(cells << 8 | 8u);
        cmd[6] = (uint16_t)((44u - cells) / 2u * 8u);
        cmd[7] = (uint16_t)(lines[i] * 8u);
    }
    w[END_WORD + 96] = SAT_V1_END_CODE;
    for (unsigned i = 0; i < 2048u; ++i) /* 'A' is 0x41, dot 0 in the high nibble */
        w[0x6e00u / 2u + i] = (uint16_t)(i & 1u ? 0x1141 : 0x4111);
    assert(commit_both(t, MVC_MODE_TABLE_BYTES, offset, 500, good, memo,
                       &glyphs, &full, &patch) == MVC_PAUSE_OK);
    assert(!memcmp(want, vram, sizeof want));
    assert(patch.end == END_WORD * 2u + 192u && t[patch.end / 2u] == SAT_V1_END_CODE);
    for (unsigned i = 0; i < MVC_MODE_MEMO; ++i)
        assert(memo[i] == (i >= 500u && i <= 506u ? 0xffffffffu : 0x37373737u));

    /* Re-entry. Only the native END is put back, so the old rows and their END
     * still follow it. A count one too high finds an old row. */
    memcpy(&kept, &patch, sizeof kept);
    memset(memo, 0x37, sizeof memo);
    for (uint32_t count = 500; count <= 501u; ++count) {
        assert(commit_both(t, MVC_MODE_TABLE_BYTES, offset, count, good, memo,
                           &glyphs, &full, &patch) == MVC_PAUSE_ERR_STATE);
        assert(!memcmp(want, vram, sizeof want) && !memcmp(&kept, &patch, sizeof kept));
        for (unsigned i = 0; i < MVC_MODE_MEMO; ++i) assert(memo[i] == 0x37373737u);
        t[END_WORD] = w[END_WORD] = SAT_V1_END_CODE;
    }
    assert(commit_both(t, MVC_MODE_TABLE_BYTES, offset, 500, MVC_MODE_COMMIT_IDLE, memo,
                       NULL, &blank, &patch) == MVC_PAUSE_OK);
    assert(patch.end == END_WORD * 2u && !memcmp(want, vram, sizeof want));
    for (unsigned i = 0; i < MVC_MODE_MEMO; ++i)
        assert(memo[i] == (i == 500u ? 0xffffffffu : 0x37373737u));
    assert(commit_both(t, MVC_MODE_TABLE_BYTES, offset, 500, good, memo,
                       &glyphs, &full, &patch) == MVC_PAUSE_OK);
    w[END_WORD] = 0;
    assert(!memcmp(want, vram, sizeof want) && patch.end == kept.end);
}

/* The direct commit against the staged one beyond the real pages: every set of
 * rows at every width, each kind of first cell, all pens, and refusals with two
 * faults, which fix the order of the checks. */
static void direct_commits(unsigned side)
{
    static const uint16_t counts[] = {0, 500, 506, 511, 512, 520, 870, 871};
    static const MVC_pause_status expected[] = {
        MVC_PAUSE_ERR_TEXT, MVC_PAUSE_ERR_TEXT, MVC_PAUSE_ERR_TEXT, MVC_PAUSE_ERR_STATE,
        MVC_PAUSE_ERR_TEXT, MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE,
        MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE
    };
    static uint16_t bank[BANK_WORDS], native[BANK_WORDS], before[BANK_WORDS];
    static uint32_t memo[MVC_MODE_MEMO];
    static MVC_mode_pause_patch patch;
    const uint32_t base = side * MVC_MODE_TABLE_BYTES;
    const uint32_t good = MVC_MODE_COMMIT_IDLE | MVC_MODE_COMMIT_BANK95;
    const unsigned end = (96u + 500u * 32u) / 2u;
    MVC_pause_text full = {{{0}}}; /* exactly 128 cells */
    uint16_t lone = 0;
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) memset(full.row[i], 'A', i < 5u ? 24 : 8);
    for (unsigned i = 0; i < BANK_WORDS; ++i) native[i] = (uint16_t)(i * 0x6b43u + side);
    native[32] = 4;
    native[33] = 0;
    /* All nine pairs of pens 0, 1 and 2, shifted from each code to the next. */
    for (unsigned i = 0; i < sizeof glyphs.glyph; ++i)
        glyphs.glyph[i / 32u][i % 32u] =
            (uint8_t)((((i / 32u + i) % 3u) << 4) | ((i / 32u + i / 3u) % 3u));

    for (unsigned n = 0; n < 64u * MVC_PAUSE_TEXT_COLUMNS; ++n) {
        const unsigned mask = n & 63u, width = n / 64u + 1u, count = counts[(n + n / 64u) % 8u];
        MVC_pause_text text = {{{0}}};
        unsigned rows = 0;
        for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
            if (!((mask >> i) & 1u)) continue;
            for (unsigned x = 0; x < width; ++x)
                text.row[i][x] = (char)((x + i) % 5u == 4u ? ' ' :
                                        '!' + (int)((x * 5u + i * 11u + n) % 63u));
            text.row[i][0] = "> A"[(n / 3u + i) % 3u];
            ++rows;
        }
        memcpy(bank, native, sizeof bank);
        bank[48u + count * 16u] = SAT_V1_END_CODE;
        memset(memo, 0x37, sizeof memo);
        assert(commit_both(bank, MVC_MODE_TABLE_BYTES, base, count, good, memo, &glyphs, &text, &patch)
               == (count + rows > 876u ? MVC_PAUSE_ERR_STATE :
                   rows * width > 128u ? MVC_PAUSE_ERR_ARGUMENT : MVC_PAUSE_OK));
    }

    memset(memo, 0x37, sizeof memo);
    memset(&patch, 0xa5, sizeof patch);
    for (unsigned trial = 0; trial < sizeof expected / sizeof expected[0]; ++trial) {
        MVC_pause_text text = full;
        const MVC_pause_text *source = &text;
        const MVC_mode_font *font = &glyphs;
        uint32_t flags = good;
        code_glyphs();
        memcpy(bank, native, sizeof bank);
        bank[end] = SAT_V1_END_CODE;
        switch (trial) {
        case 0: text.row[5][7] = 'a'; bank[end] = 0x5000; break;
        case 1: memset(text.row[5], 'A', sizeof text.row[5]); break; /* no NUL */
        case 2: text.row[0][3] = '\x80'; break;
        case 3: text.row[5][7] = 'a'; flags = MVC_MODE_COMMIT_BANK95; break;
        case 4: text.row[5][8] = 'A'; glyphs.glyph[0][0] = 0x30; break;
        case 5: text.row[5][8] = 'A'; memset(glyphs.glyph['A' - '!'], 0, 32); break;
        case 6: font = NULL; bank[end] = 0x5000; break;
        case 7: font = NULL; flags = MVC_MODE_COMMIT_IDLE; break;
        case 8: source = NULL; bank[end] = 0x5000; break;
        case 9: memset(&text, 0, sizeof text); flags = 0; break;
        default: memset(&text, 0, sizeof text); bank[end] = 0x5000; break;
        }
        memcpy(before, bank, sizeof before);
        assert(commit_both(bank, MVC_MODE_TABLE_BYTES, base, 500, flags, memo, font, source, &patch)
               == expected[trial]);
        assert(!memcmp(before, bank, sizeof before));
        for (unsigned i = 0; i < MVC_MODE_MEMO; ++i) assert(memo[i] == 0x37373737u);
        patch_untouched(&patch);
    }

    /* A bank that is not granted is not read either. Only one word exists here,
     * so the address sanitizer stops any look at the list. */
    code_glyphs();
    for (unsigned i = 0; i < 3u; ++i)
        assert(mvc_modes_pause_commit_direct(&lone, MVC_MODE_TABLE_BYTES, base, i == 2u ? 877u : 500u,
            !i ? MVC_MODE_COMMIT_BANK95 : i == 1u ? good | MVC_MODE_COMMIT_READOUT : good,
            memo, &glyphs, &full, &direct_spans) == MVC_PAUSE_ERR_STATE);
    assert(!lone);

    /* Negative control. One wrong bit or offset has to fail the comparison. */
    memcpy(bank, native, sizeof bank);
    bank[end] = SAT_V1_END_CODE;
    memcpy(full.row[1], "> RESUME", sizeof "> RESUME");
    assert(commit_both(bank, MVC_MODE_TABLE_BYTES, base, 500, good, memo, &glyphs, &full, &patch)
           == MVC_PAUSE_OK);
    for (unsigned i = 0; i < 5u; ++i) {
        static const unsigned at[] = {MVC_MODE_TAIL / 2u, (96u + 506u * 32u) / 2u, MVC_MODE_LOADER / 2u};
        uint16_t *hit = i < 3u ? &direct_bank[1u + at[i]] : &direct_spans.end;
        if (i == 4u) direct_memo[1u + 506u] ^= 1u;
        else *hit ^= 1u;
        assert(!direct_matches(bank, memo, &patch));
        if (i == 4u) direct_memo[1u + 506u] ^= 1u;
        else *hit ^= 1u;
        assert(direct_matches(bank, memo, &patch));
    }
}

/* The same list through the table writer and through a committed patch. Every
 * byte outside the list starts as position-dependent rubbish. */
static MVC_pause_status patch_case(const MVC_pause_text *text, unsigned side, unsigned count)
{
    static uint8_t direct[MVC_MODE_TABLE_BYTES], staged[MVC_MODE_TABLE_BYTES];
    static uint32_t memo[2][MVC_MODE_MEMO];
    static MVC_mode_pause_patch patch, kept;
    const unsigned base = side * MVC_MODE_TABLE_BYTES, rows = mvc_pause_text_commands(text);
    const MVC_mode_font *font = rows ? &glyphs : NULL;
    MVC_mode_target target = {direct, memo[0], (uint16_t)base, (uint16_t)count, 1,
                              (uint8_t)(rows != 0u), 0};
    MVC_mode_pause_list list;
    MVC_mode_frame frame;
    MVC_pause_status want, got;
    uint16_t end = 0xbeef;
    for (unsigned i = 0; i < sizeof direct; ++i)
        direct[i] = (uint8_t)(i * 7u + (i >> 8) * 13u + side);
    put_word(direct + 0x40, 4);
    put_word(direct + 0x42, 0);
    put_word(direct + 0x60 + count * 32u, SAT_V1_END_CODE);
    memcpy(staged, direct, sizeof staged);
    memset(memo, 0x37, sizeof memo);
    memset(&patch, 0xa5, sizeof patch);
    list = observe(staged, base, count);
    list.bank95_free = target.bank95_free;
    want = mvc_modes_table_end(MVC_MODES_PAUSE_VIEW, text, font, &target, &frame, &end);
    got = mvc_modes_pause_patch(&list, text, font, &patch);
    assert(got == want);
    commit_same(staged, direct, memo[0], &patch, want, text, side, count);
    if (got != MVC_PAUSE_OK) {
        patch_untouched(&patch);
        assert(end == 0xbeef && !memcmp(direct, staged, sizeof direct));
        return got;
    }
    assert(patch.command_offset == 96u + count * 32u && patch.command_bytes == rows * 32u + 2u);
    assert(patch.end == end && end == 96u + (count + rows) * 32u);
    assert(!memcmp(&patch.frame, &frame, sizeof frame));
    for (unsigned i = frame.texture_bytes; i < sizeof patch.texture; ++i)
        assert(patch.texture[i] == 0xa5);
    for (unsigned i = patch.command_bytes; i < sizeof patch.commands; ++i)
        assert(patch.commands[i] == 0xa5);
    commit_patch(&patch, staged, memo[1]);
    assert(!memcmp(direct, staged, sizeof direct) && !memcmp(memo[0], memo[1], sizeof memo[0]));
    for (unsigned i = 0; i < MVC_MODE_MEMO; ++i)
        assert(memo[1][i] == (i >= count && i <= count + rows ? 0xffffffffu : 0x37373737u));
    if (rows) {
        /* The committed list is no longer a native one. */
        memcpy(&kept, &patch, sizeof kept);
        list = observe(staged, base, count);
        assert(!list.native_end);
        assert(mvc_modes_pause_patch(&list, text, font, &patch) == MVC_PAUSE_ERR_STATE);
        assert(!memcmp(&kept, &patch, sizeof kept));
    }
    return got;
}

/* Around the last memo entry and around the last command that fits. */
static void patch_counts(const MVC_pause_text *text)
{
    static const uint16_t counts[] = {
        0, 1, 505, 506, 507, 510, 511, 512, 513, 520, 869, 870, 871, 876, 877
    };
    const unsigned rows = mvc_pause_text_commands(text);
    for (unsigned side = 0; side < 2u; ++side)
        for (unsigned i = 0; i < sizeof counts / sizeof counts[0]; ++i)
            assert(patch_case(text, side, counts[i]) ==
                   (counts[i] + rows <= 876u ? MVC_PAUSE_OK : MVC_PAUSE_ERR_STATE));
}

/* C lets memo + first reach one past the last entry, even for no entries. */
static int memo_span(unsigned first, unsigned count)
{
    return first <= 512u && count <= 512u - first;
}

/* The exported span by literal values. The live commit forms its pointer from
 * the same two fields, and patch_counts compares its patch and its memo. */
static void memo_spans(unsigned side)
{
    static const struct { uint16_t commands, first, full, blank; } cases[] = {
        {505, 505, 7, 1}, {506, 506, 6, 1}, {510, 510, 2, 1}, {511, 511, 1, 1},
        {512, 512, 0, 0}, {513, 512, 0, 0}, {520, 512, 0, 0}, {870, 512, 0, 0},
        {876, 512, 0, 0}, {877, 512, 0, 0}, {UINT16_MAX, 512, 0, 0}
    };
    static MVC_mode_pause_patch patch;
    MVC_pause_text text[2] = {{{{0}}}, {{{0}}}}; /* blank, then six rows */
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) text[1].row[i][0] = 'A';
    code_glyphs();
    for (unsigned n = 0; n < 2u * sizeof cases / sizeof cases[0]; ++n) {
        const unsigned rows = n & 1u ? 6u : 0u, k = cases[n / 2u].commands;
        const MVC_mode_pause_list list = {(uint16_t)(side * MVC_MODE_TABLE_BYTES),
                                          (uint16_t)k, 4, 0, SAT_V1_END_CODE, 1, 1, 0};
        const MVC_pause_status want = k + rows <= 876u ? MVC_PAUSE_OK : MVC_PAUSE_ERR_STATE;
        /* The old export was the sprite count with no entries. From 513 up that
         * is outside the memo, so this check has to reject it. */
        assert(memo_span(k, 0) == (k <= 512u));
        memset(&patch, 0xa5, sizeof patch);
        assert(mvc_modes_pause_patch(&list, &text[n & 1u], &glyphs, &patch) == want);
        if (want != MVC_PAUSE_OK) {
            patch_untouched(&patch);
            continue;
        }
        assert(memo_span(patch.memo_first, patch.memo_count));
        assert(patch.memo_first == cases[n / 2u].first);
        assert(patch.memo_count == (rows ? cases[n / 2u].full : cases[n / 2u].blank));
        /* Only the memo span is cut. The list still follows the real count. */
        assert(patch.command_offset == 96u + k * 32u && patch.end == 96u + (k + rows) * 32u);
    }
}

static void patch_refused(unsigned side)
{
    static const MVC_pause_status expected[] = {
        MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE,
        MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE,
        MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE, MVC_PAUSE_ERR_STATE,
        MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_ERR_ARGUMENT,
        MVC_PAUSE_ERR_TEXT, MVC_PAUSE_ERR_MISSING, MVC_PAUSE_ERR_TEXT, MVC_PAUSE_ERR_TEXT,
        MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_ERR_ARGUMENT, MVC_PAUSE_ERR_ARGUMENT
    };
    static const uint8_t lines[MVC_PAUSE_TEXT_ROWS] = {8, 11, 13, 15, 17, 20};
    static MVC_mode_pause_patch patch;
    const unsigned base = side * MVC_MODE_TABLE_BYTES, native_end = 96u + 500u * 32u;
    const MVC_mode_pause_list good = {(uint16_t)base, 500, 4, 0, SAT_V1_END_CODE, 1, 1, 0};
    MVC_pause_text full = {{{0}}}; /* exactly 128 cells */
    _Static_assert(sizeof patch.texture == 4096u && sizeof patch.commands == 194u, "patch spans");
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) memset(full.row[i], 'A', i < 5u ? 24 : 8);
    memset(&patch, 0xa5, sizeof patch);
    for (unsigned trial = 0; trial < sizeof expected / sizeof expected[0]; ++trial) {
        MVC_mode_pause_list bad = good;
        const MVC_mode_pause_list *list = &bad;
        MVC_pause_text text = full;
        const MVC_pause_text *source = &text;
        const MVC_mode_font *font = &glyphs;
        MVC_mode_pause_patch *out = &patch;
        code_glyphs();
        switch (trial) {
        case 0: bad.back_ready = 0; break;
        case 1: bad.back_ready = 2; break;
        case 2: bad.readout = 1; break;
        case 3: bad.bank95_free = 0; break;
        case 4: bad.bank95_free = 2; break;
        case 5: bad.commands = 871; break;
        case 6: bad.commands = UINT16_MAX; break;
        case 7: /* the stale jump Option Mode would accept */
            bad.control = 0x1004;
            bad.link = (uint16_t)((base + native_end) >> 3);
            break;
        case 8: bad.link = (uint16_t)((base + native_end) >> 3); break;
        case 9: bad.native_end = 0x5000; break; /* label jump */
        case 10: bad.native_end = 0; break; /* old menu row or wrong count */
        case 11: bad.base = 32; break;
        case 12: font = NULL; break;
        case 13: text.row[5][8] = 'A'; break; /* 129 cells reach the loader */
        case 14: glyphs.glyph['_' - '!'][31] = 0x13; break;
        case 15: /* missing in the very last cell */
            text.row[5][7] = 'Z';
            memset(glyphs.glyph['Z' - '!'], 0, 32);
            break;
        case 16: text.row[5][7] = 'a'; break;
        case 17: text.row[0][24] = 'A'; break; /* no NUL */
        case 18: list = NULL; break;
        case 19: source = NULL; break;
        default: out = NULL; break;
        }
        assert(mvc_modes_pause_patch(list, source, font, out) == expected[trial]);
        patch_untouched(&patch);
    }

    /* Literal commands, apart from the table writer. */
    code_glyphs();
    assert(mvc_modes_pause_patch(&good, &full, &glyphs, &patch) == MVC_PAUSE_OK);
    assert(patch.frame.texture_bytes == 4096 && patch.command_bytes == 194);
    assert(patch.command_offset == native_end && patch.end == native_end + 192u);
    assert(patch.memo_first == 500 && patch.memo_count == 7);
    for (unsigned i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        const uint8_t *cmd = patch.commands + i * 32u;
        const unsigned w = i < 5u ? 24u : 8u;
        assert(!word(cmd) && !word(cmd + 2) && word(cmd + 4) == 0x880 && word(cmd + 6) == 0xe5f0);
        assert(word(cmd + 8) * 8u == base + 0x6e00u + i * 768u && word(cmd + 10) == (w << 8 | 8u));
        assert(word(cmd + 12) == (44u - w) / 2u * 8u && word(cmd + 14) == lines[i] * 8u);
        for (unsigned j = 16; j < 32u; ++j) assert(!cmd[j]);
    }
    assert(word(patch.commands + 192) == SAT_V1_END_CODE);
    patch_counts(&full);
    full.row[5][8] = 'A';
    assert(patch_case(&full, side, 500) == MVC_PAUSE_ERR_ARGUMENT);
}

/* A paused fight through the kit's driver. Both move pages, Practice Settings
 * and the closed menu, each on a rebuilt list in bank A then bank B. */
static void pause_table(uint8_t port)
{
    static uint8_t want[PICTURE_WIDTH * PICTURE_HEIGHT], got[sizeof want];
    static mvc_training training;
    static const uint16_t counts[] = {509, 870, 500, 870}; /* 509 crosses the memo */
    Fixture f;
    SatVdp1 v;
    uint16_t regs[32] = {0};
    MVC_pause_state pause;
    MVC_pause_move_set set = {{0x12, 0, 0}, MVC_PAUSE_PROFILE_CLASSIC,
                              MVC_PAUSE_CLASSIC_SHARED_COUNT, mvc_pause_classic_shared};
    MVC_pause_moves_request live = {0};
    MVC_pause_moves_view view;
    MVC_practice_menu menu = {0};
    MVC_pause_text moves = {{{0}}};
    setup(&f, port);
    code_glyphs();
    assert(mvc_modes_pause_init(&pause, MVC_secrets_PRACTICE, MVC_PAUSE_CAP_MASK) == MVC_PAUSE_OK);
    pause.owner = menu.owner = port;
    pause.screen = MVC_PAUSE_SCREEN_MOVES;
    live.point[port].fighter = 0x12;
    live.sets = &set;
    live.set_count = 1;
    live.shared = mvc_pause_classic_shared;
    live.shared_count = MVC_PAUSE_CLASSIC_SHARED_COUNT;
    assert(mvc_home_moves_open(&pause, &f.controls, &live, &view) == MVC_PAUSE_OK && pause.pages == 2);
    assert(mvc_training_init(&training) == MVC_TRAINING_OK);
    training.token = menu.token = 1;
    training.mode = MVC_TRAINING_MODE_LIVE;
    menu.row = 1;

    memset(ram, 0xab, sizeof ram);
    sat_v1_init(&v, ram, regs, 0, MVC_MODE_TABLE_BYTES, PICTURE_WIDTH, PICTURE_HEIGHT, plot_ticks);
    v.wait_max = 1000;
    sat_v1_vblank(&v);
    memset(ram + MVC_MODE_LOADER, 0x5a, 512);
    memset(ram + MVC_MODE_TABLE_BYTES + MVC_MODE_LOADER, 0xa5, 512);
    for (unsigned pass = 0; pass < 8u; ++pass) {
        const unsigned page = pass / 2u, side = pass & 1u, count = counts[page];
        const unsigned base = side * MVC_MODE_TABLE_BYTES, other = MVC_MODE_TABLE_BYTES - base;
        const unsigned native_end = 96u + count * 32u;
        uint8_t *t = ram + base;
        MVC_mode_target target = {t, cache[side], (uint16_t)base, (uint16_t)count, 0, 1, 0};
        MVC_mode_frame frame;
        unsigned rows, tail;
        uint16_t end = 0xbeef;
        if (page < 2u) {
            pause.page = (uint8_t)page;
            pause_page(&f, &pause, &f.controls, &view, &live, NULL, NULL);
            assert(!memcmp(f.text.row[0], port ? "MOVES P2" : "MOVES P1", 8));
            assert(!strcmp(f.text.row[1], "TAG OUT TEAM") && !strcmp(f.text.row[3], "PARTNER ASSIST TEAM"));
            moves = f.text;
        } else if (page == 2u) {
            pause.page = pause.pages = 0;
            pause.screen = MVC_PAUSE_SCREEN_PRACTICE;
            pause_page(&f, &pause, &f.controls, NULL, NULL, &menu, &training);
            assert(!memcmp(f.text.row[0], "PRACTICE", 8) && f.text.row[2][0] == '>');
        } else {
            pause.screen = MVC_PAUSE_SCREEN_GAME;
            pause.owner = MVC_PAUSE_NO_OWNER;
            target.bank95_free = 0;
            assert(mvc_modes_pause_render(&pause, &f.controls, NULL, NULL, NULL, NULL, &f.text)
                   == MVC_PAUSE_OK);
        }
        rows = mvc_pause_text_commands(&f.text);
        assert(rows == (page < 3u ? 6u : 0u));
        if (!side) patch_counts(&f.text); /* own buffers, both banks */

        assert(sat_v1_cmd(&v) == t + 64);
        native_list(&v, count);
        paint(t, base, want);
        expect_text(want, &f.text);
        memcpy(frozen, ram, sizeof ram);
        memset(cache[side], 0x37, sizeof cache[side]);
        target.back_ready = back_ready(&v, side);
        assert(mvc_modes_table_end(MVC_MODES_PAUSE_VIEW, &f.text, page < 3u ? &glyphs : NULL,
                                   &target, &frame, &end) == MVC_PAUSE_OK);
        assert(end == native_end + rows * 32u && word(t + end) == SAT_V1_END_CODE);
        assert(!frame.hide_title_sprites && !frame.hide_native_prompt);
        paint(t, base, got);
        assert(!memcmp(want, got, sizeof want));

        /* Only the two ranges named in the header may differ. */
        tail = MVC_MODE_TAIL + frame.texture_bytes;
        assert(tail <= MVC_MODE_LOADER);
        assert(!memcmp(ram + other, frozen + other, MVC_MODE_TABLE_BYTES));
        assert(!memcmp(t, frozen + base, native_end));
        assert(!memcmp(t + end + 2, frozen + base + end + 2, MVC_MODE_TAIL - end - 2u));
        assert(!memcmp(t + tail, frozen + base + tail, MVC_MODE_TABLE_BYTES - tail));
        for (unsigned i = 0; i < MVC_MODE_MEMO; ++i)
            assert(cache[side][i] == (i >= count && i <= count + rows ? 0xffffffffu : 0x37373737u));
        assert(sat_v1_plot(&v));
        sat_v1_vblank_ended(&v, 1);
        assert(v.shown == pass + 1u);
    }
    pause_refused(&moves, 0);
    pause_refused(&moves, 1);
    memo_spans(0);
    memo_spans(1);
    patch_refused(0);
    patch_refused(1);
}

/* Feed the rendered Practice Settings rows directly to the pause raster.
 * Use the Option layout as a separate command-table capacity check. */
static void practice_heading(unsigned n)
{
    static const struct { const char *text; uint8_t port, mode; } cases[] = {
        {"PRACTICE P1 REC 510/511", 0, MVC_TRAINING_MODE_RECORD},
        {"PRACTICE P2 LOOP 510/511", 1, MVC_TRAINING_MODE_LOOP},
        {"PRACTICE P2 FULL 511/511", 1, MVC_TRAINING_MODE_LIVE}
    };
    static mvc_training training;
    const char *heading = cases[n / 4u].text;
    const unsigned len = (unsigned)strlen(heading), row = n & 3u;
    const uint8_t port = cases[n / 4u].port;
    Fixture f;
    MVC_pause_state pause;
    MVC_practice_menu menu = {0};
    MVC_pause_text bad;
    MVC_mode_frame frame;
    _Static_assert(MVC_TRAINING_SAMPLE_LIMIT == 511u, "planned heading limit");
    setup(&f, port);
    assert(mvc_modes_pause_init(&pause, MVC_secrets_PRACTICE, MVC_PAUSE_CAP_MASK) == MVC_PAUSE_OK);
    pause.owner = menu.owner = port;
    pause.screen = MVC_PAUSE_SCREEN_PRACTICE;
    assert(mvc_training_init(&training) == MVC_TRAINING_OK);
    training.token = menu.token = 1;
    training.mode = cases[n / 4u].mode;
    training.player = port;
    /* Text-only snapshot of a 510-sample recording or a full stored take. */
    training.slot[0] = MVC_TRAINING_SLOT_SCHEMA;
    training.slot[1] = (uint8_t)(port ^ 1u);
    training.slot[2] = 1;
    training.slot[3] = training.mode == MVC_TRAINING_MODE_RECORD ? 254u : 255u;
    training.cursor = training.mode == MVC_TRAINING_MODE_LOOP ? 510u : 0u;
    menu.row = (uint8_t)row;
    menu.loop = (uint8_t)(training.mode == MVC_TRAINING_MODE_LOOP);
    pause_page(&f, &pause, &f.controls, NULL, NULL, &menu, &training);

    assert(len == (n < 4u ? 23u : 24u) && len <= MVC_PAUSE_TEXT_COLUMNS);
    assert(f.text.row[0][len] == 0 && !memcmp(f.text.row[0], heading, len));
    assert(mvc_pause_text_commands(&f.text) == 6 && !strcmp(f.text.row[5], "B BACK"));
    for (unsigned i = 0; i < 4u; ++i) assert(f.text.row[i + 1u][0] == (i == row ? '>' : ' '));
    placement(MVC_MODES_PAUSE_VIEW, &f.text, 0);
    placement(MVC_MODES_OPTIONS, &f.text, 0);

    code_glyphs();
    patch_counts(&f.text);
    for (unsigned side = 0; side < 2u; ++side) {
        const unsigned base = side * MVC_MODE_TABLE_BYTES, tail = base + MVC_MODE_TAIL;
        uint8_t *t = ram + base, *cmd = t + 96 + 500 * 32;
        MVC_mode_target target = {t, cache[side], (uint16_t)base, 500, 1, 1, 0};
        uint16_t end = 0;
        unsigned bytes;
        assert(mvc_modes_layout(MVC_MODES_PAUSE_VIEW, &f.text, &frame) == MVC_PAUSE_OK);
        bytes = frame.texture_bytes;
        memset(ram, 0xab, sizeof ram);
        memset(ram + MVC_MODE_LOADER, 0x5a, 512);
        memset(ram + MVC_MODE_TABLE_BYTES + MVC_MODE_LOADER, 0xa5, 512);
        memcpy(t + 64, "\0\4\0\0", 4);
        memset(cache[side], 0x37, sizeof cache[side]);
        memcpy(frozen, ram, sizeof ram);

        /* No NUL in the heading, one byte short, then over 4096 bytes. */
        bad = f.text;
        memset(bad.row[0] + len, '1', sizeof bad.row[0] - len);
        heading_refused(MVC_MODES_PAUSE_VIEW, &bad, &target, 4096, MVC_PAUSE_ERR_TEXT);
        heading_refused(MVC_MODES_OPTIONS, &bad, &target, 0, MVC_PAUSE_ERR_TEXT);
        heading_refused(MVC_MODES_PAUSE_VIEW, &f.text, &target, bytes - 1u, MVC_PAUSE_ERR_ARGUMENT);
        bad = f.text;
        for (unsigned i = 1; i < 4u; ++i) memset(bad.row[i] + 2, 'A', MVC_PAUSE_TEXT_COLUMNS - 2u);
        assert(mvc_modes_layout(MVC_MODES_OPTIONS, &bad, &frame) == MVC_PAUSE_OK);
        assert(frame.texture_bytes > 4096u); /* the layout fits, the table does not */
        heading_refused(MVC_MODES_OPTIONS, &bad, &target, 0, MVC_PAUSE_ERR_ARGUMENT);
        for (const char *p = "/015"; *p; ++p) {
            uint8_t keep[32], *glyph = glyphs.glyph[*p - '!'];
            if (!strchr(heading, *p)) continue;
            memcpy(keep, glyph, sizeof keep);
            memset(glyph, 0, sizeof keep);
            heading_refused(MVC_MODES_PAUSE_VIEW, &f.text, &target, bytes, MVC_PAUSE_ERR_MISSING);
            heading_refused(MVC_MODES_OPTIONS, &f.text, &target, 0, MVC_PAUSE_ERR_MISSING);
            memcpy(glyph, keep, sizeof keep);
        }

        assert(mvc_modes_raster(MVC_MODES_PAUSE_VIEW, &f.text, &glyphs, ram + tail,
                                bytes, &frame) == MVC_PAUSE_OK);
        assert(frame.lines[0].column == 10 && frame.lines[0].row == 8);
        heading_cells(ram + tail, &f.text, 0);
        assert(!memcmp(ram, frozen, tail));
        assert(!memcmp(ram + tail + bytes, frozen + tail + bytes, sizeof ram - tail - bytes));

        assert(mvc_modes_table_end(MVC_MODES_OPTIONS, &f.text, &glyphs, &target, &frame, &end)
               == MVC_PAUSE_OK);
        assert(end == 96u + 506u * 32u && word(t + end) == SAT_V1_END_CODE);
        assert(word(cmd + 8) * 8u == tail && word(cmd + 10) == (len << 8 | 16u));
        assert(word(cmd + 12) == 80u && word(cmd + 14) == 24u);
        bytes += len * 32u; /* the Option heading is two cells high */
        assert(frame.texture_bytes == bytes);
        heading_cells(ram + tail, &f.text, 1);
        /* Both loader tails and the whole other table are in these spans. */
        assert(!memcmp(ram, frozen, base + 64u));
        assert(!memcmp(ram + tail + bytes, frozen + tail + bytes, sizeof ram - tail - bytes));
    }
}

/* Synthetic SMPC replies through the poll guard, the five-byte capture in a
 * four-slot ring and the selector. No registers or observed pad data. */
enum { PAD_POLL = 0x5a, SR_FIRST = 0xc0, SR_BROKEN = 0x80 };
typedef struct {
    Fixture f;
    MVC_home_poll poll;
    MVC_home_sample ring[4];
    size_t length;
    uint32_t token;
    uint8_t oreg[8], head, count;
} Live;

static void pad_wire(Live *v, unsigned key, unsigned peer, unsigned plugged)
{
    size_t n = 0;
    memset(v->oreg, 0xa5, sizeof v->oreg);
    for (unsigned p = 0; p < 2u; ++p) {
        unsigned bits = 0xffffu ^ (p == v->f.port ? key : peer);
        if (!(plugged & (1u << p))) {
            v->oreg[n++] = 0xf0;
            continue;
        }
        v->oreg[n++] = 0xf1;
        v->oreg[n++] = 0x02;
        v->oreg[n++] = (uint8_t)(bits >> 8);
        v->oreg[n++] = (uint8_t)bits;
    }
    v->length = n;
}

static void pad_queue(Live *v, uint32_t raw, uint8_t connected)
{
    assert(v->count < 4u);
    assert(mvc_options_capture(&v->ring[(v->head + v->count) & 3u], raw, connected));
    ++v->count;
}

static void pad_ask(Live *v)
{
    v->token = mvc_home_poll_begin(&v->poll, PAD_POLL, 0);
    assert(v->token);
}

static MVC_home_poll_result pad_reply(Live *v, uint8_t owner, uint32_t token,
                                      uint8_t sf, uint8_t sr)
{
    uint32_t raw = 0x12345678u;
    uint8_t connected = 0xee;
    MVC_home_poll_result result = mvc_home_poll_finish(&v->poll, owner, token, sf, sr,
        v->oreg, v->length, &raw, &connected);
    if (result == MVC_HOME_POLL_OK) pad_queue(v, raw, connected);
    else assert(raw == 0x12345678u && connected == 0xee);
    return result;
}

/* Negative control. Queue the same bytes by payload alone. */
static void pad_bypass(Live *v)
{
    uint32_t raw;
    uint8_t connected;
    assert(mvc_home_smpc_decode(0, SR_BROKEN, v->oreg, v->length, &raw, &connected));
    pad_queue(v, raw, connected);
}

static void pad_admit(Live *v, unsigned key, unsigned peer, unsigned plugged)
{
    pad_ask(v);
    pad_wire(v, key, peer, plugged);
    assert(pad_reply(v, PAD_POLL, v->token, 0, SR_FIRST) == MVC_HOME_POLL_OK);
}

static uint8_t pad_deliver(Live *v, uint8_t field)
{
    uint8_t event;
    Fixture *f = &v->f;
    assert(v->count);
    assert(mvc_options_unpack(&v->ring[v->head], &f->sample));
    v->head = (uint8_t)((v->head + 1u) & 3u);
    --v->count;
    assert(mvc_modes_poll(&f->s, &f->options, &f->controls, &f->sample,
                          field, v->count, NULL, &event));
    render(f);
    return event;
}

static uint8_t pad_cycle(Live *v, unsigned key, unsigned peer, unsigned plugged)
{
    pad_admit(v, key, peer, plugged);
    return pad_deliver(v, 1);
}

/* The button is already up again before its press is consumed. */
static uint8_t pad_tap(Live *v, unsigned key)
{
    uint8_t event;
    pad_admit(v, key, 0, 3);
    pad_admit(v, 0, 0, 3);
    event = pad_deliver(v, 1);
    assert(!pad_deliver(v, 0) && !v->count);
    return event;
}

static void guarded_start(uint8_t port, int demo)
{
    const unsigned peer = 1u << (port ^ 1u), frames = demo ? 4u : 151u;
    const uint8_t want = (uint8_t)(demo ? MVC_MODES_REQUEST_TITLE : MVC_MODES_HOLD_TITLE);
    const mvc_controls_port *map;
    Live ready, v, other;
    uint32_t old;
    memset(&ready, 0, sizeof ready);
    setup(&ready.f, port);
    if (demo) assert(mvc_modes_attract_begin(&ready.f.s, 0));
    /* Held since boot, so that port is absent until its first neutral. */
    for (unsigned i = 0; i < frames; ++i) {
        assert(!pad_cycle(&ready, i < 3u ? START : 0, 0, 3));
        assert(ready.f.sample.connected == (i < 3u ? peer : 3u));
    }
    assert(ready.f.s.owner == MVC_PAUSE_NO_OWNER && ready.f.s.armed == 3u);
    assert(ready.f.s.screen == (demo ? MVC_MODES_CLOSED : MVC_MODES_TITLE));
    assert(demo || !strcmp(ready.f.text.row[2], "PRESS START"));

    /* The old Start bytes do act if only their format is checked. */
    v = ready;
    pad_wire(&v, START, 0, 3);
    pad_bypass(&v);
    assert(pad_deliver(&v, 1) == want);

    for (unsigned trial = 0; trial < 7u; ++trial) {
        v = ready;
        pad_ask(&v);
        old = v.token;
        pad_wire(&v, START, 0, 3);
        assert(!mvc_home_poll_begin(&v.poll, PAD_POLL, 0));
        switch (trial) {
        case 0: /* leftovers are visible while SF is set */
            assert(pad_reply(&v, PAD_POLL, old, 1, SR_FIRST) == MVC_HOME_POLL_BUSY && !v.count);
            pad_wire(&v, 0, 0, 3);
            assert(pad_reply(&v, PAD_POLL, old, 0, SR_FIRST) == MVC_HOME_POLL_OK);
            assert(!pad_deliver(&v, 1));
            break;
        case 1:
            assert(pad_reply(&v, PAD_POLL, old, 0, SR_BROKEN) == MVC_HOME_POLL_REJECTED);
            break;
        case 2:
            assert(pad_reply(&v, PAD_POLL, old, 0, SR_FIRST | 0x20) == MVC_HOME_POLL_REJECTED);
            break;
        case 3:
            --v.length;
            assert(pad_reply(&v, PAD_POLL, old, 0, SR_FIRST) == MVC_HOME_POLL_REJECTED);
            break;
        case 4:
            assert(mvc_home_poll_cancel(&v.poll, PAD_POLL, old));
            assert(!mvc_home_poll_cancel(&v.poll, PAD_POLL, old));
            break;
        case 5: /* a late reply cannot use up the poll that replaced it */
            assert(mvc_home_poll_cancel(&v.poll, PAD_POLL, old));
            pad_ask(&v);
            assert(v.token != old);
            assert(pad_reply(&v, PAD_POLL, old, 0, SR_FIRST) == MVC_HOME_POLL_STALE && !v.count);
            pad_wire(&v, 0, 0, 3);
            assert(pad_reply(&v, PAD_POLL, v.token, 0, SR_FIRST) == MVC_HOME_POLL_OK);
            assert(!pad_deliver(&v, 1));
            break;
        default:
            assert(pad_reply(&v, PAD_POLL + 1, old, 0, SR_FIRST) == MVC_HOME_POLL_STALE);
            assert(mvc_home_poll_cancel(&v.poll, PAD_POLL, old));
            break;
        }
        pad_wire(&v, START, 0, 3);
        assert(pad_reply(&v, PAD_POLL, old, 0, SR_FIRST) == MVC_HOME_POLL_STALE);
        assert(!v.count && v.f.s.owner == MVC_PAUSE_NO_OWNER);
        assert(v.f.s.screen == ready.f.s.screen && v.f.s.attract == ready.f.s.attract);
        assert(!pad_cycle(&v, 0, 0, 3));
        assert(pad_cycle(&v, START, 0, 3) == want);
        assert(!pad_cycle(&v, START, 0, 3)); /* held, delivered once */
    }

    if (!demo) {
        /* A rejected neutral is no release. Publishing it would let the
         * same held Start choose Arcade on the new list. */
        v = ready;
        assert(pad_cycle(&v, START, 0, 3) == want);
        other = v;
        pad_ask(&v);
        pad_wire(&v, 0, 0, 3);
        assert(pad_reply(&v, PAD_POLL, v.token, 0, SR_BROKEN) == MVC_HOME_POLL_REJECTED);
        assert(!pad_cycle(&v, START, 0, 3) && v.f.s.screen == MVC_MODES_LIST);
        pad_wire(&other, 0, 0, 3);
        pad_bypass(&other);
        assert(!pad_deliver(&other, 1));
        assert(!pad_cycle(&other, START, 0, 3) && other.f.s.screen == MVC_MODES_RELEASE);
    }

    /* Reconnect held, with the other pad still usable. */
    v = ready;
    assert(!pad_cycle(&v, 0, 0, peer) && v.f.sample.connected == peer);
    for (unsigned i = 0; i < 2u; ++i) {
        assert(!pad_cycle(&v, START, 0, 3));
        assert(v.f.sample.connected == peer && v.f.sample.raw[port] == UINT16_MAX);
    }
    other = v;
    assert(pad_cycle(&other, START, START, 3) == want);
    assert(other.f.sample.raw[port ^ 1u] == (UINT16_MAX ^ START));
    assert(demo || other.f.s.owner == (port ^ 1u));
    assert(!pad_cycle(&v, 0, 0, 3) && v.f.sample.connected == 3u);
    assert(pad_cycle(&v, START, 0, 3) == want);
    assert(demo || v.f.s.owner == port);

    /* Both halves of a quick Start are queued before either is consumed. */
    v = ready;
    pad_admit(&v, START, 0, 3);
    pad_admit(&v, 0, 0, 3);
    assert(v.count == 2u && pad_deliver(&v, 1) == want);
    if (demo) {
        assert(mvc_modes_title_reply(&v.f.s, v.f.s.generation, 1, v.count));
        assert(!pad_deliver(&v, 0));
        for (unsigned i = 0; i < 150u; ++i) assert(!pad_cycle(&v, START, 0, 3));
        assert(pad_cycle(&v, START, 0, 3) == MVC_MODES_HOLD_TITLE);
        assert(v.f.s.owner == MVC_PAUSE_NO_OWNER);
        assert(!pad_cycle(&v, 0, 0, 3));
    } else assert(!pad_deliver(&v, 0) && v.f.s.owner == port);
    assert(!v.count && v.f.s.screen == MVC_MODES_LIST && !v.f.s.cursor);

    /* Continue to Button Config. with quick presses only. */
    assert(!pad_tap(&v, UP) && v.f.s.cursor == 3 && v.f.s.owner == port);
    assert(!pad_tap(&v, START) && v.f.s.screen == MVC_MODES_OPTIONS);
    assert(!pad_tap(&v, DOWN) && v.f.s.cursor == 1);
    assert(!pad_tap(&v, A) && v.f.s.screen == MVC_MODES_BUTTONS && v.f.s.port == port);
    assert(!pad_tap(&v, DOWN) && v.f.s.cursor == 1);
    map = v.f.controls.active.port;
    pad_ask(&v);
    pad_wire(&v, RIGHT, 0, 3);
    assert(mvc_home_poll_cancel(&v.poll, PAD_POLL, v.token));
    assert(pad_reply(&v, PAD_POLL, v.token, 0, SR_FIRST) == MVC_HOME_POLL_STALE);
    assert(!pad_cycle(&v, 0, 0, 3));
    assert(map[port].action[MVC_controls_BTN_X] == MVC_controls_ACT_LP);
    assert(pad_cycle(&v, RIGHT, 0, 3) == MVC_MODES_BINDINGS_CHANGED);
    pad_ask(&v);
    pad_wire(&v, 0, 0, 3);
    assert(pad_reply(&v, PAD_POLL, v.token, 0, SR_BROKEN) == MVC_HOME_POLL_REJECTED);
    assert(!pad_cycle(&v, RIGHT, 0, 3)); /* still one swap */
    assert(map[port].action[MVC_controls_BTN_Y] == MVC_controls_ACT_LP);
    assert(map[port].action[MVC_controls_BTN_X] == MVC_controls_ACT_MP);
    assert(map[port ^ 1u].action[MVC_controls_BTN_X] == MVC_controls_ACT_LP);
    assert(!pad_cycle(&v, 0, 0, 3));
    assert(!pad_tap(&v, START) && v.f.s.screen == MVC_MODES_OPTIONS && v.f.s.cursor == 1);
}

#ifdef MVC_MODES_FONT_EXPORT
int main(int argc, char **argv)
#else
int main(void)
#endif
{
    MVC_mode_frame frame = {0};
    MVC_mode_frame previous;
    MVC_pause_text invalid = {{{0}}};
#ifdef MVC_MODES_FONT_EXPORT
    if (argc > 2) {
        fputs("usage: test_modes [font output file]\n", stderr);
        return 2;
    }
#endif
#ifdef MVC_MODES_GLYPHS
    font_source(); /* first, every pause page below draws with it */
#endif
    invalid.row[1][0] = 'x';
    assert(mvc_modes_layout(MVC_MODES_LIST, &invalid, &frame) == MVC_PAUSE_ERR_TEXT);
    memset(invalid.row[1], 'A', sizeof invalid.row[1]);
    assert(mvc_modes_layout(MVC_MODES_LIST, &invalid, &frame) == MVC_PAUSE_ERR_TEXT);
    assert(mvc_modes_layout(MVC_MODES_CLOSED, &invalid, &frame) == MVC_PAUSE_ERR_STATE);
    memcpy(invalid.row[1], "> ARCADE MODE", sizeof "> ARCADE MODE");
    assert(mvc_modes_layout(MVC_MODES_LIST, &invalid, &frame) == MVC_PAUSE_OK);
    assert(frame.lines[1].column == 14 && frame.lines[1].highlighted);
    previous = frame;
    invalid.row[5][0] = 'x';
    assert(mvc_modes_layout(MVC_MODES_OPTIONS, &invalid, &frame) == MVC_PAUSE_ERR_TEXT);
    assert(!memcmp(&previous, &frame, sizeof frame));
    raster();
    table_guards();
    loader_boundary(0);
    loader_boundary(1);
    commit_guards(0);
    commit_guards(1);
    direct_commits(0);
    direct_commits(1);
    label_edges();
    tail_reuse();
    for (unsigned n = 0; n < 12u; ++n) practice_heading(n); /* 3 headings, 4 rows */
    for (unsigned list = 0x7e00; list < 0x10000; list += 0x8000)
        for (int stale = 0; stale <= 1; ++stale) {
            indicator_handoff(MVC_MODES_LIST, 500, list, stale);
            indicator_handoff(MVC_MODES_OPTIONS, 500, list, stale);
            indicator_handoff(MVC_MODES_LIST, 871, list, stale); /* five rows */
            indicator_handoff(MVC_MODES_OPTIONS, 870, list, stale);
            indicator_handoff(MVC_MODES_PAUSE_VIEW, 500, list, stale);
            indicator_handoff(MVC_MODES_PAUSE_VIEW, 870, list, stale);
        }
    attract();
    refusal();
    for (uint8_t p = 0; p < 2u; ++p) {
        real_layouts(p);
        pause_layouts(p);
#ifdef MVC_MODES_GLYPHS
        font_menus(p);
#endif
        pause_table(p);
        restore_prompt(p, 0);
        restore_prompt(p, 1);
        title_restore(p, 0);
        title_restore(p, 1);
        title_prompt(p);
        guarded_start(p, 0);
        guarded_start(p, 1);
        delayed_menu(p);
        idle_handoff(p);
        off_title(p);
        attract_return(p);
        selector_paths(p);
        settings(p);
        saved_controls(p);
        protected_controls(p);
        save_guards(p);
        queues(p);
        for (unsigned scenario = NO_BUTTONS; scenario <= AMBIGUOUS_PAIR; ++scenario)
            practice_choice(p, scenario);
        paused(p);
        for (int always = 0; always <= 1; ++always)
            for (int qualified = 0; qualified <= 1; ++qualified)
                for (int remap = 0; remap <= 1; ++remap)
                    direct_practice(p, always, qualified, remap);
        for (unsigned scenario = ORIGINAL_OPTION; scenario < SECRET_CASES; ++scenario) {
            verified_load(p, MVC_secrets_VERSUS, scenario);
            verified_load(p, MVC_secrets_PRACTICE, scenario);
        }
    }
    printf("HOME title, options, mode routing and pause passed, state %u bytes\n",
           (unsigned)sizeof(MVC_home_modes));
#ifdef MVC_MODES_GLYPHS
    printf("HOME-05 source font passed, %u glyphs in %u bytes\n",
           (unsigned)FONT_SOURCE, (unsigned)sizeof source_font);
#endif
#ifdef MVC_MODES_FONT_EXPORT
    if (argc == 2) return font_export(argv[1]);
#endif
    return 0;
}
