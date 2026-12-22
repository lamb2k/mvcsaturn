"""Emit a host-only fixture using the live unoptimized Scroll 3 path."""
from pathlib import Path
import sys


def fixture(gfx):
    src = (gfx / "sat_gfx.c").read_text()
    bg = (gfx / "sat_bgcells.h").read_text()
    layer, = (line for line in src.splitlines() if "} SpLayer;" in line)
    read, = (line for line in src.splitlines() if "inline u32 b16(" in line)
    first = src.index("static u32 sp_char_addr")
    name = src.index("static u32 sp_name(", first)
    last = src.index("#ifdef SAT_BGDIRTY", name)
    cell = bg[bg.index("static void bg_cell_write"):bg.index("/* before the three layers")]
    return """
#include "gfx_dbg.h"
typedef unsigned int u32;
typedef int s32;
typedef unsigned char u8;
static const u8 *sp_pk;
static u32 sp_stage, sat_gfx_smx[1024], count, output[8];
SatGfxDbg sat_gfxdbg;
static void store(u32 a,u32 v) {
    assert(count < 4);
    output[2*count]=a;
    output[2*count+1]=v;
    ++count;
}
#define BG_STORE_NAME(a,v) store((a),(v))
#define MVC_SCROLL_QUADS 1
""" + layer + "\n" + read + "\n" + src[first:name] + """
/* Include the quad path's missing-code logger above. Compile the
 * reference lookup and cell writer below with their own legacy logger. */
#undef MVC_SCROLL_QUADS
#define MVC_SCROLL_QUADS 0
""" + src[name:last] + cell + '\n#include "scroll_quads.h"\n'


if __name__ == "__main__":
    gfx = Path(__file__).resolve().parents[2] / "saturn/gfx"
    with Path(sys.argv[1]).open("x", encoding="ascii") as out:
        out.write(fixture(gfx))
