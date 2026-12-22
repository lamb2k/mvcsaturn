#!/bin/bash
# run_where.sh TAGDIR RUNNAME [FIGHT_FRAMES] [extra mvy.py args]: one Ymir run for lane where (docs/notes/lanes/89-where.md; MODELLED-YMIR).
# Master PC samples every PCS cycles (default 20000) into mv.log, the exact per instruction profile (hwprof_run.txt) and the overlay slot residents and load log at the end (sat_ovl_res, sat_ovl_log).
# TAGDIR = the image folder (w_TAG: TAG.cue, rt.elf). RUNNAME = the output folder under $WH_RUNS. Environment: WH_RUNS, MV_YMIR, MV_YMIR_EXE, MV_PIDS, MV_LANE, JO (see tools/ymir/mvy.py), ROUTE, DELAY (HW_BOOTDELAY),
# PICKS (picks:stage for a normal play image, as tools/irqtime/run_ymir.sh), SW (window title word).
# A benchmark image (-DSAT_BENCH) plays the same fight whatever the delay; a production image plays normal play (pin the fighters with PICKS).
set -e
dir=$1; run=$2; ff=${3:-2300}; shift; shift; [ $# -gt 0 ] && shift
tag=$(basename "$dir" | sed s/^w_//)
out=${WH_RUNS:-runs}/$run
mkdir -p "${WH_RUNS:-runs}"
extra=""
if [ -n "$DELAY" ] && [ "$DELAY" != 0 ]; then
  main=$("$JO/Compiler/WINDOWS/sh-elf/bin/nm.exe" "$dir/rt.elf" | awk '$3=="_sat_main"{print $1}')
  extra="--env HW_BOOTDELAY=$DELAY --env HW_MAIN=0$main"
fi
pin=""
if [ -n "$PICKS" ] && [ "$PICKS" != - ]; then pin="--picks ${PICKS%%:*} --stage ${PICKS##*:}"; fi
python -I "$(dirname "$0")/../ymir/mvy.py" --cue "$dir/$tag.cue" --elf "$dir/rt.elf" --out "$out" --fight-frames "$ff" --shots-every "${SHOTS:-0}" --cd-speed 2 \
  --title-route "${ROUTE:-$tag}" --title-switch "${SW:-where}" --env HW_CARTBEAT=10 --env MV_PCSAMP="${PCS:-20000}" $extra $pin \
  --dumpsym "sat_cpu:104,RAMB+0x40b0:16,RAMB+0x4113:1,RAMB+0x4160:1,RAMB+0x40d8:4,sat_bn:32,sat_bn_h:416,sat_iq:32,sat_ovl_res:48,sat_hot:32,sat_hot_arm:1,sat_ovl_log:4096,sat_poolmin:16,sat_ovl:48,sat_dacc:64,sat_dk:32" "$@" > "$out.out" 2>&1
