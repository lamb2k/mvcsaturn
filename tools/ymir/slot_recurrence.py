"""Measure observed owner arrivals in adjacent complete tick intervals."""
from collections import Counter
from typing import NamedTuple


class Sample(NamedTuple):
    field: int
    tick: int
    owners: tuple[int | None, ...]
    pending: tuple[int, int] | None  # group and zero-based index in owners
    context_ok: bool


def recurrence(samples):
    """Use [a,b) and [b,c) with three unit advances. No inferred transfers.

    The caller supplies one contiguous phase with verified group mapping.
    Empty slots use None. A group moving directly between slots is counted
    separately from a group absent at a sampled boundary before returning.
    """
    result = Counter()
    previous = None
    recent = []
    for row in samples:
        owners = row.owners
        groups = [g for g in owners if g is not None]
        if (not owners or any(type(x) is not int or x < 0
                              for x in (row.field, row.tick, *groups))
                or len(groups) != len(set(groups)) or type(row.context_ok) is not bool):
            raise ValueError("invalid sample or duplicate group")
        if row.pending is not None:
            group, index = row.pending
            if (type(group) is not int or group < 0 or type(index) is not int
                    or not 0 <= index < len(owners)):
                raise ValueError("invalid pending request")
        if previous is not None:
            step = row.tick - previous.tick
            if (row.field != previous.field + 1 or step < 0
                    or len(owners) != len(previous.owners)):
                raise ValueError("discontinuous samples")
            if step:
                if len(recent) == 2:
                    (first, left), (second, right) = recent
                    if (first, second, step) != (1, 1, 1):
                        result["multistep"] += 1
                    elif not row.context_ok or any(not r.context_ok for r in left + right):
                        result["bad_context"] += 1
                    else:
                        _count(left, right, result)
                    recent.pop(0)
                recent.append((step, [previous]))
            if recent:
                recent[-1][1].append(row)
        previous = row
    return dict(result)


def _arrivals(rows):
    for before, after in zip(rows, rows[1:]):
        for index, group in enumerate(after.owners):
            if group is not None and before.owners[index] != group:
                yield group, index, before


def _count(left, right, result):
    prior = {group for group, _, _ in _arrivals(left)}
    repeated = set()
    result["pairs"] += 1
    result["fields"] += len(right) - 1
    runs = _request_runs(right)
    for group, index, before in _arrivals(right):
        result["arrivals"] += 1
        if group in prior:
            repeated.add(group)
            result["repeated"] += 1
            result["previously_absent"] += group not in before.owners
            result["preceded_by_request"] += before.pending == (group, index)
            if group not in before.owners and before.pending == (group, index):
                if before.field not in runs:
                    result["pending_at_arrival"] += 1
                    continue
                length, bounded = runs[before.field]
                result["request_fields"] += length
                if bounded:
                    result["bounded_request_fields"] += length
                    result["bounded_requests"] += 1
    result["distinct_repeats_per_pair_sum"] += len(repeated)
    result["pairs_with_repeats"] += bool(repeated)


def _request_runs(rows):
    """Match only the last pending sample before a change of descriptor.

    The first row is the predecessor of this interval. A run present
    there has an unknown start within the earlier interval or before it.
    Never count the predecessor toward elapsed fields.
    """
    runs = {}
    start = 0
    for i, (before, after) in enumerate(zip(rows, rows[1:])):
        if before.pending != after.pending:
            if before.pending is not None:
                runs[before.field] = (i + 1 - max(1, start), start > 0)
            start = i + 1
    return runs
