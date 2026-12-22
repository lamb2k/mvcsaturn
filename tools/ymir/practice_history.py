"""Compare verified two-team input histories without assuming one read per poll."""
from dataclasses import dataclass

from fight_entry import SLOTS


@dataclass(frozen=True)
class HistoryComparison:
    lengths: tuple[int, int]
    first_order: int | None
    first_history: int | None
    shifted_reads: tuple[int, ...]


def compare_histories(take, replay):
    """Use a list per delivered sample, including samples with no reads.

    Each read is (actor address, previous word, current word) in observed
    order. Supply a continuous window with no external input-history writes.
    The first previous word of each actor is observed, not inferred.
    Verify delivery, read coverage and the actual stores independently.
    A match says nothing about wall time, random state or other game state.
    """
    if not take or len(take) != len(replay):
        raise ValueError("different or empty delivery windows")

    def flatten(groups):
        stream = []
        history = {}
        for sample, group in enumerate(groups):
            for actor, previous, current in group:
                if type(actor) is not int or actor not in SLOTS:
                    raise ValueError("unknown fighter")
                if any(type(v) is not int or v & ~0x77f for v in (previous, current)):
                    raise ValueError("invalid gameplay word")
                if actor in history and previous != history[actor]:
                    raise ValueError("discontinuous fighter history")
                history[actor] = current
                stream.append((sample, actor, previous, current))
        if not all(set(history).intersection(team) for team in (SLOTS[:2], SLOTS[2:])):
            raise ValueError("both teams required")
        return stream

    a, b = flatten(take), flatten(replay)
    end = min(len(a), len(b)) if len(a) != len(b) else None
    order = next((i for i, (x, y) in enumerate(zip(a, b)) if x[1] != y[1]), end)
    history = next((i for i, (x, y) in enumerate(zip(a, b)) if x[1:] != y[1:]), end)
    # Beyond the first differing read the two ordinals may refer to different events.
    shifted = tuple(i for i, (x, y) in enumerate(zip(a, b))
                    if (history is None or i < history) and x[0] != y[0])
    return HistoryComparison((len(a), len(b)), order, history, shifted)
