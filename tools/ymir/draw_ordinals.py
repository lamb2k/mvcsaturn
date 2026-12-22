"""Index completed draws at pre-field boundaries and input publication.

Only for the MVC1360 and MVC1439 draws.tsv observer. Verify image and
observer identity separately. A boundary can fall inside a two-byte store.
"""
from irq_events import next_random

CALL, STORE, DONE = 0x6036e20, 0x6038430, 0x603844a
PUBLISH = 0x6018f92
ROW, AFTER_ROW = 0x278be2a, 0x278be2c


def index(rows, fields):
    """Validate a complete cold trace without inferring ordinals from seed equality."""
    if type(fields) is not int or fields <= 0:
        raise ValueError("invalid field count")
    draws, boundaries, publications = [], [], []
    call = None
    writing = False
    field, seed = -1, 0
    for seq, r in enumerate(rows, 1):
        if len(r) != 15 or any(type(v) is not int or not 0 <= v < 2**32 for v in r):
            raise ValueError("invalid observation")
        number, frame, line, pc, op, pr, r5, _, count, word, *_ = r
        if (seq != number or line >= 512 or op > 65535 or any(v > 65535 for v in r[8:])
                or frame != field + int(pc == 0) or frame >= fields):
            raise ValueError("broken trace order or width")
        if pc == 0:
            field = frame
            if op:
                raise ValueError("instruction at boundary")
            allowed = {seed}
            if writing:
                new = next_random(seed)
                allowed.update((new, (new & 0xff00) | (seed & 255),
                                (seed & 0xff00) | (new & 255)))
            if word not in allowed:
                raise ValueError("unexplained boundary word")
            boundaries.append((len(draws), count, word, writing))
        elif pc == DONE:
            if (not writing or op != 0x7140 or pr != 0x6036e8e or
                    word != next_random(seed) or (r5 & 65535) != word):
                raise ValueError("invalid completed draw")
            draws.append((call[1], call[8], call[5], seed, word))
            call, writing, seed = None, False, word
        elif word != seed:
            raise ValueError("unobserved word change")
        elif pc == CALL:
            if call is not None or op != 0x2f86:
                raise ValueError("unexpected call")
            call = r
        elif pc == STORE:
            if call is None or writing or op != 0x65e2 or pr != 0x6036e8e:
                raise ValueError("unexpected store")
            writing = True
        elif pc == PUBLISH:
            if writing or op != 0x5782:
                raise ValueError("invalid publication")
            publications.append((field, count, len(draws), word))
        elif pc not in (ROW, AFTER_ROW):
            raise ValueError("unexpected observer site")
    if field + 1 != fields or call is not None:
        raise ValueError("truncated observation")
    return draws, boundaries, publications
