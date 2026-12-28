#!/usr/bin/env python3
"""Opcode view table bytes (OPX) per owner (lane matchcode, RUNTIME.md section 45).

The lifted code reads jump tables and constants that sit inside the 68000 code through OP8/16/32 (rt.c mvc_opx*): the bytes live in a merged range list, OPX.BIN in low work RAM
(0x200000 up). Until now one list served every function of the program, resident or demand loaded (351 KB, 209 KB of it for functions that are overlays). Here the ranges are cut
per owner: a range belongs to the chunk set (the resident image, or one overlay group) whose lifted code has an OP site with a base address inside it. A range no site claims stays with
the resident image (the safe side). Each overlay group carries its own list in its file; the runtime registers it when the group is loaded (rt.c opx_find).

Range sources (the same three as tools/build/build.py, which this replaces for the split):
  1. every jump table of cfg_dyn.json: (k, k + 2 * entries + 16)
  2. the census bytes (host runner BYTECENSUS .op files, merged runs) padded by `pad` each side
  3. the 512 byte window at an OP site no census range is near (a table the routes never read)
Blob format = OPX.BIN: u32 n, n x (u32 start, u32 length, u32 offset of the bytes from the blob start), the bytes. A range's data sits at an offset of the same parity as its first address."""
import bisect, os, pathlib, re

SITE = re.compile(r"OP(?:8|16|32)\(\(0x([0-9a-f]+)u\+")


def sites_of(paths):
    """OP site base addresses of lifted chunk files (list of paths)"""
    out = set()
    for p in paths:
        out |= {int(m[1], 16) for m in SITE.finditer(pathlib.Path(p).read_text())}
    return out


def census_ranges(files):
    ob = 0
    for f in files:
        ob |= int.from_bytes(pathlib.Path(f).read_bytes(), "little")
    return [(m.start(), m.end()) for m in re.finditer("1+", bin(ob)[2:][::-1])]


_PADDR = None


def next_p(b):
    """the next lifted instruction address after b (all resident and group chunks of MVC_CODE_OUT), or None"""
    global _PADDR
    if _PADDR is None:
        root = pathlib.Path(os.environ["MVC_CODE_OUT"]); st = set()
        for f in list(root.glob("sh2/c*/lifted_mem.c")) + list(root.glob("ovl/g/c*/lifted_mem.c")):
            st |= {int(m, 16) for m in re.findall(r"P\(0x([0-9a-f]+)u\)", f.read_text())}
        _PADDR = sorted(st)
    i = bisect.bisect_right(_PADDR, b)
    return _PADDR[i] if i < len(_PADDR) else None


def all_ranges(cfg_tables, census, pad, site_sets):
    """-> list of (start, end, kind) before merging. cfg_tables {hex key: entries}, census list of (s0, e0) runs or None, site_sets a list of sets of site bases (every owner)"""
    rs = [(int(k, 16), int(k, 16) + 2 * len(v) + 16, "t") for k, v in cfg_tables.items()]
    if census is not None:
        for s0, e0 in census:
            rs.append((max(0, s0 - pad), e0 + pad, "c"))
        ce = [e0 for s0, e0 in census]
        for sites in site_sets:
            for b0 in sites:
                k0 = bisect.bisect_left(ce, b0 - 512)
                if not (k0 < len(census) and census[k0][0] < b0 + 512):
                    rs.append((b0, b0 + 512, "w"))
    else:
        for sites in site_sets:
            for b0 in sites:
                rs.append((b0, b0 + 512, "w"))
    cover = int(os.environ.get("MVC_OPX_COVER", "0") or 0)
    if cover:      # lane master2 (RUNTIME 61.5): the near census run rule above leaves sites whose table start is in no range (a read there is an opx_miss: RUNTIME 58.6, site 0x955d2); give each such site a window of `cover` bytes
        mer = merge([(a_, b_) for a_, b_, k_ in rs]); st_ = [m_[0] for m_ in mer]
        for sites in site_sets:
            for b0 in sorted(sites):
                i = bisect.bisect_right(st_, b0) - 1
                if not (i >= 0 and mer[i][0] <= b0 < mer[i][1]):
                    rs.append((b0, b0 + cover, "w"))
    holes = int(os.environ.get("MVC_OPX_HOLES", "1024") or 0)   # lane e3 (RUNTIME 64): on by default as gated; MVC_OPX_HOLES=0 turns it off
    if holes:      # lane e3 (RUNTIME 64.2): a site whose table start is in no range (the golden routes never ran its function: 223 of 3,376 sites) gets the data hole after it: up to the next lifted instruction, at least 32 and at most `holes` bytes
        mer = merge([(a_, b_) for a_, b_, k_ in rs]); st_ = [m_[0] for m_ in mer]
        for sites in site_sets:
            for b0 in sorted(sites):
                i = bisect.bisect_right(st_, b0) - 1
                if not (i >= 0 and mer[i][0] <= b0 < mer[i][1]):
                    nx = next_p(b0)
                    rs.append((b0, b0 + min(holes, max(32, (nx - b0) if nx else holes)), "h"))
    tails = int(os.environ.get("MVC_OPX_TAILS", "0") or 0)
    if tails and holes:      # lane palon (RUNTIME-ARCHIVE not touched, docs/notes/lanes/84-palon.md): the table start is in a range but the range ends before the table does. The range that holds the start was made for another
        # table (the 3 entry jump table at 0x9b9a8 ends at 0x9b9be, the data tables read at 0x9b9ae and 0x9b9b2 run to 0x9b9ed), so a read of a later entry was an opx_miss (0x9b9ea, only in fights that reach entry 14 or 15).
        # Every site whose range stops short of the next lifted instruction (at most `holes` bytes after the site) gets the rest of the data hole. OFF by default (MVC_OPX_TAILS=1): on the recipe it is 1,660 sites and 38,124 bytes, 5,724 of them in the resident OPX.BIN, and the low RAM region has 1,264 bytes free; the one hole that was reached is closed by an extra census file instead (nba.sh OPXC).
        mer = merge([(a_, b_) for a_, b_, k_ in rs]); st_ = [m_[0] for m_ in mer]
        for sites in site_sets:
            for b0 in sorted(sites):
                i = bisect.bisect_right(st_, b0) - 1
                if i >= 0 and mer[i][0] <= b0 < mer[i][1]:
                    nx = next_p(b0)
                    lim = b0 + min(holes, max(32, (nx - b0) if nx else holes))
                    if mer[i][1] < lim:
                        rs.append((mer[i][1], lim, "h"))
    return rs


FUNC = re.compile(r"^(?:__attribute__\(\(weak\)\) )?void f_([0-9a-f]+)\(void\)\{", re.M)


def fn_starts(paths):
    """every function start of lifted chunk files (the universe, resident and groups)"""
    out = set()
    for p in paths:
        out |= {int(m[1], 16) for m in FUNC.finditer(pathlib.Path(p).read_text())}
    return sorted(out)


def split_ranges(ranges, starts):
    """cut every range at the function starts inside it: a census run is a merge of the tables of many functions, and each piece goes to the function it lies in.
    -> list of (start, end, kind, owner function start)"""
    out = []
    for s, e, k in ranges:
        i = bisect.bisect_right(starts, s) - 1
        a = s
        while a < e:
            nx = starts[i + 1] if i + 1 < len(starts) else e
            b = min(e, nx)
            out.append((a, b, k, starts[i] if i >= 0 else -1))
            a = b
            i += 1
    return out


def owned(ranges, sites, funcs=None):
    """indices of the pieces a chunk set claims: a site base in [start - 640, end), or (funcs: the set of its function starts) the piece lies inside one of its functions"""
    ss = sorted(sites)
    out = set()
    for k, r in enumerate(ranges):
        s, e = r[0], r[1]
        i = bisect.bisect_left(ss, s - 640)
        if i < len(ss) and ss[i] < e:
            out.add(k)
        elif funcs is not None and len(r) > 3 and r[3] in funcs:
            out.add(k)
    return out


def merge(rs):
    rs = sorted(rs)
    mer = []
    for st, en in rs:
        if mer and st <= mer[-1][1]:
            mer[-1][1] = max(mer[-1][1], en)
        else:
            mer.append([st, en])
    return mer


def blob(mer, ops):
    """OPX.BIN format bytes of the merged ranges, the data read from the opcode view image `ops`"""
    off = 4 + 12 * len(mer)
    hdr, body = len(mer).to_bytes(4, "big"), b""
    for st, en in mer:
        if (off + len(body)) % 2 != st % 2:
            body += bytes(1)
        hdr += st.to_bytes(4, "big") + (en - st).to_bytes(4, "big") + (off + len(body)).to_bytes(4, "big")
        body += ops[st:en]
    return hdr + body
