#!/bin/bash
# ctimg.sh TAG CTTAG [ROUTES]: images TAG_<route> from the lists cfg/ct/{res,order,spec}_CTTAG with one fresh lift (the first route), the others reuse it; one build at a time. PCFG overrides the lists dir (sizes: cfg/sizeU.json.new)
cd /e/MvC/work/codetier
tag=$1; ct=$2; routes=${3:-k01 h1 kw 1p lose}
rm_=cfg/ct
mkdir -p cfg/run_$ct
cp cfg/ct/res_$ct.txt cfg/run_$ct/res_q7.txt.new; cp cfg/ct/order_$ct.txt cfg/run_$ct/order_q7.txt; cp cfg/ct/spec_$ct.json cfg/run_$ct/spec_q7.json.new; cp cfg/sizeU.json.new cfg/run_$ct/sizeU.json.new
export PCFG=/e/MvC/work/codetier/cfg/run_$ct
first=1
for r in $routes; do
  case $r in k01) INS=/e/MvC/work/picture/ins/pair_00_01.inscript;; h1) INS=/e/MvC/work/picture/ins/pair_32_31.inscript;; kw) INS=/e/MvC/work/bgsafe/ins/worst_wb1.inscript;; lose) INS=/e/MvC/work/artfit/ins/lose.inscript;; 1p) INS=/e/MvC/work/picture/ins/match1p_win.inscript;; esac
  t=${tag}_$r
  if [ $first = 1 ]; then SKIP=0 bash satb.sh $t $INS codeh 1; base=$t; first=0
  else [ -d sat/code_$t ] || cp -r sat/code_$base sat/code_$t; SKIP=1 bash satb.sh $t $INS codeh 1; fi
  echo "$t built $(date +%H:%M:%S) $(tail -1 sat/build_$t.log)" >> logs/ctimg.log
done
