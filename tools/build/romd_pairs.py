"""Optional ROMD data windows for two adjacent 1 KiB ring slots."""
import hashlib

SECTOR = 2048
PAGES = 1024
FIRST = 3 * (PAGES + 256)


def append_windows(romd, program):
    """Keep the data and opcode pieces in place. Use the final data view."""
    if len(romd) != FIRST * SECTOR or len(program) != PAGES * 4096:
        raise ValueError("unexpected ROMD or program length")
    windows = bytearray()
    for page in range(PAGES):
        base = page * 6144
        source = program[page*4096:(page+1)*4096]
        if romd[base:base+4096] != source:
            raise ValueError(f"wrong data view at page {page}")
        windows.extend(source[1024:3072])
    romd.extend(windows)
    return dict(first_sector=FIRST, sectors=PAGES, sha256=hashlib.sha256(windows).hexdigest())
