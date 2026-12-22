"""Compare fighter history across headless ladder replays."""
from draw_stages import stamp


def compare_reads(reference, trial, *, first, last):
    """Compare two audited P1 ladder_history slices, including unread decodes.

    Pass the same inclusive, read-bounded window without the pending tail.
    Pair by decode and read order. Keep scanline differences separate from
    field and game scheduling, input history and fighter identity.
    """
    def checked(rows):
        if (first >= last or len(rows) != last - first + 1
                or not rows[0]["reads"] or not rows[-1]["reads"]):
            raise ValueError("incomplete read window")
        clock = -1
        for index, row in enumerate(rows, first):
            if row["decoded"] != index:
                raise ValueError("decode gap")
            for event in row["reads"]:
                when = stamp(event["field"], event["line"])
                if (when < clock or event["decoded"] != index or event["side"] != 0
                        or event["slot"] not in (0, 2) or event["raw"] != row["word"]
                        or event["word"] != event["raw"] & 0x77f
                        or event["pressed"] != event["word"] & ~event["previous"]):
                    raise ValueError(f"invalid P1 history at {index}")
                clock = when

    checked(reference)
    checked(trial)
    decoded = []
    changes = []
    shifts = []
    keys = ("field", "gf", "tick", "slot", "raw", "word", "previous", "pressed")
    for a, b in zip(reference, trial):
        gf = a["decoded"]
        if a["word"] != b["word"]:
            decoded.append(gf)
        if len(a["reads"]) != len(b["reads"]):
            raise ValueError(f"read count differs at {gf}")
        for i, (x, y) in enumerate(zip(a["reads"], b["reads"])):
            changed = {k: (x[k], y[k]) for k in keys if x[k] != y[k]}
            if changed:
                changes.append((gf, i, changed))
            delta = stamp(y["field"], y["line"]) - stamp(x["field"], x["line"])
            if delta:
                shifts.append((gf, i, delta))
    return dict(decoded=decoded, reads=changes, scanlines=shifts)
