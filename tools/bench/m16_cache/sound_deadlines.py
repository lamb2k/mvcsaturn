"""Offline M17 effect scheduling diagnostic. Never changes the strict comparison.

Estimate two deliveries at +16 and +40 VB ticks (two 16-tick reads with
an 8-tick service gap). These assumptions are neither guarantees nor a
simulation of altered gameplay. Report observed reads separately.

Run on an expanded recording with python sound_deadlines.py IMAGE DIR [DIR].
Analyze the first 4000 updates. API consumers can instead pass read(name)
and the result of sound_plan.from_image(path) to analyze. Use pair for
diagnosis only. The existing strict comparison remains authoritative.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from compare import require, step_records
from effect_delays import effects
from effect_queue import EMPTY
from effect_wait import CANCEL, DEMAND, events
from sound_plan import from_image
from park_check import music
from sparse_trial import underruns

SERVICE = 0x2499438
FIRST, SECOND = 16, 40


def slack(clip, age):
    # wait_clip may retire newer sounds as soon as age 31, depending on
    # pitch and length. Do not infer an exact expiry from the clip ID.
    return (30 if clip >= 607 else 90) - age


def choose(queue, ages, sectors, *, partial, idle, space, lead, rate):
    """Return the preferred clip or None (unchanged). No future events."""
    if (len(queue) != 2 or len(set(queue)) != 2 or partial or not idle or
            not space or rate != 16000 or lead is None or
            lead - 4096 - (SECOND * rate + 59) // 60 < 18432):
        return None
    if any(not 0 <= ages.get(c, -1) <= 90 or
           not 1 <= sectors.get(c, 0) <= 10 for c in queue):
        return None
    a, b = queue
    if FIRST <= slack(b, ages[b]) < SECOND <= slack(a, ages[a]):
        return b
    return None


def playback(read, last=4000):
    """Keep first check and key-on order distinct, including same-tick ties."""
    require(last >= 4000, "Short fight")
    fields, _ = step_records(read("step.tsv"), last)
    start, end = fields[5], fields[4000]
    checked = effects(read, last)
    index = {}
    starts = []
    for line in read("voices.tsv").splitlines():
        row = line.split()
        if row[0] == b"C" or not start <= int(row[1]) < end:
            continue
        f, _, ptr, clip, due, born, now, _ = map(int, row[1:9])
        key = clip, due, born
        if key not in index:
            item = checked[len(index)]
            require((item["clip"], item["born"], item["checked_at"]) ==
                    (clip, born, f), "First check mismatch")
            item.update(due=due, play_address=ptr, last_check=f)
            index[key] = item
        item = index[key]
        if row[0] == b"Q":
            item["last_check"] = f
        else:
            item.update(start_tick=now, start_index=len(starts))
            starts.append((clip, item["occurrence"]))
    # Cancellation is per clip in phase.tsv. Do not assign it to another
    # overlapping occurrence. A missing K alone is not a confirmed drop.
    cancelled = Counter((f, c) for f, _, pc, c, age, *_ in events(read("phase.tsv"))
                        if pc != DEMAND and age == CANCEL)
    unresolved = Counter((e["last_check"], e["clip"]) for e in checked
                         if e["delay"] is None)
    for e in checked:
        key = e["last_check"], e["clip"]
        e["status"] = ("started" if e["delay"] is not None else
                       "cancelled" if cancelled[key] == unresolved[key] == 1
                       else "unresolved")
    return checked, starts


def capacity(row, queue, clips):
    """Demand two unused slots and a nonoverlapping unwrapped cache tail."""
    if row is None or list(map(int, row[8:16])) != queue:
        return False
    base, size, cursor = map(int, row[3:6])
    live = [list(map(int, e.split(b":"))) for e in row[16:]]
    need = [c for c in queue if c != EMPTY]
    end = base + cursor + sum(clips[c][2] for c in need)
    return (len(live) + len(need) <= 24 and end <= base + size and
            all(c not in need and (a + n <= base + cursor or end <= a)
                for _, c, a, n in live))


def analyze(read, meta, last=4000):
    """read(name) returns bytes. meta from sound_plan.from_image(path)."""
    clips = meta[0]
    fields, _ = step_records(read("step.tsv"), last)
    begin, end = fields[5], fields[4000]
    checked, starts = playback(read, last)
    service = {}
    for line in read("flow.tsv").splitlines():
        x = list(map(int, line.split()))
        require(len(x) == 21, "Bad service row")
        if x[2] == SERVICE:
            service.setdefault(x[0], []).append(x)
    cache = {}
    for line in read("voices.tsv").splitlines():
        x = line.split()
        if x[0] == b"C":
            cache[int(x[1])] = x
    reads = []
    previous = 0
    for line in read("ldchk.tsv").splitlines():
        x = line.split()
        require(len(x) == 9 and int(x[0]) >= previous, "Bad delivery row")
        previous = int(x[0])
        if begin <= int(x[0]) < end and x[3].startswith((b"SND", b"MUS")):
            require(x[7] == b"same", "Unverified delivery")
            reads.append(dict(field=int(x[0]), file=x[3].decode(),
                              sector=int(x[4]), count=int(x[5]), size=int(x[6])))
    age = {}
    # When several voices ask for one clip, keep the oldest observed age
    # within a field. Do not retain ages after cancellation.

    decisions = []
    for f, step, pc, clip, waited, raw, _, partial in events(read("phase.tsv")):
        if pc != DEMAND:
            if waited == CANCEL:
                age.pop(clip, None)
            else:
                prev, old = age.get(clip, (-1, 0))
                age[clip] = f, max(old, waited) if prev == f else waited
            continue
        q = [c for c in raw if c != EMPTY]
        if not begin <= f < end or len(q) < 2:
            continue
        require(all(0 <= c < len(clips) for c in q), "Unknown clip")
        ages = {c: age[c][1] + f - age[c][0] for c in q
                if c in age and f - age[c][0] <= 1}
        sectors = {c: (clips[c][1] % 2048 + clips[c][2] + 2047)//2048 for c in q}
        # Conservative when several service calls share a recorded field.
        calls = service.get(f, [])
        idle = bool(calls) and all(x[3] == 15 and x[4] == 2 and
                                   not any(x[11:14]) and x[8] == 16000 for x in calls)
        lead = min((x[6] - x[10] for x in calls), default=None)
        space = capacity(cache.get(f-1), raw, clips)
        pick = choose(q, ages, sectors, partial=partial, idle=idle,
                      space=space, lead=lead, rate=calls[0][8] if calls else 0)
        spans = {c: ("SND%02d.BIN" % (clips[c][0]*2), clips[c][1]//2048,
                     sectors[c]) for c in q}
        decisions.append(dict(field=f, update=step-1, queue=q, ages=ages,
                              spans=spans, slack={c: slack(c, age) for c, age in ages.items()},
                              sectors=sectors, lead=lead, partial=partial,
                              idle=idle, space=space, proposed_first=pick))
    return dict(checks=checked, starts=starts, deliveries=reads, decisions=decisions,
                music_start=music(read, fields[0])-fields[0],
                underruns=underruns(read("snd.tsv"), fields[0], end),
                proposals=[d for d in decisions if d["proposed_first"] is not None])


def pair(before, after):
    """Report order changes even when both measured delays are zero."""
    def order(run):
        return [(e["clip"], e["occurrence"]) for e in run["checks"]]

    def diff(a, b):
        return [i for i in range(max(len(a), len(b))) if a[i:i+1] != b[i:i+1]]

    a, b = before["starts"], after["starts"]
    common = set(a) & set(b)
    # A restored start at index zero otherwise shifts every later index.
    return dict(check_order_changes=diff(order(before), order(after)),
                common_start_order_changes=diff([x for x in a if x in common],
                                                [x for x in b if x in common]),
                start_order_changes=diff(a, b),
                lost=sorted(set(a) - set(b)), restored=sorted(set(b) - set(a)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("recordings", type=Path, nargs="+")
    args = parser.parse_args()
    table = from_image(args.image)
    runs = [analyze(lambda f: (root / f).read_bytes(), table)
            for root in args.recordings]
    print(json.dumps(dict(runs=runs, pairs=[pair(runs[0], r) for r in runs[1:]])))
