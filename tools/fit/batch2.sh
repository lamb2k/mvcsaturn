#!/bin/bash
# needs FIT_WORK (evidence folder, outside git), FIT_TOOLS (this folder), MAME_EXE, CPS2SAT_ROMPATH. Pad-driven; pokes marked DIAGNOSTIC.
# batch2: 15 runs, P1 point = grid cell i, mash 1900 frames, obj dump every frame, snaps, vram dumps, one wram
set -euo pipefail
cd $FIT_WORK
cell() { echo "$(( $1 / 3 )),$(( $1 % 3 ))"; }
for i in $(seq 0 14); do
  j=$(( (i + 7) % 15 ))
  p="$(( (i+2) % 5 )),$(( (i+1) % 4 ))"
  fs=$(python $FIT_TOOLS/gen_seq.py "$(cell $i)" "$(cell $j)" "$p" 1900 $((200 + i)) 100:gfxram 300:wram 900:gfxram 1500:gfxram 2>&1 >seqs/b2_$i.txt | tail -1)
  ./run.sh b2_$i $FIT_WORK/seqs/b2_$i.txt $((fs + 1950)) 150 $((fs)) $((fs + 1900)) 1 > logs/b2_$i.log 2>&1 &
done
wait
