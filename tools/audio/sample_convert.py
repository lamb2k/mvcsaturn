#!/usr/bin/env python3
"""QSound sample segments -> SCSP-format PCM (12 kHz; 8-bit or 16-bit signed, big-endian as the SCSP reads).

Choice and why: the SCSP has 8-bit and 16-bit linear PCM only (no ADPCM; YMF292 sample formats are PCM8/PCM16, and
the 68000 sound CPU would have to decode a 4-bit codec in software at the cost of sound CPU time and RAM for the
decoder). The QSound ROM is already 8-bit signed, so PCM8 loses no depth; the only loss is bandwidth: 24038 Hz -> 12019 Hz
halves the data and cuts everything above 6 kHz. PCM16 keeps the filter headroom (no 8-bit requantisation after the
lowpass) at twice the bytes; option --bits 16 exists for the few clips where it is audible. Pitch: the SCSP plays a
sample at 44100 * 2^OCT * (1 + FNS/1024) Hz, so 12019 Hz is OCT -2 with FNS ~ 93; per-clip pitch from the QSound
rate register (0x1000 = 24038 Hz native) scales that.

Host tool, no game bytes in git. Input: qsound.bin (8 MB dump, tools/audio/dumpqs.lua), a segments JSON.
Tier: converter output is MODELLED; sound level checked against MAME in compare_clip.py (EMULATOR/MAME tier).
"""
import argparse, json, os, sys, struct
import numpy as np

QS_RATE = 24038.46     # 60 MHz / 2 / 1248
OUT_RATE = QS_RATE / 2  # 12019.23 Hz

def rom_segment(rom, bank, start, end):
    base = (bank & 0x7fff) << 16
    a, b = base + start, base + end
    return rom[a:b].view(np.int8)

def halfband_lowpass(n_taps=63, cutoff=0.9):
    """Kaiser-windowed sinc lowpass at cutoff * (output Nyquist), designed at the input rate"""
    k = np.arange(n_taps) - (n_taps - 1) / 2
    fc = cutoff * 0.25                      # cycles/sample at the input rate; 0.25 = output Nyquist
    h = np.sinc(2 * fc * k) * 2 * fc * np.kaiser(n_taps, 8.0)
    return h / h.sum()

H = halfband_lowpass()

def to_12k(seg, loop_len=0):
    """int8 samples at 24 kHz -> float at 12 kHz (lowpass then decimate by 2). Loop length is halved."""
    x = seg.astype(np.float32)
    pad = len(H) // 2
    xp = np.r_[np.full(pad, x[0]), x, np.full(pad, x[-1])]
    y = np.convolve(xp, H, mode="valid")[::2]
    return y, loop_len // 2

def quantise(y, bits):
    if bits == 16:
        return np.clip(np.round(y * 256), -32768, 32767).astype(">i2").tobytes()
    return np.clip(np.round(y), -128, 127).astype(np.int8).tobytes()

def convert(rom, segs, bits=8, align=2):
    """segs: list of dicts {bank,start,end,loop,pitch}. Returns (blob, index). Identical segments are stored once."""
    blob = bytearray(); index = []; seen = {}
    for s in segs:
        key = (s["bank"], s["start"], s["end"], s.get("loop", 0))
        if key in seen:
            index.append(dict(s, **seen[key], shared_with_earlier=True)); continue
        seg = rom_segment(rom, s["bank"], s["start"], s["end"])
        if len(seg) < 2:
            index.append(dict(s, error="empty")); continue
        y, ll = to_12k(seg, s.get("loop", 0))
        q = quantise(y, bits)
        while len(blob) % (align * (bits // 8)): blob.append(0)
        ent = {"offset": len(blob), "samples": len(y), "bytes": len(q), "loop_samples": ll}
        blob += q
        seen[key] = ent
        index.append(dict(s, **ent))
    return bytes(blob), index

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True); ap.add_argument("--segs", required=True, help="JSON list of segments")
    ap.add_argument("--out", required=True, help="output prefix"); ap.add_argument("--bits", type=int, default=8, choices=(8, 16))
    a = ap.parse_args()
    rom = np.fromfile(a.rom, dtype=np.uint8)
    segs = json.load(open(a.segs))
    blob, idx = convert(rom, segs, a.bits)
    open(a.out + ".pcm", "wb").write(blob)
    json.dump({"rate_hz": OUT_RATE, "bits": a.bits, "bytes": len(blob), "segments": idx}, open(a.out + ".json", "w"), indent=1)
    print(len(blob), "bytes,", len(idx), "segments")

if __name__ == "__main__":
    main()
