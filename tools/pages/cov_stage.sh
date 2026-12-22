#!/bin/bash
# lane census2 (RUNTIME 72): one versus coverage script, optionally steered to a stage. usage: cov_stage.sh NAME PICK1 PICK2 STYLE SEED STAGE [LAST]
# The game takes the stage from the frame count at the fight start (a fight start frame always gives the same stage), so BOT_SELDELAY (frames, multiples of 10, added before
# the select presses) moves the fight start: probe runs of the bot (pad only, 9 s each, stop at the fight start) look for the delay that gives STAGE, then the script runs with it.
# env as cov_job.sh (ROOT, MAME_EXE, ...). STAGE "-" = no steering. The stage found is checked again in the final run's state.txt (FIGHT line) and logged to ROOT/cov/stage.log.
n=$1; p1=$2; p2=$3; st=$4; sd=$5; want=${6:--}; last=${7:-9000}
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
d=0
if [ "$want" != "-" ]; then
  found=-1
  for d in 0 10 20 30 40 50 60 70 80 90 100 120 130 140 150 160 170 180 190 200 210 220 230 240 250 260 270 280 290 300 310 320 330 340 350 360 370 380 390 400 410 420 430 440 450 460 470 480 490 500 510 520 530 540 550 560 570 580 590 600; do
    pd="$ROOT/probe/$n.$d"
    bash "$repo/tools/routes/run_bot.sh" "$pd" 6000 BOT_P2=1 "BOT_PICK=$p1" "BOT_PICK2=$p2" BOT_STYLE=$st BOT_SEED=$sd BOT_SELDELAY=$d BOT_STOPMODE=8 BOT_STOPDELAY=5 > /dev/null 2>&1
    s=$(grep -m1 FIGHT "$pd/state.txt" | sed 's/.*stage=\([0-9]*\).*/\1/')
    rm -rf "${pd:?}"
    if [ "$s" = "$want" ]; then found=$d; break; fi
  done
  if [ "$found" -lt 0 ]; then echo "$n stage $want not found" >> "$ROOT/cov/stage.log"; exit 1; fi
  d=$found
fi
bash "$here/cov_job.sh" "$n" "$last" BOT_P2=1 "BOT_PICK=$p1" "BOT_PICK2=$p2" BOT_STYLE=$st BOT_SEED=$sd BOT_SELDELAY=$d BOT_STOPMODE=12 BOT_STOPDELAY=300
echo "$n want $want delay $d got $(grep -m1 FIGHT "$ROOT/bot/$n/state.txt" | sed 's/.*stage=\([0-9]*\).*/\1/')" >> "$ROOT/cov/stage.log"
