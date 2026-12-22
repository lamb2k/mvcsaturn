#!/bin/bash
# build the SH-2 model of mvt5.c / mvt5_sh2.S (Git Bash on Windows; JO = Jo Engine root, SH2_TOOLS only executed, never modified) and the host driver (WSL: gcc, Yabause source)
#   bash build_model.sh sh2 OUTDIR [SRCDIR]       SRCDIR = folder with mvt5.c, mvt5.h and optionally mvt5_sh2.S (default saturn/codec); CFLAGS_EXTRA adds flags (e.g. -g)
#   bash build_model.sh host OUTDIR YABAUSE_SRC     (WSL) the model driver
#   bash build_model.sh rcmap OUTDIR SRCDIR         (WSL) host tool: reference decoder output over the code window of a file, for the driver's RCMAP check
#   bash build_model.sh run OUTDIR MX.BIN expected.bin [stride]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../../.." && pwd)
case "${1:?}" in
sh2) O=${2:?}; S=${3:-$repo/saturn/codec}; mkdir -p "$O"; JOU=$(cygpath -u "${JO:?}"); export PATH="$JOU/Compiler/WINDOWS/bin:$PATH"
  FL="-m2 -mb -O2 -ffixed-r14 -fno-strict-aliasing -fno-builtin -ffreestanding -w ${CFLAGS_EXTRA:-}"
  if [ ! -f "$S/mvt5_sh2.S" ] && grep -q MVT5_NOASM "$S/mvt5.c"; then FL="$FL -DMVT5_NOASM"; fi   # C only build of the new decoder
  OBJS="$O/me.o $O/mvt5.o"
  sh-elf-gcc.exe $FL -I "$S" -c "$here/model_entry.c" -o "$O/me.o"; sh-elf-gcc.exe $FL -I "$S" -c "$S/mvt5.c" -o "$O/mvt5.o"
  if [ -f "$S/mvt5_sh2.S" ]; then sh-elf-gcc.exe -m2 -mb ${CFLAGS_EXTRA:-} -I "$S" -c "$S/mvt5_sh2.S" -o "$O/mvt5s.o"; OBJS="$OBJS $O/mvt5s.o"; fi
  sh-elf-gcc.exe -m2 -mb -nostartfiles -nostdlib -T "$repo/tools/codec/model/model.ld" $OBJS -lgcc -o "$O/m.elf"; "$JO/Compiler/WINDOWS/sh-elf/bin/nm.exe" "$O/m.elf" > "$O/m.sym"
  sh-elf-gcc.exe $FL -I "$S" -S "$S/mvt5.c" -o "$O/mvt5.s" ;;
host) O=${2:?}; Y=${3:?}; gcc -O2 -fwrapv -fno-strict-aliasing -ffunction-sections -fdata-sections -DHAVE_STDINT_H -w -I "$Y" -Wl,--gc-sections "$here/driver.c" -lm -o "$O/driver" ;;
rcmap) O=${2:?}; S=${3:?}; gcc -m32 -O2 -DMVT5_HOST -I "$S" "$here/rcmap.c" "$S/mvt5.c" -o "$O/rcmap" ;;
run) O=${2:?}; "$O/driver" "$O/m.elf" "$O/m.sym" "${3:?}" "${4:?}" "$O/res.json" "${5:-1}" ;;
esac
