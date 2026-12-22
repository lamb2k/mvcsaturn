"""Diagnose practice playback without treating a team prefix as a global match."""
from dataclasses import dataclass

from fight_entry import SLOTS
from practice_history import HistoryComparison, compare_histories


@dataclass(frozen=True)
class TeamPrefix:
    lengths: tuple[int, int]
    common_reads: int
    shifted_reads: tuple[int, ...]
    # First unmatched (delivery, actor, previous word, current word) per arm.
    take: tuple[int, int, int, int] | None
    replay: tuple[int, int, int, int] | None


@dataclass(frozen=True)
class PlaybackHistory:
    overall: HistoryComparison
    p1: TeamPrefix
    p2: TeamPrefix


def compare_teams(take, replay):
    """Use zero-based ordinals. Include empty deliveries and both reserves.

    Require the same validation as the ordered comparison. Project each
    side separately to distinguish read interleaving from an actual change
    in that side's history. Never realign after a mismatch.
    """
    arms = [tuple(tuple(group) for group in arm) for arm in (take, replay)]
    overall = compare_histories(*arms)

    def prefix(slots):
        a, b = [[(i, *read) for i, group in enumerate(arm)
                 for read in group if read[0] in slots] for arm in arms]
        common = next((i for i, (x, y) in enumerate(zip(a, b)) if x[1:] != y[1:]),
                      min(len(a), len(b)))
        shifted = tuple(i for i in range(common) if a[i][0] != b[i][0])
        return TeamPrefix((len(a), len(b)), common, shifted,
                          a[common] if common < len(a) else None,
                          b[common] if common < len(b) else None)

    return PlaybackHistory(overall, prefix(SLOTS[:2]), prefix(SLOTS[2:]))
