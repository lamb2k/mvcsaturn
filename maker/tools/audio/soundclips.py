#!/usr/bin/env python3
"""Clip library for the MvC Saturn sound pack (lane sound, 2026-11-17): every QSound segment the sound table can start, as SCSP PCM8 at a per-clip rate.

Why not "24 kHz to 12 kHz" as the first lane did: the QSound pitch register of almost every effect is 0x800 (678 of 736 voices; 0x1000 = 24,038 Hz), so
the ROM samples are played at 12,019 Hz already. Decimating them again to 12 kHz (the earlier plan) cuts them at 2.7 kHz and plays them at 6 kHz, and
93% of the bytes carry more than 1% of their energy above that. The native rate keeps everything and costs twice the earlier size estimates.
Rate choice per clip (the kit's rule): the lowest stored rate of {12019, 8013, 6010} Hz at which at most BOUND of the clip's spectral energy lies above
0.9 x the new Nyquist; a voice with native rate above 12,019 Hz (pitch 0x1000) is stored at 12,019 at most. Level is kept (no normalising).
Output: clips.bin (all clips, PCM8 signed, 2-byte aligned), clips.json (list: id, bank, start, end, loop_len, native_hz, rate_hz, offset, samples, loop_start,
energy_above).
usage: soundclips.py TABLE.json QSOUND.BIN OUT_PREFIX [--bound 0.01]
Tier: HOST conversion. Sizes are MEASURED file sizes. Nobody has listened."""
import argparse, json, sys
import numpy as np

QS_HZ = 24038.46
RATES = (12019.23, 8012.82, 6009.62)
TAPS = 16        # sinc half width in output-rate zero crossings


def native_hz(pitch):
    return QS_HZ * (pitch or 4096) / 4096.0


def band_energy(x, rate, cut_hz):
    if len(x) < 32: return 0.0
    X = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    f = np.fft.rfftfreq(len(x), 1.0 / rate)
    return float(X[f > cut_hz].sum() / (X.sum() + 1e-9))


def resample(x, src_hz, dst_hz):
    """windowed-sinc resample of a float array src_hz -> dst_hz with the lowpass at 0.9 x min(Nyquists); edge samples held"""
    if abs(src_hz - dst_hz) < 1e-6: return x.copy()
    ratio = dst_hz / src_hz
    n_out = max(1, int(len(x) * ratio))
    fc = 0.9 * min(1.0, ratio) / 2          # cycles per input sample
    half = int(np.ceil(TAPS / (2 * fc))) if fc > 0 else TAPS
    half = min(half, 256)
    pad = np.r_[np.full(half, x[0]), x, np.full(half + 2, x[-1])]
    out = np.empty(n_out, dtype=np.float64)
    step = 1.0 / ratio
    CH = 4096
    for a in range(0, n_out, CH):
        j = np.arange(a, min(n_out, a + CH))
        t = j * step
        i0 = np.floor(t).astype(np.int64)
        k = np.arange(-half + 1, half + 1)
        idx = i0[:, None] + k[None, :] + half
        d = (t[:, None] - (i0[:, None] + k[None, :]))
        w = np.sinc(2 * fc * d) * 2 * fc * (0.5 + 0.5 * np.cos(np.pi * d / half))
        w = w * (np.abs(d) < half)
        out[j - a + a] = (pad[idx] * w).sum(axis=1) / w.sum(axis=1)
    return out


def pick_rate(x, nat, bound):
    cap = min(nat, RATES[0])
    best = None
    for r in RATES:
        if r > cap + 1: continue
        e = band_energy(x, nat, 0.9 * r / 2)
        if e <= bound: best = (r, e)       # keep going down while it still satisfies
        elif best is None and r == RATES[0]: best = (r, e)   # nothing satisfies: top rate
    if best is None: best = (cap, band_energy(x, nat, 0.9 * cap / 2))
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("table"); ap.add_argument("rom"); ap.add_argument("out")
    ap.add_argument("--bound", type=float, default=0.01)
    ap.add_argument("--fixed", type=float, default=0, help="force one stored rate (Hz) for all clips, e.g. 12019.23")
    a = ap.parse_args()
    t = json.load(open(a.table))
    rom = np.fromfile(a.rom, dtype=np.int8)
    segs = {}
    for k, v in sorted(t.items()):
        for s in v:
            key = (s["bank"], s["start"], s["end"])
            e = segs.setdefault(key, dict(loop=0, pitches={}))
            e["loop"] = max(e["loop"], s["loop"])
            e["pitches"][s["pitch"]] = e["pitches"].get(s["pitch"], 0) + 1
    blob = bytearray(); idx = []
    for cid, ((bank, start, end), e) in enumerate(sorted(segs.items())):
        x = rom[(bank << 16) + start:(bank << 16) + end].astype(np.float64)
        base_pitch = max(e["pitches"], key=lambda p: e["pitches"][p])
        nat = native_hz(base_pitch)
        if a.fixed: r, en = a.fixed, band_energy(x, nat, 0.9 * min(a.fixed, nat) / 2)
        else: r, en = pick_rate(x, nat, a.bound)
        r = min(r, nat) if not a.fixed else r
        y = resample(x, nat, r) if len(x) >= 2 else x
        q = np.clip(np.round(y), -128, 127).astype(np.int8).tobytes()
        while len(blob) % 2: blob.append(0)
        loop_len = e["loop"]
        ls = max(0, int(round((len(x) - loop_len) * r / nat))) if loop_len > 256 else 0
        idx.append(dict(id=cid, bank=bank, start=start, end=end, loop_len=loop_len, base_pitch=base_pitch, native_hz=round(nat, 2), rate_hz=round(r, 2),
                        offset=len(blob), samples=len(q), loop_start=ls, looped=loop_len > 256, energy_above=round(en, 5)))
        blob += q
    open(a.out + ".bin", "wb").write(bytes(blob))
    json.dump(idx, open(a.out + ".json", "w"))
    n = {}
    for c in idx: n[c["rate_hz"]] = n.get(c["rate_hz"], 0) + c["samples"]
    print(len(idx), "clips,", len(blob), "bytes; bytes by rate", {str(k): v for k, v in sorted(n.items())})


if __name__ == "__main__":
    main()
