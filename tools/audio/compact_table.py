"""Optional MVA3 and MVA4 tables for MVC_AUDIO_COMPACT builds only.

Six-byte keys point to contiguous segments by absolute byte offset. Header
16 holds the clip table offset, 18 the resident clip ID, 24 its PCM offset.
26 holds an optional second clip ID plus one (zero if absent).
MVA4 packs each clip into ten bytes. Playback uses the segment pitch.
The rate field is unused by the driver. Preserve all fallback files.
"""
from pathlib import Path
import argparse
import struct


def packed_clips(table, cp, nc, nf):
    result = bytearray()
    for i in range(nc):
        f, samples, start, loop, flags, density, _rate = struct.unpack_from(
            ">HHIHHHH", table, cp+16*i)
        if (f >= min(nf, 256) or start >= 1 << 24 or start % 2 or not samples
                or flags > 1 or loop >= min(32768, samples)):
            raise ValueError("unrepresentable packed clip")
        length, = struct.unpack_from(">I", table, cp+16*(nc+f)+12)
        if start+samples > length:
            raise ValueError("packed clip exceeds file")
        result += struct.pack(">IHHH", f << 24 | start, samples,
                              flags << 15 | loop, density)
    return result


def compact(table, clip, read_file, second=None, *, packed=False):
    if len(table) < 32 or table[:4] != b'MVA2' or any(table[16:20]+table[24:32]):
        raise ValueError("expected plain MVA2")
    nk, nc, nm, nf, no = struct.unpack_from(">5H", table, 4)
    cp = 32 + 24*nk
    tail = cp + 16*(nc+nf+nm) + 2*no + 64
    if not 0 <= clip < nc <= 640 or no != nc or tail != len(table) or tail > 32768:
        raise ValueError("invalid table dimensions or clip")
    keys, segments = bytearray(), bytearray()
    prev = -1
    for i in range(nk):
        row = table[32+24*i:56+24*i]
        key, _, count = struct.unpack_from(">HBB", row)
        end = 4+6*count
        if key <= prev or not 1 <= count <= 3 or any(row[end:]):
            raise ValueError("invalid command or padding")
        prev = key
        if any(struct.unpack_from(">H", row, j)[0] >= nc for j in range(4, end, 6)):
            raise ValueError("invalid segment clip")
        keys += row[:4] + struct.pack(">H", 32+6*nk+len(segments))
        segments += row[4:end]
    def sample(clip):
        file, size, start = struct.unpack_from(">HHI", table, cp+16*clip)
        if file >= nf or not size or start % 2:
            raise ValueError("invalid source clip")
        name, _, _, length = struct.unpack_from(">8sHHI", table, cp+16*(nc+file))
        if name[:3] != b'SND' or not name[3:5].isdigit() or name[5:] != b'   ':
            raise ValueError("invalid filename")
        source = read_file(name[:5].decode()+'.BIN')
        if len(source) != length or start+size > length:
            raise ValueError("invalid source extent")
        return source[start:start+size] + bytes(size % 2)

    out = bytearray((b'MVA4' if packed else b'MVA3') + table[4:32])+keys+segments
    struct.pack_into(">HH", out, 16, len(out), clip)
    if packed:
        out += packed_clips(table, cp, nc, nf)
        out += table[cp+16*nc:]
    else:
        out += table[cp:]
    struct.pack_into(">H", out, 24, len(out))
    out += sample(clip)
    if second is not None:
        if not 0 <= second < nc or second == clip:
            raise ValueError("invalid second clip")
        struct.pack_into(">H", out, 26, second+1)
        out += sample(second)
    if len(out) > (len(table)+2047)//2048*2048:
        raise ValueError("resident sample exceeds original table budget")
    return bytes(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("clip", type=int)
    parser.add_argument("output", type=Path)
    parser.add_argument("--second", type=int)
    parser.add_argument("--packed", action="store_true")
    args = parser.parse_args()
    def read(name):
        return (args.folder/name).read_bytes()
    result = compact(read("SNDTAB.BIN"), args.clip, read, args.second, packed=args.packed)
    with args.output.open("xb") as stream:
        stream.write(result)
