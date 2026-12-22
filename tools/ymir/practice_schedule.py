"""Compare previously verified seed-call streams at aligned update checkpoints."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ScheduleComparison:
    first_seed_difference: int | None
    first_count_difference: int | None
    compensating_updates: tuple[int, ...]


def compare_schedules(take, replay):
    """Each checkpoint is (update, input counter, seed, ordered call events).

    Each event is (inside_irq, before, after). The first checkpoint anchors
    both streams. The caller must verify capture coverage, sites and seed
    transitions independently. Counts do not identify individual callers.
    """
    def totals(stream):
        out = []
        irq = other = 0
        for i, (tick, counter, seed, calls) in enumerate(stream):
            if any(type(n) is not int or not 0 <= n <= limit
                   for n, limit in ((tick, 65535), (counter, 65535), (seed, 32767))):
                raise ValueError("invalid checkpoint")
            if i == 0:
                first_tick, first_counter, previous = tick, counter, seed
            if tick != (first_tick + i) % 65536:
                raise ValueError("nonconsecutive update")
            for inside, before, after in calls:
                if not i or type(inside) is not bool:
                    raise ValueError("invalid call context")
                if (type(before) is not int or before != previous or
                        type(after) is not int or not 0 <= after <= 32767):
                    raise ValueError("broken call chain")
                previous = after
                irq += int(inside)
                other += int(not inside)
            if previous != seed or counter != (first_counter + irq) % 65536:
                raise ValueError("checkpoint disagrees with call history")
            out.append((seed, irq, other))
        return out

    a, b = totals(take), totals(replay)
    if len(a) < 2 or len(a) != len(b) or a[0] != b[0]:
        raise ValueError("need matched windows and a common starting seed")
    first_seed = first_counts = None
    compensated = []
    for i, (x, y) in enumerate(zip(a, b)):
        if x[0] != y[0] and first_seed is None:
            first_seed = i
        if x[1:] != y[1:]:
            if first_counts is None:
                first_counts = i
            if x[0] == y[0] and x[1]+x[2] == y[1]+y[2]:
                compensated.append(i)
    return ScheduleComparison(first_seed, first_counts, tuple(compensated))
