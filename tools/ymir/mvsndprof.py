#!/usr/bin/env python3
"""mvsndprof.py RUN [RUN ...]: lane music2 (104; MODELLED-YMIR). What the sound driver costs the slave, from an image built with -DSAT_SLAVEPROF -DSAT_SOUND (sat_gfx.c `sat_sndprof`).
FRT ticks of 128 cycles in the window of sat_sprof (from 300 vblanks after the first mode 8 picture to the dump), split by where the driver was called (inside a picture / in the slave's idle loop) and by
whether the call read the disc; ticks of the CD pause and resume around other loads; the driver's counters (mvc_audio_stats) when the run dumped them.
Printed per second of the window: frames of slave time (a frame is 477,273 master cycles). Needs --dumpsym sat_sprof:400,sat_sndprof:80[,mvc_audio_stats:200]."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvpicsprof as P

FRAME = 477273.0
STATS = "commands sfx_ok sfx_late sfx_missing sfx_stolen sfx_unknown music_started controls frames cd_sent cd_status last_command late_frames_sum late_frames_max reads bytes_read cache_wait queue_full match_clips match_bytes match_load_frames match_planned_bytes cache_loads cd_resumes cd_pauses cd_pause_timeouts music_dropped preempts steps w16 play_frames gap_frames gaps gap_max".split()


def one(run):
    h = P.symwords(run, "sat_sprof"); s = P.symwords(run, "sat_sndprof")
    if not h or not s: print(run, "no sat_sprof or sat_sndprof"); return None
    wv = max(1, h[3] - h[2]); sec = wv / 60.0; npic = h[1]
    r = {"run": os.path.basename(run.rstrip("/\\")), "win_vb": wv, "pics": npic}
    names = ["in picture", "idle loop"]
    out = []
    for i in (0, 1):
        b = 4 * i
        calls, ticks, dcalls, dticks = s[b], s[b + 1], s[8 + b], s[9 + b]
        out.append((names[i], calls, ticks * 128.0 / FRAME / sec, dcalls, dticks * 128.0 / FRAME / sec, dticks * 128.0 / max(1, dcalls) / FRAME))
        r[names[i]] = out[-1]
    print("%s: window %d vblanks (%.1f s), %d pictures" % (r["run"], wv, sec, npic))
    print("  %-11s %8s %12s %10s %14s %16s" % ("where", "calls", "frames/s", "disc steps", "step frames/s", "frames a step"))
    for o in out: print("  %-11s %8d %12.3f %10d %14.3f %16.2f" % o)
    r["pause"] = s[16] * 128.0 / FRAME / sec
    print("  CD pause/resume around other loads: %d calls, %.3f frames/s" % (s[17], r["pause"]))
    st = P.symwords(run, "mvc_audio_stats")
    if st:
        d = dict(zip(STATS, st)); r["stats"] = d
        print("  driver (whole run): " + ", ".join("%s %d" % (k, d[k]) for k in ("commands", "sfx_ok", "sfx_late", "sfx_missing", "reads", "bytes_read", "cache_loads", "steps", "preempts", "match_load_frames")))
    return r


if __name__ == "__main__":
    for a in sys.argv[1:]: one(a)
