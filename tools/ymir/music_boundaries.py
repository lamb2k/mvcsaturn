"""Explain an unscored continuous music window without trimming it."""
from music_phase import verified_progress
from music_progress import ROW


def inspect(blob, start, stop, track):
    """Describe all sampled identity and counter breaks, even after the first.

    Input must be a single authenticated field range. A rejected clock stays
    rejected. Counter changes alone do not establish publication or restart.
    """
    if (any(type(i) is not int for i in (start, stop, track))
            or not 0 <= start < stop-1 or not 0 <= track < 256
            or len(blob) != (stop-start)*ROW.size):
        raise ValueError("bad capture range")
    counts, first = {}, {}

    def record(kind, field, before, after):
        counts[kind] = counts.get(kind, 0) + 1
        first.setdefault(kind, (field, before, after))

    previous = None
    for field, row in enumerate(ROW.iter_unpack(blob), start):
        if row[0] != field or row[1] not in (737, 738):
            raise ValueError(f"invalid field or callback count at {field}")
        if row[17] != track:
            record("other_track_fields", field, track, row[17])
        if row[10] != 1 or row[16] != 2:
            record("inactive_fields", field, (1, 2), (row[10], row[16]))
        if row[13] != row[14]:
            record("counter_split_fields", field, row[13], row[14])
        if previous is not None:
            for col, name in ((17, "track_changes"), (18, "origin_changes"),
                              (15, "rate_changes"), (10, "slot_changes"),
                              (16, "producer_changes")):
                if row[col] != previous[col]:
                    record(name, field, previous[col], row[col])
            for col, name in ((13, "written_decreases"), (14, "position_decreases")):
                if row[col] < previous[col]:
                    record(name, field, previous[col], row[col])
        previous = row
    try:
        summary = verified_progress(blob, start, stop, track)
    except ValueError as exc:
        return dict(scored=False, reason=str(exc), counts=counts, first=first)
    return dict(scored=True, progress=summary, counts=counts, first=first)
