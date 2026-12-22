"""Check demand in two headless SNAP object traces before comparing misses.

Input rows are field, game frame, snapshot, picks, state, command count,
then hex XY:CA pairs. Estimate visibility before HUD shifts as in sat_gfx.c.
Snapshots can be mid-copy. Coverage alone cannot certify a displayed picture,
input equivalence, or performance.
"""
import argparse
from pathlib import Path


def visible(xy, ca):
    x, y = xy >> 16, xy & 0xffff
    attr = ca & 0xffff
    if y >= 0x8000 or attr >= 0xff00:
        raise ValueError("unexpected end marker in object trace")
    code = (ca >> 16) + ((y & 0x6000) << 3)
    nx, ny = 1 + ((attr >> 8) & 15), 1 + (attr >> 12)
    if attr & 0x80:
        x += 64
        y += 16
    for ty in range(ny):
        if not -16 < ((y + 16 * ty) & 1023) - 16 < 224:
            continue
        row = ny - 1 - ty if attr & 64 else ty
        for tx in range(nx):
            if not -16 < ((x + 16 * tx) & 1023) - 80 < 352:
                continue
            col = nx - 1 - tx if attr & 32 else tx
            yield ((code & ~15) + ((code + col) & 15) + 16 * row) & 0x3ffff


def classify_demand(targets, catalog, resident):
    """Classify nonblank demand for one observed lookup order.

    catalog maps pack IDs to mvt6_extend.lengths results from one image.
    Pass only ready packs in actual lookup order. Split at changes of state.
    A length of one falls through, zero resolves to a blank. A tile hit
    still needs decode, command and scanout checks.
    """
    order = tuple(resident)
    keys = set(targets)
    if not keys or min(keys) < 0 or max(keys) >= 1 << 18:
        raise ValueError("expected nonempty 18-bit tile IDs")
    if not catalog or len(order) != len(set(order)) or set(order) - catalog.keys():
        raise ValueError("need a catalog and distinct known resident packs")
    result = {}
    for key in sorted(keys):
        holders = tuple(pack for pack, sizes in catalog.items() if sizes.get(key, 1) > 1)
        first = next((pack for pack in order if catalog[pack].get(key, 1) != 1), None)
        if first is None:
            status = "not_resident" if holders else "no_payload"
        else:
            status = "tile" if first in holders else "blank"
        result[key] = status, first, holders
    return result


def audit_requests(catalog, samples):
    """Yield (field, key, classification, next observed ready field).

    Samples are chronological (field, ordered ready pack IDs, requested keys)
    from one scene. Empty key lists are valid observations. A later hit is
    evidence of availability at that sample only, never proof of a retry.
    Preserve same-field ordering and repeated requests.
    """
    rows = [(field, tuple(order), tuple(keys)) for field, order, keys in samples]
    if not rows or rows[0][0] < 0 or any(b[0] < a[0] for a, b in zip(rows, rows[1:])):
        raise ValueError("expected chronological scene samples")
    keys = {key for _, _, demand_keys in rows for key in demand_keys}
    by_order = {order: classify_demand(keys, catalog, order)
                for order in dict.fromkeys(row[1] for row in rows)}
    next_ready = {}
    output = []
    preceding = [None] + [row[1] for row in rows[:-1]]
    for (field, order, requested), prior in zip(reversed(rows), reversed(preceding)):
        state = by_order[order]
        for key in reversed(requested):
            later = None if state[key][0] == "tile" else next_ready.get(key)
            output.append((field, key, state[key], later))
        # Only the first sample of each uninterrupted order can be the
        # earliest later hit for a miss under a different order.
        if prior == order:
            continue
        for key, (status, _, _) in state.items():
            if status == "tile":
                next_ready[key] = field
    return reversed(output)


def demand(rows, targets):
    seen = set()
    frames = 0
    previous = None
    for line in rows:
        field, gf, snap, picks, state, count, *objects = line.split()
        field = int(field)
        if previous is not None and field != previous + 1:
            raise ValueError(f"non-contiguous trace at field {field}")
        previous = field
        hits = set()
        for cell in objects:
            xy, ca = (int(word, 16) for word in cell.split(":"))
            hits.update(targets.intersection(visible(xy, ca)))
        if hits:
            frames += 1
            seen.update(hits)
    return seen, frames


def check(targets, control, candidate):
    if not targets or min(targets) < 0 or max(targets) > 0x3ffff:
        raise ValueError("expected nonempty 18-bit tile IDs")
    baseline, trial = (demand(rows, targets) for rows in (control, candidate))
    common = baseline[0] & trial[0]
    return dict(targets=len(targets), control=len(baseline[0]), candidate=len(trial[0]),
                common=len(common), control_fields=baseline[1], candidate_fields=trial[1],
                covered=common == targets)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("codes", type=Path, help="whitespace-separated hex sprite IDs")
    parser.add_argument("control", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    with args.control.open() as control, args.candidate.open() as candidate:
        result = check({int(s, 16) for s in args.codes.read_text().split()}, control, candidate)
    print(result)
    raise SystemExit(0 if result["covered"] else 1)
