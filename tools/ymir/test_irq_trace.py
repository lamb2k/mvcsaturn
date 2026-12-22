import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from irq_trace import audit, compare, verify, READ, DELIVERY, HANDLER


def row(pc, gf=10, forced=0, random=0):
    r = [0] * 40
    r[1], r[2], r[4], r[10] = pc, gf, int(pc == HANDLER), forced
    r[33], r[34] = random, int(pc == DELIVERY)
    return tuple(r)


class InterruptTests(unittest.TestCase):
    def test_wrap_and_rng(self):
        a = [row(READ), row(DELIVERY, 65535), row(HANDLER, 65535),
             row(DELIVERY, 0), row(HANDLER, 0)]
        b = a.copy()
        b[3] = row(DELIVERY, 0, 1, 42)
        report = compare(audit(a), audit(b))
        self.assertEqual(report["deliveries"]["rng"][:3], [1, 0, 0])
        self.assertEqual(report["deliveries"]["forced"], [1, 0, 0, 0, 1])
        self.assertIsNone(report["reads"]["request"])

    def test_quiet_entry_breaks_stall(self):
        arm = [row(READ)]
        for gf, forced in enumerate([1, 0, 1, 1, 0]):
            arm.extend([row(DELIVERY, gf, forced), row(HANDLER, gf)])
        result = compare(audit(arm), audit(arm))
        self.assertEqual(result["longest_forced_same_tick"][0],
                         dict(count=2, tick=0, first=2, last=3))

    def test_pairing(self):
        q, h = row(DELIVERY), row(HANDLER)
        for seq in ([q], [h], [q, q, h], [q, row(HANDLER, 11)],
                    [q, h, q, h], [row(DELIVERY, forced=2), h], [q, h[:-1]]):
            with self.assertRaises(ValueError):
                audit([row(READ), *seq])

    def test_exact_baseline(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            old = root / "previous"
            old.mkdir()
            rows = [row(READ), row(DELIVERY), row(HANDLER)]
            for d in (root, old):
                (d / "logic283.tsv").write_text("".join(
                    " ".join(map(str, r[:33])) + "\n" for r in rows if r[1] != DELIVERY))
                (d / "access.bin").write_bytes(b"test")
            trace = root / "logic284.tsv"
            trace.write_text("".join(" ".join(map(str, r)) + "\n" for r in rows))
            self.assertEqual(verify(old, root), audit(rows))
            (root / "access.bin").write_bytes(b"fail")
            with self.assertRaisesRegex(ValueError, "changed baseline"):
                verify(old, root)
            (root / "access.bin").write_bytes(b"test")
            trace.write_text(trace.read_text().replace(str(READ), str(HANDLER)))
            with self.assertRaisesRegex(ValueError, "passive samples"):
                verify(old, root)
