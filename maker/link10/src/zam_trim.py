"""Lane memoadopt (RUNTIME 60): a copy of SH2ZAM's sh2zam_memo.c with the kernels the port does not use cut out, so that only the three it uses and
the portable paths they jump to take high RAM (the whole file is 2,462 bytes, the three kernels with their portable paths about 750). The submodule is read only;
the cut is made on the text at build time and checked: every asm block is one kernel (.global name .. .size name), every cut C function is named below."""
import re

CUT_C = ("sh2zi_memo_put4_c", "sh2zi_memo_diff8_runs_c")
# what each adoption links: asm kernel and the portable paths it jumps to (unaligned pointers; the port never takes them)
NEED = {"pal": ({"_sh2z_memo_sync16w_batch"}, {"sh2zi_memo_sync16w_batch_c", "sh2zi_memo_sync16w_c"}),
        "snap": ({"_sh2z_memo_copy8_until"}, {"sh2zi_memo_copy8_until_c"})}


def trim_for(src, zam):
    keep, cc = set(), set()
    for z in zam:
        keep |= NEED[z][0]; cc |= NEED[z][1]
    allc = set().union(*(v[1] for v in NEED.values()))
    return trim(src, keep, tuple(CUT_C) + tuple(sorted(allc - cc)))


def trim(src, keep_asm, cut_c=CUT_C):
    out, pos, kept, dropped = [], 0, [], []
    # asm blocks: __asm__(  ...  );  one kernel each
    for m in re.finditer(r'__asm__\(\n(?:".*\n)+?\);\n', src):
        names = re.findall(r'\.global (\w+)', m.group(0))
        if len(names) != 1:
            raise SystemExit("zam_trim: an asm block with %d .global names" % len(names))
        out.append(src[pos:m.start()])
        pos = m.end()
        if names[0] in keep_asm:
            out.append(m.group(0))
            kept.append(names[0])
        else:
            dropped.append(names[0])
    out.append(src[pos:])
    text = "".join(out)
    if set(kept) != set(keep_asm):
        raise SystemExit("zam_trim: kernels missing from the source: %s" % sorted(set(keep_asm) - set(kept)))
    for fn in cut_c:   # definitions at the start of a line, closed by a } at the start of a line
        m = re.search(r'^[A-Za-z0-9_ ]+\*?\s*' + fn + r'\([^;{]*\)\s*\{\n(?:.*\n)*?\}\n', text, re.M)
        if not m:
            raise SystemExit("zam_trim: no definition of " + fn)
        text = text[:m.start()] + text[m.end():]
    return text


def vlc2_consts_only(src):
    """Lane vlc2 (RUNTIME 62): of SH2ZAM's sh2zam_vlc2.c the port links only the 256 byte constant block the inline decode step reads (sh2z_vlc2_consts); the table builder and the table check
    (about 1.5 KB of code, the port has its own check in mvt6.c) are cut. The decode step itself is inline in the header. Checked: the block is present and the cut keeps nothing after it."""
    a = src.index("const uint32_t sh2z_vlc2_consts[64]={")
    b = src.index("};\n", a) + 3
    out = src[:b]
    if "sh2z_vlc2_consts" not in out or "#include \"sh2zam/vlc2_experimental.h\"" not in out:
        raise SystemExit("zam_trim: vlc2 constants or the include line missing")
    return out
