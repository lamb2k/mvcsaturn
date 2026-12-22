#!/bin/bash
# Bit exactness of the SH-2 build (mvt5.c + mvt5_sh2.S, run on the Yabause SH-2 core inside the model driver) over every tile of every MXnn.BIN, the absent (-1) and blank (0) codes
# (RCMAP: the original decoder of commit ac0933e is the reference over the whole code window of the file), and a negative control (one flipped bit in the bit stream must be caught).
# Two steps (the toolchain is a Windows build, the driver is a Linux program):
#   Git Bash:  JO=<Jo Engine root> bash build_model.sh sh2 ELFDIR
#   WSL:       bash test_model.sh ELFDIR MXDIR EXPDIR YABAUSE_SRC [WORKDIR]
# MXDIR holds MX01.BIN ...; EXPDIR holds eNN.bin (expected tiles from tools/gfx/mvt5_dump.py, records of u32 code + 128 B). MODEL_CACHE, MODEL_STALL, MODEL_FLUSH, MODEL_SHUF, MODEL_TAB, MODEL_STEP are passed
# to the driver (default: CPU only). All cycle numbers are MODELLED (no console exists). Exit status 0 only when every check passes.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../../.." && pwd)
elf=${1:?ELFDIR}; mx=${2:?MXDIR}; ex=${3:?EXPDIR}; ys=${4:?YABAUSE_SRC}; w=${5:-$(mktemp -d)}
mkdir -p "$w/bin" "$w/ref" "$w/res"
for f in c h; do   # the reference decoder: the C decoder as first landed (git.exe for a worktree whose .git file holds a Windows path)
  git -C "$repo" show ac0933e:saturn/codec/mvt5.$f > "$w/ref/mvt5.$f" 2>/dev/null || git.exe -C "$(wslpath -w "$repo")" show ac0933e:saturn/codec/mvt5.$f > "$w/ref/mvt5.$f"
done
bash "$here/build_model.sh" host "$w/bin" "$ys"; bash "$here/build_model.sh" rcmap "$w/bin" "$w/ref"
export here w elf mx ex
one() { nn=$1; [ -f "$ex/e$nn.bin" ] || exit 0
  [ -f "$w/res/r$nn.rc" ] || "$w/bin/rcmap" "$mx/MX$nn.BIN" "$w/res/r$nn.rc" > /dev/null
  RCMAP="$w/res/r$nn.rc" "$w/bin/driver" "$elf/m.elf" "$elf/m.sym" "$mx/MX$nn.BIN" "$ex/e$nn.bin" "$w/res/$nn.json" 1 | sed "s|^$mx/||"; }
export -f one
ls "$mx" | sed -n 's/^MX\([0-9][0-9]\)\.BIN$/\1/p' | xargs -P 4 -I{} bash -c 'one {}' | sort | tee "$w/res/all.txt"
python3 - "$w/res" <<'PY'
import glob, json, sys
tiles = bad = rcn = rcbad = 0
for f in glob.glob(sys.argv[1] + '/[0-9][0-9].json'):
    d = json.load(open(f)); tiles += d['tiles']; bad += d['mismatch']; rcn += d['rcmap']['codes']; rcbad += d['rcmap']['bad']
print('files %d, tiles %d, mismatches %d, reference window codes %d (absent and blank included), reference mismatches %d' % (len(glob.glob(sys.argv[1] + '/[0-9][0-9].json')), tiles, bad, rcn, rcbad))
sys.exit(1 if (bad or rcbad or not tiles) else 0)
PY
# negative control: one flipped bit in the middle of the stream of the first file must give a mismatch
nn=$(ls "$mx" | sed -n 's/^MX\([0-9][0-9]\)\.BIN$/\1/p' | while read -r k; do if [ -f "$ex/e$k.bin" ]; then echo "$k"; break; fi; done)
python3 - "$mx/MX$nn.BIN" "$w/neg.BIN" <<'PY'
import sys
b = bytearray(open(sys.argv[1], 'rb').read()); b[len(b) // 2 + 1234] ^= 0x10; open(sys.argv[2], 'wb').write(b)
PY
"$w/bin/driver" "$elf/m.elf" "$elf/m.sym" "$w/neg.BIN" "$ex/e$nn.bin" "$w/neg.json" 1 > /dev/null 2>&1 || true
python3 - "$w/neg.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); print('negative control (one bit flipped): %d tiles differ %s' % (d['mismatch'], '(caught)' if d['mismatch'] else '(NOT CAUGHT)')); sys.exit(0 if d['mismatch'] else 1)
PY
