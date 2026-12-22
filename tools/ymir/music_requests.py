"""Validate graphics request snapshots at music start and return on MVC1439.

These are instantaneous observations. An idle request at both points does
not establish that the loader was idle throughout a transfer.
"""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json

HEADER = "seq field line pcm_frames state pc ret arg sectors result req rom cap dst"
LOADER = "field line state op pc pr arg sectors name result"


def parse(lines, header):
    it = iter(lines)
    if next(it, "").split() != header.split():
        raise ValueError("unexpected header")
    for line in it:
        cells = line.split()
        if len(cells) != len(header.split()):
            raise ValueError("partial row")
        yield cells


def transactions(snapshots, loader, clock, anchors=None):
    """Join by occurrence and verify both event sites and PCM field bounds."""
    records = list(parse(snapshots, HEADER))
    ops = [r for r in parse(loader, LOADER) if int(r[3]) == 4]
    if not 0 < len(records) <= 1024 or len(records) != len(ops) or len(records) % 2:
        raise ValueError("incomplete music pairs")
    result = []
    last = (-1, -1)
    previous_pcm = -1
    for i, (r, op) in enumerate(zip(records, ops)):
        begin = i % 2 == 0
        state = "begin" if begin else "end"
        seq, field, line, pcm = map(int, r[:4])
        pc, ret, arg, sectors, status, req, rom, cap, dst = map(int, r[5:])
        stamp = field, (line - 232) % 263
        if (seq != i // 2 + 1 or r[4] != state or op[2] != state or
                r[1:3] != op[:2] or r[5] != op[4] or op[8:] != ["-", "0"] or
                status or ret != 0x249aaf4 or arg != 0x2e4d20 or
                not 1 <= sectors <= 10 or pc != (0x6004528 if begin else ret)):
            raise ValueError("music event mismatch")
        if (not 0 <= line < 263 or stamp < last or field not in clock or
                field+1 not in clock or not clock[field] <= pcm <= clock[field+1] or
                pcm < previous_pcm):
            raise ValueError("invalid music clock")
        # Same-line observations have no ordering across files.
        for other_line, sample in (anchors or {}).get(field, ()):
            delta = (other_line - 232) % 263 - stamp[1]
            if delta * (sample - pcm) < 0:
                raise ValueError("music event contradicts sampled audio order")
        if req not in (0, 1, 2) or any(not 0 <= v < 2**32 for v in (rom, cap, dst)):
            raise ValueError("invalid descriptor")
        last, previous_pcm = stamp, pcm
        # Non-pending descriptors can contain stale values.
        descriptor = (req, rom, cap, dst) if req == 1 else None
        if begin:
            if r[6:9] != op[5:8]:
                raise ValueError("start arguments changed")
            start = dict(seq=seq, field=field, line=line, pcm=pcm,
                         sectors=sectors, entry=descriptor)
        else:
            if r[6:9] != records[i-1][6:9] or op[5:8] != ["0"] * 3:
                raise ValueError("return arguments changed")
            result.append(dict(start, end_field=field, end_line=line,
                               end_pcm=pcm, returned=descriptor))
    return result


def load(folder):
    clock = {}
    with (folder / "pins1034.tsv").open() as stream:
        for line in stream:
            field, _, _, _, _, pcm = map(int, line.split())
            if field in clock or field < 0 or pcm < 0 or (clock and
                    (field-1 not in clock or pcm - clock[field-1] not in (737, 738))):
                raise ValueError("discontinuous PCM clock")
            clock[field] = pcm
    anchors = defaultdict(list)
    for name, column in (("drain1040", 3), ("ring1041", 2), ("voice983", 2), ("plays1029", 2)):
        with (folder / (name + ".tsv")).open() as stream:
            for line in stream:
                cells = line.split()
                field, scan = map(int, cells[:2])
                sample = int(cells[column])
                if (field not in clock or not 0 <= scan < 263 or
                        not clock[field] <= sample <= clock.get(field+1, clock[field])):
                    raise ValueError("invalid audio anchor")
                anchors[field].append((scan, sample))
    with (folder / "music_request_dec19.tsv").open() as s, (folder / "loader636.tsv").open() as l:
        return transactions(s, l, clock, anchors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route", type=Path)
    rows = load(parser.parse_args().route)
    print(json.dumps(dict(events=len(rows), pending_entry=sum(r["entry"] is not None for r in rows),
                          pending_return=sum(r["returned"] is not None for r in rows),
                          sizes=Counter(r["sectors"] for r in rows)), indent=2))
