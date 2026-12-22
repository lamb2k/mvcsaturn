"""HOST-only HOME-02 contract. No Saturn input hooks.

Call consume exactly once per game input consumption, including deferred
deliveries. Never advance on a display callback or menu action. The caller
owns freeze policy and supplies logical held/edge masks after binding and
menu processing. Bits 0..3 are directions and 4..9 the six attacks, active
high here, unlike the hardware words in saturn/rt/pad.c. Start, coin and
menu shortcuts must be removed before routing. The resulting two samples
replace CPU inputs on both teams for the practice session.

The fixed slot references HOME-03's immutable setup outside the payload.
Profiles in setup must identify bindings and version. Keep initial variants
and options in setup, not transient tag or transformation state. A change
requires configure before any further delivery. Runtime size and precise
hitstop timing remain unverified.
"""
from enum import Enum, auto
from struct import Struct
from typing import NamedTuple


class Sample(NamedTuple):
    held: int = 0
    edge: int = 0


class Mode(Enum):
    LIVE = auto()
    OPPONENT = auto()
    RECORD = auto()
    ONCE = auto()
    LOOP = auto()


HEADER = Struct(">BBH")  # schema, recorded side (0/1), sample count
SAMPLE = Struct(">HH")
BUDGET = 2048
LIMIT = (BUDGET - HEADER.size) // SAMPLE.size


class Training:
    def __init__(self, setup, restore, player=0):
        self._restore = restore
        self._slot = bytearray(BUDGET)
        self.configure(setup, player)

    def configure(self, setup, player):
        if player not in (0, 1):
            raise ValueError("invalid player")
        if getattr(self, "identity", None) == (setup, player):
            return
        self.state = self._restore(setup)
        self.identity = setup, player
        self.mode = Mode.LIVE
        self.cursor = 0
        HEADER.pack_into(self._slot, 0, 1, 1-player, 0)

    @property
    def count(self):
        return HEADER.unpack_from(self._slot)[2]

    @property
    def full(self):
        return self.count == LIMIT

    def control_opponent(self):
        if self.mode != Mode.LIVE:
            raise ValueError("stop current action first")
        self.mode = Mode.OPPONENT

    def record(self):
        if self.mode != Mode.OPPONENT:
            raise ValueError("control opponent first")
        self.state = self._restore(self.identity[0])
        HEADER.pack_into(self._slot, 0, 1, 1-self.identity[1], 0)
        self.mode = Mode.RECORD

    def stop(self):
        self.state = self._restore(self.identity[0])
        self.cursor = 0
        self.mode = Mode.LIVE

    def play(self, *, loop=False):
        if self.mode != Mode.LIVE or not self.count:
            raise ValueError("stop recording and select a nonempty slot")
        self.stop()
        self.mode = Mode.LOOP if loop else Mode.ONCE

    def consume(self, live, *, consumed=True):
        """Deliver P1/P2 samples or None. Apply final sample before resetting."""
        if not consumed:
            return None
        if any(not 0 <= value <= 0x3ff for value in live):
            raise ValueError("unexpected gameplay mask")
        if self.mode == Mode.RECORD and self.full:
            self.stop()
        if self.mode == Mode.LOOP and self.cursor == self.count:
            self.state = self._restore(self.identity[0])
            self.cursor = 0

        own, other = live, Sample()
        if self.mode in (Mode.OPPONENT, Mode.RECORD):
            own, other = Sample(), live
            if self.mode == Mode.RECORD:
                count = self.count
                SAMPLE.pack_into(self._slot, HEADER.size + count*SAMPLE.size, *other)
                HEADER.pack_into(self._slot, 0, 1, 1-self.identity[1], count+1)
        elif self.mode in (Mode.ONCE, Mode.LOOP):
            other = Sample(*SAMPLE.unpack_from(self._slot, HEADER.size + self.cursor*SAMPLE.size))
            self.cursor += 1
            if self.mode == Mode.ONCE and self.cursor == self.count:
                self.mode = Mode.LIVE
                self.cursor = 0
        return (own, other) if self.identity[1] == 0 else (other, own)