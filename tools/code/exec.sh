#!/bin/bash
# Run MAME headless with tools/code/exec.lua. Usage: exec.sh <run-dir> <seq-file> <last-frame> [VAR=value ...]
# Needs MAME_EXE and CPS2SAT_ROMPATH. One MAME at a time. Output only under <run-dir>.
set -euo pipefail
dir=${1:?run dir}; seq=${2:?seq file}; last=${3:?last frame}; shift 3
mame=${MAME_EXE:?set MAME_EXE}
here=$(cd "$(dirname "$0")" && pwd)
rom=${CPS2SAT_ROMPATH:?set CPS2SAT_ROMPATH}
mkdir -p "$dir"
out=$(cygpath -m "$dir")
env PROBE_SEQ="$seq" EXEC_OUT="$out" EXEC_LAST="$last" "$@" \
  timeout 900 "$mame" "${MVC_SET:-mvscur1}" -rompath "$rom" -video none -sound none -nothrottle -skip_gameinfo \
  -nvram_directory "$out/nv" -cfg_directory "$out/cfg" -snapshot_directory "$out/snap" \
  -autoboot_script "$(cygpath -m "$here/exec.lua")" 2>&1 | tail -3
