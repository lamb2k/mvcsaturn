"""Attribute MVC1915 misses on the exact MVC1439 link to draw or read-ahead.

Use the checked events from partner_misses and the origin stream of that
same run. Addresses are SH-2 return PCs and source buffers for this link.
An in-crop object is evidence of demand, not a displayed pixel.
"""
import struct

import object_tiles

RECORD = struct.Struct("<6I")
DRAW = 0x06024C4A
PREFETCH = 0x06025364
SNAP = 0x060DDB90
BANKS = (0x060B5180, 0x060B7180)


def check(raw, events):
    """Join in stream order, including duplicate keys and busy requests.

    Each record precedes an 8192-byte object bank only for prefetch.
    The actual fetch can cross a field boundary after the initial call.
    Return the placements from the source the caller used, before clipping.
    """
    offset = 0
    result = []
    for i, event in enumerate(events, 1):
        if offset + RECORD.size > len(raw):
            raise ValueError("missing origin record")
        index, key, link, call, pointer, field = RECORD.unpack_from(raw, offset)
        offset += RECORD.size
        if (index, key, field) != (i, event["key"], event["field"]):
            raise ValueError("origin and miss differ")
        if event["cpu"] != 1 or field - call not in (0, 1):
            raise ValueError("wrong CPU or call field")
        if link == DRAW and pointer == SNAP:
            placements = event["placements"]
        elif link == PREFETCH and pointer in BANKS:
            words = object_tiles.snapshot_words(raw[offset:offset + 8192])
            offset += 8192
            placements = [pos for k, pos in object_tiles.tiles(words) if k == key]
        else:
            raise ValueError("unknown caller or object buffer")
        if not placements:
            raise ValueError("key absent from caller's object list")
        result.append(dict(key=key, field=field, call=call, pointer=pointer,
                           prefetch=link == PREFETCH, placements=placements,
                           in_crop=any(-16 < x < 352 and -16 < y < 224
                                       for x, y, *_ in placements)))
    if offset != len(raw):
        raise ValueError("unconsumed origin bytes")
    return result
