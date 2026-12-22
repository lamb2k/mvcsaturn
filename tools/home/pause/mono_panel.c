#include "mono_panel.h"

#define FIRST_SPRITE 0x60u
#define COMMAND_BYTES 32u
#define TABLE_LIMIT ((MVC_MODE_TAIL - FIRST_SPRITE) / COMMAND_BYTES - 1u)
#define LOADER_START 0x7e00u
_Static_assert(LOADER_START - MVC_MODE_TAIL == 4096u, "pause texture budget");
_Static_assert(MVC_MODE_TABLE_BYTES - LOADER_START == 512u, "loader budget");

MVC_pause_status mvc_pause_mono_commit(volatile uint16_t *bank, uint32_t capacity,
    uint32_t base, uint32_t count, uint32_t flags, uint32_t *memo,
    const MVC_pause_mono *font, const MVC_pause_text *text, MVC_pause_mono_spans *spans)
{
    MVC_mode_frame frame;
    MVC_pause_status status;
    volatile uint32_t *entry;
    volatile uint16_t *end, *cmd, *to;
    unsigned i, x, first, entries, source;
    if (!bank || ((uintptr_t)bank & 1u) || capacity < MVC_MODE_TABLE_BYTES ||
        (base && base != MVC_MODE_TABLE_BYTES) || !memo || !spans ||
        (flags & ~(uint32_t)MVC_MONO_FLAGS)) return MVC_PAUSE_ERR_ARGUMENT;
    if ((flags & (MVC_MONO_IDLE | MVC_MONO_READOUT)) != MVC_MONO_IDLE ||
        count > TABLE_LIMIT) return MVC_PAUSE_ERR_STATE;
    status = mvc_modes_layout(MVC_MODES_PAUSE_VIEW, text, &frame);
    if (status != MVC_PAUSE_OK) return status;
    entries = mvc_pause_text_commands(text) + 1u;
    if (count + entries - 1u > TABLE_LIMIT ||
        (frame.texture_bytes && !(flags & MVC_MONO_BANK95))) return MVC_PAUSE_ERR_STATE;
    cmd = bank + (FIRST_SPRITE - COMMAND_BYTES) / 2u;
    end = bank + (FIRST_SPRITE + count * COMMAND_BYTES) / 2u;
    if (cmd[0] != 4u || cmd[1] || *end != 0x8000u) return MVC_PAUSE_ERR_STATE;
    if (frame.texture_bytes) {
        if (!font) return MVC_PAUSE_ERR_ARGUMENT;
        if (frame.texture_bytes > LOADER_START - MVC_MODE_TAIL) return MVC_PAUSE_ERR_ARGUMENT;
    }
    for (i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        const char *p = text->row[i];
        for (; *p; ++p) {
            if (*p == ' ') continue;
            for (x = 0; x < 8u && !font->glyph[*p - '!'][x]; ++x) {}
            if (x == 8u) return MVC_PAUSE_ERR_MISSING;
        }
    }

    /* Nothing below can fail. The native END stands until the last store. */
    spans->texture_bytes = frame.texture_bytes;
    spans->command_offset = (uint16_t)(FIRST_SPRITE + count * COMMAND_BYTES);
    spans->command_bytes = (uint16_t)((entries - 1u) * COMMAND_BYTES + 2u);
    spans->end = (uint16_t)(spans->command_offset + spans->command_bytes - 2u);
    first = count < MVC_MODE_MEMO ? (unsigned)count : MVC_MODE_MEMO;
    if (entries > MVC_MODE_MEMO - first) entries = MVC_MODE_MEMO - first;
    spans->memo_first = (uint16_t)first;
    spans->memo_count = (uint16_t)entries;
    for (entry = memo + first; entries; --entries) *entry++ = 0xffffffffu;

    cmd = end;
    to = bank + MVC_MODE_TAIL / 2u;
    source = (unsigned)(base + MVC_MODE_TAIL) >> 3;
    for (i = 0; i < MVC_PAUSE_TEXT_ROWS; ++i) {
        const char *row = text->row[i];
        const uint8_t pens[2] = {3u, (uint8_t)(1u + frame.lines[i].highlighted)};
        unsigned width = 0, y;
        while (row[width]) ++width;
        if (!width) continue;
        for (y = 0; y < 8u; ++y) {
            for (x = 0; x < width * 2u; ++x) {
                const char ch = row[x / 2u];
                unsigned dots = ch == ' ' ? 0u : font->glyph[ch - '!'][y];
                if (!(x & 1u)) dots >>= 4;
                *to++ = mvc_pause_mono_word(dots, pens);
            }
        }
        if (cmd != end) cmd[0] = 0;
        cmd[1] = 0;
        cmd[2] = 0x0880u;
        cmd[3] = 0xe5f0u;
        cmd[4] = (uint16_t)source;
        cmd[5] = (uint16_t)((width << 8) | 8u);
        cmd[6] = (uint16_t)(frame.lines[i].column * 8u);
        cmd[7] = (uint16_t)(frame.lines[i].row * 8u);
        for (x = 8; x < COMMAND_BYTES / 2u; ++x) cmd[x] = 0;
        source += width * 4u; /* 32 bytes a cell, in units of 8 */
        cmd += COMMAND_BYTES / 2u;
    }
    *cmd = 0x8000u;
    if (cmd != end) *end = 0;
    return MVC_PAUSE_OK;
}
