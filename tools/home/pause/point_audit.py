"""Check the HOME-05 point lookup against the archived winning MAME run.

Report aggregate counts only. A point swap can be a tag or a KO. Slot
identity does not establish form, facing, controls or a visible move list.
"""
import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import struct
import sys


REPO = Path(__file__).resolve().parents[3]
WIN = "0d088a2dfc55100c83297fe48611f8c33f65024ccfecf6ab0442dc9946cf3594"


@dataclass(frozen=True)
class Layout:
    mode: int
    pointers: int
    first: int
    stride: int
    actor: int
    base: int
    size: int

    def __post_init__(self):
        if (self.size != 65536 or self.base != 0xff0000 or
                not 0 <= self.mode <= self.size - 2 or
                not 0 <= self.pointers <= self.size - 16 or
                not 0 <= self.actor < self.stride or
                not self.base <= self.first <= self.base + self.size - 4 * self.stride):
            raise ValueError("invalid work RAM layout")

    def side(self, ram, side):
        if side not in (0, 1) or len(ram) != self.size:
            raise ValueError("invalid side or work RAM size")
        if struct.unpack_from(">H", ram, self.mode)[0] != 8:
            return None
        point, waiting = struct.unpack_from(">II", ram, self.pointers + 8 * side)
        if any(p >> 24 not in (0, 255) for p in (point, waiting)):
            raise ValueError("invalid pointer extension")
        point &= 0xffffff
        waiting &= 0xffffff
        first = self.first + side * self.stride
        second = first + 2 * self.stride
        if (point, waiting) not in ((first, second), (second, first)):
            raise ValueError("inconsistent point and waiting slots")
        actor = ram[point - self.base + self.actor]
        if actor < 2 or actor > 0x2c or actor % 2:
            raise ValueError("unknown actor")
        return (side if point == first else side + 2, actor)


@dataclass
class Counts:
    playable: int = 0
    nonfight: int = 0
    boss_or_none: int = 0
    swaps: int = 0


def audit(layout, records, object_bytes, expected):
    previous = [None, None]
    counts = [Counts(), Counts()]
    n = 0
    for irq, _, image in records:
        if irq != n or len(image) != layout.size + object_bytes:
            raise ValueError(f"invalid record at IRQ {n}")
        n += 1
        ram = memoryview(image)[:layout.size]
        for i, c in enumerate(counts):
            result = layout.side(ram, i)
            if result is None:
                c.nonfight += 1
            elif result[1] == 0x22:
                c.boss_or_none += 1
            else:
                c.playable += 1
                if previous[i] is not None and previous[i] != result[0]:
                    c.swaps += 1
                previous[i] = result[0]
                continue
            previous[i] = None
    if n != expected or not n:
        raise ValueError("wrong interrupt count")
    return counts


def winning_run(path):
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != WIN:
            raise ValueError("expected the archived full1p_onslaught_win delta golden")
    sys.path.insert(0, str(REPO / "kit/tools"))
    try:
        from golden_reader import cfg, records, sizes
    finally:
        sys.path.pop(0)
    config = cfg.load(REPO / "configs/mvscur1.yaml")
    base, size, obj = sizes(config)
    state = config["state"]
    layout = Layout(state["game_mode"] - base, state["point_pointers"] - base,
                    state["char_struct_base"], state["char_struct_stride"],
                    state["char_id_offset"], base, size)
    result = audit(layout, records(path, size, obj, True), obj, 139388)
    if result != [Counts(101906, 37482, 0, 43), Counts(95817, 37482, 6089, 35)]:
        raise ValueError("point coverage changed")
    return {f"P{i+1}": asdict(c) for i, c in enumerate(result)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("golden", type=Path)
    print(json.dumps(winning_run(parser.parse_args().golden), indent=2))
