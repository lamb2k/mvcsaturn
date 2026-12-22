#!/bin/bash
# Phase 1 code gate, end to end. Needs: MAME_EXE, CPS2SAT_ROMPATH, MVC_DUMPS (folder with ops.bin and prog.bin from the identity lane),
# MVC_CODE_OUT (lane work folder, outside git), SH2_TOOLS (folder holding bin/sh-elf-gcc.exe, GCC 9.3, the AvP build compiler).
# One MAME at a time. Steps are separate so a failed one can be rerun alone.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); root=$(cd "$here/../.." && pwd)
out=${MVC_CODE_OUT:?}; export MVC_CODE_OUT MVC_DUMPS=${MVC_DUMPS:?} SH2_TOOLS=${SH2_TOOLS:?}
mkdir -p "$out"
# 1. static code maps: certain (vectors only), full (+ scanned roots and code pointers)
CFG_MODE=certain python -I "$here/cfg68k.py" build
CFG_MODE=full python -I "$here/cfg68k.py" build
# 2. MAME traces (idle scheduler loop 0x318-0x34a excluded; data reads counted from frame 2800 = the match)
python -I "$here/mkmash.py" "$root/routes/match1p.seq" "$out/mash1.seq" 1 3150 6900
"$here/exec.sh" "$out/run1" "$root/routes/match1p.seq" 7400 EXEC_DATA=1 EXEC_TOPK=8 EXEC_IDLE="318-34b" EXEC_DFROM=2800
"$here/exec.sh" "$out/run2" "$out/mash1.seq" 7000 EXEC_DATA=1 EXEC_TOPK=8 EXEC_IDLE="318-34b" EXEC_DFROM=2800
# (run3 and run4 use two other pick routes made from match1p.seq with different cursor presses, see FIT-CODE.md)
# 3. close the map over what MAME executed, lift and compile everything, model
cat "$out"/run*/counts.tsv | awk '{c[$1]+=$2} END{for(a in c) print a, c[a]}' > "$out/counts_all.tsv"
python -I "$here/dyn.py" "$out/counts_all.tsv" 6
python -I "$here/measure.py" local
LIFT_FLAT=1 python -I "$here/measure.py" local
python -I "$here/model.py" localO2
python -I "$here/scen.py" localO2 localO2flat
