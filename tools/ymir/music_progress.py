"""Field-boundary music progress. No subfield deadlines or sample claims."""
import struct


# Field, callback count in preceding field, slot 18 state, producer state.
ROW = struct.Struct(">19I")


def progress(blob, start, stop, track):
    """Summarize one linear active track over [start,stop) field boundaries.

    Compare the producer and slot in relative bytes. An unknown opening
    lead prevents inferring the first underrun. Two field snapshots can
    miss a stop or restart between them.
    """
    if (not 0 <= start < stop-1 or len(blob) != (stop-start)*ROW.size
            or type(track) is not int or not 0 <= track < 256):
        raise ValueError("invalid music window")
    samples = wraps = changes = longest = run = 0
    prior = None
    for expected, row in enumerate(ROW.iter_unpack(blob), start):
        field, pairs, cursor, phase, following = row[:5]
        written, position, rate, active, ident, origin = row[13:]
        if (field != expected or pairs not in (737, 738)
                or row[5:13] != (1486, 14, 0x68000, 0, 61440, 1, 1, 0)
                or (rate, active, ident) != (16000, 2, track)
                or cursor >= 61440 or phase >= 16384+5944
                or following != phase % 16384 + 5944
                or written % 2048 or position % 2048):
            raise ValueError(f"invalid music state at {field}")
        if prior is None:
            initial = written
            first_cursor = cursor
            first_origin = origin
        else:
            if origin != first_origin or written < prior or position < prior_pos:
                raise ValueError(f"producer reset at {field}")
            advance = (cursor - prior_cursor) % 61440
            # The probe can land on either side of a phase carry.
            if abs(advance * 16384 - pairs * 5944) > 2 * 16384:
                raise ValueError(f"unexpected cursor advance at {field}")
            wraps += cursor < prior_cursor
            samples += advance
            changes += written != prior
            run = run+1 if written == prior else 0
            longest = max(run, longest)
        prior, prior_pos, prior_cursor = written, position, cursor
    if samples != wraps*61440 + prior_cursor-first_cursor:
        raise ValueError("inconsistent cursor history")
    return dict(intervals=stop-start-1, advanced=samples, wraps=wraps,
                produced=prior-initial, changes=changes, longest_flat=longest)
