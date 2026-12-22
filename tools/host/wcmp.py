#!/usr/bin/env python3
"""Locate the first HOST/MAME write difference. See README.md for trace boundaries."""
import argparse
from pathlib import Path
import sys


def records(path, mame, first, last, limit):
    """wtap.lua emits a final empty IRQ marker. host_kernel.c does not."""
    irq = first - 1
    count = 0
    with path.open(encoding="ascii") as stream:
        for number, line in enumerate(stream, 1):
            row = line.split()
            if not row:
                continue
            try:
                if row[0] == "I" and len(row) == 2:
                    irq += 1
                    if int(row[1]) != irq or irq > last + int(mame):
                        raise ValueError(f"expected consecutive IRQ {irq} within window")
                    if irq <= last:
                        yield irq, None, ()
                    continue
                if not first <= irq <= last:
                    raise ValueError("record outside IRQ window")
                if not mame and row[0] == "P" and len(row) == 2:
                    int(row[1], 16)  # Optional WTR_PC marker.
                    continue
                if len(row) != 5 or row[0] != "W":
                    raise ValueError("invalid write")
                pc, addr, x, y = (int(v, 16) for v in row[1:])
                if min(pc, addr, x, y) < 0:
                    raise ValueError("negative value")
                if mame:
                    if y not in (0xff, 0xff00, 0xffff) or x > 0xffff:
                        raise ValueError("invalid MAME data or mask")
                    data = tuple(((addr & ~1) + i, byte)
                                 for i, byte in enumerate(x.to_bytes(2, "big"))
                                 if y & (0xff00 >> (8*i)))
                else:
                    count += 1
                    if count >= limit:
                        raise ValueError("HOST reached WTR_MAX, recapture with a higher cap")
                    if x not in (1, 2, 4) or y >= 1 << (8*x):
                        raise ValueError("invalid HOST width or value")
                    data = tuple(enumerate(y.to_bytes(x, "big"), addr))
                yield irq, pc, data
            except ValueError as exc:
                raise ValueError(f"{path}:{number}: {exc} ({line.strip()})") from exc
    if irq != last + int(mame):
        raise ValueError(f"{path}: incomplete IRQ window, last marker {irq}")


def visible(data, legacy):
    return tuple((a, b) for a, b in data if not legacy or not (
        0xff2300 <= a <= 0xff245f or 0xff0000 <= a < 0xff0208 or a == 0xff4406))


def transactions(rows, legacy):
    for irq, pc, data in rows:
        part = visible(data, legacy)
        if pc is None or part:
            yield irq, pc, part


def show(item):
    if item is None:
        return "EOF"
    irq, pc, data = item
    if pc is None:
        return f"IRQ {irq} boundary"
    writes = " ".join(f"{a:x}={v:02x}" for a, v in data)
    return f"IRQ {irq} pc={pc:x} {writes}"


def compare(host, mame, first, last, limit=2000000, legacy=False):
    if first < 0 or last < first or limit <= 0 or host.samefile(mame):
        raise ValueError("require distinct inputs, an ordered IRQ window and positive cap")
    left = transactions(records(host, False, first, last, limit), legacy)
    right = transactions(records(mame, True, first, last, limit), legacy)
    count = 0
    while True:
        a, b = next(left, None), next(right, None)
        if a is None and b is None:
            break
        # A single HOST long can arrive as two bus words in either order.
        # Never sort separate stores from repeated executions of the same PC.
        if a and b and len(a[2]) == 4 and len(b[2]) == 2 and a[:2] == b[:2]:
            second = next(right, None)
            if second and second[:2] == b[:2] and len(second[2]) == 2:
                pair = b[2] + second[2]
                if b[2][0][0] == a[2][2][0]:
                    pair = second[2] + b[2]
                b = (*b[:2], pair)
        if a != b:
            raise ValueError(f"after {count} matched bytes: HOST {show(a)} | MAME {show(b)}")
        count += len(a[2])
    if not count:
        raise ValueError("no comparable writes")
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", type=Path)
    parser.add_argument("mame", type=Path)
    parser.add_argument("--first", required=True, type=int)
    parser.add_argument("--last", required=True, type=int)
    parser.add_argument("--wtr-max", type=int, default=2000000)
    parser.add_argument("--legacy-mask", action="store_true", help="historical diagnostic exclusions")
    args = parser.parse_args()
    try:
        n = compare(args.host, args.mame, args.first, args.last, args.wtr_max, args.legacy_mask)
    except (ValueError, OSError) as exc:
        sys.exit(f"FAIL {exc}")
    print(f"IRQ {args.first}..{args.last} matched {n} byte writes including PC, legacy mask={args.legacy_mask}")


if __name__ == "__main__":
    main()
