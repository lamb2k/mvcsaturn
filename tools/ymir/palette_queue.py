"""Replay MVC828 palette calls against the existing 4 KiB payload budget.

HOST sizing only. Preserve every write, even across an abandoned plot. Seal
records at successful commits and reclaim only on the recorded applied serial.
The original early direct writes never release space in this model.
"""
import argparse
import json
import struct
from collections import namedtuple
from pathlib import Path

from field_gaps import active_rows

# MVC810 linked PCs only. Recheck the map and instruction bytes after a relink.
COMMIT, ABANDON, PLOT = 0x060a3d2c, 0x060a3d34, 0x060a4068
WRITE, FULL, DRAIN, PUBLISH = 0x060a4394, 0x060a43ce, 0x060a442e, 0x060a461c
Event = namedtuple("Event", "field line pc idx value spin newest applied gated head "
                   "tail pub direct nh nt np started shown")
RECORD = struct.Struct("<18I")


class Ring:
    """Run header = repeat bit, count minus one (4 bits), start index (11).

    Only mutate the current unpublished run. Two equal leading words select
    repeat mode. A different value then begins a new run. Never cross a bank.
    """
    def __init__(self, size=2048, repeat=True):
        self.words = [0] * size
        self.head = self.tail = self.begin = 0
        self.last = None
        self.repeat = repeat

    def used(self):
        return self.head - self.tail

    def put(self, idx, value):
        if not 0 <= idx < 2048 or not 0 <= value < 65536:
            raise ValueError("invalid color")
        size = len(self.words)
        if self.last is not None:
            header = self.words[self.last % size]
            start, count = header & 2047, ((header >> 11) & 15) + 1
            if idx == start + count and idx // 16 == start // 16:
                equal = value == self.words[(self.last + 1) % size]
                if self.repeat and (count == 1 or header & 32768) and equal:
                    self.words[self.last % size] = (header + 2048) | 32768
                    return
                if not header & 32768:
                    if self.used() >= size:
                        raise BufferError("literal overflow")
                    self.words[self.head % size] = value
                    self.head += 1
                    self.words[self.last % size] += 2048
                    return
        if self.used() + 2 > size:
            raise BufferError("run overflow")
        self.last = self.head
        self.words[self.head % size] = idx
        self.words[(self.head + 1) % size] = value
        self.head += 2

    def seal(self):
        self.last = None
        self.begin = self.head
        return self.head

    def read(self, end):
        if not self.tail <= end <= self.begin:
            raise ValueError("unpublished or stale endpoint")
        pos, size = self.tail, len(self.words)
        result = []
        while pos < end:
            header = self.words[pos % size]
            pos += 1
            start, count = header & 2047, ((header >> 11) & 15) + 1
            length = 1 if header & 32768 else count
            if pos + length > end or (start % 16) + count > 16:
                raise ValueError("bad run boundary")
            for i in range(count):
                result.append((start+i, self.words[(pos + i % length) % size]))
            pos += length
        return result


def replay(data, first, *, repeat=True, size=2048):
    if not data or len(data) % RECORD.size:
        raise ValueError("empty or truncated palette trace")
    ring = Ring(size, repeat)
    initial = Event(*RECORD.unpack_from(data))
    serial = initial.started
    if initial.applied != serial or initial.tail != initial.head or initial.field >= first:
        raise ValueError("need idle pre-roll")
    head = initial.head
    previous = -1
    last_pc = None
    pending = None
    writes = []
    peak = active_peak = peak_field = commits = abandoned = direct = 0
    for raw in RECORD.iter_unpack(data):
        e = Event(*raw)
        if (e.field < previous or e.line >= 263 or e.gated != 1 or
                e.pc not in (WRITE, PLOT, COMMIT, ABANDON, PUBLISH, FULL, DRAIN) or
                not 0 <= e.head - e.tail <= 1024 or e.shown > e.started or
                e.applied > e.shown or e.started != serial + (e.pc == COMMIT)):
            raise ValueError("invalid gate event")
        if ((last_pc == PLOT) != (e.pc in (COMMIT, ABANDON)) or
                (last_pc in (COMMIT, ABANDON)) != (e.pc == PUBLISH) or
                (e.pc == PUBLISH and e.idx != serial + (last_pc == ABANDON))):
            raise ValueError("missing or mismatched plot result")
        previous, last_pc = e.field, e.pc
        if e.pc not in (FULL, DRAIN) and e.head != head:
            raise ValueError("missing color write")
        if pending and e.applied == serial:
            end, expected = pending
            if ring.read(end) != expected:
                raise ValueError("pending palette changed")
            ring.tail = end
            pending = None
        if e.applied != serial - int(pending is not None):
            raise ValueError("invalid applied serial")
        if e.pc == WRITE:
            head += 1
            pair = e.idx, e.value & 65535
            try:
                ring.put(*pair)
            except BufferError as err:
                raise BufferError(f"field {e.field} at {ring.used()} words") from err
            writes.append(pair)
            if ring.used() > peak:
                peak, peak_field = ring.used(), e.field
        elif e.pc == COMMIT:
            if pending:
                raise ValueError("outstanding picture")
            serial = e.started
            end = ring.seal()
            if ring.read(end) != writes:
                raise ValueError("palette replay mismatch")
            pending = end, writes
            writes = []
            commits += e.field >= first
        elif e.pc == ABANDON:
            abandoned += e.field >= first
        elif e.pc == DRAIN:
            direct += e.field >= first
        if e.field >= first:
            active_peak = max(active_peak, ring.used())
    if writes or not commits or previous < first or e.pc != PUBLISH or e.idx != serial:
        raise ValueError("incomplete terminal publication")
    return dict(peak=peak, peak_field=peak_field, active_peak=active_peak,
                commits=commits, abandoned=abandoned, baseline_direct=direct,
                writes=head-initial.head)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("routes", type=Path, nargs="+")
    parser.add_argument("--literal", action="store_true")
    args = parser.parse_args()
    for path in args.routes:
        with (path / "timed.tsv").open() as stream:
            first = active_rows(stream, 900)[0]["field"]
        print(json.dumps(dict(route=str(path), **replay(
            (path / "pal828.bin").read_bytes(), first, repeat=not args.literal))))
