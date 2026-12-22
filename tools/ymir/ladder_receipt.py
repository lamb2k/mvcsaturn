"""Bind ladder telemetry to independently retained batch and child receipts."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

import ladder_boss
import ladder_controls
import ladder_progress
import ladder_replay


STREAMS = ("progress.tsv", "ladder.tsv", "pads.bin", "route.txt", "state.txt")


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate receipt key")
    return obj


def _verified(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"digest mismatch: {path.name}")
    return data


def _receipt(folder, digest):
    data = _verified(folder / "manifest.jsonl", digest)
    if not data.endswith(b"\n"):
        raise ValueError("partial receipt")
    events = [json.loads(line, object_pairs_hook=_unique) for line in data.splitlines()]
    names = [e["event"] for e in events]
    if names[:1] != ["start"] or names[-1:] != ["complete"] or "failed" in names:
        raise ValueError("unclosed receipt")
    return _unique([(event["event"], event) for event in events])


def verify(folder, batch_sha, part_sha, iso_sha, *, observed=None):
    part, batch = folder.parent, folder.parent.parent
    parent = _receipt(batch, batch_sha)
    child = _receipt(part, part_sha)
    jobs = [name for name, item in parent["parts"]["jobs"].items()
            if item["folder"] == part.name]
    if (len(jobs) != 1 or child["start"]["parent"] != batch.name
            or child["start"]["pid"] != parent["start"]["pid"]):
        raise ValueError("wrong batch or job")
    launches = [k for k in child if k in ("cold", "cold1924")]
    if len(launches) != 1:
        raise ValueError("ambiguous or unsupported launch")
    launch = child[launches[0]]
    iso = launch["disc"] if "cold" in child else launch["media"]["iso"]
    if folder.name != launch["case"] or iso != iso_sha:
        raise ValueError("wrong case or image")
    order = [list(child).index(k) for k in (launches[0], "exit", "files")]
    if order != sorted(order):
        raise ValueError("receipt order")
    end = child["exit"]
    code = int((part / (folder.name + ".exit")).read_text())
    if type(end["code"]) is not int or code != end["code"] or end.get("err") or end.get("error"):
        raise ValueError("exit mismatch or error")
    if code not in ((3,) if "cold1924" in child else (0, 3)):
        raise ValueError("unsupported ladder exit")
    if (folder / "fatal.tsv").exists() or "fatal.tsv" in child["files"]["files"]:
        raise ValueError("fatal capture cannot qualify")
    script = folder.name + ".ps1"
    driver = _verified(part / script, launch["pins"][script])
    if "cold1924" in child:
        limits = re.findall(
            rb"(?m)^[ \t]*\$arguments=@\(\$env:IPL,\$env:CUEFILE,\$env:SYMFILE,"
            rb"\$env:BOT_OUT,'([0-9]+)','race',\$env:SHIM,\$env:BOTFILE\)", driver)
        if len(limits) != 1 or int(limits[0]) != launch.get("cap"):
            raise ValueError("cold1924 launcher cap mismatch")
    timed = {k: v for k, v in launch["pins"].items() if re.fullmatch(r"timed[0-9]+\.lua", k)}
    for name, digest in timed.items():
        _verified(part / name, digest)
    if "policy1919" in child and ("timed1713.lua" not in timed
                                  or timed["timed1713.lua"] != child["policy1919"]["target"]):
        raise ValueError("retry policy mismatch")
    probe_stop = {}
    if observed is not None:
        summaries = [key for key in ("progress", "status") if key in child]
        if len(summaries) != 1 or not order[1] < list(child).index(summaries[0]) < order[2]:
            raise ValueError("missing, ambiguous or misplaced route summary")
        saved = child[summaries[0]]
        if "cap" in launch or "cold1924" in child:
            cap = launch.get("cap")
            progress = observed["progress"]
            if type(cap) is not int or cap <= 0 or progress["pad_field"] > cap:
                raise ValueError("invalid ladder cap")
        if "cold1924" in child:
            if progress["wins"] < 4 and progress["pad_field"] < cap - 10:
                raise ValueError("invalid cold1924 stop")
            remaining = cap-progress["pad_field"]
            probe_stop = dict(reason="near_cap" if remaining else "at_cap",
                              fields_to_cap=remaining)
            if progress["wins"] >= 4:
                threshold = progress["win_fields"][3] + 500
                # The loop can reach its cap without another pad sample.
                first = next((f for f, _, _ in struct.iter_unpack(
                    "<III", (folder / "pads.bin").read_bytes()) if f >= threshold), None)
                if first is not None and first != progress["pad_field"]:
                    raise ValueError("cold1924 continued past fourth-win stop")
                # A missing request cannot prove either cap arrival or a
                # watchdog failure. Marker continuity is not in pads.bin.
                if first is not None:
                    probe_stop["reason"] = "fourth_win_request"
                elif remaining:
                    probe_stop["reason"] = "unobserved_tail"
                probe_stop.update(threshold=threshold, first_request=first)
        for key in ("progress", "controls"):
            if json.dumps(saved.get(key), sort_keys=True) != json.dumps(observed[key], sort_keys=True):
                raise ValueError(f"recorded {key} differs from telemetry")
    hashes = child["files"]["files"]
    if not set(STREAMS).issubset(hashes):
        raise ValueError("missing route evidence")
    if (folder / "watch.txt").exists() and "watch.txt" not in hashes:
        raise ValueError("unverified body watch")
    for name, digest in hashes.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9]+", name):
            raise ValueError("invalid evidence name")
        _verified(folder / name, digest)
    return dict(job=jobs[0], case=folder.name, iso=iso, exit=code,
                observer=launch["pins"]["ymir-s1.exe"], scripts=timed,
                streams=list(STREAMS) + (["watch.txt"] if "watch.txt" in hashes else []),
                files_checked=len(hashes), **({"probe_stop": probe_stop} if probe_stop else {}))


def _check_points(parts, hp):
    """Pinned S records give point HP and slot pointers in hexadecimal."""
    def words(key, count):
        values = [token[len(key)+1:] for token in parts if token.startswith(key + "=")]
        if len(values) != 1:
            raise ValueError("missing or duplicate " + key)
        raw = values[0].split("/")
        if len(raw) != count or any(not re.fullmatch("[0-9A-Fa-f]{1,4}", x) for x in raw):
            raise ValueError("invalid " + key)
        return tuple(int(x, 16) for x in raw)

    point = words("ptr", 2)
    for side, slots in enumerate(((0x3000, 0x3800), (0x3400, 0x3c00))):
        value, = words(f"hp{side+1}", 1)
        if point[side] not in slots or hp[2*side + slots.index(point[side])] != value:
            raise ValueError(f"conflicting P{side+1} point health at request {parts[0]}")


def health_anchors(pads, state, rows):
    """Join a closed 45-request bot log to already checked campaign rows.

    Values are (counter, mode, P1 first, P1 second, P2 body). The fourth
    actor has no independent column in this observer. Do not interpolate.
    """
    anchors = {}
    for r in rows:
        if any(not 0 <= hp <= 144 for hp in r[5:8]):
            raise ValueError(f"health outside range at field {r[0]}")
        anchors[r[0]] = (r[1], r[2], *r[5:8])
    overlap = 0
    expected = 45
    for line in state:
        parts = line.split()
        if parts[1:2] != ["S"]:
            continue
        if (int(parts[0]) != expected or expected > len(pads) or len(parts) < 5
                or not parts[2].startswith("mode=") or not parts[-1].startswith("H=")
                or any(t.startswith("H=") for t in parts[:-1])):
            raise ValueError("missing or malformed 45-request snapshot")
        field, counter, _ = pads[expected-1]
        hp = parts[-1][2:].split("/")
        if len(hp) != 4 or not all(re.fullmatch("[0-9A-Fa-f]{1,4}", v) for v in hp):
            raise ValueError("invalid health snapshot")
        hp = tuple(int(v, 16) for v in hp)
        if max(hp) > 144:
            raise ValueError("health outside range")
        mode = int(parts[2][5:])
        # Opening pointers can be uninitialized. Title entry may precede
        # the next periodic sample, so check only snapshots actually seen.
        if mode in (4, 8, 12, 16, 28, 20, 24):
            _check_points(parts, hp)
        value = (counter, mode, *hp[:3])
        if field in anchors:
            if anchors[field] != value:
                raise ValueError(f"conflicting health at {field}")
            overlap += 1
        anchors[field] = value
        expected += 45
    if expected <= len(pads):
        raise ValueError("missing final 45-request snapshot")
    return anchors, overlap


def _watch_changes(pads, lines, target):
    """The observer logs an initial word, then changes at one-based requests."""
    prior = 0
    changes = {}
    for line in lines:
        index, address, word = line.split()
        index = int(index)
        if not 1 <= index <= len(pads) or index < prior:
            raise ValueError("invalid watch timeline")
        prior = index
        if address.lower() != target:
            continue
        if index in changes or not re.fullmatch("[a-fA-F0-9]{4}", word):
            raise ValueError(f"bad {target} watch record")
        value = int(word, 16)
        if changes and changes[next(reversed(changes))] == value:
            raise ValueError(f"repeated {target} watch value")
        changes[index] = value
    if changes and 1 not in changes:
        raise ValueError(f"missing initial {target} watch value")
    return changes


def check_identity_watch(pads, lines, samples, attempts):
    """Cross-check the P2 body word only at requests in the retained stream."""
    changes = _watch_changes(pads, lines, "ff3452")
    if not changes:
        return None
    details = {row[0]: row for row in samples}
    # The seventh award still belongs to the previous opponent. Start only
    # at a validated boss entry. Detail rows include every observed mode edge.
    entries = {attempt["entry"] for attempt in attempts}
    active = False
    checked = 0
    for index, (field, _, _) in enumerate(pads, 1):
        if index in changes:
            identity = changes[index]
        row = details.get(field)
        if row is not None:
            if identity != row[9] >> 16:
                raise ValueError(f"P2 identity watch mismatch at {field}")
            if row[2] != 8:
                active = False
        if field in entries:
            active = True
        if active:
            if identity != 34:
                raise ValueError(f"boss identity changed at request {index}, field {field}")
            checked += 1
    return checked


def body_watch(pads, lines, anchors):
    """Decode FF3670 changes at one-based pad samples, never between them."""
    changes = _watch_changes(pads, lines, "ff3670")
    if not changes:
        raise ValueError("missing initial body health")
    if max(changes.values()) > 144:
        raise ValueError("invalid body health change")
    values = {}
    for index, (field, counter, _) in enumerate(pads, 1):
        if index in changes:
            hp = changes[index]
        if field in values:
            raise ValueError("duplicate pad field")
        if field in anchors and (counter, hp) != (anchors[field][0], anchors[field][-1]):
            raise ValueError(f"body watch mismatch at {field}")
        values[field] = hp
    if anchors.keys() - values.keys():
        raise ValueError("health sample outside pad timeline")
    return values


def check_winning_health(boss, values):
    """Check all retained health observations against the winning attempt only."""
    entry, award, ending = boss["entry"], boss["award"], boss["ending"][0]
    lo, hi = boss["refill_window"]
    if any(f not in values for f in (entry, boss["full"], lo, hi, boss["second_damage"], award)):
        raise ValueError("missing winning health anchor")
    if (values[boss["full"]] != 144 or values[hi] != 144 or not 0 < values[lo] < 96
            or not 0 < values[boss["second_damage"]] < 144):
        raise ValueError("contradictory winning health anchor")
    previous = None
    refill = None
    for field, hp in sorted(values.items()):
        if not entry <= field < ending:
            continue
        if not 0 <= hp <= 144 or (field >= award and hp):
            raise ValueError(f"invalid winning health at {field}")
        if previous is None:
            if hp == 144:
                previous = hp
            continue
        if hp > previous:
            if refill is not None or not (lo < field <= hi and 0 < previous < 96 and hp == 144):
                raise ValueError(f"contradictory boss refill at {field}")
            refill = field
        previous = hp
    if refill is None:
        raise ValueError("missing winning refill")
    return refill


def timeline(folder, *, watch=False, boss=None):
    """Include the detailed tail of capped attempts without inferring an outcome."""
    pads, samples, state = ladder_replay.capture(folder)
    header, *lines = (folder / "progress.tsv").read_text().splitlines()
    if header.split() != ladder_progress.HEADER:
        raise ValueError("wrong progress header")
    events = [tuple(map(int, line.split())) for line in lines]
    rows = ladder_boss.merged(events, (r[:9] + r[-1:] for r in samples), pads)
    ladder_progress.check(rows, continuous=True)
    previous = 0
    for row in rows:
        if row[8] < previous:
            raise ValueError(f"cumulative misses decreased at field {row[0]}")
        previous = row[8]
    entries = ladder_boss.fight_entries(pads, samples, state)
    # Older observers omit attempt markers. Where present, require the
    # entire ordered sequence of starts, independent of seed annotations.
    starts = [parts for line in state if (parts := line.split())[1] == "BOSS"
              and parts[-1] == "start"]
    expected = [str(e["sample"]) for e in entries if e["wins"] == 7]
    if starts and starts != [[index, "BOSS", "attempt", str(i), "start"]
                             for i, index in enumerate(expected, 1)]:
        raise ValueError("boss attempt markers disagree with fights")
    attempts = ladder_boss.boss_attempts(rows, samples, entries)
    ladder_boss.phase_counts(pads, rows, attempts)
    anchors, overlap = health_anchors(pads, state, rows)
    last = dict(zip(ladder_progress.HEADER, rows[-1], strict=True))
    result = dict(last_sample=last, fight_entries=len(entries),
                  boss_attempts=attempts,
                  health_fields=len(anchors), shared_health_fields=overlap,
                  fields_after_sample=pads[-1][0]-last["field"],
                  misses_after_progress=last["missing"]-events[-1][8])
    if watch:
        data = (folder / "watch.txt").read_bytes()
        if not data.endswith(b"\n"):
            raise ValueError("truncated watch")
        lines = data.decode().splitlines()
        values = body_watch(pads, lines, anchors)
        result["body_watch_samples"] = len(values)
        if attempts and attempts[-1]["award"] is not None:
            from boss_watch import post_award
            result["post_award"] = post_award(values, samples, attempts[-1]["award"])
        checked = check_identity_watch(pads, lines, samples, attempts)
        if checked is not None:
            result["boss_identity_requests"] = checked
    elif boss is not None:
        values = {f: sample[-1] for f, sample in anchors.items()}
    if boss is not None:
        result["observed_refill_field"] = check_winning_health(boss, values)
    return result


def report(folder, batch_sha, part_sha, iso_sha):
    receipt = verify(folder, batch_sha, part_sha, iso_sha)
    progress = ladder_progress.report(folder)
    controls = ladder_controls.report(folder, require_wins=True)
    boss = ladder_boss.report(folder) if receipt["exit"] == 0 else None
    coverage = timeline(folder, watch="watch.txt" in receipt["streams"], boss=boss)
    observed = dict(progress=progress, controls=controls)
    checked = verify(folder, batch_sha, part_sha, iso_sha, observed=observed)
    # Stop evidence is derived only after timeline validation. Compare
    # the original receipt fields independently of this derived result.
    if "probe_stop" in checked:
        coverage["probe_stop"] = checked.pop("probe_stop")
    if checked != receipt:
        raise ValueError("capture changed during review")
    return dict(receipt=receipt, progress=progress, controls=controls, coverage=coverage, boss=boss)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    for name in ("batch", "part", "iso"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    print(json.dumps(report(args.folder, args.batch, args.part, args.iso)))
