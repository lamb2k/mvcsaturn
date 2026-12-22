#!/bin/bash
# arttier lane: run one lab. Usage: at_run.sh <work-dir> <name> <picks "r,c;r,c"> <axis h|v> <mode hunt|misc|timeover|ko> [first-fight-offset]
# Needs MAME_EXE, CPS2SAT_ROMPATH (memory lane env.sh). Menu route by tools/routes/run_bot.sh (2P versus, P2 idle), lab part by at_plan.py, run by at_tap.lua.
set -euo pipefail
wd=${1:?work dir}; name=${2:?name}; picks=${3:?picks}; axis=${4:?axis}; mode=${5:?mode}; tagf=${6:-}; hyp=${7:-}
base=$mode${tagf:+_t}
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
mame=${MAME_EXE:?}; rom=${CPS2SAT_ROMPATH:?}
mkdir -p "$wd/menu_$name" "$wd/$name"
if [ ! -s "$wd/menu_$name/route.txt" ]; then
  bash "$repo/tools/routes/run_bot.sh" "$wd/menu_$name" 5200 BOT_AXIS=$axis BOT_P2=1 BOT_P2IDLE=1 BOT_PAIRSTOP=1 BOT_PAIRTAIL=100 "BOT_PICK=$picks" "BOT_PICK2=${PICK2:-1,1;0,2}" >/dev/null
fi
f0=$(grep -m1 "MODE 4 -> 8" "$wd/menu_$name/state.txt" | cut -d' ' -f1)
grep PICKS "$wd/menu_$name/state.txt"
python3 "$here/at_plan.py" --menu "$wd/menu_$name/route.txt" --f0 "$f0" --mode "$mode" --out "$wd/$name" --name "$base" ${tagf:+--tag-first} ${hyp:+--hypers "$hyp"}
last=$(grep '^last' "$wd/$name/$base.route" | cut -d' ' -f2)
bits=$(sed -n '/route_bits:/,/Port layout/p' "$repo/configs/mvscur1.yaml" | grep -o '\[":IN[0-9]", "[^"]*"\]' | sed -E 's/\[":(IN[0-9])", "(.*)"\]/:\1|\2/' | paste -sd';')

d=$(mktemp -d "$wd/mm.XXXXXX")
env AT_ROUTE="$(cygpath -m "$wd/$name/$base.route")" AT_LABELS="$(cygpath -m "$wd/$name/$base.labels")" AT_POKES="$(cygpath -m "$wd/$name/$base.pokes")" \
  AT_OUT="$(cygpath -m "$wd/$name/$base.log")" AT_LAST=$last CPS2SAT_ROUTE_BITS="$bits" \
  timeout 1500 "$mame" mvscur1 -rompath "$rom" -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 \
  -nvram_directory "$(cygpath -m "$d")/nv" -cfg_directory "$(cygpath -m "$d")/cfg" -snapshot_directory "$(cygpath -m "$d")/snap" \
  -autoboot_script "$(cygpath -m "$here/at_tap.lua")" >/dev/null 2>&1 || true
rm -rf "${d:?}"
echo done "$name/$base" $(wc -l < "$wd/$name/$base.log") lines
