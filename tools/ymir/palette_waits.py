"""Classify full queues in the compact MVC1439 observer 54bd6137 only.

Supply the inclusive range of pre-field samples from the paired timing file.
Check capture identity separately. Visits are loop observations, not cycles.
"""
import argparse
import json
from pathlib import Path

WAIT, FALLBACK, RESUME = 0x60a40ae, 0x60a410e, 0x60a40c6


def classify(rows, first, last):
    if not 0 <= first <= last:
        raise ValueError("invalid field window")
    field = first - 1
    pending = None
    results = []
    for seq, r in enumerate(rows, 1):
        if len(r) != 31 or any(type(x) is not int or not 0 <= x <= 0xffffffff for x in r):
            raise ValueError("invalid compact record")
        number, f, line, side, pc, visits, head, tail, published, direct = r[:10]
        if (number != seq or line >= 263 or side > 2 or not 0 <= head-tail <= 1024
                or published > head or r[21] > r[20]):
            raise ValueError("invalid queue or timestamp")
        if side == 2:
            field += 1
            if pc:
                raise ValueError("instruction at field boundary")
        elif r[23+side] != pc:
            raise ValueError("wrong processor")
        if f != field or f < first:
            raise ValueError("missing pre-field sample")
        if pc == WAIT:
            if (pending is not None or side != 1 or visits != 1 or head-tail != 1024
                    or r[28] != 200000):
                raise ValueError("invalid full queue")
            pending = r
        elif pc in (FALLBACK, RESUME):
            if (pending is None or side != 1 or not 1 <= visits <= 200000
                    or visits + r[28] != 200000 or head != pending[6]
                    or tail < pending[7] or direct != pending[9]):
                raise ValueError("unmatched wait exit")
            delta = pending[8] - pending[7]
            newest, started = pending[17], pending[20]
            if delta <= 0:
                state = "no outstanding publication"
            else:
                slot = newest & 1
                if (pending[11+slot] != newest or pending[13+slot] != pending[8]
                        or pending[15+slot] & 1):
                    raise ValueError("unconfirmed publication slot")
                state = "unstarted" if newest > started else "started"
            results.append(dict(first=pending[1], last=f, state=state,
                                published_minus_tail=delta, drained=tail-pending[7],
                                visits=visits, at_limit=visits == 200000,
                                fallback=pc == FALLBACK))
            pending = None
    if field != last or pending is not None:
        raise ValueError("incomplete capture")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("first", type=int)
    parser.add_argument("last", type=int)
    args = parser.parse_args()
    with args.path.open() as stream:
        print(json.dumps(classify((tuple(map(int, line.split())) for line in stream),
                                  args.first, args.last), indent=2))
