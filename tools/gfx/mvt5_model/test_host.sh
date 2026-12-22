#!/bin/bash
# HOST test of the C decoder (saturn/codec/mvt5.c, -DMVT5_HOST, 32 bit build) over every tile of every MXnn.BIN, with the absent-code check and the one-bit negative control.
#   bash test_host.sh MXDIR EXPDIR      MXDIR holds MX01.BIN..., EXPDIR holds eNN.bin (records of u32 code + 128 B from tools/gfx/mvt5_dump.py). Run in WSL or any Linux with gcc -m32.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../../.." && pwd); mx=${1:?MXDIR}; ex=${2:?EXPDIR}
out=$(mktemp -d); trap 'rm -rf "${out:?}"' EXIT
gcc -m32 -O2 -Wall -DMVT5_HOST -o "$out/t" "$repo/saturn/codec/test_mvt5.c" "$repo/saturn/codec/mvt5.c"
rc=0
for f in "$mx"/MX*.BIN; do nn=$(basename "$f" .BIN); nn=${nn#MX}; [ -f "$ex/e$nn.bin" ] || { echo "$f: no expected tiles, skipped"; continue; }; "$out/t" "$f" "$ex/e$nn.bin" || rc=1; done
exit $rc
