"""Read a passive slave loader trace and identify whole fields with no calls.

The single open file can remain open between reads. Idle fields inside that
interval are excluded. Field numbers identify the frame being executed.
This cannot establish transfer deadlines or the availability of the CPU.
"""
import csv
from collections import Counter


def audit(lines, first, stop, *, closed_tail=False):
    """Summarize [first, stop). Include trace context before and after it.

    Start tracing between calls. File ownership at trace start is unknown
    until a close or a successful open. Ignore an unfinished call after stop.
    For closed_tail, validate through the final return. The caller must
    establish the next boundary independently, e.g. with producer pins.
    """
    if first < 0 or stop <= first:
        raise ValueError("empty loader window")
    rows = csv.DictReader(lines, delimiter=" ")
    current = None
    pending = None
    previous = -1
    idle_since = None
    gaps = []
    reads = Counter()
    addresses = {}
    async_read = False
    stopped = False
    for row in rows:
        if None in row or None in row.values():
            raise ValueError("incomplete loader record")
        f, op, pc, pr, sectors, result = (int(row[k]) for k in
                                         ("field", "op", "pc", "pr", "sectors", "result"))
        if f < previous or not 0 <= op <= 6:
            raise ValueError("invalid loader order or operation")
        previous = f
        if f >= stop:
            stopped = True
            break
        if row["state"] == "begin":
            if pending or addresses.setdefault(op, pc) != pc or not pr:
                raise ValueError("nested call or changed entry")
            if op == 0:
                if current or row["name"] == "-":
                    raise ValueError("overlapping or unnamed open")
                if idle_since is not None and max(first, idle_since) < f:
                    gaps.append((max(first, idle_since), f))
                idle_since = None
            elif current == "":
                raise ValueError("operation on a closed file")
            pending = op, pr, f, row["name"], sectors
            continue
        if row["state"] != "end" or not pending or pending[:2] != (op, pc):
            raise ValueError("unmatched loader return")
        _, _, begin, name, count = pending
        pending = None
        if op not in (2, 6) and result < 0:
            raise ValueError(f"loader failure at {begin}")
        if op == 0:
            current = name
        elif op == 2:
            if async_read:
                raise ValueError("close with transfer outstanding")
            current = ""
            idle_since = f + 1
        elif op in (1, 4):
            if async_read or not 0 < count <= 4096:
                raise ValueError("invalid transfer")
            if begin >= first:
                reads[current or "?"] += count
            async_read = op == 4
        elif op == 5:
            if current and (not async_read or result not in (0, 1)):
                raise ValueError("invalid asynchronous poll")
            async_read = not result
        elif op == 6:
            async_read = False
        elif async_read:
            raise ValueError("seek during transfer")
    if closed_tail:
        if stopped or previous != stop - 1 or pending is not None:
            raise ValueError("expected final return on last field")
    elif not stopped:
        raise ValueError("missing trace event at or beyond window end")
    if idle_since is not None and max(first, idle_since) < stop:
        gaps.append((max(first, idle_since), stop))
    return gaps, dict(reads)


def file_spans(lines, first, stop):
    """Clip verified open-entry to close-return spans to an NTSC field gap.

    Return (name, start, end) in absolute scanlines, with VCNT 232 at
    each field boundary. Start at a known open before the gap. Include
    a later event after any overlapping close. Ownership includes time between polls.
    It cannot establish CPU stalls or time saved by removing a read.
    """
    if first < 0 or stop <= first:
        raise ValueError("empty loader window")
    trace = list(lines)
    left, right = first * 263, stop * 263
    spans = []
    opened = previous = None
    for row in csv.DictReader(trace, delimiter=" "):
        if None in row or None in row.values():
            raise ValueError("incomplete loader row")
        field, line = int(row["field"]), int(row["line"])
        now = field * 263 + (line - 232) % 263
        if not 0 <= line < 263 or (previous is not None and now < previous):
            raise ValueError("invalid loader clock")
        if previous is None and (now > left or row["state"] != "begin" or row["op"] != "0"):
            raise ValueError("missing loader context")
        previous = now
        if now >= right and opened is None:
            audit(trace, first, stop)
            return spans
        if row["state"] == "begin" and row["op"] == "0":
            if opened is not None:
                raise ValueError("overlapping files")
            opened = row["name"], now
        elif row["state"] == "end" and row["op"] == "2":
            if opened is None:
                raise ValueError("missing open")
            name, begin = opened
            opened = None
            if now > left and now > begin:
                spans.append((name, max(left, begin), min(right, now)))
            if now >= right:
                audit(trace, first, field + 1)
                return spans
    raise ValueError("missing loader tail")


def missed_handoffs(samples, lines):
    """Join automatic 60-mode misses to loader ownership on the slave.

    Pipeline samples are taken after each field. Loader rows use the field
    being executed. An interval can contain several missed game handoffs.
    Attribute a whole interval only when it has a single owner throughout.
    File ownership alone cannot distinguish a blocking read from a poll.
    """
    it = iter(samples)
    prev = next(it, None)
    trace = list(lines)
    if prev is None or prev["force"] or prev["miss60"] < 0 or prev["mode"] not in (0, 1):
        raise ValueError("need automatic pipeline samples")
    intervals = []
    for row in it:
        start, stop = prev["field"], row["field"]
        n = row["miss60"] - prev["miss60"]
        if (stop != start + 1 or row["force"] or row["mode"] not in (0, 1)
                or n < 0 or n > row["flips"] - prev["flips"]):
            raise ValueError("missing or inconsistent pipeline interval")
        if n:
            spans = file_spans(trace, start, stop)
            owner = None
            if len(spans) == 1 and spans[0][1:] == (start * 263, stop * 263):
                owner = spans[0][0]
            intervals.append(dict(field=start, misses=n, owner=owner,
                                  spans=[(name, b-a) for name, a, b in spans]))
        prev = row
    return intervals


def worst_windows(report, lines):
    """Join every tied maximum in field_gaps.report to loader ownership."""
    trace = list(lines)
    for key in ("tick", "spriteHash", "playfield"):
        metric = report[key]
        for gap in metric["gaps"]:
            if gap["fields"] != metric["max_gap"]:
                continue
            spans = file_spans(trace, gap["start"], gap["end"])
            totals = Counter()
            for name, begin, end in spans:
                totals[name] += end - begin
            yield dict(metric=key, gap=gap, spans=spans, lines=totals,
                       unowned=gap["fields"] * 263 - sum(totals.values()))


def decode_slots(gaps, polls, first, stop, min_lines):
    """Candidate fields with consecutive idle-loop samples and no file.

    polls maps field to an iterable of scanlines. A loop visit does not
    prove spare cycles or permission to delay an incoming request.
    """
    if first < 0 or stop <= first or min_lines < 1:
        raise ValueError("bad decode window")
    eligible = []
    previous = -1
    for begin, end in gaps:
        if begin < previous or end <= begin:
            raise ValueError("invalid idle intervals")
        previous = end
        for field in range(max(begin, first), min(end, stop)):
            last = -2
            count = 0
            for line in sorted(set(polls[field])):
                count = count + 1 if line == last + 1 else 1
                if count >= min_lines:
                    eligible.append(field)
                    break
                last = line
    return eligible

def master_fills(lines, first, stop):
    """Yield (start, end, ROMD sector, offset, bytes, slot) from master798.

    Endpoints are elapsed scanlines including service work. Only whole
    successful calls inside [first, stop) are returned. NTSC gate only.
    """
    if first < 0 or stop <= first:
        raise ValueError("empty master window")
    pending = None
    previous = -1
    entry = None
    for row in csv.DictReader(lines, delimiter=" "):
        if None in row or None in row.values():
            raise ValueError("truncated or oversized master trace row")
        field, line, pc, pr = (int(row[k]) for k in ("field", "line", "pc", "pr"))
        if not 0 <= line < 263:
            raise ValueError("unexpected NTSC line")
        now = field * 263 + (line - 232) % 263
        if now < previous:
            raise ValueError("backwards master clock")
        previous = now
        if row["state"] == "begin":
            if entry is None:
                entry = pc
            if pending or pc != entry or not pr:
                raise ValueError("nested fill or changed entry")
            p, g, slot, length = (int(row[k]) for k in ("p", "g", "slot", "len"))
            if not (0 <= p < 1024 and 0 <= g < 64 and g % 16 == 0 and
                    length in (1024, 2048, 3072, 4096) and
                    (g * 64 + length <= 4096 or (g == 32 and length == 4096 and p < 1023))
                    and slot >= 0):
                raise ValueError("invalid fill geometry")
            pending = now, pr, p, g, slot, length
        elif row["state"] == "end" and pending:
            start, ret, p, g, slot, length = pending
            if pc != ret or int(row["result"]) != 1:
                raise ValueError("failed fill or mismatched return")
            if start >= first * 263 and field < stop:
                yield start, now, 3 * p + g // 32, g % 32 * 64, length, slot
            pending = None
        else:
            raise ValueError("unpaired master trace")
    if pending and pending[0] < stop * 263:
        raise ValueError("incomplete fill")
