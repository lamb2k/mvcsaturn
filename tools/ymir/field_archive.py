"""Lossless indexing of fixed-size field samples from one authenticated run."""
from hashlib import sha256


def pack(expected, records, *, size):
    """Expected is the ordered field schedule. Never collapse timing metadata.

    Each input is (field, published tick, sprite hash, screen hash, bytes).
    Compare bytes before sharing storage. A screen hash is only a label.
    """
    if type(size) is not int or size <= 0:
        raise ValueError("invalid record size")
    blobs, index = {}, []
    last = -1
    for target, (field, tick, sprite, screen, data) in zip(expected, records, strict=True):
        if (any(type(n) is not int or n < 0 for n in (target, field, tick, sprite, screen))
                or field != target or field <= last or max(sprite, screen) >= 2**64):
            raise ValueError("unexpected field or metadata")
        if not isinstance(data, bytes) or len(data) != size:
            raise ValueError("wrong field payload")
        key = sha256(data).hexdigest()
        if blobs.setdefault(key, data) != data:
            raise ValueError("payload digest collision")
        index.append((field, tick, sprite, screen, key))
        last = field
    if not index:
        raise ValueError("empty field archive")
    return index, blobs


def verify(expected, index, blobs, *, size):
    """Check the complete index against independently retained metadata.

    Expected rows include the original payload SHA-256. Supply the original
    ordered list, never a list regenerated from the archive under review.
    """
    if type(size) is not int or size <= 0:
        raise ValueError("invalid record size")
    used = set()
    last = -1
    for reference, row in zip(expected, index, strict=True):
        field, tick, sprite, screen, key = row
        if (tuple(reference) != tuple(row) or not isinstance(key, str)
                or any(type(n) is not int or n < 0 for n in (field, tick, sprite, screen))
                or field <= last
                or max(sprite, screen) >= 2**64):
            raise ValueError("field index mismatch")
        if key not in used:
            data = blobs.get(key)
            if (not isinstance(data, bytes) or not data or len(data) != size
                    or sha256(data).hexdigest() != key):
                raise ValueError("missing or corrupt field payload")
            used.add(key)
        last = field
    if not used or used != blobs.keys():
        raise ValueError("unexpected payload inventory")
    return len(used) * size
