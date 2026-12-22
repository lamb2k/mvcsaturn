#!/bin/bash
# Run MAME (pinned 0.289, mvscur1) with tools/tap.lua. Usage: tap.sh <run-dir> <seq-file> <last-frame> [VAR=value...]
set -euo pipefail
dir=${1:?run dir}; seq=${2:?seq file}; last=${3:?last frame}; shift 3
mame=${MAME_EXE:?set MAME_EXE to the pinned MAME 0.289 exe}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$dir"
out=$(cygpath -m "$dir")
env PROBE_SEQ="$seq" TAP_OUT="$out/tap.txt" TAP_LAST="$last" "$@" \
  timeout 600 "$mame" "${MVC_SET:-mvscur1}" -rompath "${CPS2SAT_ROMPATH:?set CPS2SAT_ROMPATH}" -video none -sound none -nothrottle -skip_gameinfo \
  -nvram_directory "$out/nv" -cfg_directory "$out/cfg" -snapshot_directory "$out/snap" \
  -autoboot_script "$(cygpath -m "$here/tap.lua")" 2>&1 | tail -2
