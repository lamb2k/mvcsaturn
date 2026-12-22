"""Bracket boss phase changes at pad requests within verified attempts."""
from bisect import bisect_left


def phases(values, attempts):
    """Use body_watch and the same receipt's validated boss_attempts.

    Keep a loss exit out of the fight and include the award request.
    A capped tail can extend past the last detailed health sample.
    No inference about intervening fields or who dealt damage.
    """
    fields = list(values)
    if (not fields or any(type(f) is not int or f < 1 for f in fields)
            or any(b <= a for a, b in zip(fields, fields[1:]))):
        raise ValueError("invalid request order")
    result = []
    prior = 0
    for a in attempts:
        entry, loss, award = a["entry"], a["loss"], a["award"]
        if (type(entry) is not int or entry <= prior or entry not in values
                or (loss is not None and award is not None)
                or any(f is not None and (type(f) is not int or f not in values)
                       for f in (loss, award))):
            raise ValueError("invalid attempt order or endpoint")
        if result and result[-1]["award"] is not None:
            raise ValueError("retry after award")
        prior = loss or award or fields[-1]
        stop = prior - int(loss is not None)
        if not entry <= a["last"] <= stop or values.get(a["last"]) != a["hp"]:
            raise ValueError("inconsistent last observation")
        full = refill = damage = zero = prev = None
        for i in range(bisect_left(fields, entry), bisect_left(fields, stop+1)):
            f = fields[i]
            hp = values[f]
            if type(hp) is not int or not 0 <= hp <= 144:
                raise ValueError("invalid body health")
            if full is None:
                if hp == 144:
                    full = f
            elif hp > values[prev]:
                if refill or hp != 144 or not 0 < values[prev] < 96:
                    raise ValueError("unexpected health increase")
                refill = (prev, f)
            elif refill and hp < 144 and zero is None:
                if hp == 0:
                    zero = (prev, f)
                elif damage is None:
                    damage = (prev, f)
            prev = f
        if a["full"] is not None and (full is None or full > a["full"]
                                       or values.get(a["full"]) != 144):
            raise ValueError("missing full health")
        bounds = a["refill_window"]
        if bounds and (not refill or not bounds[0] <= refill[0] < refill[1] <= bounds[1]):
            raise ValueError("refill outside observed window")
        if a["second_damage"] is not None and (not damage or damage[1] > a["second_damage"]):
            raise ValueError("missing second damage")
        if award and (not damage or not zero or values[award] != 0 or a["last"] != award):
            raise ValueError("award lacks second-bar evidence")
        result.append(dict(entry=entry, full=full, refill=refill, damage=damage,
                           zero=zero, last=(prev, values[prev]), award=award, loss=loss))
    return result


def post_award(values, samples, award):
    """Check every observed body value until mode 28 or the capture cut."""
    end = next((r for r in samples if r[0] > award and r[2] != 8), None)
    if end is not None and (end[2] != 28 or end[0] not in values):
        raise ValueError("unexpected mode after award")
    if award not in values:
        raise ValueError("missing award request")
    last = None
    for field, hp in values.items():
        if field >= award and (end is None or field <= end[0]):
            if hp != 0:
                raise ValueError(f"nonzero boss health after award at {field}")
            last = field
    return dict(through=last, ending_entry=None if end is None else end[0])


def report(folder, batch_sha, part_sha, iso_sha):
    """Use only a closed, matched receipt with a body watch."""
    import ladder_receipt
    import ladder_replay

    checked = ladder_receipt.report(folder, batch_sha, part_sha, iso_sha)
    if "watch.txt" not in checked["receipt"]["streams"]:
        raise ValueError("missing body watch")
    pads, _, _ = ladder_replay.capture(folder)
    values = ladder_receipt.body_watch(pads, (folder / "watch.txt").read_text().splitlines(), {})
    result = phases(values, checked["coverage"]["boss_attempts"])
    if result and result[-1]["award"] is not None:
        result[-1]["post_award"] = checked["coverage"]["post_award"]
    if ladder_receipt.verify(folder, batch_sha, part_sha, iso_sha) != checked["receipt"]:
        raise ValueError("receipt changed")
    return result
