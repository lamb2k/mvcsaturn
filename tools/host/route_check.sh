#!/bin/bash
# Run host runners (hk plain, hku native unit) on one route's golden with the VDP compare on; print one table line per runner.
# usage (WSL): route_check.sh NAME ROOT GEN [runners...]   ROOT/NAME/{golden.bin,vdp.txt}; GEN = dir with host/<runner> and mask.txt
# env: MVC_DUMPS TMO RASTER_DIR (dir with NAME.txt level 4/6 records from route_rtap.sh; used when non-empty). Output: "NAME runner clean/total firstdiff" and the log ROOT/NAME/<runner>.log
set -uo pipefail
n=${1:?name}; root=${2:?root}; gen=${3:?gen}; shift 3
runners=${*:-hk hku}
D=${MVC_DUMPS:?}; G=$root/$n/golden.bin
tot=$(( $(stat -c %s "$G.io.txt" >/dev/null; grep -c '^V' "$G.io.txt") ))
for r in $runners; do
  ras=""; [ -s "${RASTER_DIR:-/nonexistent}/$n.txt" ] && ras=${RASTER_DIR}/$n.txt
  ( cd "$gen/host" && env ${ras:+RASTER=$ras} VDPLOG=$root/$n/vdp.txt timeout "${TMO:-1500}" ./$r "$D/prog.bin" "$D/ops.bin" "$G" "$G.io.txt" "$tot" "$gen/mask.txt" > "$root/$n/$r.log" 2>&1 )
  rc=$?
  res=$(grep -m1 '^RESULT' "$root/$n/$r.log" || true)
  first=$(grep -m1 -E '^(DIFF|VDIFF|NOFN|UNH|HANG)' "$root/$n/$r.log" || true)
  echo "$n $r rc=$rc total=$tot | $res | ${first:-none}"
done
