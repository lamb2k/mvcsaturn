#!/bin/bash
# needs FIT_WORK (evidence folder, outside git), FIT_TOOLS (this folder), MAME_EXE, CPS2SAT_ROMPATH. Pad-driven; pokes marked DIAGNOSTIC.
# usage: run.sh <runname> <seqfile> <last> [snapstep] [dumpfrom dumpto step]  -> evidence in $FIT_WORK/runs/<runname>
set -euo pipefail
n=${1:?}; seq=${2:?}; last=${3:?}
d=$FIT_WORK/runs/$n
mkdir -p "$d"
export FIT_ROOT="$(cygpath -m "$d")" FIT_SEQ="$(cygpath -m "$seq")" FIT_LAST=$last FIT_SNAP_STEP=${4:-0}
[ -n "${5:-}" ] && export FIT_DUMP_FROM=$5 FIT_DUMP_TO=${6:?} FIT_DUMP_STEP=${7:-1}
timeout 600 $FIT_TOOLS/mame.sh "$d" "$FIT_TOOLS/probe.lua" -seconds_to_run 400 2>&1 | tail -1
