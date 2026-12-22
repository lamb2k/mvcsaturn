"""Reconcile a verified miss stream with one sampled Classic fight.

Check manifests and matching route, image and inputs before calling.
The ladder counter can lag a request. Only flag a request later than
its published count, never require publication in its request field.
"""


def fight_gaps(ladder, requests, *, stage):
    """Accept integer (field, mode, stage, missing) and (field, count, key) rows.

    Use original counter ordinals, including the pre-burst offset. The
    caller supplies one fight starting at its entry sample. An optional
    non-fight row records the observed exit. Its counter is kept separate
    because it may already include transition art. A zero gap covers
    sampled counter increments only, never pixels or unsampled draws.
    """
    samples = list(ladder)
    if len(samples) < 2 or tuple(samples[0][1:3]) != (8, stage):
        raise ValueError("need fight entry and a later sample")
    first, _, _, base = samples[0]
    prev, before = -1, 0
    fight = []
    for i, (field, mode, scene, missing) in enumerate(samples):
        if not (prev < field and before <= missing <= 0xffffffff):
            raise ValueError("field or counter reversed")
        if mode == 8:
            if scene != stage:
                raise ValueError("stage changed in fight")
            fight.append((field, missing))
        elif i != len(samples) - 1:
            raise ValueError("multiple fights or transition rows")
        prev, before = field, missing
    last, final = fight[-1]
    if first == last:
        raise ValueError("missing in-fight sample")
    cursor = base
    keys = set()
    prev = first
    gaps = []
    pos = 0
    for field, count, key in requests:
        if not (prev <= field <= last and cursor < count <= final
                and 0 <= key < 0x40000):
            raise ValueError("request order, range or key")
        while fight[pos][1] < count:
            pos += 1
        if field > fight[pos][0]:
            raise ValueError("request after publication")
        if count > cursor + 1:
            gaps.append((cursor + 1, count - 1))
        prev, cursor = field, count
        keys.add(key)
    if cursor != final:
        gaps.append((cursor + 1, final))
    return dict(first=first, last=last, baseline=base, increments=final - base,
                distinct=len(keys), uncovered=gaps,
                exit_field=None if last == samples[-1][0] else samples[-1][0],
                transition_increments=before - final)


ROLES = ("team1", "team2", "helper1", "helper2")
PREFIX = ("ladder.tsv", "pads.bin", "route.txt", "progress.tsv")


def roster_window(raw, ladder, *, entry, end, stage, picks):
    """Check MVC2366 pre-frame records against the independent ladder.

    Return observations through the field preceding the observed exit, plus the
    master CPU clock and miss count for every field including the exit.
    A bus/CPU discrepancy is a finding, never silently pick one view.
    """
    import csv
    import struct

    record = struct.Struct("<11I")
    if end <= entry or len(raw) != (end - entry) * record.size:
        raise ValueError("incomplete roster")
    checkpoints = {}
    for row in csv.DictReader(ladder.decode("ascii").splitlines(), delimiter="\t"):
        f = int(row["field"])
        if entry <= f < end:
            if checkpoints and f <= last:
                raise ValueError("unordered ladder")
            checkpoints[f] = tuple(int(row[k]) for k in ("gf", "missing", "teamB", "mode", "stage"))
            last = f
    if entry not in checkpoints:
        raise ValueError("missing entry sample")
    exit_field = next((f for f, v in checkpoints.items() if v[3] != 8), None)
    if exit_field is None or exit_field == entry:
        raise ValueError("missing fight or exit")
    roles, boundaries = [], []
    last_gf = last_count = 0
    for expected, row in enumerate(record.iter_unpack(raw), entry):
        f, gf, count, a, b, h1, h2, mode, scene, cpu_gf, cpu_count = row
        if (f != expected or not last_gf <= gf <= 65535 or count < last_count
                or (gf, count) != (cpu_gf, cpu_count)):
            raise ValueError("roster clock or counter drift")
        if f in checkpoints and checkpoints[f] != (gf, count, b, mode, scene):
            raise ValueError("roster differs from ladder")
        if f < exit_field:
            if (mode, scene, h1, h2) != (8, stage, *picks):
                raise ValueError("fight mode, stage or helper changed")
            roles.extend((f, role, value) for role, value in zip(ROLES, (a, b, h1, h2)))
        boundaries.append((f, cpu_gf, cpu_count))
        last_gf, last_count = gf, count
    return roles, boundaries


def check_boundaries(boundaries, events, service, *, prior=0):
    """Cross-check the old service overlap and close each new miss interval."""
    from partner_misses import SERVICE

    if len(service) % SERVICE.size:
        raise ValueError("partial service record")
    old = [(r[2], r[12], r[28]) for r in SERVICE.iter_unpack(service) if not r[0]]
    overlap = [r for r in boundaries if 7000 <= r[0] < 11000]
    if len(overlap) != 4000 or old != overlap:
        raise ValueError("different service prefix")
    if not 0 <= prior <= len(events) or (prior and boundaries[0][0] != 7000):
        raise ValueError("invalid service-only offset")
    if any(e["field"] >= boundaries[0][0] or e["gf"] > boundaries[0][1] for e in events[:prior]):
        raise ValueError("prior miss outside service prefix")
    i = prior
    for f, gf, count in boundaries:
        while i < len(events) and events[i]["field"] < f:
            if events[i]["field"] != f - 1 or events[i]["gf"] > gf:
                raise ValueError("miss outside field interval")
            i += 1
        if count != i or (i < len(events) and events[i]["gf"] < gf):
            raise ValueError("wrong miss count or clock")
    if i != len(events):
        raise ValueError("unclosed final miss")


def stage8_extension(control, capture, opening, service):
    """Verify MVC2366 against the longer Ladder log and MVC1915 opening.

    Supply hash-checked (image digest, files) pairs. Only the initial
    4,000 service samples are independent of the new roster observer.
    """
    import partner_misses as pm
    import partner_origins as po

    image, files = capture
    miss, snap, distinct, origin = ("miss1870.bin", "snap1870.bin", "distinct1870.bin", "origin1915.bin")
    if image != opening[0] or image != control[0]:
        raise ValueError("different Stage 8 media")
    for name in (*PREFIX, "watch.txt", "state.txt", miss, snap, distinct, origin):
        if not opening[1][name] or not files[name].startswith(opening[1][name]):
            raise ValueError("changed opening: " + name)
    for name in ("watch.txt", "state.txt"):
        if not control[1][name].startswith(files[name]):
            raise ValueError("different control: " + name)
    prior = opening[1]
    first = pm.check(prior[miss], prior[snap], prior[distinct], service,
                     stage=8, picks=(60, 68))
    first_origins = po.check(prior[origin], first)
    if len(first) != 554 or sum(o["prefetch"] for o in first_origins) != 36:
        raise ValueError("different Stage 8 opening")
    roles, clock = roster_window(files["roster2366.bin"], control[1]["ladder.tsv"],
                                 entry=5709, end=15500, stage=8, picks=(60, 68))
    # Adapt the new three-column samples to the original decoder's layout.
    # It consumes only the field, game counter and miss counter at boundaries.
    suffix = bytearray()
    for f, gf, count in clock:
        if f >= 11000:
            row = [0] * 44
            row[2], row[12], row[28] = f, gf, count
            suffix.extend(pm.SERVICE.pack(*row))
    events = pm.check(files[miss], files[snap], files[distinct], service + suffix,
                      stage=8, picks=(60, 68), end=15500)
    check_boundaries(clock, events, service)
    origins = po.check(files[origin], events)
    requests = [(e["field"], i, e["key"]) for i, e in enumerate(events, 1)]
    report = reconcile_fight(control, capture, requests, entry=5709, stage=8, roster=roles,
                             roster_through=15345)
    if (report["exit_field"] != 15346 or report["increments"] != 562
            or report["uncovered"] or len(events) != 562):
        raise ValueError("incomplete Stage 8 control")
    return report, events, origins


def reconcile_fight(control, capture, requests, *, entry, stage, roster=(), links=(),
                    roster_through=None):
    """Join one control fight to a verified request capture on the same image.

    control and capture are (ISO SHA256, filename -> bytes). Verify both
    manifests externally. Entry is an actual ladder field. Pass requests
    as in fight_gaps from this fight in the shorter capture. Roster rows
    are (field, role, ID) for every observed field, with packed team words
    and roulette words. Do not interpolate between samples.

    Optional links are (ordinal, key, role, ID, art, command, display).
    Supply only independently verified actor bindings. Art means a matching
    decoded tile at the actual draw, command means a correlated submitted
    command, display means its list was shown. Do not use offline pack
    hits, read-ahead or crop tests as links. No pixel verdict is possible.
    """
    import csv

    image, full = control
    other, short = capture
    if (image != other or len(image) != 64
            or any(c not in "0123456789abcdef" for c in image)):
        raise ValueError("need the same verified image")
    for name in PREFIX:
        if not short.get(name) or not full.get(name, b"").startswith(short[name]):
            raise ValueError("unmatched route prefix: " + name)

    def rows(raw):
        for r in csv.DictReader(raw.decode("ascii").splitlines(), delimiter="\t"):
            yield tuple(int(r[k]) for k in ("field", "mode", "stage", "missing", "teamB"))

    if not short["ladder.tsv"].endswith(b"\n"):
        raise ValueError("partial ladder row")
    captured = list(rows(short["ladder.tsv"]))
    if not captured:
        raise ValueError("empty capture ladder")
    limit, _, _, ceiling, _ = captured[-1]
    samples = []
    previous = None
    opponents = {}
    for field, mode, scene, count, team in rows(full["ladder.tsv"]):
        if field < entry:
            previous = mode
            continue
        if not samples and (field != entry or previous in (None, 8) or limit < field):
            raise ValueError("missing fight entry")
        samples.append((field, mode, scene, count))
        if mode != 8:
            break
        opponents[field] = team
    events = list(requests)
    result = fight_gaps(samples, events, stage=stage)
    if roster_through is None:
        roster_through = result["last"]
    elif (result["exit_field"] is None or limit < result["exit_field"]
          or not result["last"] <= roster_through < result["exit_field"]):
        raise ValueError("roster extension requires observed exit")
    result["roster_through"] = roster_through
    if any(field > limit or count > ceiling for field, count, _ in events):
        raise ValueError("request beyond matched ladder")
    identities = {role: {} for role in ROLES}
    for field, role, value in roster:
        if (role not in identities or not entry <= field <= roster_through
                or field in identities[role] or type(value) is not int
                or not 0 <= value < (0x100000000 if role.startswith("team") else 0x10000)):
            raise ValueError("invalid roster observation")
        identities[role][field] = value
    for field, value in opponents.items():
        if identities["team2"].setdefault(field, value) != value:
            raise ValueError("opponent disagrees with ladder")
    bound = {}
    by_count = {n: (field, key) for field, n, key in events}
    for n, key, role, value, art, command, display in links:
        if n in bound or n not in by_count or role not in identities:
            raise ValueError("unmatched actor link")
        field, actual = by_count[n]
        if key != actual or field not in identities[role] or identities[role][field] != value:
            raise ValueError("wrong key or actor")
        if (any(type(v) is not bool for v in (art, command, display))
                or command and not art or display and not command):
            raise ValueError("broken presentation chain")
        bound[n] = (role, art, command, display)

    # A missing actor binding is itself an evidence gap. Keep this
    # separate from links that exist but stop short of presentation.
    result["first_missing"] = {}
    for i, label in enumerate(("actor", "art", "command", "display")):
        n = next((n for _, n, _ in events if n not in bound or not bound[n][i]), None)
        if gaps := result["uncovered"]:
            n = gaps[0][0] if n is None else min(n, gaps[0][0])
        result["first_missing"][label] = n

    result["roles"] = {}
    for role, observations in identities.items():
        seen = sorted(observations)
        missing = next((entry + i for i, f in enumerate(seen) if f != entry + i),
                       entry + len(seen))
        attributed = [(n, flags) for n, (who, *flags) in bound.items() if who == role]
        result["roles"][role] = dict(
            ids=sorted(set(observations.values())), samples=len(seen),
            first_unknown=missing if missing <= roster_through else None,
            attributed=len(attributed),
            first_unverified={label: min((n for n, flags in attributed if not flags[i]),
                                         default=None)
                              for i, label in enumerate(("art", "command", "display"))})
    result["unassigned"] = len(events) - len(bound)
    result["first_unassigned"] = next((n for _, n, _ in events if n not in bound), None)
    return result
