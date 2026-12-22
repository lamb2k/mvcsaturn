#!/bin/bash
# usage: mame.sh <evroot> <lua> [extra mame args]; env passes through. Own nvram/cfg/snap per evroot.
set -euo pipefail
ev=${1:?}; lua=${2:?}; shift 2
M=${MAME_EXE:?set MAME_EXE to the MAME 0.289 binary}; ROMS=${CPS2SAT_ROMPATH:?set CPS2SAT_ROMPATH}
mkdir -p "$ev/nv" "$ev/cfg" "$ev/snap"
cd "$ev"
exec "$M" mvscur1 -rompath "$ROMS" -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 \
  -nvram_directory "$(cygpath -m "$ev/nv")" -cfg_directory "$(cygpath -m "$ev/cfg")" \
  -snapshot_directory "$(cygpath -m "$ev/snap")" -autoboot_script "$(cygpath -m "$lua")" "$@"
