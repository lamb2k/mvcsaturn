"""Require one consistent playback clock across a slot 18 capture."""
from music_progress import ROW, progress

UNIT, STEP, LOOP = 16384, 5944, 61440


def verified_progress(blob, start, stop, track):
    """Check cumulative phase before accepting boundary cursor progress.

    The first sample may be mid-track. A callback can be observed before
    its phase step or before carrying that step into the cursor.
    """
    summary = progress(blob, start, stop, track)
    elapsed = 0
    origins = None
    for row in ROW.iter_unpack(blob):
        field, pairs, cursor, phase = row[:4]
        state = cursor * UNIT + phase % UNIT
        if origins is None:
            origins = {state, state + STEP, state + UNIT}
        else:
            elapsed += pairs * STEP
        valid = set()
        for origin in origins:
            position = origin + elapsed
            delta = (position - state) % (LOOP * UNIT)
            if delta not in (0, STEP, UNIT) or (delta == UNIT and phase < UNIT):
                continue
            advanced = position - (STEP if delta == STEP else 0)
            expected = (advanced - STEP) % UNIT + STEP if advanced else 0
            if phase == expected:
                valid.add(origin)
        if not valid:
            raise ValueError(f"inconsistent playback phase at {field}")
        origins = valid
    return summary
