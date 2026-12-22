#!/bin/bash
# Replay a route file through the ports (same way golden.lua does) and log checkpoints.
# Usage: replay.sh <run-dir> <route-file> [VAR=value ...]   (RP_* env for replay.lua: RP_LAST, RP_CK, RP_SNAP, RP_SAVEAT, RP_SAVENAME)
set -euo pipefail
dir=${1:?run dir}; route=${2:?route file}; shift 2
mame=${MAME_EXE:?set MAME_EXE}; rom=${CPS2SAT_ROMPATH:?set CPS2SAT_ROMPATH}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$dir/snap"
out=$(cygpath -m "$dir")
last=$(awk '/^last/{print $2}' "$route")
env RP_OUT="$out" RP_ROUTE="$(cygpath -m "$route")" RP_BITS="$(cat "$here/bits.txt")" "$@" \
  timeout 1500 "$mame" "${MVC_SET:-mvscur1}" -rompath "$rom" -video none -sound none -nothrottle -skip_gameinfo \
  -seconds_to_run $((last/50+200)) -nvram_directory "$out/nv" -cfg_directory "$out/cfg" -snapshot_directory "$out/snap" \
  -state_directory "$out/sta" -autoboot_script "$(cygpath -m "$here/replay.lua")" 2>&1 | tail -2
