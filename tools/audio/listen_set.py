#!/usr/bin/env python3
"""Owner listening set: 5 music loops with their wrap, 5 converted clips beside the MAME originals. Writes WAVs and index.md into OUT. Host tool.
Music: the first lane's mNN.wav (MAME render, 44.1 kHz stereo) cut as the last 8 s before the end of the track, then a HARD splice to the loop start and 12 s of the loop,
which is what a CD play-range loop does on the console. Clips: slices of the MAME script render and of the MODELLED playback of the pack's 12 kHz PCM8 clips
(the Saturn driver's slot data and SCSP RAM read over Yaba's MCP; Yaba has no audio output). Nobody has listened to any of it.
usage: listen_set.py MUSIC_DIR WORK OUT"""
import json, sys, wave, pathlib
import numpy as np
mdir, work, out = map(pathlib.Path, sys.argv[1:4])
RATE = 44100
out.mkdir(parents=True, exist_ok=True)

def rd(p):
    with wave.open(str(p)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2)

def wr(p, x):
    with wave.open(str(p), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(np.asarray(x, dtype="<i2").tobytes())

mj = json.load(open(mdir / "music.json"))
picks = [("02", "title / attract theme"), ("15", "stage music (stage ids 0, 7), intro then loop"), ("16", "stage music (stage ids 2, 5, 8)"), ("1c", "stage music (stage ids 1, 4)"), ("18", "stage music (stage id 10), long intro")]
lines = ["# MvC Saturn audio listening set (audio2 lane, 2026-11-15)", "",
         "Nobody has listened to any of this yet. Please note what you hear against the questions below; short answers are fine.", "",
         "## Music loops (5)", "",
         "Each file is 20 s: the last 8 s of the rendered track, then a hard splice (no crossfade, as a CD play-range loop does) to the start of the loop, then 12 s of the loop.",
         "The splice is at 8.0 s into the file. Listen at the splice for a click, a gap, a jump in level or a beat that lands wrong.", "",
         "| File | Track | What it is | Loop point (spectral call, not sample-exact) |", "| --- | --- | --- | --- |"]
for tid, what in picks:
    m = mj[tid]; x = rd(mdir / ("m%s.wav" % tid))
    end = len(x); ls = int(m["loop_start_s"] * RATE)
    seg = np.concatenate([x[end - 8 * RATE:end], x[ls:ls + 12 * RATE]])
    wr(out / ("music_%s_wrap.wav" % tid), seg)
    lines.append("| music_%s_wrap.wav | 0x%s | %s | loop %.1f s from %.1f s; similarity %.2f |" % (tid, tid, what, m["period_s"], m["loop_start_s"], m["sim"]))
lines += ["", "Listen for: (1) the splice, (2) whether the loop feels like one piece repeating, (3) level and harshness of the arcade render itself (peak is only -9.5 dB below full scale, the disc master will add gain).", "",
          "## Clips: MAME original vs converted (5 pairs)", "",
          "Each pair is 2 s. `_mame.wav` is the arcade sound as MAME renders it. `_saturn.wav` is the same command through the pack: 12 kHz, 8-bit, the SCSP's pitch, the pack's volume trim and pan, as the Saturn driver started it.",
          "The `_saturn` file is a MODELLED mix of the driver's real slot settings and SCSP RAM (read from Yaba), not a recording from a console or emulator output.", "",
          "| Pair | Command (class:id) | What to listen for |", "| --- | --- | --- |"]
ref = rd(work / "ref_trim.wav"); cap = np.frombuffer((work / "cap.raw").read_bytes(), dtype="<i2").reshape(-1, 2)
tsv = [l.split("\t") for l in open(work / "script_sfx.tsv")]
times = [int(r[0]) for r in tsv]
fps = 59.637
# 2 s windows that start at a command and contain no other command start in the first 1.5 s: isolated sounds, one per class where possible
chosen, seen = [], set()
for n, r in enumerate(tsv):
    c, i = int(r[1]), int(r[2])
    nxt = times[n + 1] if n + 1 < len(times) else 10 ** 9
    if (nxt - times[n]) / fps < 0.9 or c in seen or (c == 0 and i < 0x3a): continue
    chosen.append((n, c, i)); seen.add(c)
for n, c, i in chosen[:5] if len(chosen) >= 5 else chosen:
    pass
if len(chosen) < 5:
    for n, r in enumerate(tsv):
        c, i = int(r[1]), int(r[2]); nxt = times[n + 1] if n + 1 < len(times) else 10 ** 9
        if (nxt - times[n]) / fps >= 0.9 and (n, c, i) not in chosen and not (c == 0 and i < 0x3a): chosen.append((n, c, i))
        if len(chosen) >= 5: break
notes = {0: "UI / global effect", 1: "character voice or special, side 1", 2: "hit / common effect, side 1", 3: "common effect, side 1", 4: "special effect, side 1", 5: "character voice or special, side 2", 6: "hit / common effect, side 2", 7: "common effect, side 2", 8: "special effect, side 2"}
for k, (n, c, i) in enumerate(chosen[:5], 1):
    t = int(times[n] / fps * RATE); s = max(0, t - 2000)
    wr(out / ("clip%d_mame.wav" % k), ref[s:s + 2 * RATE]); wr(out / ("clip%d_saturn.wav" % k), cap[s:s + 2 * RATE])
    lines.append("| clip%d | %d:%02x (%s) | tone and brightness (12 kHz drops above 6 kHz), hiss, level against the original, any echo tail missing in the Saturn copy |" % (k, c, i, notes.get(c, "")))
lines += ["", "Known differences to expect: the MAME render includes the QSound DSP (echo and stereo spread); the Saturn model has pan only. Level trims are fitted per class only for the global effects, so some clips may be louder or quieter.", "",
          "Questions: Does the 12 kHz 8-bit copy sound acceptable? Which pair is worst? Any loop that you would not want to repeat as is?"]
(out / "index.md").write_text("\n".join(lines) + "\n")
print("wrote", len(list(out.glob("*.wav"))), "wavs and index.md")
