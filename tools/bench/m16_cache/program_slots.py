"""M16 host experiment. Repartition the last two cartridge execution slots."""
from hashlib import sha256
import struct

GROUP = 233
LIMITS = (53248, 43792, 42992, 40544) + (16384,) * 8
CART = 0x02787000
END = 0x027A7000
PLACEMENT = {
    "_ovl_sbase": 0x06019B1C,
    "_ovl_ssz": 0x06019DC0,
    "_ovl_skind": 0x06019DB4,
    "_mvc_ovl_gkind": 0x0246E9FC,
    "_mvc_ovl_gneed16": 0x0246EAEC,
}


def require(condition, text):
    if not condition:
        raise ValueError(text)


def validate(bases, sizes, kinds, budgets, lengths):
    """Check both the selector budget and the rounded length of each transfer."""
    require(len(bases) == len(sizes) == 12 and len(lengths) == len(kinds) == len(budgets) == 240,
            "Unexpected table length")
    require(sizes[:4] == LIMITS[:4] and bases[:4] == (0x22C1E0, 0x2391E0, 0x243CF0, 0x24E8E0),
            "Low RAM layout changed")
    cursor = CART
    for start, size in zip(bases[4:], sizes[4:]):
        require(start == cursor and size > 0 and size % 4096 == 0,
                "Unaligned or noncontiguous cartridge slots")
        cursor += size
    require(cursor == END, "Cartridge area changed")
    for g, (kind, units, length) in enumerate(zip(kinds, budgets, lengths)):
        need = 16 * units
        require(kind in (0, 1) and 16 <= length <= need and length % 4 == 0,
                f"Bad program metadata for {g}")
        eligible = [i for i, size in enumerate(sizes) if (i >= 4) == kind and size >= need]
        require(eligible, f"No slot for {g}")
        # The low RAM loader retains the original, independently sized padding.
        if kind:
            transfer = (length + 2047) & ~2047
            require(all(transfer <= sizes[i] for i in eligible), f"Transfer overflow for {g}")
            if g == GROUP:
                require(eligible == [10], "Unexpected slot for group 233")
            else:
                require(len(eligible) >= 7, "Too few regular slots")
    require(kinds[GROUP] == 1 and budgets[GROUP] == 1300 and lengths[GROUP] == 20340,
            "Unexpected group 233")


def trial(sections, symbols, lengths):
    """Return a new section map. No writes to the input link or the disc."""
    for key, address in PLACEMENT.items():
        require(symbols.get(key) == address, f"Unexpected symbol {key}")
    origin, rt = sections[".hw"]
    cart, image = sections[".cart0"]
    require(origin == 0x06014000 and sha256(rt).hexdigest() ==
            "2150d4c46bfd2e33770c9d38ce54a7a9c14914dc47234c6f5bee86af49315f42",
            "Expected stock M16 runtime")
    require(cart == 0x02460000 and sha256(image).hexdigest() ==
            "61b6dc1135154168366a4faf7f3928d361b9284182823215dc3ed293d8967fd2",
            "Expected stock M16 cartridge")
    pool = symbols["_ovl_sbase"] - origin
    cap = symbols["_ovl_ssz"] - origin
    kinds = symbols["_ovl_skind"] - origin
    table = symbols["_mvc_ovl_gkind"] - cart
    budgets = struct.unpack_from(">240H", image, symbols["_mvc_ovl_gneed16"] - cart)
    require(rt[kinds:kinds+12] == bytes([0]*4 + [1]*8), "Unexpected slot types")
    bases = struct.unpack_from(">12I", rt, pool)
    require(bases[4:] == tuple(range(CART, END, 16384)) and
            struct.unpack_from(">12I", rt, cap) == LIMITS and image[table+GROUP] == 0,
            "Unexpected starting layout")

    runtime, program = bytearray(rt), bytearray(image)
    struct.pack_into(">I", runtime, pool + 44, END - 8192)
    struct.pack_into(">2I", runtime, cap + 40, 24576, 8192)
    program[table+GROUP] = 1
    validate(struct.unpack_from(">12I", runtime, pool), struct.unpack_from(">12I", runtime, cap),
             program[table:table+240], budgets, lengths)
    output = sections.copy()
    output[".hw"] = origin, bytes(runtime)
    output[".cart0"] = cart, bytes(program)
    return output
