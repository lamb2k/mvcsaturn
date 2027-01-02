"""Find cartridge programs worth keeping from match setup and audit a paired replay."""
from collections import Counter
from dataclasses import dataclass
import struct

from compare import STEP, require, step_records
from slot_pressure import directory


@dataclass(frozen=True)
class Request:
    field: int
    end: int
    step: int
    group: int
    dest: int
    source: str
    pages: tuple


def requests(raw, loader, table):
    """Join outer calls to normal lookups, in-place execution and verified transfers."""
    transfers = []
    for line in loader.splitlines():
        row = line.split()
        if row[3] != b"OVL.BIN" or int(row[4]) == 0:
            continue
        group, sectors = table[int(row[4])]
        require(len(row) == 9 and row[2] == b"read" and row[7] == b"same"
                and int(row[5]) == sectors and int(row[6]) == 2048*sectors, "Bad program transfer")
        transfers.append((int(row[0]), group, "disc"))
    return match_transfers(raw, transfers)


def match_transfers(raw, transfers):
    """Match explicit, already verified completions to the nested program calls."""
    stack, events = [], []
    i = 0
    for line in raw.splitlines():
        row = line.split(b"\t")
        if row[2] not in (b"group", b"load"):
            continue
        field, step, exit_flag, g, dst = (int(row[j]) for j in (0, 1, 3, 4, 5))
        require(len(row) == 20 and exit_flag in (0, 1), "Bad slot record")
        if row[2] == b"group" and not exit_flag:
            # A slave call can accept another request after signalling completion,
            # before its own return. Preserve entry order across nested returns.
            stack.append([field, step, g, dst, len(events), None, None])
            events.append(None)
            continue
        require(stack and field >= stack[-1][0] and g == stack[-1][2], "Unpaired program load")
        current = stack[-1]
        status = current[5]
        if row[2] == b"load":
            if not exit_flag:
                require(status is None, "Duplicate lookup")
                current[5] = "pending"
            else:
                require(status == "pending" and row[7] in (b"0", b"1"), "Bad lookup")
                current[5] = "disc" if row[7] == b"0" else "copy"
                if current[5] == "disc":
                    require(i < len(transfers) and transfers[i][1] == g
                            and transfers[i][0] >= field, "Missing program read")
                    current[6] = transfers[i][0]
                    current[5] = transfers[i][2]
                    require(current[5] in ("disc", "bundle"), "Unknown program delivery")
                    i += 1
            continue
        require(dst == current[3] and status != "pending", "Incomplete program load")
        pages = [tuple(map(int, x.split(b":"))) for x in row[19].split()]
        owned = [p for p in pages if p[0] == g]
        require(len(owned) <= 1 and all(len(p) == 5 and p[2] > 0 for p in owned), "Bad run pages")
        if status in ("disc", "bundle"):
            require(current[6] <= field, "Late program transfer")
        if status is None:
            require(owned, "No matching in-place program")
        events[current[4]] = Request(current[0], field, current[1], g, dst, status or "resident",
                                     (owned[0][1], owned[0][2], owned[0][4]) if owned else ())
        stack.pop()
    require(not stack and i == len(transfers), "Incomplete program trace")
    return events


def retained_delivery(read):
    """Trace just group 234 from the original setup through its last request."""
    calls = [line for line in read("keep.tsv").splitlines() if line.split()[4] == b"234"]
    reads = [line for line in read("ldchk.tsv").splitlines()
             if line.split()[3:5] == [b"OVL.BIN", b"1440"]]
    require(reads and all(line.split()[8] == b"44b5629f8a4ba2bb" for line in reads),
            "Unexpected program 234 payload")
    return requests(b"\n".join(calls), b"\n".join(reads), {1440: (234, 8)})


def retained_requests(before, after, programs, other, *, later=False):
    """Require one bypass at step 45 in both the outer and lookup streams."""
    def entries(read, kind):
        return [(int(row[1]), int(row[4])) for row in map(bytes.split, read("keep.tsv").splitlines())
                if row[2] == kind and row[3] == b"0"]

    counts = {}
    for kind in (b"group", b"load"):
        old, new = entries(before, kind), entries(after, kind)
        require(old.count((45, 234)) == 1, "Missing or duplicate original reload")
        if kind == b"load":
            require([g for _, g in old] == programs and [g for _, g in new] == other,
                    "Unaccounted program lookup")
        old.remove((45, 234))
        counts[kind.decode()] = len(new)
        if later and kind == b"load":
            require(new.count((1616, 234)) == 1, "Missing deferred read")
            new.remove((1616, 234))
        require(old == new, "Unexpected change to program requests")
    if later:
        base, probe = retained_delivery(before), retained_delivery(after)
        require([(r.step, r.source) for r in base] == [(0, "disc"), (45, "disc"), (1616, "resident")]
                and [(r.step, r.source) for r in probe] == [(0, "disc"), (1616, "disc")]
                and base[1].pages == base[2].pages == (687, 4, 41426944)
                and probe[1].pages == (657, 4, 41304064), "Deferred program delivery mismatch")
        counts["deferred_update"] = 1615
    return counts


def profile(read, table, last):
    opening = read("ram0.bin")
    require(len(opening) == 65536 and opening[0x4113] == 3
            and struct.unpack_from(">4H", opening, 0x40b0) == (18, 36, 38, 40), "Wrong matchup")
    fields, rows = step_records(read("step.tsv"), last)
    events = requests(read("keep.tsv"), read("ldchk.tsv"), table)
    begin = [r.group for r in events if r.step == 1 and r.source == "disc"
             and fields[0] <= r.field < fields[5] and 0x2787000 <= r.dest < 0x27a7000]
    later = {r.group for r in events if fields[5] <= r.field < fields[4000] and r.source == "disc"}
    pad = STEP.index("pad")
    return tuple(row[pad] for row in rows[:4001]), events, set(begin) & later


def train(readers, ovl, only=None):
    table = directory(ovl)
    runs = [profile(read, table, last) for read, last in zip(readers, (4000, 4000, 4100), strict=True)]
    require(len({r[0] for r in runs}) == 3, "Repeated training input")
    keys = sorted(set.intersection(*(r[2] for r in runs)))
    if only is not None:
        require(only in keys, "Program was not predicted by training")
        keys = [only]
    lengths = {k: struct.unpack_from(">H", ovl, 14+8*k)[0] for k in keys}
    return dict(groups=keys, sizes=lengths, pages=sum((n+4095)//4096 for n in lengths.values()))


def audit(control, trial, table, groups):
    pads, x, _ = profile(control, table, 4000)
    other, y, _ = profile(trial, table, 4000)
    require(pads == other, "Different input")
    require([r.group for r in x] == [r.group for r in y], "Changed outer program order")
    marked = [tuple(map(int, row.split())) for row in trial("first107.tsv").splitlines()]
    require(groups and all(len(row) == 5 for row in marked)
            and sorted(row[2] for row in marked) == sorted(groups), "Wrong early admissions")
    assigned = set()
    sectors = {g: count for g, count in table.values()}
    for field, step, g, pc, old in marked:
        early = [r for r in y if r.group == g and r.step == 1]
        require(len(early) == 1 and early[0].source == "disc" and early[0].pages
                and early[0].field <= field <= early[0].end and step == 1 and old == 0
                and pc == 0x28e550, "Unverified first admission")
        ix, n, base = early[0].pages
        require(n == (sectors[g]+1)//2 and 638 <= ix and ix+n <= 691
                and base == 0x2400000+(211+ix)*4096 and assigned.isdisjoint(range(ix, ix+n)),
                "Invalid first-read pool placement")
        assigned.update(range(ix, ix+n))
        require(all(r.pages == early[0].pages for r in y if r.group == g and r.step > 1),
                "Saved program moved or dropped")
        require(not any(r.group == g and r.step == 1 and r.pages for r in x),
                "Control already saved the program")
    changes = []
    for a, b in zip(x, y, strict=True):
        if a.source != b.source:
            require(a.group in groups and a.source == "disc" and b.source == "resident"
                    and a.step == b.step and a.step > 1, "Unexpected program source change")
            changes.append((b.step-1, b.group))
    return dict(requests=len(x), control=dict(Counter(r.source for r in x)),
                trial=dict(Counter(r.source for r in y)), restored=changes)
