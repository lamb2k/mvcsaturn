"""HOST contract tests with synthetic fighter state and commands."""
import unittest

from .pause_model import (A, B, DOWN, EXIT_ACTIONS, NEUTRAL, START, UP, Context,
                          Move, Pause, move_list)


class PauseTests(unittest.TestCase):
    def setUp(self):
        self.menu = Pause(practice=True, exits=EXIT_ACTIONS)

    def step(self, p1=0, p2=0, safe=True):
        result = self.menu.poll((NEUTRAL ^ p1, NEUTRAL ^ p2), safe=safe)
        self.assertTrue(result.service)
        return result

    def test_classic_words_and_no_pause_during_ordinary_input(self):
        for w in range(65536):
            if w & START:
                self.assertEqual(self.menu.poll((w, w), safe=True).words, (w, w))

    def test_deferred_open_consumes_start_before_gameplay(self):
        prior = self.step(UP, B).words
        out = self.step(A, START | A, safe=False)
        self.assertEqual((out.owner, out.screen, out.words), (1, "pending", prior))
        self.assertEqual(self.step(START, safe=False).owner, 1)
        self.assertEqual(self.step(START, A).screen, "menu")
        self.assertEqual(self.step(0, A).screen, "menu")
        self.assertEqual(self.step(B, DOWN).owner, 1)
        self.assertEqual(self.step(START, A).screen, "Move List")
        self.assertEqual(self.step(0, B).screen, "menu")

    def test_simultaneous_start_and_release_barrier(self):
        self.assertEqual(self.step(START, START).owner, 0)
        for pressed in (START, 0, B, B | A, A, 0, 0):
            self.assertIsNone(self.step(pressed, DOWN | A).words)
        self.assertIsNone(self.step(safe=False).words)
        self.assertEqual(self.step().words, (NEUTRAL, NEUTRAL))
        self.assertEqual(self.step(A, UP).words, (NEUTRAL ^ A, NEUTRAL ^ UP))

    def test_mode_capabilities(self):
        self.assertEqual(Pause().items, ("Resume", "Move List", "Controls"))
        self.assertIn("Practice Settings", self.menu.items)
        with self.assertRaises(ValueError):
            Pause(exits=("Practice Settings",))

    def test_exit_requires_separate_confirm_then_dispatches_once(self):
        for i, action in enumerate(reversed(EXIT_ACTIONS)):
            self.menu = Pause(exits=EXIT_ACTIONS)
            self.step(START)
            for _ in range(i + 1):
                self.step(UP)
                self.step()
            self.assertEqual(self.step(A).screen, "confirm")
            self.assertIsNone(self.step(A).navigation)
            self.assertEqual(self.step(B | A).screen, "menu")
            self.step()
            self.step(A)
            self.step()
            self.assertIsNone(self.step(A, safe=False).navigation)
            self.step()
            self.assertEqual(self.step(A).navigation, action)
            self.assertIsNone(self.step().words)
            self.assertIsNone(self.step(A).navigation)

    def test_pause_does_not_advance_simulated_clock(self):
        # A deliberately faulty adapter forwarding neutral on pause must diverge.
        rows = [self.step(A), self.step(START), self.step(), self.step(B),
                self.step(A), self.step(), self.step(DOWN)]
        delivered = [r.words for r in rows if r.words is not None]
        expected = [(NEUTRAL ^ A, NEUTRAL), (NEUTRAL, NEUTRAL), (NEUTRAL ^ DOWN, NEUTRAL)]
        self.assertEqual(delivered, expected)
        self.assertNotEqual(len([r.words or (NEUTRAL, NEUTRAL) for r in rows]), len(expected))


class MoveListTests(unittest.TestCase):
    def setUp(self):
        self.points = [(1, "base", "normal"), (1, "hidden", "changed")]
        self.profiles = ["Classic", "Classic"]
        self.bindings = [{"P": "X", "K": "A"}, {"P": "Z", "K": "C"}]
        self.catalog = {Context(*point, "Classic"): (Move(point[1], ("QCF", "@P"), "air"),)
                        for point in self.points}
        self.shared = {"Classic": (Move("team", ("@P", "+", "@K")),)}

    def show(self, owner):
        return move_list(owner, self.points, self.profiles, self.bindings,
                         self.catalog, self.shared)

    def test_contexts_and_current_assignments(self):
        self.assertEqual(self.show(1), (Move("hidden", ("QCF", "Z"), "air"),
                                        Move("team", ("Z", "+", "C"))))
        self.assertEqual(self.show(0)[0].name, "base")
        self.points.reverse()
        self.assertEqual(self.show(0)[0], Move("hidden", ("QCF", "X"), "air"))

    def test_no_stale_form_variant_profile_or_unbound_prompt(self):
        for point in [(1, "base", "changed"), (1, "hidden", "normal"), (2, "base", "normal")]:
            self.points[0] = point
            with self.assertRaises(KeyError):
                self.show(0)
        self.profiles[1] = "missing"
        with self.assertRaises(KeyError):
            self.show(1)
        self.profiles[1] = "Classic"
        del self.bindings[1]["K"]
        with self.assertRaises(KeyError):
            self.show(1)
