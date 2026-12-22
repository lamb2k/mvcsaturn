"""Check one local team KO in original IRQ snapshots, not a runtime trigger."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ResultSample:
    irq: int
    mode: int
    humans: int
    rounds: tuple
    side: int
    winner: int
    target: int
    timeout: int
    hp: tuple

    @classmethod
    def from_ram(cls, irq, ram):
        if len(ram) not in (0x10000, 0x12000):
            raise ValueError("incomplete result RAM")
        hp = tuple(int.from_bytes(ram[i:i+2], "big") for i in range(0x3270, 0x4000, 1024))
        return cls(irq, ram[0x4105], ram[0x4101], tuple(ram[0x4002:0x4004]),
                   ram[0x4004], ram[0x4005], ram[0x4097], ram[0x400d], hp)


def local_ko(rows):
    """One uninterrupted mode-8 visit through the first mode-12 sample.

    Return the IRQ of the fresh result, the one-based winning side and
    the result screen IRQ. Scope is a single-round, decisive local KO.
    Controller connectivity and the causing code path need separate taps.
    """
    if len(rows) < 3 or rows[0].irq < 0:
        raise ValueError("incomplete fight")
    winner = committed = reduced = None
    for i, s in enumerate(rows):
        if (s.irq != rows[0].irq+i or s.mode != (12 if i == len(rows)-1 else 8)
                or s.target != 1 or s.timeout or len(s.hp) != 4
                or any(h < 0 or h > 144 for h in s.hp)):
            raise ValueError("unexpected fight boundary or setup")
        if not s.winner:
            if winner or s.humans != 3 or s.rounds != (0, 0) or s.mode != 8:
                raise ValueError("missing or reset result")
            continue
        if s.winner not in (1, 2) or s.side != s.winner-1:
            raise ValueError("invalid winner")
        if winner is None:
            if not i or s.mode != 8 or s.humans != 3:
                raise ValueError("stale or late result")
            winner, committed = s.winner, s.irq
            if not all(sum(rows[i-1].hp[side::2]) for side in (0, 1)):
                raise ValueError("missing live teams before commit")
        losing_hp = s.hp[1::2] if winner == 1 else s.hp[::2]
        winning_hp = s.hp[::2] if winner == 1 else s.hp[1::2]
        if (s.winner != winner or s.rounds != (int(winner == 1), int(winner == 2))
                or sum(losing_hp) or not sum(winning_hp)):
            raise ValueError("winner, team health or round totals changed")
        if s.humans == winner and s.mode == 8:
            reduced = True
        if s.humans != (winner if reduced else 3):
            raise ValueError("wrong human mask transition")
    if not reduced:
        raise ValueError("missing pre-result mask change")
    return committed, winner, rows[-1].irq
