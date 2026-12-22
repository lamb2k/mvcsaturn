#!/bin/bash
# stages lane whole pipeline (stages2 version). env: STG_WORK (evidence folder, outside git), MAME_EXE, CPS2SAT_ROMPATH, STG_GFX (graphics region dump).
# 0. graphics region dump (5 s, once)  1. coverage runs: 12 stages x 8 variants (run_batch.sh, about 40 min, two MAME at a time at most)
# 2. packs + leave-one-run-out check + in-sample check (check.py)  3. register census (raster, row scroll)  4. effect packs and their check
# 5. translation cost model (needs the SH-2 model built once: model_run.sh sh2, then model_run.sh host from WSL)  6. tables (report.py)
# census.py (stages lane, one 1,500 frame run per stage) is superseded by evidence.py + census2.py and no longer matches the run layout.
set -euo pipefail
: "${STG_WORK:?}" "${MAME_EXE:?}" "${CPS2SAT_ROMPATH:?}"
T="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$STG_WORK/regions" "$STG_WORK/packs" "$STG_WORK/logs"
if [ ! -f "$STG_WORK/regions/gfx.bin" ] && [ -z "${STG_GFX:-}" ]; then
  FIT_ROOT="$STG_WORK/regions" "$T/../fit/mame.sh" "$STG_WORK/regions_ev" "$(cygpath -m "$T/../fit/dumpregions.lua")" -seconds_to_run 30 >/dev/null
fi
VARIANTS=${STG_VARIANTS:-"0 1 2 3 4 5 6 7"}
bash "$T/run_batch.sh" "0 1 2 3 4 5" "$VARIANTS" > "$STG_WORK/logs/batchA.log" 2>&1 &
bash "$T/run_batch.sh" "6 7 8 9 10 11" "$VARIANTS" > "$STG_WORK/logs/batchB.log" 2>&1 &
wait
python "$T/check.py" --holdout --sheets > "$STG_WORK/logs/check_holdout.log"
python "$T/check.py" --sheets > "$STG_WORK/logs/check_in.log"
python "$T/ref_check.py" > "$STG_WORK/logs/ref_check.log"
python "$T/census2.py" > "$STG_WORK/logs/census2.log"
python "$T/effects.py" build > "$STG_WORK/logs/effects_build.log"
python "$T/effects.py" check > "$STG_WORK/logs/effects_check.log"
python "$T/xlat_cost.py" > "$STG_WORK/logs/xlat_cost.log"
python "$T/report.py" > "$STG_WORK/report.md"
