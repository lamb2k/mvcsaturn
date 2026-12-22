"""Decode the port's fixed three-plane layout for a 352x224 integer crop.

Assumes the stage pack layout from tools/stages/convert.py, no line scroll,
normal transparency and no color math. Index zero denotes the back screen.
This models only backgrounds. Check against debugger layer captures.
"""
import struct

import numpy as np

from scroll_view import pattern_pens


def layer(mem, index, x, y):
    """Return CRAM indices after flips and wrapping, in display order."""
    if index not in (0, 1, 2) or len(mem) != 0x80000:
        raise ValueError("invalid layer or VDP2 dump")
    size = 8 if index == 0 else 16
    side = 128 if index == 2 else 64
    out = np.zeros((224 + size, 352 + size), dtype=np.uint16)
    for top in range(0, 225, size):
        row = ((y + top) // size) % side
        for left in range(0, 353, size):
            col = ((x + left) // size) % side
            if index == 0:
                addr = (64 * row + col) * 4
            else:
                plane = (row // 64 * 2 + col // 64) * 4
                page = (row % 64 // 32) * 2 + col % 64 // 32
                addr = (index * 16384 + (plane + page) * 4096
                        + (row % 32 * 32 + col % 32) * 4)
            name, = struct.unpack_from(">I", mem, addr)
            if index == 0:
                start = (name & 0xffff) * 32
                packed = np.frombuffer(mem, np.uint8, count=32, offset=start)
                tile = np.stack([packed >> 4, packed & 15], 1).reshape(8, 8)
                if name & 0x80000000:
                    tile = tile[::-1]
                if name & 0x40000000:
                    tile = tile[:, ::-1]
            else:
                tile = np.frombuffer(pattern_pens(mem, name), np.uint8).reshape(16, 16)
            bank = (name >> 16) & 127
            out[top:top+size, left:left+size] = np.where(
                tile, bank * 16 + tile.astype(np.uint16), 0)
    return out[y % size:y % size + 224, x % size:x % size + 352]


def composite(layers, priorities):
    """A disabled plane has priority zero. Lower layer number wins ties."""
    if len(layers) != 3 or len(priorities) != 3 or any(
            not 0 <= p <= 7 for p in priorities):
        raise ValueError("expected three background priorities in 0..7")
    result = np.zeros((224, 352), dtype=np.uint16)
    for i in sorted((2, 1, 0), key=priorities.__getitem__):
        if priorities[i]:
            np.copyto(result, layers[i], where=layers[i] != 0)
    return result


def exposed_quadrants(front, middle, x, y, *, block=1):
    """Scroll 3 window indices behind two higher-priority backgrounds.

    Only for the simple layout above. Ignore sprites, which can move while
    the same background map remains applied. A mixed block retains every
    underlying quadrant it intersects. Recompute when either cover changes.
    """
    if block not in (1, 2, 4, 8, 16) or any(
            t.shape != (224, 352) for t in (front, middle)):
        raise ValueError("invalid block or foreground geometry")
    exposed = (front == 0) & (middle == 0)
    if block != 1:
        blocks = exposed.reshape(224 // block, block, 352 // block, block)
        exposed = blocks.any(axis=(1, 3)).repeat(block, 0).repeat(block, 1)
    rows, cols = np.nonzero(exposed)
    rows = (rows + (y & 31)) // 16
    cols = (cols + (x & 31)) // 16
    return set(np.unique(((rows // 2 * 13 + cols // 2) * 4)
                         + 2 * (rows & 1) + (cols & 1)).tolist())


def opaque_cells(mem, *, block=8):
    """Offline flags per 8x8 cell. Credit only fully opaque subblocks."""
    if block not in (1, 2, 4, 8):
        raise ValueError("invalid opacity block")
    packed = np.frombuffer(mem, np.uint8).reshape(16384, 32)
    pixels = np.stack((packed >> 4, packed & 15), axis=2) != 0
    side = 8 // block
    flags = pixels.reshape(16384, side, block, side, block).all(axis=(2, 4))
    return flags[:, 0, 0] if block == 8 else flags


def foreground(mem, opaque, index, x, y):
    """Conservative 8x8 cover from map words and a table of opaque cells.

    Caller must validate the stage pack and higher layer priority. Never
    credit mixed cells, sprites or patterns whose contents can change.
    """
    if (index not in (0, 1) or len(mem) < 32768 or opaque.dtype != np.bool_
            or opaque.shape not in ((16384,), (16384, 2, 2), (16384, 4, 4), (16384, 8, 8))):
        raise ValueError("invalid foreground map or opacity table")
    names = np.frombuffer(mem, '>u4', count=4096, offset=index * 16384)
    row, col = np.ogrid[:29, :45]
    row = (row + y // 8) % (64 << index)
    col = (col + x // 8) % (64 << index)
    if index:
        page = (row // 64) * 2 + col // 64
        words = names[page * 1024 + (row // 2 % 32) * 32 + col // 2 % 32]
        indices = (words & 65535) + (((row % 2) * 2 + col % 2) ^ (words >> 30))
    else:
        words = names[row * 64 + col]
        indices = words & 65535
    if opaque.ndim == 1:
        flags, block = opaque[indices], 8
    else:
        side = opaque.shape[1]
        block = 8 // side
        dy, dx = np.ogrid[:side, :side]
        flip = (words >> 30)[:, :, None, None]
        flags = opaque[indices[:, :, None, None], dy ^ ((flip >> 1) * (side - 1)),
                       dx ^ ((flip & 1) * (side - 1))]
        flags = flags.transpose(0, 2, 1, 3).reshape(29 * side, 45 * side)
    covered = flags.repeat(block, axis=0).repeat(block, axis=1)
    return covered[y % 8:y % 8 + 224, x % 8:x % 8 + 352]
