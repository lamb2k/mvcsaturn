"""Host checks for a proposed stage-3 read followed by two supplemental reads."""
import argparse
import json
from pathlib import Path
import struct

from compare import LOAD, RECORD, requests, require, step_records
from dual_partner import ARENA, PAGE, POOL, START, STOP
from evictions import entries, ownership
from preload_replay import POOL as POOL_MAP, residency

SECTOR = 2048
STAGE = ARENA+220160
READS = ((1030, 16, STAGE), (1046, 35, POOL), (1081, 7, START))


def segments(stage, cold):
    """Host views for consecutive ROMG sectors. Do not write an image."""
    require(len(stage) == 16*SECTOR and struct.unpack_from(">HHI", stage) == (484, 0, 1024),
            "Wrong stage")
    require(len(cold) == 23*PAGE and not any(cold[35*SECTOR:18*PAGE])
            and not any(cold[-3*SECTOR:]), "Nonzero omitted bytes")
    return stage, cold[:35*SECTOR], cold[18*PAGE:-3*SECTOR]


def stage_sum(stage, cold):
    """Compute TRIAL4_EXPECTED from exactly the three reads in stage_read.c."""
    total = 0
    for chunk in segments(stage, cold):
        for word, in struct.iter_unpack(">I", chunk):
            total = (((total << 1) | (total >> 31)) + word) & 0xffffffff
    return total


def verify_rebuild(previous, candidate, old, new):
    """Require this fixed SH-2 probe to change only its layout constant."""
    a, b = struct.pack(">I", old), struct.pack(">I", new)
    require(len(previous) == 540 and old != new and previous.count(a) == 1 and
            previous.index(a) % 4 == 0 and candidate == previous.replace(a, b),
            "Stale or unexpected stage reader")


def receive(chunks, expected):
    """Model staging privately. Expose neither destination until all bytes match."""
    require(len(chunks) == 3, "Missing transfer")
    for (_, count, _), data in zip(READS, chunks, strict=True):
        require(len(data) == count*SECTOR, "Incomplete transfer")
    stage, pool, arena = chunks
    cold = pool + bytes(SECTOR) + arena + bytes(3*SECTOR)
    require((stage, cold) == expected, "Delivery differs from checked stage or bank")
    return stage, cold


def intervals(tags, top=START-ARENA):
    """Tag addresses are in 256-byte units relative to pool indexes or arena."""
    ranges = ((620*16, 638*16), (0x3000+top//256, 0x3000+(STOP-ARENA)//256))
    return sorted(k for k, (a, b) in tags.items() if any(lo < b and a < hi for lo, hi in ranges))


def audit(read):
    """Check the *existing* window, before adding any read time or changing ownership."""
    fields, _ = step_records(read("step.tsv"), 4000)
    ram = read("ram0.bin")
    require(len(ram) == 65536 and ram[0x4113] == 3
            and struct.unpack_from(">4H", ram, 0x40b0) == (18, 36, 38, 40), "Wrong matchup")
    rows = [line.split() for line in read("field.tsv").splitlines()
            if fields[0] <= int(line.split()[0]) < fields[1]]
    require([int(row[0]) for row in rows] == list(range(fields[0], fields[1])), "Missing fields")
    idx = next((i for i, r in enumerate(rows) if r[3:8] == [b"8", b"4", b"3", b"1", b"4370"]), 0)
    require(idx > 0 and int(rows[idx][8], 16) == STAGE and rows[idx][31] == b"32000"
            and rows[idx-1][18] == b"220160" and rows[idx][18] == b"252160", "Wrong stage handoff")
    first = int(rows[idx-1][0])
    prior = [int(row[3]) for line in read("gran67.tsv").splitlines()
             if fields[0] <= int((row := line.split())[0]) <= first and row[2] == b"enter" and row[4] == b"0"]
    require(prior == [63, 18, 38], "Missing prerequisite registration")
    init = read("sparse85.tsv").splitlines()[0].split()
    end = int(init[0])
    require(fields[1] <= end < fields[4000] and init[2] == b"init", "No reader activation")
    mapping = read("rkpg.bin")
    require(len(mapping) == 2052 and struct.unpack_from(">I691H", mapping) == (691, *POOL_MAP),
            "Changed pool map")
    snapshots = list(residency(read("residency25.bin"), first, end))
    previous = max(f for f, _ in snapshots if f <= first)
    samples = [ownership(blob, mapping)[0][1:] for f, blob in snapshots if previous <= f <= end]
    samples += [r[1:] for r in ownership(read("rk.bin"), mapping) if first <= r[0] <= end]
    for programs, owners, top in samples:
        require(not any(owners[620:638]) and programs.isdisjoint(range(620, 638))
                and top <= START-ARENA, "Storage already claimed")
    raw = read("ranks.bin")
    requests(raw, first, end)
    offset = max(i for i in range(0, len(raw), RECORD) if struct.unpack_from(">I", raw, i+4)[0] <= first)
    tags = entries(raw, offset)
    extra = intervals(tags)
    demand = set()
    for i in range(0, len(raw), RECORD*2):
        _, field, _, op, key, x, n = struct.unpack_from(">7I", raw, i)
        if op == LOAD and first <= field < end:
            demand.update(range(key, key+1+(x+n-1)//2048))
    return dict(before_stage=first, activation=end, samples=len(samples),
                tag_field=struct.unpack_from(">I", raw, offset+4)[0],
                reserved_tags=len(intervals(tags, 252160)), supplemental_tags=len(extra),
                requested_again=sorted(demand.intersection(extra)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(lambda n: (args.capture/n).read_bytes()), indent=2))
