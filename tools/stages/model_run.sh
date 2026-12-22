#!/usr/bin/env bash
# CPU-only SH-2 model of the per-frame map translation kernel (MODELLED). Same two stages as tools/probe/model_run.sh (the SH-2 compiler is a Windows exe,
# the host C compiler lives in WSL); reuses the Yabause sources the probe lane fetched (pinned commit 7e38821d) when WORK_PROBE has them.
#   JO=<Jo Engine root, Windows path> WORK=<work dir> bash tools/stages/model_run.sh sh2      (Git Bash on Windows: SH-2 ELF)
#   WORK=<work dir as seen from WSL> YAB=<yabause checkout as seen from WSL> bash tools/stages/model_run.sh host   (WSL: driver binary)
# then xlat_cost.py runs the jobs (it calls the driver through wsl).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
WORK=${WORK:?set WORK to the work dir}; M="$WORK/model"; mkdir -p "$M"
case "${1:-}" in
sh2)
  : "${JO:?set JO to the Jo Engine root}"
  JOU=$(cygpath -u "$JO"); export PATH="$JOU/Compiler/WINDOWS/bin:$PATH"
  sh-elf-gcc.exe -m2 -mb -O2 -fno-strict-aliasing -fno-builtin -fno-delete-null-pointer-checks -w -c "$here/model/xlat_model.c" -o "$M/xlat_model.o"
  sh-elf-gcc.exe -m2 -mb -nostartfiles -nostdlib -T "$here/../probe/model/model.ld" "$M/xlat_model.o" -lgcc -o "$M/xlat_model.elf"
  "$JO/Compiler/WINDOWS/sh-elf/bin/nm.exe" "$M/xlat_model.elf" > "$M/xlat_model.sym"
  "$JO/Compiler/WINDOWS/sh-elf/bin/objdump.exe" -d "$M/xlat_model.elf" > "$M/xlat_model.dis" || true ;;
host)
  : "${YAB:?set YAB to the yabause checkout (the directory that holds yabause/src)}"
  gcc -O2 -fwrapv -fno-strict-aliasing -ffunction-sections -fdata-sections -DHAVE_STDINT_H -w -I "$YAB/yabause/src" -Wl,--gc-sections \
      "$here/model/xlat_driver.c" -lm -o "$M/xlat_driver"
  echo "built $M/xlat_driver" ;;
*) echo "usage: model_run.sh sh2|host" >&2; exit 2 ;;
esac
