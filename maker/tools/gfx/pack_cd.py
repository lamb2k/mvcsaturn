#!/usr/bin/env python3
"""Repack MVSP v1 VDP2 packs (tools/stages/convert.py, docs/notes/STAGES.md) for streaming from the disc (lane gfx 2).
The runtime reads the head (header, layer records, recipe, CRAM table, code tables) into low RAM and streams the character data straight to VDP2 VRAM, so the pack
file is rewritten with every code table first, the head padded to a 2,048 byte sector, then the characters of layer 1, 2, 3 in order (the pieces of each layer in order).
Same container, same field meanings: only the layer records' table and character offsets change, and header flags (0x1c) bit 1 says "tables first". Derived game data: outputs stay outside git.
Lane gfx 3: --zip (default) writes the body (the character data) as independent raw deflate chunks of 16 KB each, every chunk padded to whole sectors: header flags bit 2 (0x4).
Right after the head sectors comes one directory sector: u32 'ZCHK', u32 nchunks, u32 chunk_raw (16384), u32 raw_total, then u16 sectors for each chunk (compressed bytes rounded up to sectors).
Then the chunk streams in order. The runtime stores the compressed file in cart pages while the stage is still on the select screen and inflates it into VDP2 VRAM when the fight starts.
usage: pack_cd.py [--plain] OUTDIR  IN.mvsp[@ID] ...   writes OUTDIR/STnn.BIN (ID 0..11, from the file's stage id) or OUTDIR/SCnn.BIN (ID 0x100 + nn, screen packs); prints sizes and head sizes.
       ID overrides the id written in the header (screen packs are built as ids 0x100, 0x101)."""
import os, struct, sys, zlib

HEAD_MAX = 0x6000


def repack(raw: bytes, new_id=None) -> bytes:
    magic, ver, st, nl, nrec, rec_off, cram_off, lrs, vram = struct.unpack(">IHHHHIIII", raw[:0x1c])
    flags = struct.unpack(">I", raw[0x1c:0x20])[0]
    assert magic == 0x4D565350 and ver == 1 and nl == 3 and not flags & 2, "not a plain MVSP v1 pack"
    recs = [bytearray(raw[0x20 + L * lrs:0x20 + (L + 1) * lrs]) for L in range(3)]
    tabs, chars = [], []
    for r in recs:
        t_off, t_len, c_off, c_len = struct.unpack(">IIII", bytes(r[8:24]))
        tabs.append(raw[t_off:t_off + t_len])
        chars.append(raw[c_off:c_off + c_len])
    head = bytearray(raw[:0x20 + 3 * lrs])
    cursor0 = (cram_off + 96 + 3) & ~3
    head += raw[0x20 + 3 * lrs:cursor0]                       # recipe + CRAM table
    cur = len(head)
    for L in range(3):
        cur = (cur + 3) & ~3
        head += b"\0" * (cur - len(head))
        struct.pack_into(">I", recs[L], 8, cur)
        head += tabs[L]
        cur = len(head)
    head_len = (len(head) + 2047) & ~2047
    assert head_len <= HEAD_MAX, f"head {head_len} bytes does not fit {HEAD_MAX}"
    head += b"\0" * (head_len - len(head))
    body, off = b"", head_len
    for L in range(3):
        struct.pack_into(">I", recs[L], 0x10, off)
        body += chars[L]
        off += len(chars[L])
    for L in range(3):
        head[0x20 + L * lrs:0x20 + (L + 1) * lrs] = recs[L]
    struct.pack_into(">I", head, 0x1c, flags | 2)
    if new_id is not None:
        struct.pack_into(">H", head, 6, new_id)
    return bytes(head) + body


CHUNK = 16384


def zipbody(data: bytes) -> bytes:
    assert not struct.unpack(">I", data[0x1c:0x20])[0] & 4, "already a zipped pack"
    """data = tables-first pack (repack output). Returns the same head with flag bit 2, the directory sector and the chunk streams."""
    head_len = min(struct.unpack(">I", data[0x20 + L * 0x58 + 0x10:0x20 + L * 0x58 + 0x14])[0] for L in range(3))
    head, body = bytearray(data[:head_len]), data[head_len:]
    chunks, secs = [], []
    for i in range(0, len(body), CHUNK):
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        z = c.compress(body[i:i + CHUNK]) + c.flush()
        n = (len(z) + 2047) // 2048
        assert n <= 9, 'a chunk needs more than 9 sectors'
        chunks.append(z + bytes(n * 2048 - len(z)))
        secs.append(n)
    fl = struct.unpack(">I", head[0x1c:0x20])[0]
    struct.pack_into(">I", head, 0x1c, fl | 4)
    d = struct.pack(">4sIII", b"ZCHK", len(chunks), CHUNK, len(body)) + b"".join(struct.pack(">H", s) for s in secs)
    d += bytes(2048 - len(d))
    assert len(d) == 2048, "too many chunks for one directory sector"
    return bytes(head) + d + b"".join(chunks) + bytes(2048)    # one spare sector: the inflater may read 4 bytes past a stream


def main():
    args = sys.argv[1:]
    plain = "--plain" in args
    args = [x for x in args if x != "--plain"]
    out = args[0]
    os.makedirs(out, exist_ok=True)
    for a in args[1:]:
        fn, _, nid = a.partition("@")
        nid = int(nid, 0) if nid else None
        raw = open(fn, "rb").read()
        data = raw if struct.unpack('>I', raw[0x1c:0x20])[0] & 2 else repack(raw, nid)      # a pack that is already tables-first (an earlier STnn.BIN) is only zipped
        if nid is not None and data is raw:
            data = bytearray(raw); struct.pack_into('>H', data, 6, nid); data = bytes(data)
        if not plain:
            data = zipbody(data)
        pid = struct.unpack(">H", data[6:8])[0]
        name = ("SC%02d.BIN" % (pid - 0x100)) if pid >= 0x100 else ("ST%02d.BIN" % pid)
        open(os.path.join(out, name), "wb").write(data)
        head = min(struct.unpack(">I", data[0x20 + L * 0x58 + 0x10:0x20 + L * 0x58 + 0x14])[0] for L in range(3))
        print(f"{name}: id {pid}, {len(data)} bytes, head {head} bytes, body {len(data) - head} bytes{' (deflate chunks)' if not plain else ''}")


if __name__ == "__main__":
    main()
