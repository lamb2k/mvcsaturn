#!/bin/bash
# DIAGNOSTIC boss tuning: load a state saved at the boss fight's idle frame (BOT_SAVEBOSS) and play one attempt with a given seed and
# parameters. Usage: bosstune.sh <state> <out-root> <tag> <seed> [BOT_BP params] [extra VAR=value ...]. Prints one summary line.
set -euo pipefail
st=${1:?state}; root=${2:?root}; tag=${3:?tag}; seed=${4:?seed}; bp=${5:-}; shift 5 || shift $#
here=$(cd "$(dirname "$0")" && pwd)
d="$root/$tag"; rm -rf "${d:?}"
BOT_STATEDIR=${BOT_STATEDIR:?} BOT_SECS=2900 bash "$here/run_bot.sh" "$d" 6000 BOT_SEED=1 "BOT_PICK=0,1;1,2" BOT_LOAD="$st" BOT_BFLOAD=${BFLOAD:-300} \
  BOT_BOSSSEEDS="$seed" "BOT_BP=$bp" BOT_LOGSTEP=10 BOT_STOPMODE=12 BOT_STOPDELAY=5 "$@" >/dev/null 2>&1 || true
python3 "$here/bosssum.py" "$d/state.txt" "$tag"
rm -rf "${d:?}/snap" "${d:?}/nv" "${d:?}/cfg"
