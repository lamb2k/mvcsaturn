#!/bin/bash
# load.sh [KIND]: what is running on the machine right now, against the caps of docs/LANES.md. Run it before every launch.
# Prints one line "ymir N/4 yaba N/3 mame N/3 build N/3 lift N/1 host N/6" and exits 1 when the KIND you want to start (ymir, yaba, mame, build, lift, host)
# is already at its cap, so a script can do: bash tools/lane/load.sh ymir || exit 0   (then wait and try again; never start anyway).
# Counts every process on the machine, whoever started it (other lanes and other projects use the same CPU).
kind=$1
out=$(powershell.exe -NoProfile -Command '
$p = Get-CimInstance Win32_Process | Select-Object Name, CommandLine
$y  = @($p | Where-Object { $_.Name -match "^ymir" }).Count
$ya = @($p | Where-Object { $_.Name -match "^yaba" }).Count
$m  = @($p | Where-Object { $_.Name -match "^mame" }).Count
$b  = @($p | Where-Object { $_.Name -match "^python" -and $_.CommandLine -match "tools.build.build\.py" }).Count
$lw = @($p | Where-Object { $_.Name -match "^python" -and $_.CommandLine -match "lift68k\.py" }).Count
$l  = [int][math]::Ceiling($lw / 12)
$h  = @($p | Where-Object { $_.Name -match "^wsl(\.exe)?$" -and $_.CommandLine -match "hq\.sh|hrunx|hall\.sh|runhost|cov_" }).Count
"$y $ya $m $b $l $h"' 2>/dev/null | tr -d '\r')
set -- $out
y=${1:-0}; ya=${2:-0}; m=${3:-0}; b=${4:-0}; l=${5:-0}; h=${6:-0}
echo "ymir $y/4 yaba $ya/3 mame $m/3 build $b/3 lift $l/1 host $h/6"
case "$kind" in
  ymir)  [ "$y"  -lt 4 ] ;;
  yaba)  [ "$ya" -lt 3 ] ;;
  mame)  [ "$m"  -lt 3 ] ;;
  build) [ "$b"  -lt 3 ] ;;
  lift)  [ "$l"  -lt 1 ] ;;   # a full lift runs about 12 lifter workers: one at a time on this 16 thread machine
  host)  [ "$h"  -lt 6 ] ;;
  *) true ;;
esac
