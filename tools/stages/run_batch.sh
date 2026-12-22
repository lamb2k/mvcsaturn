#!/bin/bash
# stages2: coverage campaign. Runs capture.sh for the given stages and variants (character picks and mash seed change per variant).
# usage: run_batch.sh "<stages>" "<variants>"      e.g. run_batch.sh "0 1 2" "0 1 2 3"
# env: STG_WORK, MAME_EXE, CPS2SAT_ROMPATH as capture.sh; STG_FRAMES (mash frames, default 14000), STG_CAPS (default below).
# Each run is about 15 s of wall time. Runs land in $STG_WORK/runs/st_s<stage>v<variant>. Two of these at once is the limit (two MAME).
set -euo pipefail
T="$(cd "$(dirname "$0")" && pwd)"
: "${STG_WORK:?}" "${MAME_EXE:?}" "${CPS2SAT_ROMPATH:?}"
n=${STG_FRAMES:-14000}
for s in $1; do
  for v in $2; do
    if grep -q "^S" "$STG_WORK/runs/st_s${s}v${v}/codes.txt" 2>/dev/null; then echo "skip s${s}v${v}"; continue; fi
    STG_TAG="s${s}v${v}" STG_VARY=$v STG_SEED=$((v * 17)) STG_NODUMP=1 STG_MASH=$n STG_POKE_TO=$n \
      STG_CAPS="${STG_CAPS:-$(seq -s " " 160 350 9000)}" bash "$T/capture.sh" "$s" | tail -1
  done
done
