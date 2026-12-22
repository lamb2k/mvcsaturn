#!/bin/bash
# lane pages (RUNTIME 68): one coverage route end to end. usage: cov_pipe.sh NAME ROUTE_FILE ROOT
# 1 MAME golden (kit mame_golden_run.py), VDP delta log (tools/vtap.lua) and raster records (tools/rtap.lua), three MAME runs at once; 2 host census run (align's BCF8 runner copy, WSL) -> ROOT/NAME/NAME.f8
# env: MAME_EXE CPS2SAT_ROMPATH HKF8 (runner dir with hkf8 and mask.txt, WSL path). Output folders are outside git (game derived).
set -uo pipefail
n=${1:?name}; route=${2:?route}; root=${3:?root}
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
mkdir -p "$root/$n/nv" "$root/$n/cfg" "$root/$n/snap" "$root/$n/nv2" "$root/$n/cfg2" "$root/$n/nv3" "$root/$n/cfg3"
bits=$(python "$repo/tools/pages/routebits.py" "$repo")
export CPS2SAT_WORK=$root
rt=$(cygpath -m "$route"); out=$(cygpath -m "$root/$n")
( env CPS2SAT_ROUTE="$rt" CPS2SAT_ROUTE_BITS="$bits" VT_OUT="$out/vdp.txt" VT_LAST=10000000 timeout ${COV_TMO:-3000} "$MAME_EXE" mvscur1 -rompath "$CPS2SAT_ROMPATH" -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 -nvram_directory "$out/nv2" -cfg_directory "$out/cfg2" -snapshot_directory "$out/snap" -autoboot_script "$(cygpath -m "$repo/tools/vtap.lua")" > "$root/$n/vtap.log" 2>&1 ) &
( env CPS2SAT_ROUTE="$rt" CPS2SAT_ROUTE_BITS="$bits" RT_OUT="$out/rt.txt" RT_MASK="$(cygpath -m "$HKMASK")" timeout ${COV_TMO:-3000} "$MAME_EXE" mvscur1 -rompath "$CPS2SAT_ROMPATH" -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 -nvram_directory "$out/nv3" -cfg_directory "$out/cfg3" -snapshot_directory "$out/snap" -autoboot_script "$(cygpath -m "$repo/tools/rtap.lua")" > "$root/$n/rtap.log" 2>&1 ) &
rm -rf "${root:?}/mame/$n"
python "$repo/kit/tools/mame_golden_run.py" --config "$repo/configs/mvscur1.yaml" --name "$n" --route "$route" --delta --maxirq ${COV_MAXIRQ:-400000} --timeout ${COV_TMO:-3000} --out-root "$root/mame" > "$root/$n/golden.log" 2>&1
wait
g="$root/mame/$n/golden.bin"
mv "$g" "$root/$n/golden.bin"; mv "$g.io.txt" "$root/$n/golden.bin.io.txt"; rm -rf "${root:?}/mame/$n"
tot=$(grep -c '^V' "$root/$n/golden.bin.io.txt")
echo "$n golden irqs $tot $(tail -1 "$root/$n/golden.log")"
