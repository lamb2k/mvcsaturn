#!/usr/bin/env python3
"""Register census over the stages2 evidence runs: raster splits (do the two register sets of a picture differ, and in what), row scroll (video control
bit 0), layer orders, priority masks. Pictures = pictures of the fight scene of each run (evidence.Run.win).
usage: census2.py [stage ...]     env STG_WORK. Writes $STG_WORK/census2.json
"""
from __future__ import annotations

import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evidence as E

W = os.environ["STG_WORK"]
NAMES = {0: "obj", 1: "s1map", 2: "s2map", 3: "s3map", 4: "rowbase", 5: "pal", 6: "s1x", 7: "s1y", 8: "s2x", 9: "s2y", 10: "s3x", 11: "s3y", 16: "rowofs", 17: "vctl"}


def main(argv):
    stages = [int(x) for x in argv] or list(range(12))
    out = {}
    for st in stages:
        pics = splits = differing = rowscroll = 0
        diffs = collections.Counter()
        orders = collections.Counter()
        masks = collections.Counter()
        lines = collections.Counter()
        vctl = collections.Counter()
        for r in E.runs_of(st):
            for k in range(r.win[0] + 5, r.win[1]):
                try:
                    segs = r.tl.segments(k)
                except KeyError:
                    continue
                pics += 1
                a0, b0 = segs[0][2], segs[0][3]
                vctl[a0[17]] += 1
                if a0[17] & 1:
                    rowscroll += 1
                orders[(b0[19] >> 6) & 0xff] += 1
                masks[tuple(b0[20:24])] += 1
                if len(segs) > 1:
                    splits += 1
                    lines[(segs[0][1])] += 1
                    d = [i for i in range(32) if segs[0][2][i] != segs[-1][2][i]]
                    if segs[0][3][19] != segs[-1][3][19]:
                        d.append(100)
                    if d:
                        differing += 1
                        for i in d:
                            diffs[NAMES.get(i, "layerctl" if i == 100 else "a%d" % i)] += 1
        out[st] = dict(pictures=pics, split_pictures=splits, differing_pictures=differing, first_split_rows=dict(lines.most_common(5)),
                       registers_that_differ=dict(diffs), rowscroll_pictures=rowscroll, video_ctl_values={hex(k): v for k, v in vctl.items()},
                       layer_orders={hex(k): v for k, v in orders.items()}, priority_mask_sets={str([hex(x) for x in k]): v for k, v in masks.items()})
        print(st, out[st]["pictures"], "split", splits, "differ", differing, dict(diffs), "rowscroll", rowscroll, "vctl", out[st]["video_ctl_values"], "masks", len(masks), flush=True)
    json.dump(out, open(W + "/census2.json", "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1:])
