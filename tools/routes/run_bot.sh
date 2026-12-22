#!/bin/bash
# Run the closed-loop bot headless. Usage: run_bot.sh <run-dir> <last-frame> [VAR=value ...]   (BOT_* env for bot.lua)
set -euo pipefail
dir=${1:?run dir}; last=${2:?last frame}; shift 2
mame=${MAME_EXE:?set MAME_EXE}; rom=${CPS2SAT_ROMPATH:?set CPS2SAT_ROMPATH}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$dir/snap"
out=$(cygpath -m "$dir")
env BOT_OUT="$out" BOT_LAST="$last" BOT_BITS="$(cat "$here/bits.txt")" "$@" \
  timeout ${BOT_TMO:-900} "$mame" "${MVC_SET:-mvscur1}" -rompath "$rom" -video none -sound none -nothrottle -skip_gameinfo \
  -seconds_to_run ${BOT_SECS:-$((last/50+200))} -nvram_directory "$out/nv" -cfg_directory "$out/cfg" -snapshot_directory "$out/snap" -state_directory "${BOT_STATEDIR:-$out/sta}" \
  -autoboot_script "$(cygpath -m "$here/bot.lua")" 2>&1 | tail -2
