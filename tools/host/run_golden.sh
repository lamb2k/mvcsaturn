#!/bin/bash
# Run a built host runner against the golden (WSL). usage: run_golden.sh RUNNER_BINARY [maxirq]
# env: MVC_DUMPS (dir with prog.bin, ops.bin), GOLD (golden.bin; its IO log is GOLD.io.txt), MASK (mask file, default the lane's mask.txt),
#      VDPLOG (video/palette/register/QSound delta log from tools/vtap.lua: adds the VDP-side compare), HANG (seconds; a stuck IRQ prints state and exits),
#      CONT, NEAR, TRACEIRQ, DUMPIRQ, WTR_* (write trace window, see host_kernel.c), TMO (timeout seconds, default 300).
# Exit 0 only if every IRQ up to maxirq compared clean.
set -euo pipefail
B=${1:?runner binary}; N=${2:-7288}
D=${MVC_DUMPS:?}; G=${GOLD:?}; M=${MASK:?}
timeout "${TMO:-300}" "$B" "$D/prog.bin" "$D/ops.bin" "$G" "$G.io.txt" "$N" "$M" | tee /dev/stderr | grep -q "^RESULT reached maxirq.*first difference IRQ -1"
