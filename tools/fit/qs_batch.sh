#!/bin/bash
# needs FIT_WORK (evidence folder, outside git), FIT_TOOLS (this folder), MAME_EXE, CPS2SAT_ROMPATH. Pad-driven; pokes marked DIAGNOSTIC.
set -euo pipefail
cd $FIT_WORK
export FIT_QS=1
for n in $(seq 0 14) ; do
  fs=$(grep ' mash ' seqs/b2_$n.txt | cut -d' ' -f1)
  ./run.sh q_b2_$n $FIT_WORK/seqs/b2_$n.txt $((fs + 1950)) 0 > logs/q_b2_$n.log 2>&1 &
done
wait
for n in 0 1 2 3 4 5 6 7b 8 9 10 11; do
  fs=$(grep ' mash ' seqs/sg_$n.txt | cut -d' ' -f1)
  ./run.sh q_sg_$n $FIT_WORK/seqs/sg_$n.txt $((fs + 1550)) 0 > logs/q_sg_$n.log 2>&1 &
done
wait
