"""Build private ST00 vectors from original maps, then verify the C planner.

Run on a little-endian host with STG_WORK set. Takes ST00.BIN, plus.sym,
gate628.bin and a compiled test_effect_st00 executable. No disc writes.
"""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys
import convert as V
import effect_blocks as eb
from effect_preload import preload, seed_patterns, moving_cycles
from super_opening import unpack
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ymir"))
import scroll_view as sv


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ("stage","symbols","trace","replay"):
        parser.add_argument(arg,type=Path)
    parser.add_argument("--check-staged", type=Path, help="compare a private staged payload with the source maps")
    parser.add_argument("--check-direct", type=Path, help="check an opening-first direct cartridge capture")
    parser.add_argument("--warm", type=Path, help="MVC624 field samples, requires MVC_FX_WARM=1 host executable")
    parser.add_argument("--live", type=Path, help="require MVC686 camera crops from game VRAM")
    parser.add_argument("--rows", action="store_true", help="MVC_FX_ROWS=1 and MVC_FX_WARM=1 host executable")
    parser.add_argument("--service", type=Path, help="MVC694 idle intervals for this exact gate")
    parser.add_argument("--ticks", type=int, help="minimum observed contiguous idle FRT ticks")
    seeds = parser.add_mutually_exclusive_group()
    seeds.add_argument("--seed-map", action="store_true", help="use the ST00 moving panel cycle")
    seeds.add_argument("--seed-from", type=Path, nargs="+", help="training gate traces for cold row replay")
    parser.add_argument("--tier", type=int, help="eviction threshold for seeded host replay")
    parser.add_argument("--keep-stage", action="store_true", help="retain ordinary stage variants across views")
    parser.add_argument("--late-guard", action="store_true",
                        help="model placement at publication after observed drain, no timing credit")
    parser.add_argument("--empty-retry", action="store_true",
                        help="retrospective bound excluding superseded empty attempts")
    parser.add_argument("--visible-effects", action="store_true",
                        help="352x224 integer scroll, retain full native stage coverage")
    parser.add_argument("--vram-before", type=Path, help="VDP2 snapshot before first seeded transfer")
    parser.add_argument("--vram-after", type=Path, help="VDP2 snapshot after seeds and first demand")
    parser.add_argument("--first-serial", type=int, help="serial of the first demand transfer")
    parser.add_argument("--map-test", action="store_true",
                        help="check ST00 addresses and replacement masks with MVC_FX_MAP_TEST")
    args=parser.parse_args()
    capture = (args.vram_before, args.vram_after, args.first_serial)
    if any(v is not None for v in capture) and not (
            all(v is not None for v in capture) and args.visible_effects and args.seed_map):
        parser.error("VRAM checks require both snapshots, first serial, visible effects and seed map")
    if args.empty_retry and not args.late_guard:
        parser.error("empty retry requires late guard")
    seeded = args.seed_map or args.seed_from
    if args.visible_effects and not seeded:
        parser.error("visible effects require seeded replay")
    if args.late_guard and not seeded:
        parser.error("late guard requires seeded replay")
    if args.keep_stage and not seeded:
        parser.error("stage retention requires seeded replay")
    if seeded and (not args.rows or args.service):
        parser.error("seeding requires rows without speculative service")
    if args.tier is not None and (not seeded or not 0 <= args.tier <= 2801):
        parser.error("invalid seeded eviction threshold")
    if (args.service is None) != (args.ticks is None) or (args.service and not args.live):
        parser.error("--service and --ticks require each other and --live")
    if args.rows and not args.warm:
        parser.error("--rows requires --warm")
    if args.live and not args.warm:
        parser.error("--live requires --warm")
    if args.warm and (args.check_staged or args.check_direct):
        parser.error("warm geometry does not use the original staged or direct payload")
    if not __debug__:
        raise RuntimeError("assertions required")
    work=Path(os.environ["STG_WORK"])/"runs"
    pk=args.stage.read_bytes()
    assert hashlib.sha256(pk).hexdigest()=="5276f0a63bec39cb6b8de8c238eba25acde13b9082f9ad8543c31bff7549728a"
    gfx=V.C.Gfx()
    rows={v[0] for v in struct.iter_unpack(">5H",pk[10152:12772])}
    sym={v[2]:int(v[0],16)for line in args.symbols.read_text().splitlines() if len(v:=line.split())==3}
    with args.trace.open("rb") as fp:
        ev=list(sv.gate_events(fp,name_pc=sym["_sat_v2g_name"],publish_pc=sym["_sat_v2g_publish"]))
    old = unpack(pk)
    pool = V.LayerPool(2, gfx)
    for c in sorted(rows):
        pool.add_code(c)
    native = len(pool.blobs)
    slots_by_bytes = {bytes(old[i:i + 128]): (i - 253888) // 128 for i in range(253888, len(old), 128)}
    assert len(slots_by_bytes) == native
    remap = [slots_by_bytes[V.saturn_cells(v)] for v in pool.blobs]
    assert sorted(remap) == list(range(native))
    for c, *words in struct.iter_unpack('>5H', old[10152:12772]):
        assert [remap[k] | f << 14 for k, f in pool.table[c]] == words
    # The native table uses pack order, which may differ from conversion order.
    # Protect native views from the independent arcade stage census.
    pages = struct.unpack_from('>4096I', (work / 'st_1/vram_03210.bin').read_bytes(), 0x2c000)
    safe = {0}
    for path in (work / 'st_0').glob('vram_*.bin'):
        a = [int(x, 16) for x in path.with_name(path.name.replace('vram_', 'regs_')).with_suffix('.txt').read_text().split()]
        if a[3] != 0x9100:
            continue
        entries = struct.unpack_from('>4096I', path.read_bytes(), 65536)
        for y in range((a[11] + 16) // 32, (a[11] + 16) // 32 + 9):
            for x in range((a[10] + 80) // 32, (a[10] + 80) // 32 + 13):
                c = entries[V.C.tile_index(2, y, x)] >> 16
                safe.update((remap[k] for k, f in pool.table[c]))
    opening = struct.unpack_from('>4096I', (work / 'st_1/vram_03050.bin').read_bytes(), 0x28000)
    # Fold both effect pages against the original art before choosing preloads.
    source = V.LayerPool(2, gfx)
    for c in sorted(rows):
        source.add_code(c)
    for page in (opening, pages):
        for c in sorted({v >> 16 for v in page}):
            source.add_code(c)
    art = [V.saturn_cells(p) for p in source.blobs]
    shared, pre = preload(opening, pages, source.table, native, 0 if args.warm else 100, opening_origin=(2, 0))
    static = native + len(pre)
    ids = remap + [-1] * (len(art) - native)
    for i, k in enumerate(pre, native):
        ids[k] = i
    cursor = static
    for i, k in enumerate(ids):
        if k < 0:
            ids[i] = cursor
            cursor += 1
    assert sorted(ids) == list(range(len(art)))
    protected = safe | {ids[k] for v in opening for k, f in source.table[v >> 16] if k < native} | {ids[i] for i in shared} | set(range(native, static))
    data = {ids[k]: a for k, a in enumerate(art)}
    assets = {k: v for k, v in data.items() if k >= static}
    resident = {k: k for k in data if k < static}
    table = {code: [(ids[i], flip) for i, flip in row] for code, row in source.table.items() if code not in pool.table}
    assert set(table) == source.table.keys() - rows
    image, order, boundary = eb.tiered_image(assets, table, resident)
    names, offset = eb.raw_layout(image, static)
    backup = sorted(set(range(native)) - protected)
    geometry = (974, 2801) if args.warm else (1074, 2701)
    assert (len(names), len(backup), static, len(order)) == (1420, 486, *geometry)
    effect_table = image[16:16 + 10 * len(names)]
    row_data = b""
    if args.rows:
        packed, new_order, split, dictionary, indices, suffix = eb.row_pool(
            assets, table, resident, 2048)
        assert split == boundary and new_order[split:] == order[split:]
        assert len(dictionary) == 10722*8 and len(indices) == 2048*32
        assert len(dictionary) + len(indices) + len(suffix) + offset == 262032
        assert suffix == b"".join(assets[k] for k in new_order[2048:])
        assert sorted(new_order) == sorted(order) and packed.keys() == names.keys()
        effect_table = b"".join(eb.ENTRY.pack(code, *packed[code]) for code in sorted(packed))
        row_data = dictionary + b"".join(v[::-1] for v in
                                         (indices[i:i+2] for i in range(0, len(indices), 2)))
        order = new_order
    if args.check_direct:
        from effect_reads import direct_st00
        payload = direct_st00(image, b"".join(data[k] for k in range(native, static)))
        if args.check_direct.read_bytes() != payload:
            raise ValueError("direct payload mismatch")
        print("verified direct bytes", len(payload))
    if args.check_staged:
        from effect_reads import staged_st00
        payload = staged_st00(image, b"".join(data[k] for k in range(native, static)))
        if args.check_staged.read_bytes() != payload:
            raise ValueError("staged payload mismatch")
        print("verified staged bytes", len(payload))
    # B0 and B1 from ST00, then B1 spare and an A0 span below the text map.
    addr = [a for start, n in struct.iter_unpack('>II', pk[264:296]) for a in range(start, start + n, 128)]
    assert len(addr) == native
    addr += list(range(0x6df00, 0x7fe00, 128))
    assert len(addr) == 1196
    addr += list(range(0x18000, 0x1c000, 128))
    pubs = []
    pending = []
    missing = 0
    for e, shadow in ev:
        if shadow is None:
            pending.append(e)
            continue
        x, y, st, *tiles = shadow
        assert st == 0 and 0xffffffff not in tiles
        refs = {}
        need = {0}
        for i, ent in enumerate(tiles):
            code, attr = divmod(ent, 65536)
            bank = pk[456 + (attr & 31)]
            assert bank != 255, (e, hex(ent))
            for q in range(4):
                R = (y // 32 + i // 13) % 64 * 2 + q // 2
                C = (x // 32 + i % 13) % 64 * 2 + q % 2
                dst = 0x8000 + ((R >> 6) * 2 + (C >> 6)) * 16384 + (((R & 63) >> 5) * 2 + ((C & 63) >> 5)) * 4096 + ((R & 31) * 32 + (C & 31)) * 4
                flip = attr >> 5 & 3
                k, fl = source.table[code][q ^ flip]
                key = ids[k]
                if not args.visible_effects or code in rows or sv.visible_quadrant(i*4+q, x, y):
                    need.add(key)
                orig = sv.scroll3_name(addr[key] if code in rows else addr[0], flip ^ fl if code in rows else flip, bank)
                refs[dst] = (key, flip ^ fl, bank, orig, code not in rows)
        first = next((w for w in pending if w[3] in refs), e)
        writes = [(w[3], w[4]) for w in pending if 0x8000 <= w[3] < 0x18000]
        for dst, word in writes:
            assert refs[dst][3] == word, (e, hex(dst), hex(word), refs[dst])
            missing += refs[dst][4]
        applied = first[6]
        if args.late_guard:
            applied = sv.publication_guard(first, e, pubs[-1][0] if pubs else None)
        pubs.append((e, need, refs, pending, applied, writes))
        pending = []
    print(args.trace, 'pubs', len(pubs), 'pending', len(pending), 'missing', missing, flush=True)
    if args.empty_retry:
        omitted = {i for i, (left, right) in enumerate(zip(pubs, pubs[1:]))
                   if not left[3] and not right[3] and sv.empty_retry(left[0], right[0])}
        print("empty retries", len(omitted), flush=True)
        pubs = [p for i, p in enumerate(pubs) if i not in omitted]
        shadows = [t for _, t in ev if t is not None]
        ev = [(None, t) for i, t in enumerate(shadows) if i not in omitted]
    guards = list(sv.queue_guards(((e[3], applied, need) for e, need, _, _, applied, _ in pubs)))
    assert not pending and pubs

    early = {}
    if args.warm:
        live = args.live.read_text().splitlines() if args.live else None
        early = sv.moving_predictions(args.warm.read_text().splitlines(), pages, live=live)
        if not early:
            raise ValueError("no moving samples")
        if args.service:
            events = ((e[0], e[1], t[0] // 32 % 64, t[1] // 32 % 64)
                      for e, t in ev if t is not None)
            allowed = sv.service_fields(args.service.read_text().splitlines(), events, args.ticks)
            early = {f: v for f, v in early.items() if f in allowed}
            print("eligible warm fields", len(early), flush=True)

    if seeded:
        early = {}  # no speculative gameplay uploads
        index = {k: j for j, k in enumerate(order)}

        def demands(trace):
            with trace.open("rb") as stream:
                events = sv.gate_events(stream, name_pc=sym["_sat_v2g_name"],
                                        publish_pc=sym["_sat_v2g_publish"])
                published = False
                for _, crop in events:
                    published = crop is not None
                    if published:
                        assert crop[2] == 0 and len(crop[3:]) == 117
                        yield {index[ids[k]] for ent in crop[3:]
                               for k, _ in source.table[ent >> 16] if ids[k] >= static}
                assert published, "missing or unfinished seed trace"

        if args.seed_map:
            dynamic = {code: [index[ids[k]] for k, _ in row if ids[k] >= static]
                       for code, row in source.table.items()}
            routes = moving_cycles(pages, dynamic)
        else:
            routes = map(demands, args.seed_from)
        seed = seed_patterns(routes, 289, 289)
        boundary = boundary if args.tier is None else args.tier
        print("seed", len(seed), "tier", boundary, flush=True)

    def vectors(slots):
        """Pass one obtains placements. Pass two checks names and queue pressure."""
        indices = {k: j for j, k in enumerate(order)}

        def identity(k):
            return 0x8000 + k if k < static else indices[k]

        def words(*values):
            return struct.pack('<' + str(len(values)) + 'I', *values)
        flags = (int(bool(seeded)) << 31) | (int(args.keep_stage) << 30)
        flags |= int(args.visible_effects) << 29
        out = bytearray(words(boundary | flags, len(pubs)))
        for raw in (pk[10152:12772], effect_table):
            out += b''.join((row[::-1] for row in (raw[i:i + 2] for i in range(0, len(raw), 2))))
        out += b''.join((data[k] for k in range(static))) + b''.join((data[k] for k in order))
        out += row_data
        for j, a in enumerate(addr):
            out += words(a)
            if j < static:
                out += words(int(j in protected))
        if seeded:
            out += words(len(seed), *seed)
        last = {}
        known = {}
        jobs = []
        previous = None
        for (e, need, refs, original, applied, writes), g, shadow in zip(pubs, guards, (t for _, t in ev if t is not None), strict=True):
            x, y, st, *tiles = shadow
            if args.warm:
                # Every eligible past sample, including incorrect predictions.
                # Never borrow the current publication's applied serial.
                batch = [early[f] for f in range(previous + 1, e[0]) if f in early] if previous is not None else []
                out += words(len(batch))
                for sample in batch:
                    out += words(*sample)
                previous = e[0]
            g = g or set()
            out += words(e[3], applied, x // 32, y // 32, len(need), len(g), *sorted(map(identity, g)), *tiles)
            if args.visible_effects:
                out += words(x & 31, y & 31)
            out += words(*sorted(map(identity, need)))
            if slots is None:
                continue
            loc = dict(zip(sorted(need, key=identity), map(int, next(slots).split()), strict=True))
            extra = 0
            dirty = dict(writes)
            for index, (dst, (k, flip, bank, old, miss)) in enumerate(refs.items()):
                if index % 4 == 0:
                    changed = dst in dirty
                    out += words(int(changed), bank)
                    if args.map_test:
                        mask = 0
                        if miss:
                            for j, offset in enumerate((0, 4, 128, 132)):
                                if args.visible_effects and not sv.visible_quadrant(index+j, x, y):
                                    continue
                                slot = loc[refs[dst+offset][0]]
                                if changed or last.get(index+j) != (dst+offset, slot):
                                    mask |= 1 << j
                        out += words(dst, mask)
                assert (dst in dirty) == changed
                if args.visible_effects and miss and not sv.visible_quadrant(index, x, y):
                    if changed:
                        known[dst] = old
                    last[index] = None
                    continue
                name = sv.scroll3_name(addr[loc[k]], flip, bank)
                out += words(name)
                if changed or (miss and last.get(index) != (dst, loc[k])):
                    known[dst] = name
                    extra += not changed
                assert known.get(dst, old) == name
                last[index] = (dst, loc[k]) if miss else None
            jobs.append((e, extra, original))
            out += words(extra)
        if slots is not None:
            print('queue', max((l for f, l in sv.name_queue_load(jobs, gate_heads=bool(args.warm)))), sum((j[1] for j in jobs)))
        return out

    exe = str(args.replay.resolve())
    plan = subprocess.check_output([exe,"--plan"],input=vectors(None), timeout=30)
    slots = plan.decode().splitlines()
    assert len(slots)==len(pubs)+1
    blob = vectors(iter(slots[:-1]))
    result = subprocess.check_output([exe],input=blob, timeout=30)
    assert result==plan
    if args.vram_before:
        from st00_vram import check_cycles, check_vram
        check_cycles(pk, addr)
        check_vram(args.vram_before.read_bytes(), addr, pubs, ev, slots, order, static,
                   data, seed, args.first_serial, args.vram_after.read_bytes(), backup)
    print(slots[-1],hashlib.sha256(blob).hexdigest())


if __name__=="__main__":
    main()

