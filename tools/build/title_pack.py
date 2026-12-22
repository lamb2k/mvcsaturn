"""Experimental ROMG title preload for slot 60."""
import hashlib
import struct


def title_keys(blob, program, allow):
    """Verify the nine-sector diagnostic against this build's actual inputs.

    Sector 15 stays on its normal path, including any title prompt edit.
    Slot 60 may only duplicate one resident granule for the crossing read.
    """
    if (len(blob) != 18432 or hashlib.sha256(blob).hexdigest() !=
            "38a1298f615148e4f4184114fba29eceed9181186ab39ca5ad416d7034e343fa"):
        raise ValueError("unverified title pack")
    if len(program) != 4194304 or len(allow) != 524288:
        raise ValueError("bad source extent")
    sectors = (16, 1347, 1422, 1836, 1867, 1869, 1875, 1890, 1891, 1893, 2484, 2602)
    firsts = (s//3*64 + s%3*32 for s in sectors)
    keys = [k for first in firsts for k in range(first, first+32)
            if not allow[k*8] & 1 or k == 449*64+3]
    if (len(keys) != 271 or not allow[(449*64+3)*8] & 1
            or tuple(keys) != struct.unpack_from(">271H", blob, 8)):
        raise ValueError("title pack does not match core map")
    if any(program[k*64:k*64+64] != blob[576+i*64:640+i*64] for i, k in enumerate(keys)):
        raise ValueError("title pack does not match program")
    return keys


def pack(sectors, romd, program, allow, resident, *, tables, arena, sector_limit,
         bridges=()):
    """Return a single gl_enter pass in granpack format.

    resident maps an entire skipped ROMD sector to its live bytes. The caller
    must guard those mappings until use. Core data stays on its normal path.
    A bridge duplicates one core granule next to a non-core granule to
    serve a read spanning both. Both halves must be in the verified source.
    Budget all touched pages as new tables, even when some already exist.
    """
    if len(program) != 4194304 or len(allow) != 524288:
        raise ValueError("bad source extent")
    sectors = tuple(sectors)
    if not sectors or any(type(s) is not int or not 0 <= s < 3072 or s % 3 == 2
                          for s in sectors) or not set(resident) <= set(sectors):
        raise ValueError("invalid ROMD sector or resident set")
    keys = []
    for s in sorted(set(sectors)):
        chunk = romd[s*2048:(s+1)*2048]
        first = s//3*64 + s%3*32
        expected = program[first*64:first*64+2048]
        if chunk != expected:
            raise ValueError("ROMD differs from target program")
        if s in resident:
            if resident[s] != expected:
                raise ValueError("stale resident sector")
            continue
        keys.extend(k for k in range(first, first+32) if not allow[k*8] & 1)
    if bridges:
        needed = set(keys)
        extra = set()
        for k in bridges:
            if (type(k) is not int or not 0 <= k < 65536 or k in extra
                    or not allow[k*8] & 1 or 3*(k//64)+(k%64)//32 not in set(sectors)-set(resident)
                    or not any(j in needed and j//64 == k//64 for j in (k-1, k+1))):
                raise ValueError("invalid bridge")
            extra.add(k)
        keys = sorted(needed | extra)
    n = len(keys)
    offset = (8 + 2*n + 63)//64*64
    size = offset + 64*n
    if not 0 < n <= 384 or len({k//64 for k in keys}) > tables:
        raise ValueError("empty or exceeds index budget")
    if size > arena or size > sector_limit*2048:
        raise ValueError("arena or transfer budget exceeded")
    header = struct.pack(f">HHI{n}H", n, 0, offset, *keys)
    return header.ljust(offset, b"\0") + b"".join(program[k*64:k*64+64] for k in keys)
