/* Compare pause output to the full 4bpp rasterizer using the platform
 * table as an independent input. Build with the generated font.h. */
#include "mono_panel.h"
#include "font.h"
#include "../../../saturn/gfx/glyphs.inc"
#include <assert.h>
#include <stdio.h>
#include <string.h>

#ifdef NDEBUG
#error "Run the pause checks with assertions enabled"
#endif

static MVC_mode_font full;
static uint16_t bank[MVC_MODE_TABLE_BYTES / 2], original[MVC_MODE_TABLE_BYTES / 2];
static uint32_t memo[MVC_MODE_MEMO];
static unsigned checks;

static unsigned pen(unsigned p, unsigned accent)
{
    assert(p == 15u || p == 1u);
    return p == 15u ? 3u : 1u + accent;
}

static void check(const MVC_pause_text *text, unsigned base, unsigned count,
                  unsigned flags, MVC_pause_status expected)
{
    MVC_pause_mono_spans spans, untouched;
    unsigned end = 0x60u + 32u * count;
    memset(bank, 0xa9, sizeof bank);
    memset(memo, 0x33, sizeof memo);
    memset(&spans, 0x11, sizeof spans);
    memcpy(&untouched, &spans, sizeof spans);
    bank[32] = 4;
    bank[33] = 0;
    bank[end / 2] = 0x8000u;
    memcpy(original, bank, sizeof bank);
    assert(mvc_pause_mono_commit(bank, sizeof bank, base, count, flags, memo,
                                 &font, text, &spans) == expected);
    ++checks;
    if (expected != MVC_PAUSE_OK) {
        assert(!memcmp(bank, original, sizeof bank));
        assert(!memcmp(&untouched, &spans, sizeof spans));
        for (unsigned i = 0; i < MVC_MODE_MEMO; ++i) assert(memo[i] == 0x33333333u);
        return;
    }

    MVC_mode_frame frame;
    uint8_t raster[4096];
    assert(mvc_modes_raster(MVC_MODES_PAUSE_VIEW, text, &full, raster,
                            sizeof raster, &frame) == MVC_PAUSE_OK);
    unsigned cmd = end / 2, offset = 0;
    for (unsigned row = 0; row < MVC_PAUSE_TEXT_ROWS; ++row) {
        unsigned width = (unsigned)strlen(text->row[row]);
        if (!width) continue;
        unsigned accent = text->row[row][0] == '>';
        uint16_t list[16] = {
            0, 0, 0x0880, 0xe5f0, (uint16_t)((base + MVC_MODE_TAIL + offset) / 8u),
            (uint16_t)(width * 256u + 8u), (uint16_t)(frame.lines[row].column * 8u),
            (uint16_t)(frame.lines[row].row * 8u)
        };
        memcpy(original + cmd, list, sizeof list);
        cmd += 16;
        for (unsigned i = 0; i < width * 32u; i += 2) {
            unsigned word = 0;
            for (unsigned j = 0; j < 2; ++j) {
                unsigned x = raster[offset + j];
                word = (word << 8) | (pen(x >> 4, accent) << 4) | pen(x & 15, accent);
            }
            original[(MVC_MODE_TAIL + offset) / 2] = (uint16_t)word;
            offset += 2;
        }
    }
    original[cmd] = 0x8000u;
    assert(!memcmp(bank, original, sizeof bank));
    assert(spans.command_offset == end && spans.end == 2 * cmd);
    assert(spans.command_bytes == 2 * cmd + 2 - end);
    assert(spans.texture_bytes == offset && offset == frame.texture_bytes);
    assert(spans.memo_first == (count < MVC_MODE_MEMO ? count : MVC_MODE_MEMO));
    unsigned cleared = 0;
    for (unsigned i = 0; i < MVC_MODE_MEMO; ++i) {
        int touch = i >= count && 0x60u + 32u * i <= 2 * cmd;
        assert(memo[i] == (touch ? 0xffffffffu : 0x33333333u));
        if (touch) ++cleared;
    }
    assert(spans.memo_count == cleared);
}

int main(void)
{
    for (int i = 0; i < NGLYPH; ++i)
        for (unsigned y = 0; y < 7; ++y)
            for (unsigned x = 1; x <= 5; ++x)
                full.glyph[glyphs[i].c - '!'][4*y + x/2] |=
                    (uint8_t)((glyphs[i].r[y][x-1] - '0') << (4*(1-x%2)));
    for (unsigned base = 0; base <= MVC_MODE_TABLE_BYTES; base += MVC_MODE_TABLE_BYTES) {
        for (unsigned i = 0; i < 63; ++i) {
            MVC_pause_status status = memcmp(full.glyph[i], (uint8_t[32]){0}, 32)
                ? MVC_PAUSE_OK : MVC_PAUSE_ERR_MISSING;
            for (unsigned row = 0; row < 6; ++row) {
                for (unsigned hl = 0; hl < 2; ++hl) {
                    MVC_pause_text t = {0};
                    t.row[row][0] = hl ? '>' : ' ';
                    t.row[row][1] = ' ';
                    t.row[row][2] = (char)(i + '!');
                    check(&t, base, 0, 3, status);
                    check(&t, base, 511, 3, status);
                    check(&t, base, 512, 3, status);
                    check(&t, base, 1, 1, MVC_PAUSE_ERR_STATE);
                }
            }
        }
        MVC_pause_text t = {{"PAUSE", "> RECORD OPPONENT", "  STOP AND RETURN",
                             "  PLAY ONCE", "  TEAM MOVES", "A OK   B BACK"}};
        for (unsigned count = 0; count < 540; ++count)
            check(&t, base, count, 3, MVC_PAUSE_OK);
        check(&t, base, 1, 7, MVC_PAUSE_ERR_STATE);
        check(&t, base, (MVC_MODE_TAIL - 96) / 32 - 1, 3, MVC_PAUSE_ERR_STATE);
        for (unsigned i = 0; i < 6; ++i) {
            memset(t.row[i], 'A', 24);
            t.row[i][24] = 0;
        }
        check(&t, base, 0, 3, MVC_PAUSE_ERR_ARGUMENT);
        t.row[5][8] = 0;
        check(&t, base, 0, 3, MVC_PAUSE_OK);
        t.row[5][8] = 'A';
        t.row[5][9] = 0;
        check(&t, base, 0, 3, MVC_PAUSE_ERR_ARGUMENT);
    }
    printf("%u pause panel comparisons passed\n", checks);
    return 0;
}
