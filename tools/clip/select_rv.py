#!/usr/bin/env python3
"""select_rv.py RAWDIR...: frames of a capture one per REAL VBLANK of the runtime (lane steady30). Yaba stalls the master in demand loads for 8 to 26 frames with no vblank interrupt taken (the model's disc stalls are 3 to 6);
those frames are dropped, so the clip's time base is the runtime's real vblank, the model's own. Writes RAWDIR/sel.json: frame file index of the first frame at which the real vblank count reached rv0 + k, k = 0.."""
import sys, json, pathlib
for d in sys.argv[1:]:
    t = json.loads((pathlib.Path(d) / "take.json").read_text()); L = t["log"]
    sel = []; want = L[0][8]
    for row in L:
        while row[8] >= want:
            sel.append(row[0]); want += 1
    (pathlib.Path(d) / "sel.json").write_text(json.dumps(sel))
    print(d, "frames", len(L), "-> one per real vblank:", len(sel), "(dropped", len(L) - len(sel), "frames with no vblank taken)")
