#!/usr/bin/env python3
"""Per-match SCSP sample-RAM demand from the command sweeps (sweep.lua): merged byte ranges of every segment a SFX/voice
command can key on, for each of the 15 b2 match setups, at 24 kHz PCM8 (arcade), 12 kHz PCM8 and 12 kHz PCM16.
Also the observed-in-play subset (segments keyed from SFX messages in the fight windows of the c_b2 runs).
usage: sizes.py SW_G_TXT SW_C_DIR_PREFIX OUT.json   (e.g. runs/sw_g/sw.txt runs/sw_c out.json)
Tier: MAME (Z80 register taps); sizes MODELLED (12 kHz = half the arcade bytes, no ADPCM)."""
import sys, os, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cmdmap

def merge(ranges):
    out = []
    for b, s, e in sorted(ranges):
        a, z = (b << 16) + s, (b << 16) + e
        if out and a <= out[-1][1]: out[-1][1] = max(out[-1][1], z)
        else: out.append([a, z])
    return out

def total(r): return sum(z - a for a, z in r)

def main():
    swg, pref, outp = sys.argv[1:4]
    tg = cmdmap.table(swg)
    shared = [(k[2], k[3], k[5]) for (c, i), ks in tg.items() if c == 0 and i >= 0x3a for k in ks]
    music_instr = [(k[2], k[3], k[5]) for (c, i), ks in tg.items() if c == 0 and 1 <= i < 0x3a for k in ks]
    res = {"shared_sfx_bytes_24k": total(merge(shared)), "shared_sfx_segments": len(set(shared)),
           "music_instrument_bytes_24k_NOT_NEEDED_with_cd_audio": total(merge(music_instr)), "matches": {}}
    for n in range(15):
        t = cmdmap.table(f"{pref}{n}/sw.txt")
        per_class = {}
        allr = list(shared)
        for c in range(1, 8):
            sc = [(k[2], k[3], k[5]) for (cc, i), ks in t.items() if cc == c for k in ks]
            per_class[c] = total(merge(sc)); allr += sc
        m = total(merge(allr))
        res["matches"][n] = {"reachable_24k_bytes": m, "pcm8_12k": m // 2, "pcm16_12k": m, "per_class_24k": per_class,
                             "classes_with_sound": sum(1 for v in per_class.values() if v)}
    json.dump(res, open(outp, "w"), indent=1)
    v = [r["pcm8_12k"] for r in res["matches"].values()]
    print("shared sfx 24k", res["shared_sfx_bytes_24k"], "music instr 24k", res["music_instrument_bytes_24k_NOT_NEEDED_with_cd_audio"])
    print("12k PCM8 reachable per match: min %d med %d max %d" % (min(v), sorted(v)[7], max(v)))

if __name__ == "__main__":
    main()

def observed(run, fight_from=3000):
    """segments keyed from SFX/voice messages during the fight window of a game-driven run (lower bound of demand)"""
    import bisect, scparse
    cm = scparse.commands(scparse.load_sc(os.path.join(run, "sc.txt")))
    sfx = sorted(f for f, c, s in cm if f > 300 and (1 <= (s.get(0, 0) & 0xff) <= 7 or ((s.get(0, 0) & 0xff) == 0 and c >= 0x3a)))
    seg = []
    for (f, ch, bank, start, loop, end, pitch) in scparse.load_qs(os.path.join(run, "qs.txt")):
        i = bisect.bisect_right(sfx, f) - 1
        if f >= fight_from and i >= 0 and f - sfx[i] <= 4: seg.append((bank, start, end))
    return total(merge(seg)), len(set(seg))

if __name__ == "__main__" and len(sys.argv) > 4:
    o = {}
    for n in range(15):
        b, c = observed(f"{sys.argv[4]}{n}")
        o[n] = {"observed_24k_bytes": b, "pcm8_12k": b // 2, "segments": c}
    outp = sys.argv[3]; d = json.load(open(outp))
    for n in o: d["matches"][str(n)].update(o[n])
    d["observed_note"] = "SFX/voice key-ons in the fight window (frame >= 3000) of the 1,900-frame mash runs; a lower bound"
    json.dump(d, open(outp, "w"), indent=1)
    v = sorted(x["pcm8_12k"] for x in o.values())
    print("observed 12k PCM8 per match: min %d med %d max %d" % (v[0], v[7], v[-1]))
