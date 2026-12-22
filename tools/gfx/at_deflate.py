#!/usr/bin/env python3
"""arttier lane (HOST): deflate on top of hrd. Reads the CHnn.BIN files of tools/gfx/char_sets.py (folder argv[1], report json argv[2]) and measures raw-deflate level 9
on the data pages: independent 4 KB pages, independent 16 KB chunks (the disc pack chunk of pack_cd.py), and the whole data run.
Ratio = deflated bytes / hrd bytes. Head pages (dictionary and index) are not deflated (the decoder reads them in place).
Output: table to stdout and argv[3] json."""
import sys, json, zlib, os
d, rep, outj = sys.argv[1], json.load(open(sys.argv[2])), sys.argv[3]
def defl(b): c = zlib.compressobj(9, zlib.DEFLATED, -15); return len(c.compress(b) + c.flush())
rows = {}
tot = dict(hrd=0, p4=0, c16=0, whole=0, pages=0, p4pk=0)
print("%-17s %9s %9s %9s %9s  %s" % ("character", "hrd KB", "4K pgs", "16K chnk", "whole", "ratio 4K/16K/whole"))
for name, r in rep.items():
    b = open(os.path.join(d, r["file"]), "rb").read()
    data = b[r["head_pages"] * 4096:]
    n = len(data)
    pages = [data[i:i + 4096] for i in range(0, n, 4096)]
    p4 = [defl(p) for p in pages]
    # pack deflated pages tightly: each costs its size + 2 bytes length (a 4 KB page stored raw when deflate does not help)
    p4sz = [min(x, 4096) + 2 for x in p4]
    p4pk = sum(p4sz)
    c16 = sum(min(defl(data[i:i + 16384]), 16384) for i in range(0, n, 16384))
    wh = defl(data)
    rows[name] = dict(hrd=n, p4=sum(p4), p4pk=p4pk, c16=c16, whole=wh, pages=len(pages), page_ratio_min=min(x / 4096 for x in p4), page_ratio_max=max(x / 4096 for x in p4))
    for k, v in (("hrd", n), ("p4", sum(p4)), ("p4pk", p4pk), ("c16", c16), ("whole", wh), ("pages", len(pages))): tot[k] += v
    print("%-17s %9.0f %9.0f %9.0f %9.0f  %.3f %.3f %.3f" % (name, n / 1024, sum(p4) / 1024, c16 / 1024, wh / 1024, sum(p4) / n, c16 / n, wh / n))
print("%-17s %9.0f %9.0f %9.0f %9.0f  %.3f %.3f %.3f" % ("total", tot["hrd"] / 1024, tot["p4"] / 1024, tot["c16"] / 1024, tot["whole"] / 1024, tot["p4"] / tot["hrd"], tot["c16"] / tot["hrd"], tot["whole"] / tot["hrd"]))
json.dump(dict(rows=rows, total=tot), open(outj, "w"), indent=1)
