"""bakebg lane: reader and replay model of the .bg traces written by tools/gfx/bg_tap.lua (MAME, one record per picture hand-off). Evidence tool, nothing game derived is committed.
A record holds the CPS-A registers, the game mode and stage, the count of graphics RAM writes since the last hand-off and the content of every 128 byte granule written since then."""
import struct, numpy as np

HDR = struct.Struct("<IIHBBH")     # flip, frame, mode, stage, pad, gframe
CELL = (8, 16, 32)

def read(path):
    """generator of dicts: flip, frame, mode, stage, gframe, regs (18 u16), layerctl, nwrites, gran (dict granule -> 64 u16 words as numpy array)"""
    import gzip
    b = (gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")).read()
    p = 0
    n = len(b)
    while p + 58 <= n:
        flip, frame, mode, stage, _, gf = HDR.unpack_from(b, p); p += HDR.size
        regs = struct.unpack_from("<18H", b, p); p += 36
        lc, nw, ng = struct.unpack_from("<HIH", b, p); p += 8
        gran = {}
        for _i in range(ng):
            g = struct.unpack_from("<H", b, p)[0]; p += 2
            gran[g] = np.frombuffer(b, dtype="<u2", count=64, offset=p); p += 128
        yield dict(flip=flip, frame=frame, mode=mode, stage=stage, gframe=gf, regs=regs, lc=lc, nwrites=nw, gran=gran)

def want(mode, stage):
    """the pack the picture needs (sat_gfx.c scroll_frame): title 0x100, select and VS 0x101, the stage's own from the fight on; None = keep what is loaded"""
    if mode == 0: return 0x100
    if mode == 4: return 0x101
    if mode >= 8 and stage < 12: return stage
    return None

_idx_cache = {}
def window(L, wx, wy):
    """visible cells of layer L for a picture whose top left is at world pixel (wx, wy): arrays (map index idx, shadow index rr*64+cc), in the order of scroll_cells (rows outer, columns inner)"""
    cell = CELL[L]
    ncol = 352 // cell + 2; nrow = 224 // cell + 2
    c0 = (wx // cell) & 63; r0 = (wy // cell) & 63
    if L == 0: ncol, nrow = 46, 30
    key = (L, c0, r0)
    v = _idx_cache.get(key)
    if v is None:
        rr = (r0 + np.arange(nrow)) & 63
        cc = (c0 + np.arange(ncol)) & 63
        R, C = np.meshgrid(rr, cc, indexing="ij")
        if L == 0: idx = (R & 0x1f) + (C << 5) + ((R & 0x20) << 6)
        elif L == 1: idx = (R & 0x0f) + (C << 4) + ((R & 0x30) << 6)
        else: idx = (R & 7) + (C << 3) + ((R & 0x38) << 6)
        v = (idx.ravel().astype(np.int32), (R * 64 + C).ravel().astype(np.int32))
        _idx_cache[key] = v
    return v

def layer_geometry(regs, L):
    base = (regs[1 + L] << 8) & 0x3ffff
    wx = regs[6 + 2 * L] + 64 + 16; wy = regs[7 + 2 * L] + 16
    return base, wx, wy

class State:
    """graphics RAM image (192 KB as 16 bit words) rebuilt from the granule records"""
    def __init__(self):
        self.w = np.zeros(0x18000 // 1 // 2 * 2 // 2 * 2, dtype=np.uint16)  # 0x30000 bytes / 2 = 0x18000 words
        self.w = np.zeros(0x18000, dtype=np.uint16)
    def apply(self, gran):
        for g, words in gran.items():
            self.w[g * 64:(g + 1) * 64] = words
    def entries(self, base):
        m = self.w[base // 2: base // 2 + 0x2000].astype(np.uint32)
        return (m[0::2] << 16) | m[1::2]
