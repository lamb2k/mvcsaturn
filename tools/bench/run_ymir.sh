#!/bin/bash
# run_ymir.sh TAGDIR RUNNAME [FIGHT_FRAMES] [extra mvy.py args]: one Ymir run of a bench image and its fight hashes (lane bench, RUNTIME 82; MODELLED-YMIR)
# TAGDIR = the image folder (w_TAG: TAG.cue, rt.elf), RUNNAME = the output folder under $BENCH_RUNS. Environment (machine paths, nothing game derived):
#   BENCH_RUNS (default runs), MV_YMIR, MV_YMIR_EXE, MV_PIDS, MV_LANE, JO (see tools/ymir/mvy.py). The route name goes in ROUTE, boot delay in DELAY (HW_BOOTDELAY, needs HW_MAIN = the address of _sat_main of the image, read here with nm).
# After the run: python -I tools/ymir/mvbench.py RUNDIR   (gate table)   or   mvbench.py --hash RUNDIR RUNDIR...   (same fight?)
set -e
dir=$1; run=$2; ff=${3:-2300}; shift; shift; [ $# -gt 0 ] && shift
tag=$(basename "$dir" | sed s/^w_//)
out=${BENCH_RUNS:-runs}/$run
mkdir -p "${BENCH_RUNS:-runs}"
extra=""
if [ -n "$DELAY" ]; then
  main=$("$JO/Compiler/WINDOWS/sh-elf/bin/nm.exe" "$dir/rt.elf" | awk '$3=="_sat_main"{print $1}')
  extra="--env HW_BOOTDELAY=$DELAY --env HW_MAIN=0$main"
fi
python -I "$(dirname "$0")/../ymir/mvy.py" --cue "$dir/$tag.cue" --elf "$dir/rt.elf" --out "$out" --fight-frames "$ff" --shots-every "${SHOTS:-600}" --cd-speed 2 \
  --title-route "${ROUTE:-$tag}" --title-switch "${SW:-default}" --env HW_CARTBEAT=10 --env MV_PCSAMP="${PCS:-40000000}" $extra \
  --dumpsym "sat_cpu:104,RAMB+0x40b0:16,RAMB+0x4113:1,RAMB+0x4160:1,RAMB+0x40d8:4,sat_bn:32,sat_bn_h:${BN_HBYTES:-416},sat_wlog:1024,sat_wlog_n:4,sat_poolmin:16,sat_ovl:48,sat_dacc:64,sat_dk:32" "$@" > "$out.out" 2>&1
