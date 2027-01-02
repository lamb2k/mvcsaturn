import struct
import unittest

from compare import RECORD
from m17_delivery import decision, program_events, reuse


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        self.ram = bytearray(65536)
        struct.pack_into(">4H", self.ram, 0x40b0, 18, 36, 38, 2)
        struct.pack_into(">2H", self.ram, 0x40d8, 16, 56)
        self.ram[0x4113] = 3
        self.record = [7148, 7197, 2, 938, 274432, 38*65536+2, 0x27f9000, 24]

    def check(self, **changes):
        values = self.record.copy()
        for name, value in changes.items():
            values["start stop bank sector top other address tables".split().index(name)] = value
        return decision(self.ram, " ".join(map(str, values)).encode())

    def test_match(self):
        self.assertEqual(self.check(), (7148, 7197, True))
        for change in [dict(stop=7148), dict(bank=1), dict(sector=896), dict(top=252160),
                       dict(other=38*65536+40), dict(address=0x27f3c00), dict(tables=25)]:
            with self.assertRaises(ValueError):
                self.check(**change)

    def test_other_bank_and_assist_fall_back(self):
        for at, value in [(0x40b7, 40), (0x40b7, 4), (0x40db, 54)]:
            old = self.ram[at]
            self.ram[at] = value
            other = int.from_bytes(self.ram[0x40b4:0x40b8], "big")
            with self.assertRaises(ValueError):
                self.check(other=other)
            self.assertFalse(self.check(other=other, bank=0, sector=896, top=252160)[2])
            self.ram[at] = old

    def test_program_requires_equal_carrier_and_exactly_one_saved_read(self):
        fields = [6951] + [7270] * 15 + [7310, 12000]
        opening = b"7066 S read ROMD.BIN 5412 4 8192 same abc\n"
        demand = b"7309 S read OVL.BIN 499 4 8192 same def\n"

        def trace(enabled):
            events = [("direct", 7055, 1, 0), ("resident", 7067, 1, 0),
                      ("request", 7298, 16, 0x0600fdbc)]
            if enabled:
                events.append(("decoded", 7304, 16, 0))
            events.append(("returned", 7305 if enabled else 7298, 16, enabled))
            return "".join(f"{name} {f} {n} {enabled} {r} 4096\n"
                           for name, f, n, r in events).encode()

        self.assertEqual(program_events(trace(0), opening + demand, fields, 0)["delivered"], 7309)
        self.assertIsNone(program_events(trace(1), opening, fields, 1)["delivered"])
        for events, reads, enabled in [
            (trace(0), opening, 0),
            (trace(1), opening + demand, 1),
            (trace(1), opening + demand.replace(b"499", b"498"), 1),
            (trace(1), opening * 2, 1),
            (trace(1).replace(b"decoded", b"other"), opening, 1),
            (trace(1).replace(b"7305", b"7311"), opening, 1),
            (trace(1), opening.replace(b"same", b"bad"), 1),
            (trace(1), opening, 0),
        ]:
            with self.assertRaises(ValueError):
                program_events(events, reads, fields, enabled)

    def test_reuse_across_fields_requires_cache_and_idle_drive(self):
        raw = bytearray(4 * RECORD)
        for i, field in enumerate((7173, 8000, 10298, 10299)):
            struct.pack_into(">I", raw, i * RECORD + 4, field)
            struct.pack_into(">HH", raw, i * RECORD + 40, 0x2000 | 1090, 0x33dc)

        def span(start, end):
            return " ".join(map(str, [start] + [0] * 13 + [end]))

        drive = [span(7173, 7190), span(10300, 10320)]
        self.assertEqual(reuse(raw, drive, 7173, 10298, 10299)["snapshots"], 4)
        with self.assertRaises(ValueError):
            reuse(raw, [drive[0], span(10299, 10300), drive[1]], 7173, 10298, 10299)
        struct.pack_into(">H", raw, RECORD + 42, 0x33dd)
        with self.assertRaises(ValueError):
            reuse(raw, drive, 7173, 10298, 10299)
