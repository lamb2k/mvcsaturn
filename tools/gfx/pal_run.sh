#!/bin/bash
# pal_run.sh NAME ROUTEFILE LAST [POKES]: MAME palette write tap (tools/gfx/pal_tap.lua) of one route -> $PAL_DIR/NAME.pal (lane tick6, RUNTIME 72). Env: WT (this worktree), MAME_EXE, CPS2SAT_ROMPATH, PAL_DIR, PAL_PIDS (pid log).
n=$1; route=$2; last=$3; pokes=$4
D=$PAL_DIR/$n.d; mkdir -p $D/nv $D/cfg $D/snap
bits=$(sed -n '/route_bits:/,/Port layout/p' $WT/configs/mvscur1.yaml | grep -o '\[":IN[0-9]", "[^"]*"\]' | sed -E 's/\[":(IN[0-9])", "(.*)"\]/:\1|\2/' | paste -sd';')
out=$(cygpath -m $D)
env PAL_OUT="$(cygpath -m $PAL_DIR/$n)" BG_LAST=$last CPS2SAT_ROUTE="$(cygpath -m $route)" CPS2SAT_ROUTE_BITS="$bits" ${pokes:+AT_POKES="$(cygpath -m $pokes)"} ${BG_STAGE:+BG_STAGE=$BG_STAGE} \
  timeout 3000 "$MAME_EXE" mvscur1 -rompath "$CPS2SAT_ROMPATH" -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 -seconds_to_run 2900 \
  -nvram_directory "$out/nv" -cfg_directory "$out/cfg" -snapshot_directory "$out/snap" -autoboot_script "$(cygpath -m $WT/tools/gfx/pal_tap.lua)" > $D/log.txt 2>&1 &
pid=$!
echo "$(date +%H:%M) pal_run $n MAME child pid $pid (exits by itself)" >> ${PAL_PIDS:-$PAL_DIR/pids.txt}
wait $pid
echo "$n $(tail -1 $D/log.txt)"
