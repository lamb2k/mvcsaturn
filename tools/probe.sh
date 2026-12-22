#!/bin/bash
# Run MAME (pinned 0.289, mvscur1) headless with tools/probe.lua. Usage: probe.sh <run-dir> <seq-file> <last-frame> [env...]
# Everything is written under <run-dir>; nothing goes into git. Extra args are VAR=value pairs for probe.lua.
set -euo pipefail
dir=${1:?run dir}; seq=${2:?seq file}; last=${3:?last frame}; shift 3
mame=${MAME_EXE:?set MAME_EXE to the pinned MAME 0.289 exe}
here=$(cd "$(dirname "$0")" && pwd)
rom=${CPS2SAT_ROMPATH:?set CPS2SAT_ROMPATH}
set_name=${MVC_SET:-mvscur1}
mkdir -p "$dir/snap"
out=$(cygpath -m "$dir")
env PROBE_SEQ="$seq" PROBE_OUT="$out" PROBE_LAST="$last" "$@" \
  timeout 600 "$mame" "$set_name" -rompath "$rom" -video none -sound none -nothrottle -skip_gameinfo \
  -nvram_directory "$out/nv" -cfg_directory "$out/cfg" -snapshot_directory "$out/snap" \
  -autoboot_script "$(cygpath -m "$here/probe.lua")" 2>&1 | tail -2
