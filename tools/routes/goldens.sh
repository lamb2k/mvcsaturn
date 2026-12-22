#!/bin/bash
# Record a MAME golden (delta mode) for each named route in routes/, hash it, append to a manifest, delete the golden files.
# Usage: goldens.sh <manifest.tsv> <name>...      Env: MAME_EXE, CPS2SAT_ROMPATH, CPS2SAT_WORK (golden root). Fresh NVRAM each run.
# The manifest line: name  route_sha256  golden_sha256  io_log_sha256  irqs  golden_bytes
set -euo pipefail
man=${1:?manifest}; shift
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
root=${CPS2SAT_WORK:?set CPS2SAT_WORK}/mame
mkdir -p "$root"
for n in "$@"; do
  rm -rf "${root:?}/$n"
  out=$(python3 "$repo/kit/tools/mame_golden_run.py" --config "$repo/configs/mvscur1.yaml" --name "$n" --route "$repo/routes/$n.route" \
        --delta --maxirq 400000 --timeout 3000 --out-root "$root" 2>&1 | tail -1)
  g="$root/$n/golden.bin"
  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$n" "$(sha256sum "$repo/routes/$n.route" | cut -d' ' -f1)" "$(sha256sum "$g" | cut -d' ' -f1)" \
    "$(sha256sum "$g.io.txt" | cut -d' ' -f1)" "$(echo "$out" | sed 's/.*IRQ //')" "$(stat -c %s "$g")" >> "$man"
  rm -rf "${root:?}/$n"
done
