#!/usr/bin/env python3
"""music_stream.py: lane music2 (104), the fight music as streamed PCM8 mono for the SCSP ring (saturn/audio/mvc_audio.c, MVC_AUDIO_STREAM).

Reads the renders of the arcade's stage music (tools/audio/render_music.py: mNN.wav, 44.1 kHz stereo 16 bit, loop points in music.json) and writes one
MUSxx.BIN per track (xx = the game's music id in hex, upper case) for the disc:
  sector 0 (2048 bytes, big endian words): 'MUS1', rate Hz, SCSP pitch word, total samples, loop start sample, end sample (= loop start + loop length), music id, then zero.
  sector 1 on: signed 8 bit mono samples. Sample 0 is the first byte of sector 1; the loop start is a multiple of 2048 samples (the file begins with a short silence so that it is), so a refill that wraps
  at the end of the loop continues at a sector. The file is padded to whole sectors with the looped signal (so a read past the end is still music).
The tracks are game derived: the output is never committed.

usage: music_stream.py [--music DIR] [--out DIR] [--rate 16000] [--ids 15,16,18,19,1a,1b,1c] [--peak 0.9]
Resampling: windowed sinc (Kaiser) low pass at 0.45 of the new rate, rational ratio (rate / 44100), the loop region is extended on both sides by the loop itself so that the loop point has no filter edge.
8 bit: TPDF dither at 1 LSB, peak of the whole track normalised to --peak."""
import sys, os, json, wave, argparse
import numpy as np

SECTOR = 2048


def gcd(a, b):
    while b: a, b = b, a % b
    return a


def lowpass_resample(x, up, down, cutoff):
    """frequency domain rational resample by up/down (x is padded with its last samples to a multiple of down). The new Nyquist is taper-limited: a raised cosine from 0.80 to 0.95 of it."""
    n = len(x)
    n += (-n) % down
    x = np.concatenate([x, np.full(n - len(x), x[-1])])
    m = n // down * up
    X = np.fft.rfft(x)
    k = min(len(X), m // 2 + 1)
    Y = np.zeros(m // 2 + 1, dtype=complex)
    Y[:k] = X[:k]
    f = np.arange(m // 2 + 1) / float(m // 2)               # 1.0 = the new Nyquist
    t = np.clip((f - 0.80) / 0.15, 0.0, 1.0)
    Y *= 0.5 * (1.0 + np.cos(np.pi * t))
    return np.fft.irfft(Y, m) * (m / float(n))


def pitch_word(rate):
    """SCSP pitch word (OCT signed 4 bits << 11 | FNS 10 bits) for a clip of `rate` Hz at the 44.1 kHz base: hz = 44100 * (1024 + FNS) / 1024 * 2^OCT."""
    for oct_ in range(-8, 8):
        fns = (rate / (44100.0 * 2.0 ** oct_) - 1.0) * 1024.0
        if 0 <= fns < 1024:
            return ((oct_ & 0xf) << 11) | int(round(fns))
    raise SystemExit("no pitch word for %d Hz" % rate)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--music", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rate", type=int, default=16000)
    ap.add_argument("--ids", default="15,16,18,19,1a,1b,1c")
    ap.add_argument("--peak", type=float, default=0.9)
    a = ap.parse_args()
    meta = json.load(open(os.path.join(a.music, "music.json")))
    os.makedirs(a.out, exist_ok=True)
    rate = a.rate
    rng = np.random.default_rng(1)
    tot = 0
    for hid in a.ids.split(","):
        key = "%02x" % int(hid, 16)
        info = meta[key]
        w = wave.open(os.path.join(a.music, "m%s.wav" % key))
        nf = w.getnframes(); sr = w.getframerate(); ch = w.getnchannels()
        raw = np.frombuffer(w.readframes(nf), dtype="<i2").astype(np.float64).reshape(-1, ch)
        x = raw.mean(axis=1)
        ls, per = int(info["loop_start"]), int(info["period"])
        x = x[:ls + per]
        g = gcd(rate, 44100); up, down = rate // g, 44100 // g
        loop = x[ls:]
        ext = 8192
        lead = np.tile(loop, (ext // len(loop)) + 2)[-ext:]       # what plays before sample 0 would be the end of the loop: filter context only
        tail = np.tile(loop, (ext // len(loop)) + 2)[:ext]
        xx = np.concatenate([lead, x, tail])
        # low pass: cutoff 0.45 of the lower of the two rates, in units of the up-sampled rate
        cutoff = 0.45 * min(rate, 44100) / (44100.0 * up)
        y = lowpass_resample(xx, up, down, cutoff * 1.0)
        # position of sample 0 of x in y: ext * up / down
        o = int(round(ext * up / float(down)))
        ls16 = int(round(ls * up / float(down)))
        per16 = int(round(per * up / float(down)))
        body = y[o:o + ls16 + per16]
        # pad the front so that the loop start lands on a sector boundary
        pad = (-ls16) % SECTOR
        sig = np.concatenate([np.zeros(pad), body])
        loop_start = ls16 + pad
        end = loop_start + per16
        # the file is padded to whole sectors with the looped signal
        total = ((end + SECTOR - 1) // SECTOR) * SECTOR
        if total > end:
            extra = np.tile(sig[loop_start:end], 2)[:total - end]
            sig = np.concatenate([sig, extra])
        m = np.max(np.abs(sig[:total])) or 1.0
        s = sig[:total] / m * a.peak * 127.0
        s = s + rng.random(len(s)) - rng.random(len(s))      # TPDF dither
        q = np.clip(np.round(s), -127, 127).astype(np.int8)
        hdr = bytearray(SECTOR)
        for i, v in enumerate([0x4d555331, rate, pitch_word(rate), total, loop_start, end, int(hid, 16)]):
            hdr[i * 4:i * 4 + 4] = int(v).to_bytes(4, "big")
        name = os.path.join(a.out, "MUS%s.BIN" % key.upper())
        with open(name, "wb") as f:
            f.write(bytes(hdr)); f.write(q.tobytes())
        tot += SECTOR + total
        print("%s: %.1f s (intro %.1f s, loop %.1f s), pad %d, loop start %d, end %d, %d sectors, pitch %04x" % (os.path.basename(name), total / float(rate), loop_start / float(rate), per16 / float(rate), pad, loop_start, end, 1 + total // SECTOR, pitch_word(rate)))
    print("total %d bytes (%.1f MB)" % (tot, tot / 1e6))


if __name__ == "__main__":
    main()
