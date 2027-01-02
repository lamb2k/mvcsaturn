import unittest

from carry_trial import transfer, verify_claims, verify_loads


class CarryTrialTest(unittest.TestCase):
    def test_verify_both_copy_boundaries(self):
        def log():
            return [f"{i} {field} 0 {site} {mode} 3 {pick} 2490408 83 339968 4294967295 {state} 1".encode()
                    for i, (field, site, mode, pick, state) in enumerate([
                        (10, 0x601e650, 4, 2228260, 2), (20, 0x601e654, 4, 2228260, 2),
                        (30, 0x6023c60, 8, 1179684, 1), (40, 0x6023c64, 8, 1179684, 2)])]
        rows = b"\n".join(log())
        self.assertEqual(transfer(rows), [10, 20, 30, 40])
        for bad in (b"\n".join(log()[:-1]), rows.replace(b"339968", b"339967"),
                    rows.replace(b"1179684", b"2228260"), rows.replace(b" 30 ", b" 20 ")):
            with self.assertRaises(ValueError):
                transfer(bad)

    def test_owner_overlap_and_leaks(self):
        def sample(field, pages, value=2, reserved=()):
            owners = bytearray(691)
            for page in pages:
                owners[page] = value
            return field, set(reserved), owners, 0
        times = (10, 20, 30, 40)
        stage = range(574, 657)
        dest = [*range(33), *range(42, 54), 60, 179, 180, *range(574, 609)]
        good = [sample(21, stage, 236), sample(41, dest)]
        self.assertEqual(verify_claims(good, times), dict(full=1, published=1))
        for bad in (sample(27, stage, 236, [655]), sample(22, stage[:-1], 236),
                    sample(42, dest, 2, [179]), sample(141, [621], 236)):
            with self.assertRaises(ValueError):
                verify_claims(good+[bad], times)

    def test_second_read_must_disappear(self):
        def pack(field):
            return b"\n".join(f"{field} S read MX09.BIN {j} {n} {n*2048} same {j:x}".encode()
                              for j in range(0, 166, 10) for n in [min(10, 166-j)])
        original = pack(10)+b"\n"+pack(50)
        def check(data):
            return verify_loads(original, data, (20, 30, 40, 60))
        self.assertEqual(check(pack(10))["sectors_removed"], 166)
        for invalid in (original, pack(11), pack(10)[:-1]):
            with self.assertRaises(ValueError):
                check(invalid)
