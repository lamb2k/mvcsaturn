from dataclasses import replace
import unittest

from practice_delivery import Sample, map_ports
from practice_handoff import handoff as check_handoff


def handoff(irqs, samples, reads, owner, *, playback, lead, outgoing=False):
    points = {24: (0xff3000, 0xff3c00), 25: (0xff3000, 0xff3c00)}
    tagged = [(gf, side, word, 0xff3000 if not side else 0xff3c00)
              for gf, side, word in reads]
    if outgoing:
        tagged[9] = (*reads[9], 0xff3400)
    return check_handoff(irqs, samples, tagged, owner, playback=playback,
                         lead=lead, points=points)


def fixture(owner, play):
    route = owner + (3 if play else 1)
    irqs, samples, reads = [], [], []
    for i, r in enumerate((0, route, route, 0, 0, 0)):
        raw = 0xffffffff ^ (32 << (16 * owner)) if i == 4 else 0xffffffff
        a, _, _ = map_ports(raw, 1)
        held = (~a & 127, ~(a >> 8) & 127)
        irqs.append(dict(kind="irq", route=r, field=100+i, gf=20+i, head=i))
        samples.append(Sample(i+1, 20+i, 100+i, 100+i, raw, held))
        reads.extend((20+i, side, held[side]) for side in (0, 1))
    return irqs, samples, reads


class Handoff(unittest.TestCase):
    def test_both_ports_and_boundaries(self):
        for owner in (0, 1):
            for play in (False, True):
                args = fixture(owner, play)
                result = handoff(*args, owner, playback=play, lead=1)
                self.assertEqual(result, dict(first_live=23, pulse=24,
                                              decoded_field=104, requester=owner+1))
                with self.assertRaises(ValueError):
                    handoff(*args, 1-owner, playback=play, lead=1)

    def test_swapped_or_neutral_input(self):
        for owner in (0, 1):
            for play in (False, True):
                irqs, samples, reads = fixture(owner, play)
                for other in (samples[3], fixture(1-owner, play)[1][4]):
                    samples[4] = replace(samples[4], raw=other.raw, held=other.held)
                    reads[8:10] = [(24, j, other.held[j]) for j in (0, 1)]
                    with self.assertRaisesRegex(ValueError, "requester-only"):
                        handoff(irqs, samples, reads, owner, playback=play, lead=1)

    def test_wrong_missing_or_late_store(self):
        for stores in ([(24, 1, 32), (24, 0, 0)], [(24, 0, 32)],
                       [(24, 1, 0), (25, 0, 32)], [(24, 0, 32), (24, 1, 0), (24, 0, 0)]):
            irqs, samples, reads = fixture(0, True)
            reads[8:10] = stores
            with self.assertRaises(ValueError):
                handoff(irqs, samples, reads, 0, playback=True, lead=1)

    def test_outgoing_actor_alone_does_not_prove_return(self):
        with self.assertRaisesRegex(ValueError, "active fighters"):
            handoff(*fixture(1, True), 1, playback=True, lead=1, outgoing=True)

    def test_boundary_and_release(self):
        irqs, samples, reads = fixture(1, False)
        with self.assertRaises(ValueError):
            handoff(irqs, samples, reads, 1, playback=False, lead=0)
        with self.assertRaisesRegex(ValueError, "release"):
            handoff(irqs[:-1], samples[:-1], reads, 1, playback=False, lead=1)
        irqs[3]["route"] = 2
        with self.assertRaises(ValueError):
            handoff(irqs, samples, reads, 1, playback=False, lead=1)
