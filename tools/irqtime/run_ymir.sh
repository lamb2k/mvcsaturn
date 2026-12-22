#!/bin/bash
# run_ymir.sh TAGDIR RUNNAME [FIGHT_FRAMES] [extra mvy.py args]: one normal-play Ymir run of a lane irqtime image, switch off or on (lane irqtime, docs/notes/lanes/83-irqtime.md; MODELLED-YMIR)
# TAGDIR = the image folder (w_TAG: TAG.cue, rt.elf), RUNNAME = the output folder under $IQ_RUNS. The route name goes in ROUTE, the boot delay in DELAY (HW_BOOTDELAY, needs HW_MAIN, read here with nm).
# ARM = off (default: the image as a normal build) or on (pokes sat_iq_on=1 and sat_iq_cap=CAP, default 2, at game frame 60). Environment: IQ_RUNS, MV_YMIR, MV_YMIR_EXE, MV_PIDS, MV_LANE, JO (see tools/ymir/mvy.py).
# After the run: python -I tools/ymir/mviq.py RUNDIR [RUNDIR ...]
set -e
dir=$1; run=$2; ff=${3:-2300}; shift; shift; [ $# -gt 0 ] && shift
tag=$(basename "$dir" | sed s/^w_//)
out=${IQ_RUNS:-runs}/$run
mkdir -p "${IQ_RUNS:-runs}"
extra=""
if [ -n "$DELAY" ]; then
  main=$("$JO/Compiler/WINDOWS/sh-elf/bin/nm.exe" "$dir/rt.elf" | awk '$3=="_sat_main"{print $1}')
  extra="--env HW_BOOTDELAY=$DELAY --env HW_MAIN=0$main"
fi
poke=""
# ARM=on pokes the switch on (and the cap when CAPPOKE=1: only the -DSAT_IQ_LOG images have sat_iq_cap as a variable); ARM=off with IQDEF=1 (an image built with the switch default on, lane recipe) pokes it OFF at game frame 60 for the A/B arm.
# POKES="name=value ...": more run time bytes to poke at game frame 60 (sat_iq_cap=1 in a -DSAT_IQ_LOG image)
if [ "${ARM:-off}" = on ]; then poke="--poke sat_iq_on=1"; [ "${CAPPOKE:-1}" = 1 ] && poke="$poke --poke sat_iq_cap=${CAP:-2}"; fi
if [ "${ARM:-off}" = off ] && [ "${IQDEF:-0}" = 1 ]; then poke="--poke sat_iq_on=0"; fi
for p in ${POKES:-}; do poke="$poke --poke $p"; done
# POKEFS="name=value ...": run time bytes poked at the first fight V line (mode 8), not at game frame 60 (lane m1proof: both arms keep the same history up to the fight start)
for p in ${POKEFS:-}; do poke="$poke --poke-fight $p"; done
python -I "$(dirname "$0")/../ymir/mvy.py" --cue "$dir/$tag.cue" --elf "$dir/rt.elf" --out "$out" --fight-frames "$ff" --shots-every "${SHOTS:-0}" --cd-speed 2 \
  --title-route "${ROUTE:-$tag}" --title-switch "${SW:-$ARM}" --env HW_CARTBEAT=10 --env MV_PCSAMP="${PCS:-40000000}" $extra $poke \
  --dumpsym "sat_cpu:104,sat_ho_ring:10240,RAMB+0x40b0:16,RAMB+0x4113:1,RAMB+0x4160:1,RAMB+0x40d8:4,sat_iq:32,sat_iqf:32,sat_iq_dh:20,sat_iqdf:20,sat_iql:288,sat_iq_vcyc:4,sat_iq_ck:4,sat_iq_pn:4,sat_iq_n:4,sat_iq_dup:4,sat_iq_bm:2048,sat_opxm:192,sat_opxm_n:4,sat_wlog:1024,sat_wlog_n:4,sat_poolmin:16,sat_ovl:48,sat_dacc:64,sat_dk:32${DUMPX:+,$DUMPX}" "$@" > "$out.out" 2>&1
