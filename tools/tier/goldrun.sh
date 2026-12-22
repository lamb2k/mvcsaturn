#!/bin/bash
# codetier: golden only (no vdp/raster logs) for a census route, no rm anywhere. goldrun.sh NAME [MAXIRQ]; the route file is copied from census2/routes or pages/routes
. /e/MvC/work/codetier/env.sh
repo=/e/MvC/worktrees/codetier; root=/e/MvC/work/codetier/cov; n=$1
bits=$(python $repo/tools/pages/routebits.py $repo)
export CPS2SAT_WORK=$root
mkdir -p $root/$n $root/mame
r=/e/MvC/work/codetier/routes/$n.route
[ -f $r ] || { for d in /e/MvC/work/census2/routes /e/MvC/work/pages/routes /e/MvC/work/liftgap/routes; do [ -f $d/$n.route ] && cp $d/$n.route $r && break; done; }
python $repo/kit/tools/mame_golden_run.py --config $repo/configs/mvscur1.yaml --name $n --route $r --delta --maxirq ${2:-400000} --timeout 6000 --out-root $root/mame > $root/$n/golden.log 2>&1
g=$root/mame/$n/golden.bin
mv $g $root/$n/golden.bin; mv $g.io.txt $root/$n/golden.bin.io.txt
echo "$n golden done $(tail -1 $root/$n/golden.log)"
