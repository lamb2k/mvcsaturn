"""Prepare private, trusted pack snapshots for test_mvt6_replay.c."""
import struct

import mvt6_extend as mvt


def typed_expectations(source):
    """Feed test_mvt6 --typed from a trusted, independent source pack.

    Preserve indexed gaps and blank entries even if both decode to None.
    """
    mvt.check_saturn_widths(source)
    mvt.loader_pages(source)
    read = mvt.vlc.read1(source)
    out = bytearray()
    for key, size in sorted(mvt.lengths(source).items()):
        if not 0 <= key < 0x40000:
            raise ValueError("out-of-range tile key")
        kind = 1 if size == 0 else 2 if size == 1 else 0
        out.extend(struct.pack(">I", key | (kind << 30)))
        out.extend(bytes(128) if kind else read(key))
    if not out:
        raise ValueError("empty expectation stream")
    return bytes(out)


def dispatch_source(source):
    """Use the actual game's MVT6 slot loop without changing the game build."""
    signature = "static int chr_fetch(u32 key, const u8 **payload)\n{"
    if source.count(signature) != 1:
        raise ValueError("expected one chr_fetch definition")
    start = source.index(signature)
    body = source[start:source.index("\n}", start) + 2]
    if body.count("mvt6_tile(") != 1:
        raise ValueError("unexpected MVT6 dispatch")
    return body + "\n"


def write_replay(stream, packs, lists, pixels, missing):
    """Write the little-endian test stream. No common-art fallback is simulated.

    packs follow ready-slot order. pixels maps payload IDs to independently
    expected 128-byte tiles, including intentional prompt substitutions.
    missing explicitly lists every uncovered key expected in this window.
    A blank consumes a lookup. A filler continues to the next pack.
    """
    def put(*values):
        stream.write(struct.pack("<%dI" % len(values), *values))

    if not 1 <= len(packs) <= 10 or not lists or not any(lists):
        raise ValueError("empty demand or invalid slot count")
    missing = set(missing)
    if missing.intersection(pixels):
        raise ValueError("conflicting expectations")
    put(len(packs))
    owners, controls = {}, []
    for slot, blob in enumerate(packs):
        mvt.check_saturn_widths(blob)
        put(*mvt.loader_pages(blob))
        stream.write(blob)
        for key, size in mvt.lengths(blob).items():
            if size <= 1:
                controls.append((slot, key, size))
            if size != 1:
                owners.setdefault(key, (slot, int(size != 0)))

    put(len(lists), sum(map(len, lists)))
    seen = set()
    for requests in lists:
        put(len(requests))
        for key in requests:
            if not 0 <= key < 0x40000:
                raise ValueError("invalid tile ID")
            slot, kind = owners.get(key, (len(packs), 2))
            if (kind == 2) != (key in missing) or (kind == 1) != (key in pixels):
                raise ValueError(f"unexpected coverage at {key:#x}")
            put(key, slot, kind)
            if kind == 1:
                tile = pixels[key]
                if len(tile) != 128:
                    raise ValueError("incorrect payload size")
                stream.write(tile)
            seen.add(key)
    if not missing.issubset(seen) or not seen.issuperset(pixels):
        raise ValueError("unexercised expectations")
    put(len(controls))
    for row in controls:
        put(*row)
