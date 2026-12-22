"""Exercise the runtime demand path with deterministic prefetch completion."""
from pathlib import Path
import subprocess
import tempfile
import unittest

STUB = """
#include <assert.h>
#include <stdint.h>
typedef uint32_t u32; typedef uint16_t u16;
#define OVL_NS_ 3
#define UNCACHED(x) (x)
#define R16(a) 0u
#define MVC_WAIT_PUMP(n) ((void)0)
#define LDG_WAIT_DONE(a,b) ((void)0)
#define FLOG(a,b) ((void)0)
#define PACE_STALL() ((void)0)
static u32 sat_ovl_res[3], ovl_pend, ovl_pend_s, sat_ovl_req, issues, drains, stale;
static struct { u32 fail; } sat_ovl;
static void sat_fatal(u32 code,u32 g) { (void)code; (void)g; assert(0); }
static void ovl_finish(u32 g,u32 v,u32 ev,u32 ticks,u32 pre) {
    (void)ev; (void)ticks;
    assert(sat_ovl_req==2 && v<OVL_NS_);
    sat_ovl_req=0;
    if(pre) ++drains;
    sat_ovl_res[v]=stale && pre ? 0xffffu : g;
}
static u32 ovl_pick(u32 g) {
    (void)g; assert(!sat_ovl_req && ovl_pend==0xffffu);
    return 2;
}
static void ovl_issue(u32 g,u32 v) {
    (void)g; assert(sat_ovl_res[v]==0xffffu);
    ++issues; sat_ovl_req=2;
}
static u32 ovl_pend_ev=21;
"""
MAIN = """
int main(void) {
    for (unsigned scenario=0; scenario<4; ++scenario) {
        issues=drains=0; stale=scenario==3;
        ovl_pend=scenario==0 ? 0xffffu : scenario==1 ? 18 : 19;
        sat_ovl_req=scenario ? 2 : 0;
        ovl_pend_s=1; sat_ovl_res[1]=0xffffu; sat_ovl_res[2]=20;
        u32 slot=ovl_load(19);
        assert(slot==(JOIN_EXPECT && scenario==2 ? 1u : 2u));
        assert(sat_ovl_res[slot]==19 && !sat_ovl_req && ovl_pend==0xffffu);
        assert(drains==(scenario!=0) && issues==!(JOIN_EXPECT && scenario==2));
    }
}
"""


class Demand(unittest.TestCase):
    def test_join(self):
        runtime = Path(__file__).with_name("rt.c").read_text()
        start = runtime.index("static void ovl_pend_drain(void)    /*")
        end = runtime.index("#ifdef OVL_NG", runtime.index("static u32 ovl_load(u32 g)", start))
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)/"overlap.c"
            src.write_text(STUB + runtime[start:end] + MAIN)
            for flag in (None, 0, 1):
                args = [] if flag is None else [f"-DMVC_OVL_JOIN={flag}"]
                exe = Path(tmp)/"test"
                subprocess.run(["gcc", "-std=c99", "-Wall", "-Wextra", "-Werror",
                                f"-DJOIN_EXPECT={flag or 0}", *args, src, "-o", exe], check=True)
                subprocess.run([exe], check=True)


if __name__ == "__main__":
    unittest.main()

