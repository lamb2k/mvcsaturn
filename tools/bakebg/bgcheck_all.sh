#!/bin/bash
# bgcheck_all.sh TRACEDIR OUT [args]: bgcheck on every TRACEDIR/*.bg.gz, 8 at a time, one line each in OUT (needs bgcheck.sh built first: BG_OUT).
# env COSTDIR: also write COSTDIR/<trace>.cost (u32 flip, u32 modelled cycles pairs of the new path, for tools/decodeahead/dsim.c cellsdir=)
set -e
d=$1; out=$2; shift 2
here=$(cd "$(dirname "$0")" && pwd)
export BG_OUT=${BG_OUT:-$here/out}
export ARGS="$*"
w() { local p=$(realpath "$1"); echo "/mnt/${p:1:1}${p:2}"; }
export BGB=$(w "$BG_OUT")/bgcheck
[ -n "$COSTDIR" ] && { mkdir -p "$COSTDIR"; export COSTW=$(w "$COSTDIR"); }
ls "$d"/*.bg.gz | xargs -P 8 -I{} sh -c 'n=$(basename {} .bg.gz); c=""; [ -n "$COSTW" ] && c="-c $COSTW/$n.cost"; r=$(gzip -dc {} | MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-24.04 -e bash -c "$BGB $ARGS $c"); echo "$n $r"' | sort > "$out"
awk '{ if ($0 ~ / bad 0 /) ok++; else nok++ } END { print ok+0 " traces bad 0, " nok+0 " traces with differences" }' "$out"
