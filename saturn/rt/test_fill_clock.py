"""Exercise the SH-2 replacement helper compiled as host C."""
import subprocess
import tempfile
import unittest
from pathlib import Path


class Clock(unittest.TestCase):
    def test_bounded_scan(self):
        runtime = Path(__file__).with_name("rt.c").read_text()
        start = runtime.index("static volatile u8 fl_recent[")
        end = runtime.index("#endif", start)
        stub = """
#include <assert.h>
typedef unsigned char u8;
typedef unsigned int u32;
#define ROMG_FILL_N 24
#define MVC_FILL_CLOCK 7
static unsigned short fl_own[24];
"""
        test = """
int main(void) {
    for (u32 limit=4; limit<=24; ++limit)
    for (u32 s=0; s<limit; ++s)
    for (u32 width=1; width<=4 && s+width<=limit; ++width)
    for (u32 full=0; full<=1; ++full)
    for (u32 hot=0; hot<=limit; ++hot) {
        u32 skip = (width==1 && full) ? (hot<7 ? hot : 7) : 0;
        for (u32 i=0; i<limit; ++i) {
            fl_recent[(s+i)%limit] = i<hot;
            fl_own[i] = (full || i+1<limit) ? i : 0xffff;
        }
        assert(fl_clock(s,width,limit)==(s+skip)%limit);
        for (u32 i=0; i<limit; ++i)
            assert(fl_recent[(s+i)%limit]==(i>=skip+width && i<hot));
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/"clock.c"
            source.write_text(stub + runtime[start:end] + test)
            binary = Path(tmp)/"clock"
            subprocess.run(["gcc", "-std=c99", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=undefined", "-fno-sanitize-recover=all",
                            source, "-o", binary], check=True)
            subprocess.run([binary], check=True)


if __name__ == "__main__":
    unittest.main()
