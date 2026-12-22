#!/usr/bin/env python3
"""Level-match converted SCSP clips against MAME output (kit/tools/audio_compare.py metrics).

For each global command id: MAME renders the command alone (inject.lua, 68000 parked), the converter output for the
command's key-on segments is played back the way the SCSP would (12 kHz PCM8, pitch from the QSound rate register,
linear interpolation, summed, mono -> both channels) at the logged key-on offsets, and the two are compared.
Labels: reference = MAME (EMULATOR); cap = MODELLED playback of converter output, not the Saturn. Nobody has listened.
usage: compare_clip.py --rom qsound.bin --sw sw.txt --ids 57,4d,44 --work DIR [--hz-per-pitch ...]
"""
import argparse, os, sys, json, importlib.util
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render_music as RM, cmdmap, sample_convert as SC
spec = importlib.util.spec_from_file_location("audio_compare", os.path.join(HERE, "..", "..", "kit", "tools", "audio_compare.py"))
AC = importlib.util.module_from_spec(spec); spec.loader.exec_module(AC)
RATE = 44100

def synth(rom, keys, f0, native_div, bits=8, dur=3.0):
    out = np.zeros(int(dur * RATE), np.float32)
    for (f, ch, bank, start, loop, end, pitch, vol) in keys:
        seg = SC.rom_segment(rom, bank, start, end)
        y, _ = SC.to_12k(seg)
        y = np.clip(np.round(y), -128, 127) if bits == 8 else y
        # QSound step per output sample at 24038 Hz = pitch / native_div  -> in stored (12019 Hz) samples per 44.1k output sample:
        step = (pitch / native_div) * (SC.QS_RATE / RATE) / 2.0
        n = int(len(y) / step)
        pos = np.arange(n) * step
        i = pos.astype(int); fr = pos - i
        yi = y[np.minimum(i, len(y) - 1)] * (1 - fr) + y[np.minimum(i + 1, len(y) - 1)] * fr
        t0 = int((f - f0) / RM.FPS * RATE)
        m = min(len(yi), len(out) - t0)
        if m > 0: out[t0:t0 + m] += yi[:m] * 256 * (vol or 0x1000) / 0x4000   # gain: see AUDIO.md, fitted below
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True); ap.add_argument("--sw", required=True)
    ap.add_argument("--ids", required=True); ap.add_argument("--work", required=True)
    ap.add_argument("--native-div", type=float, default=4096.0)
    a = ap.parse_args()
    ids = [int(t, 16) for t in a.ids.split(",")]
    rom = np.fromfile(a.rom, dtype=np.uint8)
    msgs, keys = cmdmap.parse(a.sw)
    wav, times = RM.run_mame(a.work, ids, 4.0, os.environ["MAME_EXE"], os.environ["CPS2SAT_ROMPATH"],
                             os.path.join(HERE, "inject.lua"))
    allw = RM.load(wav)
    res = {}
    for i in ids:
        f = [m[0] for m in msgs if m[1] == 0 and m[2] == i][0]
        ks = [k for k in keys if f <= k[0] < f + 30]
        t0 = times[i]
        ref = allw[int(t0 * RATE):int((t0 + 3.0) * RATE)].astype(np.float32)
        cap1 = synth(rom, ks, f, a.native_div)
        cap = np.stack([cap1, cap1], axis=1)
        r = AC.compare(ref, cap)
        r["ref_rms"] = int(np.sqrt((ref ** 2).mean())); r["cap_rms"] = int(np.sqrt((cap ** 2).mean()))
        r["keyons"] = len(ks); r["tier"] = "ref MAME, cap MODELLED"
        res[f"{i:02x}"] = r
        print(f"{i:02x}", r)
    json.dump(res, open(os.path.join(a.work, "compare.json"), "w"), indent=1)

if __name__ == "__main__":
    main()
