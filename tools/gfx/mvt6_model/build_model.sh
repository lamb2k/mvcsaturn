#!/bin/bash
# build the SH-2 model of mvt6.c / mvt6_sh2.S (Git Bash on Windows; JO = Jo Engine root, SH2_TOOLS only executed, never modified) and the host driver (WSL: gcc, Yabause source)
#   bash build_model.sh sh2 OUTDIR [SRCDIR]       SRCDIR = folder with mvt6.c, mvt6.h and optionally mvt6_sh2.S (default saturn/codec); CFLAGS_EXTRA adds flags (e.g. -g)
#   bash build_model.sh host OUTDIR YABAUSE_SRC     (WSL) the model driver
#   bash build_model.sh run OUTDIR MX.BIN expected.bin [stride]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../../.." && pwd)
case "${1:?}" in
sh2) O=${2:?}; S=${3:-$repo/saturn/codec}; mkdir -p "$O"; JOU=$(cygpath -u "${JO:?}"); export PATH="$JOU/Compiler/WINDOWS/bin:$PATH"
  FL="-m2 -mb -O2 -ffixed-r14 -fno-strict-aliasing -fno-builtin -ffreestanding -w ${CFLAGS_EXTRA:-}"
  if [ ! -f "$S/mvt6_sh2.S" ]; then FL="$FL -DMVT6_NOASM"; fi
  OBJS="$O/me.o $O/mvt6.o"
  if [ -n "${VLC2:-}" ]; then   # lane vlc2 (RUNTIME 62): the vlc-2 decoder (-DMVT6_VLC2, SH2ZAM inline step) and the trimmed constant block; no mvt6_sh2.S; the model driver needs V2=1
    Z="$repo/third_party/SH2ZAM/saturn"; FL="$FL -DMVT6_VLC2 -I $Z/include"; mkdir -p "$O"
    python -c "import sys;sys.path.insert(0,r'$(cygpath -m "$repo")/tools/build');import zam_trim;open(r'$(cygpath -m "$O")/vlc2c.c','w').write(zam_trim.vlc2_consts_only(open(r'$(cygpath -m "$Z")/src/sh2zam_vlc2.c').read()))"
    sh-elf-gcc.exe $FL -c "$O/vlc2c.c" -o "$O/vlc2c.o"; OBJS="$OBJS $O/vlc2c.o"
    if [ -n "${V2ASM:-}" ]; then FL="$FL -DMVT6_V2ASM"; sh-elf-gcc.exe -m2 -mb -c "$S/mvt6_v2.S" -o "$O/mvt6v2.o"; OBJS="$OBJS $O/mvt6v2.o"; fi   # V2ASM=1: the decoder in mvt6_v2.S (the vlc-2 step in assembly) instead of rows_v2 in C
  fi
  sh-elf-gcc.exe $FL -I "$S" -c "$here/model_entry.c" -o "$O/me.o"; sh-elf-gcc.exe $FL -I "$S" -c "$S/mvt6.c" -o "$O/mvt6.o"
  if [ -f "$S/mvt6_sh2.S" ] && [ -z "${VLC2:-}" ]; then sh-elf-gcc.exe -m2 -mb ${CFLAGS_EXTRA:-} -I "$S" -c "$S/mvt6_sh2.S" -o "$O/mvt6s.o"; OBJS="$OBJS $O/mvt6s.o"; fi
  sh-elf-gcc.exe -m2 -mb -nostartfiles -nostdlib -T "$repo/tools/codec/model/model.ld" $OBJS -lgcc -o "$O/m.elf"; "$JO/Compiler/WINDOWS/sh-elf/bin/nm.exe" "$O/m.elf" > "$O/m.sym"
  sh-elf-gcc.exe $FL -I "$S" -S "$S/mvt6.c" -o "$O/mvt6.s" ;;
host) O=${2:?}; Y=${3:?}; gcc -O2 -fwrapv -fno-strict-aliasing -ffunction-sections -fdata-sections -DHAVE_STDINT_H -w -I "$Y" -Wl,--gc-sections "$here/driver.c" -lm -o "$O/driver" ;;
run) O=${2:?}; "$O/driver" "$O/m.elf" "$O/m.sym" "${3:?}" "${4:?}" "$O/res.json" "${5:-1}" ;;
esac
