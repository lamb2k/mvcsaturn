#!/bin/bash
# bgcheck.sh : builds tools/bakebg/bgcheck (WSL gcc) with the OLD scroll_cells extracted verbatim from the commit before the lane (BG_OLD, default d3127c4), then
#   bgcheck.sh run TRACE.bg.gz [args]   runs it on one trace.
# env: BG_OUT (build folder, default ./out)
set -e
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
out=${BG_OUT:-$here/out}; mkdir -p "$out"
old=${BG_OLD:-d3127c4}
git -C "$repo" show $old:saturn/gfx/sat_gfx.c | tr -d '\r' | awk '/^\/\* translate the visible cells of one CPS map/{f=1} /^static void scroll_frame\(void\)/{f=0} f' > "$out/old_cells.inc"
wc -l "$out/old_cells.inc" | sed 's/^/old loop lines: /'
cp "$here/bgcheck.c" "$out/"
w() { local p=$(realpath "$1"); echo "/mnt/${p:1:1}${p:2}"; }
MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-24.04 -e bash -c "cd $(w "$out") && gcc -O2 -w -I$(w "$repo")/saturn/gfx -o bgcheck bgcheck.c"
if [ "$1" = run ]; then shift; f=$1; shift; gzip -dc "$f" | MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-24.04 -e bash -c "$(w "$out")/bgcheck $*"; fi
