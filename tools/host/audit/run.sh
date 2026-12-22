#!/bin/bash
# Semantics audit end to end. usage: run.sh AUDIT_DIR [N] [SEED] ; env: MAME_EXE, CPS2SAT_ROMPATH, MVC_CODE_OUT, MVC_DUMPS
# 1 generate cases  2 run them on MAME's 68000 core (reference)  3 lift each with the real lifter, compile, compare  4 negative controls.
set -euo pipefail
A=${1:?}; N=${2:-100000}; SEED=${3:-2}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$A"/nv "$A"/cfg "$A"/sta "$A"/snap
python "$here/gen_cases.py" "$A" "$N" "$SEED"
rm -f "$A/ref.bin"
AUDIT_CASES="$A/cases.bin" AUDIT_OUT="$A/ref.bin" AUDIT_N="$N" timeout 600 "${MAME_EXE:?}" mvscur1 -rompath "${CPS2SAT_ROMPATH:?}" -video none -sound none \
  -nothrottle -seconds_to_run 400 -skip_gameinfo -autoboot_delay 0 -nvram_directory "$A/nv" -cfg_directory "$A/cfg" -state_directory "$A/sta" \
  -snapshot_directory "$A/snap" -autoboot_script "$here/ref.lua" > "$A/mame.log" 2>&1 || true
test "$(stat -c %s "$A/ref.bin")" = "$((N * 96))" || { echo "reference run incomplete"; exit 2; }
python -I "$here/build_audit.py" "$A"
