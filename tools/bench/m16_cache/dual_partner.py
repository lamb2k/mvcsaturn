"""Plan both partner supplements on the measured stage 3 layout. Host only."""
import struct

from compare import require
from granule_budget import packed_groups, preloaded
from partner_preload import catalog, stage_three
from sparse_replay import bank

PAGE = 4096
POOL = 0x0273f000
CODE = 0x02750000
ARENA = 0x027b6000
START = ARENA+62*PAGE
STOP = ARENA+67*PAGE


def choose(romg, romd, trained):
    tables, _ = catalog(romg)
    original = preloaded(romg, romd)
    first, stage, _ = stage_three(romg, trained)
    require(len(trained) == 1682 and first == 36 and len(set(stage)-original) == 272,
            "Wrong training set or first partner")
    extra = (set(tables[40]) & set(tables[2])) - original - trained - set(stage)
    require(len(extra) == 517 and 0x5500 not in extra, "Wrong second partner")
    return stage, trained | extra


def layout(romd, chosen, pack):
    pages, used = bank(packed_groups(romd, chosen, pack), "shared")
    require(len(pages) == 23 and pages[-2].obj is pages[-3], "Unexpected bank shape")
    return pages, used


def addresses():
    # 17 pool pages, four arena pages, shared scratch, then one cache page.
    return list(range(POOL, CODE, PAGE)) + list(range(START, STOP-PAGE, PAGE)) + [
        STOP-2*PAGE+2048, STOP-PAGE]


def install(pages, module):
    """In-memory diagnostic image. Physical slot 17 contains code and direct lines."""
    pointers = addresses()
    require(len(pages) == len(pointers) == 23 and 0 < len(module) <= 1792
            and pages[0][:4] == b"SG\0\5" and pages[0][6:8] == b"\0\x15"
            and isinstance(pages[-2], memoryview) and len(pages[-2]) == 2048
            and pages[-2].obj is pages[-3] and not any(pages[0][8:16])
            and not any(pages[-3][2048:]) and not any(pages[-2]) and not any(pages[-1]),
            "Not a cold two-partner layout")
    raw = bytearray(23*PAGE)
    for i, page in enumerate(pages):
        if i == 21:
            continue
        require(len(page) == PAGE, "Partial page")
        slot = i if i < 17 or i == 22 else i+1
        raw[slot*PAGE:(slot+1)*PAGE] = page
    struct.pack_into(">23I", raw, 16, *pointers)
    raw[17*PAGE:17*PAGE+len(module)] = module
    return raw
