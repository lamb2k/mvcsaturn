#!/bin/bash
# needs FIT_WORK (evidence folder, outside git), FIT_TOOLS (this folder), MAME_EXE, CPS2SAT_ROMPATH. Pad-driven; pokes marked DIAGNOSTIC.
# DIAGNOSTIC: poke ff4113 (stage id) 200 frames before fight start; 12 stages, varied teams
set -euo pipefail
cd $FIT_WORK
cell() { echo "$(( $1 / 3 )),$(( $1 % 3 ))"; }
for v in 0 1 2 3 4 5 6 7 8 9 10 11; do
  hv=$(printf '%x' $v); i=$(( (v * 4 + 1) % 15 )); j=$(( (i + 6) % 15 ))
  fs=$(python $FIT_TOOLS/gen_seq.py "$(cell $i)" "$(cell $j)" "$(( v % 5 )),$(( v % 4 ))" 1500 $((300+v)) -200:"poke ff4113 1 $hv" 160:gfxram 700:gfxram 1300:gfxram 2>&1 >seqs/sg_$v.txt | tail -1)
  ./run.sh sg_$v $FIT_WORK/seqs/sg_$v.txt $((fs + 1550)) 0 $fs $((fs + 1500)) 1 > logs/sg_$v.log 2>&1 &
done
wait
