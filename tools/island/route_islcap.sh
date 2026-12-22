#!/bin/bash
# MAME: record the object list copy loop calls of a route (tools/island/islcap.lua). usage: route_islcap.sh NAME OUTFILE [STEP]   env MAME_EXE CPS2SAT_ROMPATH
set -euo pipefail
n=${1:?}; o=${2:?}; st=${3:-1}
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
bits=$(python3 - "$repo" <<'PY'
import sys; sys.path.insert(0, sys.argv[1] + "/kit/tools"); import cfg
c = cfg.load(sys.argv[1] + "/configs/mvscur1.yaml")
print(";".join(f"{t}|{f}" for t, f in cfg.get(c, "inputs.route_bits")))
PY
)
d=$(mktemp -d "${TMPDIR:-/tmp}/islcap.XXXXXX")
env CPS2SAT_ROUTE="$(cygpath -m "$repo/routes/$n.route")" CPS2SAT_ROUTE_BITS="$bits" ISL_OUT="$(cygpath -m "$o")" ISL_STEP="$st" \
  timeout "${TMO:-4000}" "$MAME_EXE" mvscur1 -rompath "$CPS2SAT_ROMPATH" -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 \
  -nvram_directory "$(cygpath -m "$d")/nv" -cfg_directory "$(cygpath -m "$d")/cfg" -snapshot_directory "$(cygpath -m "$d")/snap" -autoboot_script "$(cygpath -m "$here/islcap.lua")" 2>&1 | tail -1
rm -rf "${d:?}"
