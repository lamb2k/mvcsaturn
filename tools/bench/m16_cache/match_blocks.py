"""Select whole packed blocks for a matchup. Report only retrospective coverage."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

from action_blocks import BLOCKS
from action_preload import block_sum, compact, placement, requirements, screen
from compare import picture_changes, require, step_records
from drive_overlap import directory
from holds import packed_reads


def observe(read, sizes):
    ram = read("ram0.bin")
    require(len(ram) == 65536 and struct.unpack_from(">4H", ram, 0x40b0) == (18, 36, 38, 40)
            and ram[0x4113] == 3, "Different matchup")
    steps = read("step.tsv")
    last = len(steps.splitlines())-2
    require(last in (4000, 4100), "Unexpected run length")
    f, rows = step_records(steps, last)
    signature = hashlib.sha256(" ".join(row[9] for row in rows[:4001]).encode("ascii")).hexdigest()
    lifetime = screen(read("keep.tsv"), sizes, 3, blocks=True)
    stop = min((s for s, _ in lifetime["first_conflict"].values()), default=4000)
    calls = packed_reads(read("ranks.bin"), read("ldchk.tsv"), f[0], f[4000])
    active = [q for q in calls if f[5] <= q["lookup"] <= q["done"] < f[4000]]
    usable = [q for q in active if q["update"] < stop and q["done"] < f[stop]]
    changes = picture_changes(read("visible.bin"), f[5], f[4000])
    gaps = [(a, b) for a, b in zip(changes, changes[1:]) if b-a >= 30]
    available = Counter(q["sector"] for q in usable)
    in_holds = Counter(q["sector"] for q in usable if any(a < q["done"] <= b for a, b in gaps))
    return signature, stop, len(active), available, in_holds


def score(blocks, counts):
    return sum(counts[k] for k in blocks)


def select(romd, training, *, held=None):
    """Maximize the lowest covered count, then total, then prefer fewer blocks."""
    require(len(training) >= 2, "Need multiple histories")
    if held is None:
        common = sorted(set.intersection(*(set(counts) for counts in training)))
    else:
        require(len(held) == len(training) >= 3, "Need matched hold counts")
        votes = Counter(k for counts in training for k in counts)
        common = sorted(k for k, v in votes.items() if v >= len(training)-1)
    require(0 < len(common) <= 48, "Unexpected common block count")
    pieces, lengths, contents = {}, {}, {}
    for k in common:
        data = romd[k*2048:(k+4)*2048]
        require(len(data) == 8192, "Short source block")
        n = struct.unpack_from(">H", data, 4)[0]
        if n > 8:  # The probe has room for eight descriptors per block.
            require(block_sum(data[4:]) == struct.unpack_from(">I", data)[0],
                    "Bad source block")
            continue
        compact(romd, blocks=(k,))
        table = [struct.unpack_from(">HH", data, 8+4*i) for i in range(n)] + [(0, 2048)]
        # The union without trailing zeroes is only a lower bound.
        lengths[k], pieces[k] = {}, {}
        for (tag, a), (_, b) in zip(table, table[1:]):
            payload = data[a*4:b*4].rstrip(b"\0")
            require(contents.setdefault(tag, payload) == payload, "Inconsistent stored sector")
            pieces[k][tag] = len(payload)
            lengths[k][tag] = min(lengths[k].get(tag, 8192), 4*(b-a))
    common = sorted(pieces)
    best, chosen = (0, 0, 0), ()

    def search(start, selected, union):
        nonlocal best, chosen
        for j in range(start, len(common)):
            block = common[j]
            needed = union | pieces[block]
            if sum(needed.values()) > 17*2048-1024-640:
                continue
            candidate = selected + (block,)
            hits = [score(candidate, c) for c in (held if held is not None else training)]
            rank = min(hits), sum(hits), -len(candidate)
            if rank > best:
                exact = {}
                for sector in candidate:
                    for tag, length in lengths[sector].items():
                        exact[tag] = min(exact.get(tag, 8192), length)
                plan = placement(exact)
                if plan is not None and plan[1][-1] >= 640:
                    chosen, best = candidate, rank
            if len(candidate) < 7:
                search(j+1, candidate, needed)

    search(0, (), {})
    require(chosen, "No package fits")
    compact(romd, blocks=chosen)
    return chosen


def evaluate(romd, histories, *, target_holds=False):
    require(len(histories) >= 3 and len({h[0] for h in histories}) == len(histories),
            "Need distinct input histories")
    report = []
    for i, (signature, stop, total, counts, held) in enumerate(histories):
        others = histories[:i] + histories[i+1:]
        blocks = select(romd, [h[3] for h in others],
                        held=[h[4] for h in others] if target_holds else None)
        _, budget = compact(romd, blocks=blocks)
        report.append(dict(input_hash=signature, stop=stop, packed_reads=total, blocks=blocks,
                           data_bytes=budget["data_bytes"], action=score(BLOCKS, counts),
                           selected=score(blocks, counts), action_in_holds=score(BLOCKS, held),
                           selected_in_holds=score(blocks, held)))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("recording", type=Path, nargs="+")
    parser.add_argument("--holds", action="store_true", help="Target completions during long holds")
    args = parser.parse_args()
    with args.iso.open("rb") as image:
        files = directory(image)
        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            image.seek((a-150)*2048)
            return image.read((b-a)*2048)
        sizes = requirements(get("OVL.BIN"), get("CART.BIN"))
        data = get("ROMD.BIN")
    histories = [observe(lambda name: (path/name).read_bytes(), sizes) for path in args.recording]
    print(json.dumps(evaluate(data, histories, target_holds=args.holds), indent=2))
