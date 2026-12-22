"""Run from tools with python -B -m unittest home.training.test_dummy."""
from dataclasses import replace
import unittest

from home.reset.rematch import Setup, restore
from home.training.dummy import LIMIT, Mode, Sample, Training

SETUP = Setup(((6, 12), (20, 8)), (40, 72), 3, ("p1-v1", "p2-v1"), "normal", 1234)
SEQ = (Sample(0x11, 0x11), Sample(0x11, 0), Sample(0, 0x20))
IDLE = Sample()


def recorded(side=0):
    t = Training(SETUP, restore, side)
    t.control_opponent()
    t.record()
    for sample in SEQ:
        t.consume(sample)
    t.stop()
    return t


class DummyTests(unittest.TestCase):
    def test_both_sides(self):
        for side in (0, 1):
            t = Training(SETUP, restore, side)
            t.control_opponent()
            self.assertEqual(t.consume(SEQ[0])[1-side], SEQ[0])
            t.record()
            for sample in SEQ:
                self.assertIsNone(t.consume(Sample(65535), consumed=False))
                pair = t.consume(sample)
                self.assertEqual(pair[side], IDLE)
                self.assertEqual(pair[1-side], sample)
            t.state.health[1] = 0
            t.stop()
            self.assertEqual(t.state, restore(SETUP))
            self.assertEqual(t.count, len(SEQ))
            t.play()
            for sample in SEQ:
                self.assertIsNone(t.consume(IDLE, consumed=False))
                pair = t.consume(Sample(2))
                self.assertEqual((pair[side], pair[1-side]), (Sample(2), sample))
            self.assertEqual(t.mode, Mode.LIVE)
            self.assertEqual(t.consume(IDLE), (IDLE, IDLE))

    def test_loop_reset_and_shifted_input_control(self):
        t = recorded()
        t.play(loop=True)
        for _ in range(2):
            tape = [t.consume(IDLE)[1] for _ in SEQ]
            self.assertEqual(t.state, restore(SETUP))
            self.assertEqual(tape, list(SEQ))
            self.assertNotEqual(tape, [IDLE, *SEQ[:-1]])
            t.state.history[0].append(1)
            t.state.meter[0] = 42
            t.state.uses[1] = 0
            t.state.seed = 222
        t.stop()
        self.assertEqual(t.state, restore(SETUP))
        self.assertEqual(t.mode, Mode.LIVE)

    def test_incompatible(self):
        for change in [dict(teams=((6, 8), (20, 12))), dict(speed="turbo"),
                       dict(seed=1), dict(profiles=("p1-v2", "p2-v1")),
                       dict(settings=(("form", "1"),)), dict(partners=(4, 6))]:
            t = recorded()
            t.play()
            t.configure(replace(SETUP, **change), 0)
            self.assertEqual((t.mode, t.count), (Mode.LIVE, 0))
            with self.assertRaises(ValueError):
                t.play()
        t = recorded()
        t.configure(SETUP, 1)
        self.assertEqual(t.count, 0)

    def test_slot_bound(self):
        t = recorded()
        t.control_opponent()
        t.record()
        self.assertEqual(len(t._slot), 2048)
        self.assertEqual(LIMIT, 511)
        for i in range(LIMIT):
            t.consume(Sample(i))
        self.assertTrue(t.full)
        self.assertEqual(t.consume(Sample(1)), (Sample(1), IDLE))
        self.assertEqual(t.mode, Mode.LIVE)
        t.play()
        self.assertEqual([t.consume(IDLE)[1].held for _ in range(LIMIT)], list(range(LIMIT)))

    def test_commands_excluded(self):
        t = Training(SETUP, restore)
        with self.assertRaises(ValueError):
            t.record()
        t.control_opponent()
        t.record()
        with self.assertRaises(ValueError):
            t.consume(Sample(1024))
        with self.assertRaises(ValueError):
            t.play()
        self.assertEqual(t.count, 0)
