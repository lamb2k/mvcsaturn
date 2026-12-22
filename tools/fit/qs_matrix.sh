#!/bin/bash
# needs FIT_WORK (evidence folder, outside git), FIT_TOOLS (this folder), MAME_EXE, CPS2SAT_ROMPATH. Pad-driven; pokes marked DIAGNOSTIC.
set -euo pipefail
cd $FIT_WORK
export FIT_QS=1
cell() { echo "$(( $1 / 3 )),$(( $1 % 3 ))"; }
run() { # name charA charB stage
  hv=$(printf '%x' $4)
  fs=$(python $FIT_TOOLS/gen_seq.py "$(cell $2)" "$(cell $3)" "1,1" 1500 77 -450:"poke ff4113 1 $hv" -350:"poke ff4113 1 $hv" -250:"poke ff4113 1 $hv" -150:"poke ff4113 1 $hv" -50:"poke ff4113 1 $hv" 2>&1 >seqs/$1.txt | tail -1)
  ./run.sh $1 $FIT_WORK/seqs/$1.txt $((fs+1550)) 0 > logs/$1.log 2>&1 &
}
run m_a 0 1 0     # Chun+Ryu stage 0
run m_b 0 1 6     # same team, stage 6
run m_c 0 1 10    # same team, stage 10
run m_d 2 3 0     # Zangief+Morrigan stage 0
run m_e 11 10 0   # Hulk+Venom stage 0
run m_f 5 8 0     # MegaMan+Jin stage 0
run m_g 0 1 0     # repeat of a (determinism / opponent check)
wait
