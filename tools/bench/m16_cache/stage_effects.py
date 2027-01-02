"""Inspect the effect samples carried in the seven spare stage sectors."""

import hashlib
import struct

from compare import require
from delivery_plan import segments, stage_sum
from partner_preload import loader_sum

STUB = "9ff9debd56db0a985c1759e14d9110f8cb498132471d4c2d1f663bdc248be375"
PIN_STUB = "21a7326a0e0a8a79539987bb4fe911965c32e6f1c02455478dd17002b6751acf"
PIN = 423888
FIRST = 18*4096
LENGTH = 7*2048
BASE = 208384
SECOND = BASE+4988
CURSOR = 10352
CLIPS = ((422, 9226, 4988), (611, 22594, 5363))


def payload(code, sound, pin=None):
    """Prepare an in-memory arena with room for the existing unpack scratch."""
    require(0 < len(code) <= 1024 and len(code) % 4 == 0, "Invalid program length")
    data = bytearray(LENGTH)
    data[:len(code)] = code
    pos = 1024
    for _, offset, size in CLIPS:
        require(offset+size <= len(sound) and pos+size <= LENGTH, "Short sample or stage")
        data[pos:pos+size] = sound[offset:offset+size]
        pos += (size+1) & ~1
    require(pos == CURSOR+1024, "Wrong sample lengths")
    if pin is not None:
        require(len(pin) >= 2095 and pos+2096 <= LENGTH, "Short pinned sample or stage")
        data[pos:pos+2095] = pin[:2095]
    return data


def install(cold, code, sound, pin=None):
    require(len(cold) == 23*4096 and not any(cold[FIRST:]), "Occupied stage arena")
    updated = bytearray(cold)
    updated[FIRST:FIRST+LENGTH] = payload(code, sound, pin)
    return updated


def rebuild(romg, romd, model, pack, module, code, sound, pin=None, *, tiles=None):
    from dual_partner import install as reader_image
    from granule_budget import packed_groups, unit
    from match_prediction import prediction_layout, unused_sectors
    from sparse_replay import bank
    from stage_transfer import PREDICTIONS

    tables, selected, _, histories = model
    layout, stub, total = (("stage_pin", PIN_STUB, 0xeacc6a99) if pin is not None
                           else ("stage_effects", STUB, 0x81b12843))
    require(prediction_layout(tables, selected, histories) == "opening_run"
            and hashlib.sha256(code).hexdigest() == stub, "Unexpected stage program")
    pages, _ = bank(packed_groups(romd, selected, pack), "shared", reserve_pages=21)
    require(unused_sectors(pages)["arena"] == 7, "Stage directory references sample space")
    stage = bytearray(romg[880*2048:896*2048])
    struct.pack_into(">484H", stage, 8, *tables[-1])
    stage[1024:32000] = b"".join(unit(romd, k) for k in tables[-1])
    cold = install(reader_image(pages, module), code, sound, pin)
    if tiles is not None:
        from opening_tiles import install as add_tiles
        require(pin is not None and len(code) <= 512, "Tiles require the pinned stage layout")
        cold = add_tiles(cold, *tiles)
        layout, total = "stage_tiles", 0xd12ccb01
    hashes = [loader_sum(part) for part in segments(stage, cold)]
    require(hashes == [row[2] for row in PREDICTIONS[layout]]
            and stage_sum(stage, cold) == total, "Incorrect stage payload")
    used = CURSOR + (2096 if pin is not None else 0)
    result = dict(code=len(code), samples=used, unused=LENGTH-1024-used)
    if tiles is not None:
        result.update(tile_records=len(tiles[0]), tile_stub=len(tiles[1]))
    return result


def transfer(read, records, close, fields, *, pinned=False):
    """Verify installation independently of survival until the first request."""
    name = "pinned232.tsv" if pinned else "effects232.tsv"
    start, end, step, cursor, a, b, *tail = map(int, read(name).split())
    require(tail == ([PIN] if pinned else []), "Wrong pin location")
    capacity = PIN-BASE if pinned else 217600
    require(close == start <= end < fields[1] and (step, cursor, a, b) == (1, CURSOR, BASE, SECOND),
            "Unexpected stage effects return")
    # The next ordinary seek may start on the same field as the return.
    # Its completion must still be strictly later.
    require(not any(start <= int(row[0]) < end for row in records)
            and not any(start < int(row[0]) <= end for row in map(bytes.split, read("ldchk.tsv").splitlines())),
            "Additional read during effect install")
    entries = [b"0:422:208384:4988", b"1:611:213372:5364"]
    snapshot = end
    first = {}
    starts = []
    for row in map(bytes.split, read("voices.tsv").splitlines()):
        require(row and row[0] in (b"C", b"Q", b"K"), "Unknown voice record")
        f = int(row[1])
        if not end < f <= fields[-1]:
            continue
        if row[0] == b"C":
            require(f == snapshot+1 and list(map(int, row[3:5])) == [BASE, capacity],
                    "Missing or resized ring")
            if f == end+1:
                require(list(map(int, row[2:6])) == [1, BASE, capacity, CURSOR]
                        and row[16:] == entries, "Wrong first cache snapshot")
            for item in row[16:]:
                slot, clip, address, size = map(int, item.split(b":"))
                require(0 <= slot < 24 and size > 0 and BASE <= address <= BASE+capacity-size
                        and not (pinned and clip == 623), "Sample outside sound ring")
            snapshot = f
            continue
        if not fields[5] <= f < fields[4000]:
            continue
        clip, due, born, now, address = map(int, row[4:9])
        if pinned and clip == 623:
            require(address == PIN, "Pinned effect displaced")
            if row[0] == b"K":
                starts.append((f, now-due))
        if clip in (422, 611) and clip not in first:
            require(row[0] == b"Q" and now >= due, "Missing first check")
            first[clip] = dict(field=f, born=born, delay=now-due, address=address,
                               resident=address == (a if clip == 422 else b))
    require(snapshot == fields[-1] and set(first) == {422, 611}, "Incomplete effect trace")
    return dict(close=start, returned=end, first=first, pinned_starts=starts)
