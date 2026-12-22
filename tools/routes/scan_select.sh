#!/bin/bash
# Select-screen scan (MAME, pad only): for each grid cell and each button, move the cursor there, press the button,
# log the pick words (0xff40b0..) and the P1 struct id. Finds which inputs pick which character, and any extra ids.
# Usage: scan_select.sh <out-dir> [rows] [cols]   Needs MAME_EXE and CPS2SAT_ROMPATH. Two runs at a time, ~4 s each.
set -euo pipefail
out=${1:?out dir}; rows=${2:-5}; cols=${3:-3}
here=$(cd "$(dirname "$0")" && pwd)
probe="$here/../probe.sh"
mkdir -p "$out"
one() {  # cell-row cell-col action
  local r=$1 c=$2 act=$3 tag="r${1}c${2}_${3// /_}" f=900 seq
  seq="$out/$tag.seq"
  { echo "700 Coin 1 1"; echo "705 Coin 1 0"; echo "720 Coin 1 1"; echo "725 Coin 1 0"; echo "780 1 Player Start 1"; echo "790 1 Player Start 0"
    for ((i=0;i<r;i++)); do echo "$f P1 Down 1"; echo "$((f+4)) P1 Down 0"; f=$((f+12)); done
    if ((c==0)); then echo "$f P1 Left 1"; echo "$((f+4)) P1 Left 0"; f=$((f+12)); fi
    if ((c==2)); then echo "$f P1 Right 1"; echo "$((f+4)) P1 Right 0"; f=$((f+12)); fi
    f=$((f+20))
    IFS='+' read -ra names <<< "$act"
    for n in "${names[@]}"; do echo "$f $n 1"; echo "$((f+6)) $n 0"; done
  } > "$seq"
  bash "$probe" "$out/$tag" "$seq" $((f+90)) PROBE_LOGSTEP=$((f+89)) PROBE_SNAP=$((f+89)) \
    PROBE_WATCH="p0=ff40b0/2;p1=ff40b2/2;id=ff3053/1;mode=ff4104/2" >/dev/null 2>&1 || true
  echo "$tag $(tail -1 "$out/$tag/state.txt")" >> "$out/results.txt"
}
: > "$out/results.txt"
n=0
for ((r=0;r<rows;r++)); do for ((c=0;c<cols;c++)); do
  for act in "P1 Button 1" "P1 Button 2" "P1 Button 3" "P1 Button 4" "P1 Button 5" "P1 Button 6" "1 Player Start"; do
    one $r $c "$act" &
    n=$((n+1)); if ((n%2==0)); then wait; fi
  done
done; done; wait
