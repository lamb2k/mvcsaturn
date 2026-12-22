#!/usr/bin/env python3
"""Static decode of the QSound sample directory in the Z80 program (audio3 lane). usage: z80samples.py z80prog.bin [--check qs_or_sw.txt]...
The Z80 sample setup routine (0x1350..0x1447) reads an 8-byte entry at ROM 0x5000 + sample_id*8 (0x5000 = the word at 0x3b02):
  [0] bank (written to the QSound bank register, 0x8000|bank), [1..2] start, [3..4] loop point, [5..6] end, [7] unused here.
The sample id comes from the sound program (an instrument table chosen by sound-program opcode 0x1f from the pointer table at 0x3b04).
No Z80 RAM variable is involved, so a command's voice bank is a function of (class, id) only. Input: the Z80 program image (0x0000..0x7fff,
dumped from MAME, never committed). With --check, every key-on of a register log must be an entry of this directory (tests the bank pairing).
Host tool. Tier: MAME (ROM image) / static."""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def directory(img):
    base = struct.unpack_from("<H", img, 0x3b02)[0]
    out = {}
    for sid in range(0, (0x8000 - base) // 8):
        e = img[base + sid * 8: base + sid * 8 + 8]
        if len(e) < 8 or e == bytes(8): continue
        out[sid] = (e[0] & 0x7f, e[1] | e[2] << 8, e[3] | e[4] << 8, e[5] | e[6] << 8)   # bank, start, loop point, end
    return out

if __name__ == "__main__":
    img = open(sys.argv[1], "rb").read()
    d = directory(img)
    print("entries", len(d), "banks", len({v[0] for v in d.values()}))
    segs = {(v[0], v[1], v[3]) for v in d.values()}
    if "--check" in sys.argv:
        import qsparse
        for p in sys.argv[sys.argv.index("--check") + 1:]:
            ks = qsparse.keyons(p)
            ok = sum(1 for k in ks if (k[2], k[3], k[5]) in segs)
            by_start = {(v[1], v[3]) for v in d.values()}
            ok_nb = sum(1 for k in ks if (k[3], k[5]) in by_start)
            print(p, "key-ons", len(ks), "bank+start+end in directory", ok, "start+end in directory", ok_nb)
