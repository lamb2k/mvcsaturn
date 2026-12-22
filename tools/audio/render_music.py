#!/usr/bin/env python3
"""Render QSound music tracks from MAME (EMULATOR/MAME tier, nobody has listened) and find each loop.

Method: inject.lua parks the 68000 after boot and sends "stop music" (class 0xff, id 5) then "play music" (class 0,
id N) straight into the QSound shared RAM, so the real Z80 sequencer and QSound DSP produce the audio; MAME writes it
with -wavwrite at 44.1 kHz. Each id gets its own slot. The loop is then found by sample comparison: cross-correlate a
probe window against the later signal for the period P, then walk back to the earliest start L0 where
x[t] == x[t+P] (within a small error). Output WAV = intro + one loop (L0+P samples); the 1.5 loop render is kept
in the scratch folder until the check passes, then deleted.

usage: render_music.py --ids 1,2,3 --out WORKDIR/music [--slot 240] [--par 3]
env:   MAME_EXE, CPS2SAT_ROMPATH (as tools/fit/mame.sh). Writes <out>/mNN.wav and <out>/music.json (merge on rerun).
"""
import argparse, json, os, subprocess, sys, wave, shutil, concurrent.futures as cf
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from loopfind import find_loop

FPS = 59.63          # MAME frames per second of mvscur1 (700 frames = 11.738 s)
RATE = 44100

def run_mame(work, ids, slot, mame, roms, lua):
    os.makedirs(work, exist_ok=True)
    msgs, starts = [], {}
    f0 = 620
    sf = int(slot * FPS)
    for k, i in enumerate(ids):
        f = f0 + k * sf
        msgs.append(f"{f} ff 5")
        msgs.append(f"{f + 180} 0 {i:x}")
        starts[i] = f + 180
    mp = os.path.join(work, "msgs.txt")
    open(mp, "w").write("\n".join(msgs) + "\n")
    last = f0 + len(ids) * sf + 60
    for d in ("nv", "cfg", "snap"):
        os.makedirs(os.path.join(work, d), exist_ok=True)
    env = dict(os.environ, INJ_MSGS=mp, INJ_LAST=str(last), INJ_LOG=os.path.join(work, "log.txt"))
    wav = os.path.join(work, "all.wav")
    cmd = [mame, "mvscur1", "-rompath", roms, "-video", "none", "-sound", "none", "-nothrottle", "-skip_gameinfo",
           "-autoboot_delay", "0", "-samplerate", str(RATE), "-seconds_to_run", "4000",
           "-nvram_directory", os.path.join(work, "nv"), "-cfg_directory", os.path.join(work, "cfg"),
           "-snapshot_directory", os.path.join(work, "snap"), "-wavwrite", wav, "-autoboot_script", lua]
    subprocess.run(cmd, env=env, cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3000, check=True)
    times = {}
    for l in open(os.path.join(work, "log.txt")):
        p = l.split()
        if len(p) >= 6 and p[1] == "send" and p[2] == "0":
            times[int(p[3], 16)] = float(p[5])
    return wav, times

def load(path):
    with wave.open(path) as w:
        assert w.getframerate() == RATE and w.getsampwidth() == 2, (w.getframerate(), w.getsampwidth())
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, w.getnchannels())

def crossfade_wrap(y, L0, xf=1323):
    """Make the wrap from the last sample to y[L0] continuous: blend the last xf samples with the material that
    precedes the loop start (the same musical moment one cycle earlier). 30 ms equal-power."""
    if L0 < xf or len(y) < 2 * xf: return y
    y = y.astype(np.float32).copy()
    t = np.linspace(0, np.pi / 2, xf, dtype=np.float32)[:, None]
    y[-xf:] = y[-xf:] * np.cos(t) + y[L0 - xf:L0] * np.sin(t)
    return np.clip(y, -32768, 32767).astype(np.int16)

def save_wav(path, y):
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(np.ascontiguousarray(y).tobytes())

def process(work, ids, slot, times, wav, out, raw):
    a = load(wav)
    for i in ids:
        t0 = times[i]
        save_wav(os.path.join(raw, f"m{i:02x}.wav"), a[int(t0 * RATE):int((t0 + slot - 3.5) * RATE)])
    return analyse(ids, out, raw)

def analyse(ids, out, raw):
    res = {}
    for k, i in enumerate(ids):
        x = load(os.path.join(raw, f"m{i:02x}.wav"))
        # trim leading silence to the first audible sample
        nz = np.nonzero(np.abs(x.astype(np.int32)).max(axis=1) > 8)[0]
        lead = int(nz[0]) if len(nz) else 0
        x = x[lead:]
        info = {"id": i, "lead_silence_s": round(lead / RATE, 3), "rendered_s": round(len(x) / RATE, 2),
                "peak": int(np.abs(x).max()) if len(x) else 0}
        lp = find_loop(x) if len(x) > 20 * RATE else None
        # decay-to-silence (one-shot): tail silent
        if len(x):
            tail = np.abs(x[-RATE * 3:].astype(np.int32)).max()
            info["ends_silent"] = bool(tail < 16)
        if lp and lp.get("found"):
            n = lp["loop_start"] + lp["period"]
            y = crossfade_wrap(x[:n], lp["loop_start"])
            info.update(lp)
            info["track_s"] = round(n / RATE, 3)
        else:
            if info.get("ends_silent"):
                nzs = np.nonzero(np.abs(x.astype(np.int32)).max(axis=1) > 16)[0]
                y = x[:int(nzs[-1]) + RATE // 4]
                info["oneshot"] = True; info["track_s"] = round(len(y) / RATE, 3)
            else:
                y = x
                info["loop_found"] = False; info["track_s"] = round(len(y) / RATE, 3)
            if lp: info.update(lp)
        save_wav(os.path.join(out, f"m{i:02x}.wav"), y)
        res[f"{i:02x}"] = info
    return res

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--slot", type=float, default=240); ap.add_argument("--par", type=int, default=3)
    ap.add_argument("--per-run", type=int, default=8); ap.add_argument("--raw", required=True, help="folder for the untrimmed renders (scratch)")
    ap.add_argument("--from-raw", action="store_true", help="skip MAME, analyse the renders already in --raw")
    a = ap.parse_args()
    ids = [int(t, 16) if t.startswith("0x") else int(t) for t in a.ids.split(",")]
    mame = os.environ["MAME_EXE"]; roms = os.environ["CPS2SAT_ROMPATH"]
    lua = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inject.lua")
    os.makedirs(a.out, exist_ok=True)
    scratch = os.path.join(os.path.dirname(a.out.rstrip("/\\")), "scratch")
    os.makedirs(a.raw, exist_ok=True)
    chunks = [ids[i:i + a.per_run] for i in range(0, len(ids), a.per_run)]
    def job(ci):
        ch = chunks[ci]; w = os.path.join(scratch, f"r{ci}")
        wav, times = run_mame(w, ch, a.slot, mame, roms, lua)
        r = process(w, ch, a.slot, times, wav, a.out, a.raw)
        shutil.rmtree(w, ignore_errors=True)
        return r
    allr = {}
    jp = os.path.join(a.out, "music.json")
    if os.path.exists(jp): allr = json.load(open(jp))
    if a.from_raw:
        allr.update(analyse(ids, a.out, a.raw))
        chunks = []
    with cf.ThreadPoolExecutor(a.par) as ex:
        for r in ex.map(job, range(len(chunks))):
            allr.update(r)
    json.dump(allr, open(jp, "w"), indent=1, sort_keys=True)
    print(json.dumps({k: (v.get("track_s"), v.get("loop_start_s"), v.get("period_s")) for k, v in sorted(allr.items())}))

if __name__ == "__main__":
    main()
