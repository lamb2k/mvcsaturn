#!/usr/bin/env python3
"""Merge host profiles of the exact charge form (host runner env PACEPROF, lane pacing2, RUNTIME.md section 38) into one file for the lifter (LIFT_PACE_FORM=2, env LIFT_PACE_PROF).
usage: pacemerge.py OUT.bin IN1.bin [IN2.bin ...]        file: 'PPR1', u32 executions and s64 charged cycles for every even address below 0x100000 (little endian)
The profile is derived from the program ROM run: it goes to MVC_CODE_OUT only, never into git."""
import array, sys


def main():
    out, ins = sys.argv[1], sys.argv[2:]
    n = 0x80000
    cnt, cost = array.array("I", [0]) * n, array.array("q", [0]) * n
    for f in ins:
        raw = open(f, "rb").read()
        assert raw[:4] == b"PPR1" and len(raw) == 4 + n * 12, f
        c, k = array.array("I"), array.array("q")
        c.frombytes(raw[4:4 + n * 4])
        k.frombytes(raw[4 + n * 4:])
        for i in range(n):
            if c[i]:
                cnt[i] += c[i]
                cost[i] += k[i]
    open(out, "wb").write(b"PPR1" + cnt.tobytes() + cost.tobytes())
    print(out, "executed addresses", sum(1 for x in cnt if x), "charged cycles", sum(cost))


if __name__ == "__main__":
    main()
