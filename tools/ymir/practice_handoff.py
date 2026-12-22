"""Score a requester-only pulse on an authenticated practice input trace."""


def handoff(irqs, samples, reads, owner, *, playback, lead, points):
    """Check one opening after practice_return and tagged fighter_reads.

    Use all complete deliveries and their IRQs from one nonwrapping fight.
    Predeclare the neutral delivery count before the one-delivery pulse.
    Stop needs its neutral menu release. The final playback IRQ still owns
    its delivery even if the pad callback already reports route zero.
    Append the verified actor pointer to each fighter_reads triple.
    Supply the two observed point pointers keyed by pre-increment counter.
    """
    if (owner not in (0, 1) or type(playback) is not bool or type(lead) is not int
            or lead < int(not playback) or len(irqs) != len(samples)):
        raise ValueError("invalid handoff fixture")
    route = owner + (3 if playback else 1)
    routed = []
    for i, (irq, sample) in enumerate(zip(irqs, samples)):
        if (irq["kind"] != "irq" or irq["route"] not in (0, route)
                or irq["gf"] != sample.counter or irq["field"] != sample.delivery_field
                or (irq["head"] + 1) & 0xffffffff != sample.head
                or sample.counter != samples[0].counter + i):
            raise ValueError("wrong opening or mismatched delivery")
        if irq["route"]:
            routed.append(i)
    if not routed or len(routed) != routed[-1] - routed[0] + 1:
        raise ValueError("need one routed segment")
    first = routed[-1] + 1
    pulse = first + lead
    if pulse + 1 >= len(samples):
        raise ValueError("missing probe or release")
    expected = (32, 0) if owner == 0 else (0, 32)
    for i in range(first, pulse + 2):
        raw = 0xffffffff ^ (32 << (16 * owner)) if i == pulse else 0xffffffff
        if samples[i].raw != raw or samples[i].held != (expected if i == pulse else (0, 0)):
            raise ValueError("missing or misplaced requester-only pulse")
    seen = set()
    previous = -1
    for counter, side, word, actor in reads:
        i = counter - samples[0].counter
        if (not previous <= i < len(samples) or i < 0 or side not in (0, 1)
                or word != samples[i].held[side] & 0x77f
                or actor - 0x400 * side not in (0xff3000, 0xff3800)):
            raise ValueError("fighter store disagrees with decode")
        previous = i
        if pulse <= i <= pulse + 1 and actor == points.get(counter, (None, None))[side]:
            seen.add((i, side))
    if len(seen) != 4:
        raise ValueError("need both active fighters on probe and release")
    return dict(first_live=samples[first].counter, pulse=samples[pulse].counter,
                decoded_field=samples[pulse].decoded_field, requester=owner + 1)
