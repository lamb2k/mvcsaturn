#!/bin/bash
# MAME: targets of the 8 unresolved computed-jump sites over a route (tools/dtap.lua). usage: route_dtap.sh NAME OUTFILE   env MAME_EXE CPS2SAT_ROMPATH
set -euo pipefail
n=${1:?}; o=${2:?}
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
bits=$(python3 - "$repo" <<'PY'
import sys; sys.path.insert(0, sys.argv[1] + "/kit/tools"); import cfg
c = cfg.load(sys.argv[1] + "/configs/mvscur1.yaml")
print(";".join(f"{t}|{f}" for t, f in cfg.get(c, "inputs.route_bits")))
PY
)
d=$(mktemp -d "${TMPDIR:-/tmp}/dtap.XXXXXX")
env CPS2SAT_ROUTE="$(cygpath -m "$repo/routes/$n.route")" CPS2SAT_ROUTE_BITS="$bits" DT_OUT="$(cygpath -m "$o")" \
  DT_SITES="3a0:A1;1aad8:A0:D1;21766:A0;21f0c:A0;b7c86:A1;bbf3a:A0;bbf5e:A0;bbf7e:A0" \
  timeout "${TMO:-3000}" "$MAME_EXE" mvscur1 -rompath "$CPS2SAT_ROMPATH" -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 \
  -nvram_directory "$(cygpath -m "$d")/nv" -cfg_directory "$(cygpath -m "$d")/cfg" -snapshot_directory "$(cygpath -m "$d")/snap" -autoboot_script "$(cygpath -m "$here/../dtap.lua")" 2>&1 | tail -1
rm -rf "${d:?}"
