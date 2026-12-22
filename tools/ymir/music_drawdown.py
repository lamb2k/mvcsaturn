"""Compare slot consumption with reported production without a key-on anchor."""
from music_phase import LOOP, verified_progress
from music_progress import ROW


def drawdown(blob, start, stop, track):
    """Find the largest observed decrease in producer lead on one linear stream.

    Unknown starting lead cancels in the difference. A drop larger than
    the ring exceeds even a full ring of prior credit. For a zero-based
    linear track the opening cursor is also a lower bound on prior play.
    Unknown laps can only lower the resulting upper bound on lead.
    Both counters can lag a copy. Check ring writes before interpreting
    even a discrepancy at two endpoints with agreeing counters.
    """
    verified = verified_progress(blob, start, stop, track)
    rows = ROW.iter_unpack(blob)
    first = next(rows)
    cursor = first[2]
    opening_limit = min(LOOP, first[13] - cursor)
    lowest_limit = opening_limit
    first_negative = start if opening_limit < 0 else None
    played = peak = worst = 0
    peak_field = left = right = start
    split = int(first[13] != first[14])
    aligned_peak = None if split else (0, start)
    aligned_worst = None
    crossing = None
    for row in rows:
        field = row[0]
        played += (row[2] - cursor) % LOOP
        cursor = row[2]
        lead_change = row[13] - first[13] - played
        if row[13] != row[14]:
            split += 1
        else:
            if aligned_peak is not None:
                loss = aligned_peak[0] - lead_change
                if aligned_worst is None or loss > aligned_worst[0]:
                    aligned_worst = (loss, aligned_peak[1], field)
            if aligned_peak is None or lead_change >= aligned_peak[0]:
                aligned_peak = (lead_change, field)
        if lead_change >= peak:
            peak, peak_field = lead_change, field
        drop = peak - lead_change
        limit = min(opening_limit + lead_change, LOOP - drop)
        lowest_limit = min(lowest_limit, limit)
        if limit < 0 and first_negative is None:
            first_negative = field
        if drop > worst:
            worst, left, right = drop, peak_field, field
        if drop > LOOP and crossing is None:
            crossing = (peak_field, field)
    if played != verified["advanced"]:
        raise ValueError("inconsistent playback total")
    return dict(max_drop=worst, span=(left, right), first_over_ring=crossing,
                excess=max(0, worst - LOOP), lowest_lead_ceiling=lowest_limit,
                first_negative_ceiling=first_negative, split_fields=split,
                agreeing_endpoints=aligned_worst)
