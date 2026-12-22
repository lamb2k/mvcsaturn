"""Check field samples around same-team practice restarts (MVC2248/2255).

Reports service work, never audible continuity or permission to route input.
Verify the link, sound maps and sample bytes independently.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Restart:
    # Keep all posts, including a request replaced before completion.
    posts: tuple  # (field, sequence, roster)
    completed: int
    read: int
    kept: int


def sound_restarts(rows, picks, requests):
    """Use the reset request fields, not the later fight openings, as boundaries.

    Expect one settled plan at capture start and the same plan at each end.
    Bytes count the entire interval, including work on superseded rosters.
    """
    rows = [tuple(r) for r in rows]
    requests = tuple(requests)
    picks = tuple(picks)
    if len(picks) != 4 or any(type(x) is not int or not 0 <= x < 255 for x in picks):
        raise ValueError("invalid team")
    roster = int.from_bytes(bytes(picks), 'big')
    if not rows or len(rows[0]) not in (58, 59):
        raise ValueError("missing sound trace")
    start = rows[0]
    for i, r in enumerate(rows):
        if (len(r) != len(start) or any(type(x) is not int or not 0 <= x <= 0xffffffff for x in r)
                or not r[0] or r[0] != start[0]+i):
            raise ValueError("bad or discontinuous sample")
        if (not r[1] or not r[2] or r[2] > r[1] or r[3] > 1 or r[4:6] != (0x25a78000, 1)
                or r[8] != r[1] or r[9:11] != (1, 0) or not 0 < r[11] == start[11] <= 640
                or r[-1] > 1):
            raise ValueError("invalid sound service")
        prev = rows[i-1] if i else r
        if (r[1]-prev[1] not in (0, 1) or r[2] < prev[2]
                or r[17] < prev[17] or r[20] < prev[20]):
            raise ValueError("skipped request or counter regression")
        if (not i or r[1:4] != prev[1:4]) and not r[-1]:
            raise ValueError("missing transition snapshot")
        if r[1] != prev[1]:
            if r[21:25] != tuple(r[6].to_bytes(4, 'big')):
                raise ValueError("post disagrees with prefetch")
        elif r[6] != prev[6]:
            raise ValueError("roster changed without post")
    if (any(type(f) is not int or not start[0] < f <= rows[-1][0] for f in requests)
            or tuple(sorted(set(requests))) != requests):
        raise ValueError("invalid reset fields")

    def settled(r):
        return (r[1] == r[2] == r[7] and not r[3] and r[6] == roster and r[21:25] == picks
                and r[19] == start[19] > 0 and 0 < r[25] == r[26] <= 5 and r[25:57] == start[25:57])

    ends = [f-start[0] for f in requests] + [len(rows)]
    if not settled(start) or any(not settled(rows[i-1]) for i in ends):
        raise ValueError("incomplete or different final plan")
    if any(r[1:4] != start[1:4] or (r[17], r[20]) != (start[17], start[20]) for r in rows[:ends[0]]):
        raise ValueError("work outside restart")
    results = []
    for a, b in zip(ends, ends[1:]):
        before, end = rows[a-1], rows[b-1]
        posts = tuple((rows[i][0], rows[i][1], tuple(rows[i][6].to_bytes(4, 'big')))
                      for i in range(a, b) if rows[i][1] != rows[i-1][1])
        if not posts:
            raise ValueError("missing restart post")
        done = next(i for i in range(a, b) if rows[i][2] == end[1] and not rows[i][3])
        if any(not settled(r) or (r[17], r[20]) != (end[17], end[20]) for r in rows[done:b]):
            raise ValueError("unstable completion")
        read, kept = end[17]-before[17], end[20]-before[20]
        if len(posts) == 1 and read+kept != start[19]:
            raise ValueError("unaccounted plan bytes")
        results.append(Restart(posts, rows[done][0], read, kept))
    return tuple(results)


def paired_sound_restarts(rows, picks, requests, resources, opening_fields):
    """Bind resources.tsv snapshots to sound.tsv at each observed 11ef2.

    Supply the initial and returning fields independently from init.tsv
    in the same verified capture. A final request may have no opening.
    This checks the sound join only. Check the loader and art separately.
    """
    rows = [tuple(r) for r in rows]
    requests = tuple(requests)
    results = sound_restarts(rows, picks, requests)
    fields = tuple(opening_fields)
    resources = [tuple(r) for r in resources]
    first = rows[0][0]
    if (not fields or len(fields) != len(resources) or len(fields) < len(requests)
            or any(type(f) is not int or not first <= f <= rows[-1][0] for f in fields)
            or fields != tuple(sorted(set(fields)))):
        raise ValueError("missing or invalid opening fields")
    for i, (field, resource) in enumerate(zip(fields, resources)):
        if (len(resource) != 218 or any(type(n) is not int or not 0 <= n <= 0xffffffff
                                        for n in resource) or resource[0] != field):
            raise ValueError("wrong opening resource sample")
        if (i > len(results) or (i and field < results[i-1].completed)
                or (i < len(requests) and field >= requests[i])):
            raise ValueError("opening outside settled restart window")
        # Posted, loaded, busy, base address, ready flag and packed team.
        if resource[44:50] != rows[field-first][1:7]:
            raise ValueError(f"resource and sound disagree at field {field}")
    return results
