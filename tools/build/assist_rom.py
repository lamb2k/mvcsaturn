"""Private Arthur data census for the optional ROMG slot 62.

Provide four MAME program read logs in a directory named by --assist-rom.
aon/aoff and bon/boff each contain state.txt with a start line (RAM checksum,
stage, partners, teams), first-read hex granule and decimal frame pairs and
an end line (RAM checksum, mode, key count). Input and output stay private.
"""
from hashlib import sha256
from pathlib import Path
import struct


def read_trace(path):
    lines = path.read_text().splitlines()
    if len(lines) < 3:
        raise ValueError(f"empty fight trace {path}")
    start = lines[0].split()
    end = lines[-1].split()
    if len(start) != 7 or start[0] != "start" or len(end) != 4 or end[0] != "end" or end[2] != "8":
        raise ValueError(f"incomplete fight trace {path}")
    reads = {}
    for line in lines[1:-1]:
        key, frame = line.split()
        key, frame = int(key, 16), int(frame)
        if not 0 <= key < 65536 or key in reads or not 2800 <= frame < 3400:
            raise ValueError(f"invalid or duplicate read in {path}")
        reads[key] = frame
    if len(reads) != int(end[3]) or not reads:
        raise ValueError(f"wrong census size in {path}")
    return start, reads


def exclusive(root, side):
    start, on = read_trace(root / (side + "on") / "state.txt")
    control, off = read_trace(root / (side + "off") / "state.txt")
    if control != start or start[3 if side == "a" else 4] != "32":
        raise ValueError("assist setup mismatch")
    def before(reads):
        return {k: v for k, v in reads.items() if v < 2810}
    if not before(on) or before(on) != before(off):
        raise ValueError("pre-call ROM reads differ")
    return on.keys() - off.keys()


def verified_keys(folder, allow, prog):
    root = Path(folder)
    if len(allow) != 524288 or len(prog) != 4194304:
        raise ValueError("wrong ROM or residency length")
    bits = bytearray(8192)
    for i, b in enumerate(allow[::8]):
        bits[i >> 3] |= (b & 1) << (i & 7)
    if sha256(bits).hexdigest() != "5aca0e0ed4f156fe5eff14528eab41588edfba7dee80e22c574201c23d3af450":
        raise ValueError("Arthur trial requires the measured Classic resident map")
    common = exclusive(root, "a") & exclusive(root, "b")
    keys = sorted(k for k in common if not allow[8*k] & 1)
    if len(common) != 98 or len(keys) != 46 or len({k >> 6 for k in keys}) != 14:
        raise ValueError("unexpected helper census geometry")
    if sha256(struct.pack(">46H", *keys)).hexdigest() != "8fe94cf905e440ec2cad2734f647436d86291ea223ccff393c8ba036544380bf":
        raise ValueError("unverified helper keys")
    if sha256(b"".join(prog[64*k:64*k+64] for k in keys)).hexdigest() != "cfbaa7dfaf43c7f8b09143ebe3d54a04d4255c257d7f4b405ca2c3fa7a0f240a":
        raise ValueError("unverified helper payload")
    return keys
