"""Compare pinned host_kernel COVOUT instruction marks with the disc build's lift.

Use after audit_lift.py and check_disc_dispatch.py on the same code folder.
Each input is a clean host replay with an independently recorded SHA-256.
An observed marker does not identify which copy of an instruction ran, prove
dispatch to a function entry or establish execution on the Saturn.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

import audit_lift


def read_marks(data, digest):
    if len(data) != 0x200000 or not data.count(1) or data.count(0) + data.count(1) != len(data):
        raise ValueError("expected a nonempty 0/1 COVOUT, not a fetch bitmap")
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("coverage hash mismatch")
    return {2*i for i, value in enumerate(data) if value}


def index(sources):
    owners = defaultdict(set)
    empty = set()
    entries = set()
    flags = {"UNHANDLED": set(), "SYSREG": set()}
    for _, text in sources:
        parts = re.split(r"\bvoid f_([a-f0-9]+)\(void\)\{", text)
        for name, body in zip(parts[1::2], parts[2::2]):
            entry = int(name, 16)
            if entry >= 0x400000 or entry in entries:
                raise ValueError(f"invalid or duplicate entry {entry:#x}")
            entries.add(entry)
            pc = None
            for match in re.finditer(r"\bP\(0x([a-f0-9]+)u\);|\b(UNHANDLED|SYSREG)\(", body):
                if match[1]:
                    pc = int(match[1], 16)
                    if pc & 1 or pc >= 0x400000:
                        raise ValueError(f"invalid instruction address {pc:#x}")
                    owners[pc].add(entry)
                elif pc is None:
                    raise ValueError(f"untagged {match[2]} in {entry:#x}")
                else:
                    flags[match[2]].add(pc)
            if pc is None:
                empty.add(entry)
            elif entry & 1:
                raise ValueError(f"odd executable entry {entry:#x}")
    if not owners:
        raise ValueError("no generated instruction markers")
    return owners, empty, flags


def compare(lift, marks, stubs):
    """Report suspect PCs even when a nonempty body shares their address."""
    if not marks:
        raise ValueError("no replay marks")
    owners, empty, flags = lift
    problems = dict(missing=marks - owners.keys(), empty=marks & empty, stubs=marks & stubs)
    problems.update({name: marks & sites for name, sites in flags.items()})
    # COVOUT indexes aligned words. Never round an odd placeholder down to
    # the preceding word or interpret absence as proof of no dispatch.
    return dict(marked=len(marks), generated=len(owners),
                odd_placeholders=sum(pc & 1 for pc in empty),
                multiple_owners=sum(len(owners[pc]) > 1 for pc in marks & owners.keys()),
                review={k: list(map(hex, sorted(v))) for k, v in problems.items() if v})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("code", type=Path)
    parser.add_argument("--trace", nargs=2, metavar=("SHA256", "COVOUT"),
                        required=True, action="append")
    args = parser.parse_args(argv)
    groups = json.loads((args.code / "ovl/groups.json").read_bytes())["groups"]
    sources = list(audit_lift.full_lift(args.code, len(groups)))
    _, summary = audit_lift.check_bodies(sources)
    lift = index(sources)
    if len(lift[1]) != summary["empty_roots"]:
        raise ValueError("unexpected unmarked function")
    stubs = {int(v, 16) for v in (args.code / "sh2/stubs.txt").read_text().split()}
    union = set()
    paths = set()
    for digest, filename in args.trace:
        path = Path(filename).resolve(strict=True)
        if path in paths:
            raise ValueError("repeated coverage path")
        paths.add(path)
        if path.stat().st_size != 0x200000:
            raise ValueError(f"invalid coverage size for {path}")
        pcs = read_marks(path.read_bytes(), digest)
        union.update(pcs)
        print(json.dumps(dict(trace=str(path), **compare(lift, pcs, stubs))))
    result = compare(lift, union, stubs)
    print(json.dumps(dict(recordings=len(paths), **result)))
    return int(bool(result["review"]))


if __name__ == "__main__":
    raise SystemExit(main())
