import struct
import unittest

import romd_scratch as probe


class ScratchTests(unittest.TestCase):
    sector = bytes(range(256)) * 4 + bytes(reversed(range(256))) * 4

    def setUp(self):
        self.rows = ["field line state op pc pr arg sectors name result"]
        self.data = bytearray()
        self.calls = []
        self.request(1, 0, 1024, bytes(2048))

    def transfer(self, field, dst, name="ROMD.BIN"):
        for i, (op, arg, count, value) in enumerate((
                (0, 0, 0, 2048), (3, 0, 0, 0), (1, dst, 1, 2048), (2, 0, 0, 0))):
            line = 234 + 2 * i
            self.rows.extend((
                f"{field} {line} begin {op} {100+op} 20 {arg} {count} "
                f"{name if not op else '-'} 0",
                f"{field} {line+1} end {op} 20 0 0 0 - {value}"))

    def request(self, field, offset, n, before):
        def emit(data):
            for i in range(0, len(data), 4):
                self.data.extend(data[i:i+4][::-1])

        self.calls.append((field, 0, 0, offset // 64, 0, n))
        self.transfer(field, probe.SCRATCH if n == 1024 else probe.RING | 0x20000000)
        ack = probe.PARTIAL if n == 1024 else probe.DIRECT
        for pc, line in ((probe.ENTRY, 232), (ack, 242)):
            self.data.extend(struct.pack("<12I", field, line, pc, 8192, probe.RING,
                                         offset << 16 | n, 0, 0, 0, 0, 0, 0))
            emit((self.sector if pc == probe.PARTIAL else before) * 2)
        emit(self.sector[offset:offset+n])

    def audit(self, **kwargs):
        return probe.audit(self.data, self.calls, self.rows,
                           program=kwargs.get("program", self.sector), romd=self.sector)

    def test_half_then_direct(self):
        self.request(2, 1024, 1024, self.sector)
        self.request(3, 0, 2048, self.sector)
        self.assertEqual([r.intact for r in self.audit()], [False, True, True])

    def test_stale_entry(self):
        self.request(2, 0, 2048, bytes(2048))
        self.request(3, 0, 2048, self.sector)
        first, stale, later = self.audit()
        self.assertTrue(stale.repeat)
        self.assertFalse(stale.intact or later.intact)

    def test_trailer_overwrites_even_with_same_bytes(self):
        self.transfer(2, (probe.SCRATCH - 1024) | 0x20000000, "OVL.BIN")
        self.request(3, 1024, 1024, self.sector)
        self.assertFalse(self.audit()[-1].repeat)

    def test_missing_direct_ack(self):
        self.request(2, 0, 2048, self.sector)
        del self.data[-6192:]
        with self.assertRaisesRegex(ValueError, "missing probe"):
            self.audit()

    def test_wrong_source_and_destination(self):
        with self.assertRaisesRegex(ValueError, "delivered"):
            self.audit(program=bytes(2048))
        self.data[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "delivered"):
            self.audit()

    def test_no_credit_for_failed_or_missing_read(self):
        saved = list(self.rows)
        self.rows[-3] = self.rows[-3].replace("2048", "1024")
        with self.assertRaisesRegex(ValueError, "transaction"):
            self.audit()
        self.rows = saved
        self.transfer(2, probe.SCRATCH)
        with self.assertRaisesRegex(ValueError, "missing last"):
            self.audit()

    def test_trailing_poll_does_not_cover_missing_close(self):
        self.rows.pop()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.audit()
