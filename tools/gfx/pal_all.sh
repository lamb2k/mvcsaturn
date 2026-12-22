#!/bin/bash
# pal_all.sh: every recorded route (routes/*.route, the 48 hold routes of decodeahead bot_p01..p40 and bot_q01..q08, the 20 lab routes of tools/gfx/at_routes) through pal_run.sh, 2 at a time (lane tick6, RUNTIME 72).
# Then: python tools/gfx/pal_sites.py OUT.txt BG_SITES.txt $PAL_DIR  -> the palette site list (MVC_PALSITES). Env as pal_run.sh plus BOT_DIR (decodeahead folder with bot_pNN/route.txt).
cd $PAL_DIR
A=$WT/tools/gfx/at_routes
{
 for f in $WT/routes/*.route; do n=$(basename $f .route); last=$(grep '^last' $f | cut -d' ' -f2); echo "$n $f $last"; done
 for n in $(seq -f 'p%02g' 1 40) $(seq -f 'q%02g' 1 8); do echo "hold_$n $BOT_DIR/bot_$n/route.txt 10000"; done
 for t in VenomCapAm GamWM JinHulk CCSpid; do for m in final hunt ko ko_t timeover; do f=$A/${t}_$m.route; last=$(grep '^last' $f | cut -d' ' -f2); echo "lab_${t}_$m $f $last $A/${t}_$m.pokes"; done; done
} | xargs -P 2 -L1 bash $WT/tools/gfx/pal_run.sh
echo ALLDONE > $PAL_DIR/ALLDONE
