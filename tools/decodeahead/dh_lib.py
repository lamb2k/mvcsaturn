"""decodeahead lane: reader of the .dh traces written by tools/gfx/dh_tap.lua (MAME, one record per picture hand-off). Evidence tool, nothing game derived is committed."""
import struct, numpy as np

HDR = struct.Struct("<IIHBBHH")       # flip, frame, mode, stage, pad, nobj, gframe
ST = struct.Struct("<HHIIIBBHH")      # id, flag, frame ptr, cursor, table, cat, anim, x, y
PK = struct.Struct("<4B")

def read(path):
    """list of dicts: flip, frame, mode, stage, gframe, st (4 tuples), picks (4), objs (numpy uint16 n x 4: x y code attr)"""
    b = open(path, "rb").read()
    p = 0; out = []
    while p + HDR.size <= len(b):
        flip, frame, mode, stage, _, nobj, gframe = HDR.unpack_from(b, p); p += HDR.size
        st = []
        for k in range(4):
            st.append(ST.unpack_from(b, p)); p += ST.size
        picks = PK.unpack_from(b, p); p += PK.size
        n = nobj * 8
        objs = np.frombuffer(b, dtype="<u2", count=nobj * 4, offset=p).reshape(nobj, 4); p += n
        out.append(dict(flip=flip, frame=frame, mode=mode, stage=stage, gframe=gframe, st=st, picks=picks, objs=objs))
    return out
