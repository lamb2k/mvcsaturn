#!/bin/bash
# MAME: level 4 / level 6 interrupt records of a route (tools/rtap.lua). usage: route_rtap.sh NAME OUTFILE MASKFILE   env MAME_EXE CPS2SAT_ROMPATH
set -euo pipefail
n=${1:?}; o=${2:?}; mk=${3:?}
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
bits=$(python3 - "$repo" <<'PY'
import sys; sys.path.insert(0, sys.argv[1] + "/kit/tools"); import cfg
c = cfg.load(sys.argv[1] + "/configs/mvscur1.yaml")
print(";".join(f"{t}|{f}" for t, f in cfg.get(c, "inputs.route_bits")))
PY
)
d=$(mktemp -d "${TMPDIR:-/tmp}/rtap.XXXXXX")
env CPS2SAT_ROUTE="$(cygpath -m "$repo/routes/$n.route")" CPS2SAT_ROUTE_BITS="$bits" RT_OUT="$(cygpath -m "$o")" RT_MASK="$(cygpath -m "$mk")" \
  timeout "${TMO:-4000}" "$MAME_EXE" mvscur1 -rompath "$CPS2SAT_ROMPATH" -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 \
  -nvram_directory "$(cygpath -m "$d")/nv" -cfg_directory "$(cygpath -m "$d")/cfg" -snapshot_directory "$(cygpath -m "$d")/snap" -autoboot_script "$(cygpath -m "$here/../rtap.lua")" 2>&1 | tail -1
rm -rf "${d:?}"
