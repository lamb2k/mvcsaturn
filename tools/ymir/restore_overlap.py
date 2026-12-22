"""Check parallel replay observations against a fixed field schedule.

Use decoded, complete rows only. A live writer can end at any prefix.
The caller verifies capture provenance, input identity and closed receipts.
"""
from itertools import zip_longest


def compare(fields, baseline, continuous, restored, *, width, closed=False):
    """Compare all available pairs even when the restored pass has not begun."""
    if type(width) is not int or width < 2 or type(closed) is not bool:
        raise ValueError("invalid comparison settings")
    missing = object()
    lengths = [0, 0, 0]
    count = 0
    previous = None
    for field, *rows in zip_longest(fields, baseline, continuous, restored, fillvalue=missing):
        if type(field) is not int or field < 0 or (previous is not None and field <= previous):
            raise ValueError("invalid schedule or extra observation")
        previous = field
        count += 1
        reference = None
        for arm, row in enumerate(rows):
            if row is missing:
                if closed:
                    raise ValueError(f"missing arm {arm} at field {field}")
                continue
            if (len(row) != width or any(type(x) is not int for x in row)
                    or row[0] != field):
                raise ValueError(f"invalid arm {arm} at field {field}")
            lengths[arm] += 1
            if reference is None:
                reference = row
            else:
                for column, (a, b) in enumerate(zip(reference, row)):
                    if a != b:
                        raise ValueError(f"arm {arm} differs at field {field} column {column}")
    if not count:
        raise ValueError("empty schedule")
    return dict(expected=count, lengths=lengths, continuous_overlap=min(lengths[:2]),
                restored_overlap=min(lengths), closed=closed)
