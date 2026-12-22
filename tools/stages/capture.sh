#!/bin/bash
# stages lane capture: one stage id per run. DIAGNOSTIC: the stage id byte 0xff4113 is poked before the fight (as tools/fit/stage_batch.sh).
# usage: capture.sh <stage 0..11> ; env STG_WORK (evidence folder), MAME_EXE, CPS2SAT_ROMPATH. Evidence stays outside git.
# stages2 knobs (all optional):
#   STG_TAG     run folder suffix (runs/st_<tag>, default the stage id)
#   STG_CAPS    fight frames to take a layer-only still + full state at (default "160 500 900 1300")
#   STG_NODUMP  1 = no periodic scroll RAM dumps (the tap logs regw/mapstat/codes are always written)
#   STG_MASH    mash frames after the fight starts (default 1500); STG_SEED shifts the mash seed; STG_VARY shifts the character picks
#   STG_EXTRA   file of "<frames after fight start>:<seq command>" lines appended to the sequence (diagnostics)
#   STG_POKE_TO last fight frame (relative) the stage id is still poked at (default 0 = stop at the fight start)
set -euo pipefail
v=${1:?stage id}
W=${STG_WORK:?set STG_WORK to the evidence folder}
T="$(cd "$(dirname "$0")" && pwd)"
export MAME_EXE=${MAME_EXE:?set MAME_EXE to the MAME 0.289 binary}
export CPS2SAT_ROMPATH=${CPS2SAT_ROMPATH:?set CPS2SAT_ROMPATH}
tag=${STG_TAG:-$v}
mkdir -p "$W/seqs" "$W/runs" "$W/logs"
cell() { echo "$(( $1 / 3 )),$(( $1 % 3 ))"; }
vary=${STG_VARY:-0}
hv=$(printf '%x' "$v"); i=$(( (v * 4 + 1 + vary * 7) % 15 )); j=$(( (i + 6 + vary * 2) % 15 ))
extra=(); for P in $(seq ${STG_POKE_FROM:--700} 25 ${STG_POKE_TO:-0}); do extra+=($P:"poke ff4113 1 $hv"); done
for F in ${STG_CAPS:-160 500 900 1300}; do extra+=($((F-4)):"hide 1" $F:cap $((F+1)):"hide 0"); done
extra+=(60:gfxram)
if [ -z "${STG_NODUMP:-}" ]; then for F in $(seq 100 40 1480); do extra+=($F:gfxram); done; fi
fs=$(python "$T/../fit/gen_seq.py" "$(cell $i)" "$(cell $j)" "$(( (v + vary) % 5 )),$(( (v + vary) % 4 ))" ${STG_MASH:-1500} $((300+v+${STG_SEED:-0})) "${extra[@]}" 2>&1 >"$W/seqs/st_$tag.txt" | tail -1)
if [ -n "${STG_EXTRA:-}" ]; then while IFS=: read -r n c; do [ -n "$n" ] && echo "$((fs + n)) $c" >> "$W/seqs/st_$tag.txt"; done < "$STG_EXTRA"; fi
d=$W/runs/st_$tag; mkdir -p "$d"
export STG_TAPFROM=${STG_TAPFROM:-$((fs - 200))} STG_FS=$fs
export FIT_ROOT="$(cygpath -m "$d")" FIT_SEQ="$(cygpath -m "$W/seqs/st_$tag.txt")" FIT_LAST=$((fs + ${STG_MASH:-1500} + 20)) FIT_SNAP_STEP=${STG_SNAP:-0}
timeout 900 "$T/../fit/mame.sh" "$d" "$(cygpath -m "$T/capture.lua")" -seconds_to_run 600 > "$W/logs/st_$tag.log" 2>&1 || echo "mame exit $?" >> "$W/logs/st_$tag.log"
tail -2 "$W/logs/st_$tag.log"
