#!/bin/bash
# Discovery loop (runtime lane): grow a function list until Saturn runs with the golden's inputs reach nothing that is not in it.
# usage: discover.sh ROUNDS      env: MVC_WORK MVC_CODE_OUT MVC_DUMPS SH2_TOOLS JO (as tools/build/build.py), LIST (hex function list, grown in place), CENSUS (ROM page marks, build.py --cart-census),
#   ROUTES "name:inscript:vblanks ..." (inscripts from tools/host/inscript.py), HW (hw-code-kb, default 400), WIN (neighbour window, default 0x300), YABA_PORT (default 9771)
# Per route and round: build.py --soft-miss --inscript, yaba_run.py --until-vblanks, miss.txt (functions) and badj.txt (lifted jump table sites outside the recovered cases) are read, the misses
# and their neighbours join LIST. Ends when a full round adds no function. One line per run in $MVC_WORK/loop.log. One Yaba at a time (own ini, one MCP port).
set -u
R=$(cd "$(dirname "$0")/../.." && pwd); W=${MVC_WORK:?}; L=${LIST:?}; n=0
while [ $n -lt ${1:-6} ]; do
  n=$((n+1)); added=0
  for rt in ${ROUTES:?}; do
    IFS=: read name ins until <<<"$rt"
    python "$R/tools/build/build.py" --list "$L" --opt=-Os --chunk 25 --hw-code-kb ${HW:-400} --lw-code-kb 270 --cart-census "${CENSUS:?}" --soft-miss --inscript "$ins" --tag mvc > "$W/build_loop.log" 2>&1 || { echo "build failed" >> "$W/loop.log"; exit 1; }
    rm -f "$W/miss.txt" "$W/badj.txt"
    python "$R/tools/build/yaba_run.py" --secs 330 --keep-going --until-vblanks "$until" --port ${YABA_PORT:-9771} > "$W/run_loop_${name}_$n.log" 2>&1
    m=$(wc -w < "$W/miss.txt" 2>/dev/null || echo 0)
    old=$(tr -s ' \n' '\n\n' < "$L" | sort -u | grep -c .)
    python "$R/tools/build/expand_neighbours.py" ${WIN:-0x300} "$L" "$W/miss.txt" > "$W/expand_add.txt" 2>/dev/null
    cat "$L" "$W/miss.txt" "$W/expand_add.txt" | tr -s ' \n' '\n\n' | sort -u | grep . | tr '\n' ' ' > "$L.tmp" && mv "$L.tmp" "$L"
    cp "$W/miss.txt" "$W/miss_loop_${name}_$n.txt" 2>/dev/null
    echo "round $n $name misses $m, list $(wc -w < "$L"), bad jump sites: $(cat "$W/badj.txt" 2>/dev/null) : $(cat "$W/miss.txt" 2>/dev/null)" >> "$W/loop.log"
    added=$((added + m))
  done
  [ $added -eq 0 ] && { echo "CONVERGED after round $n" >> "$W/loop.log"; break; }
done
echo LOOPDONE >> "$W/loop.log"
