"""Build an 8x8 monochrome pause font from the platform's 5x7 glyphs."""
import re
from pathlib import Path


def pack(source):
    rows = {}
    _, start, rest = source.partition("static const Glyph glyphs[] = {")
    table, end, _ = rest.partition("};")
    if not start or not end:
        raise ValueError("missing glyph table")
    glyph = re.compile(r"""G\('(.)',\s*("[01]{5}"(?:,\s*"[01]{5}"){6})\s*\)""")
    table = table.strip()
    while table:
        match = glyph.match(table)
        if not match:
            raise ValueError(f"invalid monochrome glyph near {table[:32]!r}")
        ch, image = match.groups()
        if ch in rows or not "!" <= ch <= "_":
            raise ValueError(f"invalid character {ch!r}")
        # Blank left column, two blank right columns, blank last row.
        dots = bytes(int(bits, 2) << 2 for bits in re.findall("[01]{5}", image))
        if not any(dots):
            raise ValueError(f"empty glyph {ch!r}")
        rows[ch] = dots + bytes(1)
        table = table[match.end():].lstrip()
        if table and not table.startswith(","):
            raise ValueError("missing glyph separator")
        table = table[1:].lstrip()
    if not rows:
        raise ValueError("empty font")
    return b"".join(rows.get(chr(code), bytes(8)) for code in range(33, 96))


def header(data):
    if len(data) != 504:
        raise ValueError("invalid font length")
    lines = ["{" + ",".join(map(str, data[i:i+8])) + "}" for i in range(0, 504, 8)]
    return '#include "mono_font.h"\nstatic const MVC_pause_mono font={{\n' + ",\n".join(lines) + "\n}};\n"


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[3] / "saturn/gfx/glyphs.inc"
    print(header(pack(path.read_text(encoding="utf-8"))), end="")
