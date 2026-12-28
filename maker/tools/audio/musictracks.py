#!/usr/bin/env python3
"""CD audio tracks from the music renders (lane sound, 2026-11-17).
Input: music/mNN.wav (44.1 kHz stereo 16-bit, MAME render = intro + one loop, tools/audio/render_music.py) and music.json (loop_start, period; loopfind.py).
Output: OUT/tNN.raw (raw s16le stereo, whole 2352-byte sectors) in disc order, OUT/tracks.json {"id hex": {intro, loop, looped, intro_frames, seconds...}}.
Layout: audio tracks start at track 2 (track 1 is the data track). A music id with a loop that starts at 0.5 s or later is two tracks, intro then loop; a loop that starts
earlier is one repeating track (the loop only); a one-shot is one track that plays once.
Loop wrap: the loop is cut to a whole number of sectors (at most 13 ms off the measured period) and its last 30 ms are cross-faded (equal power) with the 30 ms of audio that
precedes the loop start in the render, so the wrap from the end to the start has no step. Levels are not changed (MAME render level).
The loop points are spectral calls (loopfind.py), not sample exact: a listening check is still open.
usage: musictracks.py MUSIC_DIR MUSIC_JSON OUT_DIR [--only 02,04,15]
Tier: HOST conversion; sizes MEASURED. Nobody has listened."""
import argparse, json, math, os, sys, wave
import numpy as np

RATE = 44100
SECTOR = 588          # stereo frames per 2352-byte sector
XF = int(0.030 * RATE)


def read_wav(p):
    with wave.open(p) as w:
        assert w.getframerate() == RATE and w.getsampwidth() == 2
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, w.getnchannels())


def pad_sector(x):
    n = (-len(x)) % SECTOR
    return np.vstack([x, np.zeros((n, 2), dtype=x.dtype)]) if n else x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("music"); ap.add_argument("json"); ap.add_argument("out"); ap.add_argument("--only", default=None)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    mj = json.load(open(a.json))
    only = {int(x, 16) for x in a.only.split(",")} if a.only else None
    tracks = {}; track = 2; total = 0
    for key in sorted(mj):
        m = mj[key]; mid = m["id"]
        if only is not None and mid not in only:
            # keep numbering stable: count the tracks it would take
            looped0 = m.get("found", False) and m["loop_start_s"] >= 0.5
            tracks["%02x" % mid] = dict(intro=track if looped0 else 0, loop=track + 1 if looped0 else track, looped=bool(m.get("found", False)), intro_frames=int(m["loop_start"] / RATE * 75) if looped0 else 0, skipped=True)
            track += 2 if looped0 else 1
            continue
        x = read_wav(os.path.join(a.music, "m%02x.wav" % mid))
        if x.shape[1] == 1: x = np.repeat(x, 2, axis=1)
        found = bool(m.get("found", False))
        if found:
            ls, per = int(m["loop_start"]), int(m["period"])
            per = max(SECTOR, (per // SECTOR) * SECTOR)           # whole sectors (cut up to 13 ms)
            loop = x[ls:ls + per].astype(np.float64)
            if len(loop) < per: loop = np.vstack([loop, np.zeros((per - len(loop), 2))])
            if ls >= XF and m["loop_start_s"] >= 0.5:
                # blend the loop's tail into the audio that precedes the loop start, so the end flows into the start
                pre = x[ls - XF:ls].astype(np.float64)
                t = np.linspace(0, math.pi / 2, XF)[:, None]
                loop[-XF:] = loop[-XF:] * np.cos(t) + pre * np.sin(t)
            two = m["loop_start_s"] >= 0.5
            if two:
                intro = pad_sector(x[:ls])
                (open(os.path.join(a.out, "t%02d.raw" % track), "wb")).write(intro.astype("<i2").tobytes())
                tracks["%02x" % mid] = dict(intro=track, loop=track + 1, looped=True, intro_frames=len(intro) // SECTOR * 588 * 75 // RATE if False else int(round(len(intro) / RATE * 75)), intro_s=round(len(intro) / RATE, 2), loop_s=round(per / RATE, 2))
                total += len(intro) * 4
                track += 1
            else:
                tracks["%02x" % mid] = dict(intro=0, loop=track, looped=True, intro_frames=0, loop_s=round(per / RATE, 2))
            open(os.path.join(a.out, "t%02d.raw" % track), "wb").write(np.clip(np.round(loop), -32768, 32767).astype("<i2").tobytes())
            total += len(loop) * 4
            track += 1
        else:
            body = pad_sector(x)
            open(os.path.join(a.out, "t%02d.raw" % track), "wb").write(body.astype("<i2").tobytes())
            tracks["%02x" % mid] = dict(intro=0, loop=track, looped=False, intro_frames=0, seconds=round(len(x) / RATE, 2))
            total += len(body) * 4
            track += 1
    json.dump(tracks, open(os.path.join(a.out, "tracks.json"), "w"), indent=1)
    print("tracks 2..%d (%d audio tracks), %.1f MB, %.1f min" % (track - 1, track - 2, total / 1e6, total / 4 / RATE / 60))


if __name__ == "__main__":
    main()
