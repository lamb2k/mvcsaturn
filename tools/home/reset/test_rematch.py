from dataclasses import replace
from itertools import product
import unittest

from .rematch import Action, DEFAULT, Restart, Setup, Vote, resolve, restore


class RematchTest(unittest.TestCase):
    def setUp(self):
        self.setup = Setup(((6, 12), (20, 8)), (40, 72), 3, ("classic1", "classic2"),
                           "normal", 17, meter=(1, 2), uses=(3, 5),
                           settings=(("secrets", "original"),))
        self.keys = frozenset({("art", "3-v2"), ("logic", "team-a"), ("audio", "3")})

    def test_symmetric_decisions(self):
        votes = [None, *(Vote(a) for a in Action), Vote(Action.EXIT, True)]
        for left, right in product(votes, repeat=2):
            self.assertEqual(resolve(left, right), resolve(right, left))
        self.assertEqual(DEFAULT, Action.REMATCH)
        self.assertIsNone(resolve(Vote(DEFAULT)))
        self.assertEqual(resolve(Vote(DEFAULT), Vote(DEFAULT)), DEFAULT)
        self.assertEqual(resolve(Vote(Action.TEAM), Vote(Action.STAGE)), Action.TEAM)
        self.assertEqual(resolve(Vote(DEFAULT), Vote(Action.STAGE)), Action.STAGE)
        self.assertIsNone(resolve(Vote(Action.EXIT), Vote(DEFAULT)))
        self.assertEqual(resolve(Vote(Action.EXIT, True), Vote(Action.TEAM)), Action.EXIT)
        with self.assertRaises(ValueError):
            Vote(Action.TEAM, True)

    def test_loop_after_tag_hyper_and_ko(self):
        ticket = Restart(self.setup, self.keys)
        fresh = restore(self.setup)
        for _ in range(5):
            current = ticket.begin(self.setup, self.keys)
            self.assertEqual(current, fresh)
            current.point[:] = [1, 3]
            current.meter[1] = current.uses[0] = current.health[0] = 0
            current.timer = current.seed = 0
            current.positions[1] = current.camera = (92, 44)
            current.facing[0] = -1
            current.history[0].append("tag")
            current.history[1].append("hyper")
            current.effects.append("freeze")
            current.helpers.append(72)
            current.projectiles.append("active")
            self.assertNotEqual(current, fresh)
            self.assertEqual(restore(self.setup), fresh)
        self.assertEqual(fresh.history, [[], []])
        self.assertEqual(fresh.uses, [3, 5])
        self.assertEqual(fresh.point, [0, 2])
        self.assertEqual(fresh.setup.teams, ((6, 12), (20, 8)))

    def test_resource_handoff(self):
        start = Restart(self.setup, self.keys)
        self.assertEqual(start.plan(set()), (set(), self.keys))
        self.assertEqual(start.plan(iter(self.keys)), (self.keys, set()))
        for option, value, replacement in (
                ("stage", 5, {("art", "5"), ("audio", "5")}),
                ("teams", ((12, 6), (20, 8)), {("logic", "team-b")})):
            selected = replace(self.setup, **{option: value})
            kinds = {kind for kind, _ in replacement}
            keep = frozenset(k for k in self.keys if k[0] not in kinds)
            change = Restart(selected, keep | replacement)
            self.assertEqual(change.plan(self.keys), (keep, replacement))
            with self.assertRaises(ValueError):
                start.begin(selected, self.keys)
            with self.assertRaises(ValueError):
                change.begin(selected, self.keys)
            self.assertEqual(change.begin(selected, keep | replacement), restore(selected))
            with self.assertRaises(ValueError):
                change.begin(selected, replacement)

    def test_negative_controls(self):
        with self.assertRaises(ValueError):
            Restart(self.setup, frozenset({("art", "stage")}))
        for update in (dict(settings=(("x", "1"), ("x", "2"))),
                       dict(teams=([6, 12], (20, 8))), dict(facing=(0, 1, 1, 1)),
                       dict(profiles=("p1",)), dict(health=(1, 2, -1, 1))):
            with self.assertRaises(ValueError):
                replace(self.setup, **update)
        for update in (dict(seed=5), dict(speed="turbo"), dict(partners=(72, 40)),
                       dict(profiles=("classic2", "classic1"))):
            with self.assertRaises(ValueError):
                Restart(self.setup, self.keys).begin(replace(self.setup, **update), self.keys)
