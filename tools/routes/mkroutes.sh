#!/bin/bash
# Build every route in routes/ from bot / scripted runs (MAME, pad only), two MAME at a time. Needs MAME_EXE, CPS2SAT_ROMPATH.
# Usage: mkroutes.sh <scratch-dir> [which...]   which: attract match1p full1p versus2p pairs hidden (default all but full1p)
# Each run writes <scratch>/<name>/route.txt (+ state.txt log); this script copies route.txt to routes/<name>.route.
set -euo pipefail
scr=${1:?scratch dir}; shift || true
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
which=${*:-attract match1p versus2p pairs hidden}
run() {  # name last env...
  local name=$1 last=$2; shift 2
  rm -rf "${scr:?}/$name"
  bash "$here/run_bot.sh" "$scr/$name" "$last" "$@" >/dev/null 2>&1 || true
  cp "$scr/$name/route.txt" "$repo/routes/$name.route"
  echo "$name $(grep -E 'PICKS|END' "$scr/$name/state.txt" | tr '\n' ' ')"
}
for w in $which; do case $w in
  attract) printf 'last 3000\n' > "$repo/routes/attract.route" ;;
  match1p) run match1p_win 12000 BOT_SEED=1 BOT_STOPMODE=12 BOT_STOPDELAY=300 ;;
  full1p)  run full1p_boss 300000 BOT_SEED=1 "BOT_PICK=0,1;1,2" BOT_STOPWON=7 BOT_STOPDELAY=3500 ;;
  versus2p) run versus2p 14000 BOT_P2=1 "BOT_PICK=0,1;2,2" "BOT_PICK2=1,1;2,1" BOT_STOPMODE=12 BOT_STOPDELAY=300 ;;
  pairs)
    # 15 pairs: fighter i first, fighter i+1 second, around the 15 grid cells (each fighter once first, once second)
    cellsl=("0,0" "0,1" "0,2" "1,2" "1,1" "1,0" "2,0" "2,1" "2,2" "3,2" "3,1" "3,0" "4,0" "4,1" "4,2")
    for i in $(seq 0 14); do j=$(((i+1)%15)); a=${cellsl[$i]}; b=${cellsl[$j]}
      ax=v; case "${a/,/}_${b/,/}" in 11_10|21_22|31_30) ax=h ;; esac   # horizontal first round a taken cell (found by checking PICKS)
      run "pair_${a/,/}_${b/,/}" 6000 BOT_PAIRSTOP=1 BOT_PAIRTAIL=1000 BOT_AXIS=$ax "BOT_PICK=$a;$b" &
      if [ $((i%2)) = 1 ]; then wait; fi
    done; wait ;;
  hidden)
    for code in 0 1 2 3 4 5; do
      pk=$(python3 "$here/mkhidden.py" "${PROG_DUMP:?set PROG_DUMP to the program-view dump}" $code | sed "s/.*BOT_PICK='\(.*\)' (.*/\1/")
      run "hidden_code${code}" 9000 BOT_PAIRSTOP=1 BOT_PAIRTAIL=1000 "BOT_PICK=$pk;1,1" &
      if [ $((code%2)) = 1 ]; then wait; fi
    done; wait ;;
esac; done
