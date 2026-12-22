#!/bin/bash
# Regenerate one route's golden (kit/tools/mame_golden_run.py, delta, fresh NVRAM) and its VDP delta log (tools/vtap.lua, same route), and check the
# golden SHA-256 against docs/notes/ROUTES.md before anything uses it. usage: route_golden.sh NAME ROOT   (ROOT/NAME/golden.bin, ROOT/NAME/vdp.txt)
# env: MAME_EXE CPS2SAT_ROMPATH (CPS2SAT_WORK is set here). Two MAME processes at once (golden + vtap). Exit 0 only if the hash matches.
set -euo pipefail
n=${1:?route name}; root=${2:?root}
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
want=$(grep -F "\`$n.route\`" "$repo/docs/notes/ROUTES.md" | grep -oE '[0-9a-f]{64}' | head -1)
[ -n "$want" ] || { echo "no recorded golden hash for $n"; exit 2; }
export CPS2SAT_WORK=$root
rm -rf "${root:?}/mame/$n"
[ -n "${NOVTAP:-}" ] || rm -rf "${root:?}/$n"   # NOVTAP=1: keep an existing ROOT/NAME/vdp.txt (same route, same golden hash) and do not run the vtap pass again
mkdir -p "$root/$n/nv" "$root/$n/cfg" "$root/$n/snap"
bits=$(python3 - "$repo" <<'PY'
import sys; sys.path.insert(0, sys.argv[1] + "/kit/tools"); import cfg
c = cfg.load(sys.argv[1] + "/configs/mvscur1.yaml")
print(";".join(f"{t}|{f}" for t, f in cfg.get(c, "inputs.route_bits")))
PY
)
out=$(cygpath -m "$root/$n")
[ -n "${NOVTAP:-}" ] && vp="" || { ( env CPS2SAT_ROUTE="$(cygpath -m "$repo/routes/$n.route")" CPS2SAT_ROUTE_BITS="$bits" VT_OUT="$out/vdp.txt" VT_LAST=10000000 \
  timeout "${TMO:-3000}" "$MAME_EXE" mvscur1 -rompath "$CPS2SAT_ROMPATH" -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 \
  -nvram_directory "$out/nv" -cfg_directory "$out/cfg" -snapshot_directory "$out/snap" -autoboot_script "$(cygpath -m "$here/../vtap.lua")" > "$root/$n/vtap.log" 2>&1 ) &
vp=$!; }
timeout "${TMO:-3000}" python3 "$repo/kit/tools/mame_golden_run.py" --config "$repo/configs/mvscur1.yaml" --name "$n" --route "$repo/routes/$n.route" \
  --delta --maxirq 400000 --timeout "${TMO:-3000}" --out-root "$root/mame" > "$root/$n/golden.log" 2>&1 || true
[ -n "$vp" ] && { wait $vp || true; }
g="$root/mame/$n/golden.bin"
mv "$g" "$root/$n/golden.bin"; mv "$g.io.txt" "$root/$n/golden.bin.io.txt"; rm -rf "${root:?}/mame/$n"
got=$(sha256sum "$root/$n/golden.bin" | cut -d' ' -f1)
echo "$n golden sha $got want $want irqs $(tail -1 "$root/$n/golden.log")"
[ "$got" = "$want" ]
