"""Check the MVC942 passive slave trace on MVC872, before menu integration.

Inspect the actual END pointer, not the last reported sprite count. A pack
map cannot prove that a palette write or a live table update would be safe.
"""
from collections import Counter


BEGIN, END, PLOT = 0x60a3e80, 0x60a3edc, 0x60a4068
SITES = ((BEGIN, 0x5144), (END, 0x9102), (PLOT, 0x2f86))
LIMIT = (0x6e00 - 0x60) // 32 - 1 - 6


def title_tables(lines):
    """Read through the first complete non-title list after the title.

    Later loader plots can reuse an earlier list without building a new one.
    They are outside this check. Do not discard a plot within the title.
    """
    titles, maps = [], set()
    last = -1
    closed = False
    for index, line in enumerate(lines):
        (field, pc, opcode, obj, arg, vram, regs, a, b, table, started, shown,
         held, sync, waits, stage, pack, *banks) = map(int, line.split())
        if (field < last or (pc, opcode) != SITES[index % 3] or
                (obj, vram, regs, a, b) != (0x60e7844, 0x25c00000, 0x25d00000, 0, 0x8000)
                or table not in (0, 1) or len(banks) != 96 * (pc == END and field < 4400)):
            raise ValueError("wrong list trace or symbol layout")
        last = field
        if pc == BEGIN:
            back = table
        elif table != back:
            raise ValueError("table changed during assembly")
        if pc == PLOT and closed:
            break
        if pc != END:
            continue
        count, misaligned = divmod(arg - vram - table * b - 0x60, 32)
        if misaligned or not 0 <= count <= 1000:
            raise ValueError("invalid end pointer")
        if stage != 0x100 or not pack:
            if titles:
                closed = True
            continue
        if closed or not banks or any(p != 255 and not 0 <= p < 95 for p in banks):
            raise ValueError("unexpected title or palette conflict")
        if count > LIMIT:
            raise ValueError("insufficient room for six selector rows")
        titles.append((field, count, table))
        maps.add(tuple(banks))
    else:
        raise ValueError("no complete transition out of the title")
    if {t for _, _, t in titles} != {0, 1}:
        raise ValueError("incomplete title")
    peak, when = max((count, field) for field, count, _ in titles)
    return dict(first=titles[0][0], last=titles[-1][0], lists=len(titles),
                per_table=dict(Counter(t for _, _, t in titles)),
                peak=peak, peak_field=when, spare=LIMIT - peak,
                maps=len(maps), banks=sorted({p for row in maps for p in row if p != 255}))
