#!/bin/bash
# mk7.sh OUTDIR [CFLAGS_EXTRA...] : build the vlc-2 SH-2 model elf
# env: VLC2_REPO (this worktree), VLC2_ENV (a shell file that sets JO and PATH), V2ASM=1 for the assembly decoder
cd "$VLC2_REPO" && . "$VLC2_ENV"
O=$1; shift; CFLAGS_EXTRA="$*" VLC2=1 V2ASM=${V2ASM:-} bash tools/gfx/mvt6_model/build_model.sh sh2 $O 2>&1 | tail -5
python "$VLC2_REPO/tools/gfx/mvt6_model/vlc2/osize.py" $O/mvt6.o
