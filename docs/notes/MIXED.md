# MIXED: mixed sharpness for fighter art, measured

Lane `mixed`, 2026-11-16, branch `lane/mixed-20261116`. Analysis and tools only: no `saturn/*`, `tools/build/build.py`, `rompack.py`, `ovl.py` or `lift68k.py` change. Labels: HOST (computed from dumps and the real encoder), MEASURED (MAME 0.289 run), MODELLED (arithmetic on measured parts). No console run, no Yaba run. Evidence (logs, captures, built files, stills) is outside git; the look stills are the owner's eyes only and are never committed. Result files with numbers only are in `tools/gfx/mixed_results`.

## 1. Verdict

1. **The owner's mixed rule cannot fit the worst match, and the reason is structural (HOST).** Specials, hypers and effect objects draw almost entirely from blocks that everyday frames also use, so those blocks must stay full. For Venom, 263 of 679 frames are specials/hypers, but only 734 of 3,771 blocks belong to them alone. Shrinking specials, hypers, effects and misc categories to 75 x 75 saves 11 pages of Venom's 186 (6 percent); the worst four 649 -> 609 pages (-40). Adding intro, win and taunt: 598.
2. **Whole match (MODELLED on FIT-TRUTH's best stack): worst match 1,111 pages for the owner's rule, 1,104 with intro/win/taunt, against 1,024 (the cart) and 922 (the 10 percent spare target).** Nothing that keeps everyday art full fits, even with rare art at 50 x 50 (1,047).
3. **Everyday art has to shrink too.** All fighter art at 75 x 75 (the fallback): 983 worst, 986 typical. It fits the 1,024 cart with 4 percent spare and misses 922 by 61 pages (FIT-TRUTH's 941 did not count the block table, 7 pages, and kept the 872 to 1,012 tiles per file that no animation list reaches shrunk; here they stay full because the sprite path has no block to name them).
4. **Least shrink that reaches 922 for the worst match: everyday art at 72 percent x 72 percent with specials, hypers, effects, misc, intro, win and taunt at 50 x 50 (919 worst, 924 typical) or all art at 2/3 x 2/3 (923, 1 page short).** Everyday 75 with the rare set at 50 gives 926 (4 over; the 112 frame ROM cache of FIT-TRUTH, -16, would close it, permatch lane to confirm).
5. **Time share (MEASURED runs, MODELLED rule):** under the owner's rule the shrunk categories (specials, hypers, misc) are on screen in 26 percent of fighter frames in natural play (bot and 1P-ladder AI runs, upper bound for human play) and 11 percent in the lab routes, but because of block sharing only 8.7 percent of frames are drawn with every block shrunk and 25.7 percent of the drawn tile area is shrunk (section 5). Under the fits-922 rules everything is shrunk, all the time.
6. **Stored twice is never cheaper.** Giving blocks shared with full frames their own shrunk copy (policy D) makes Venom 191 pages against 186 full; promoting them (keeping them full) costs nothing extra. Tiles shared between a shrunk block and a full block: none (0 overlap, HOST), so the choice only ever arises at block level.

## 2. Rule set as data (`tools/gfx/mixed_rules.json`)

A frame's class comes from the animations (category, animation) that reach it (`fit_anim.py` lists); a block is shrunk only if every frame using it is. Rules are tiers, each a `shrink` table {category: all | [animations]}, with an optional `per_character` override of the same shape. Category meaning (ARTTIER section 2, extended from the name table at 0xe00c0 and measurement): 0 stand/walk, 1 jump, 2 crouch, 3 land/stand up, 4 dash, 5 block, 6 turn, 7 push block, 8-13 stand/crouch/jump punches and kicks, 14 hit reaction, 15 misc reaction, 16 throw, 17 knockdown, 18 get up, 19 intro, 20 win, 21 taunt (animations 2, 4, 5) and tag-in (0, 1, 3), 22 special, 23 hyper, 24 effect object, 25 tag out, 26+ misc (demo, etc, twin, fly; 0.1 percent of natural play).

| Tier | Shrunk at 75 x 75 |
| --- | --- |
| T0 all full | nothing |
| T1 | 23 hypers |
| T2 | 23, 24 |
| **T3 mixed (owner rule)** | 22, 23, 24, 26 to 31 |
| T4 mixed + intro, win, taunt | T3 + 19, 20, 21 animations 2, 4, 5 |
| T5 all 75 (fallback) | every block the animation lists name |

Everyday = categories 0 to 18, 21 (tag-in), 25. Scales are tunable: `--scale` for the tier's blocks and `--rest` for every other block (a second scale id in the file). The default tables are identical for all 15 fighters; the override slot exists but no fighter needs one yet (the per-category exclusive art is the same story for all).

## 3. Fighter art pages per tier (HOST, real MVT2 encoder, 4 KB pages; T0 reproduces the shipped THnn sizes exactly)

Includes the block table (6 B a block; dense virtual codes, no tile sharing between shrunk blocks, which measured smaller than a deduplicated table: Venom T5 133 against 138 pages).

| Fighter | all full | T1 | T2 | T3 mixed | T4 +intro/win/taunt | T5 all 75 |
| --- | --- | --- | --- | --- | --- | --- |
| War Machine | 155 | 155 | 148 | 146 | 143 | 110 |
| Captain America | 155 | 155 | 151 | 145 | 142 | 115 |
| Hulk | 192 | 191 | 184 | 179 | 178 | 138 |
| Wolverine | 157 | 156 | 155 | 149 | 148 | 114 |
| Gambit | 153 | 152 | 149 | 143 | 141 | 114 |
| Venom | 186 | 186 | 179 | 175 | 172 | 135 |
| Spider-Man | 140 | 140 | 133 | 131 | 130 | 104 |
| Ryu | 108 | 108 | 102 | 98 | 98 | 79 |
| Captain Commando | 154 | 150 | 148 | 144 | 142 | 114 |
| Chun-Li | 88 | 88 | 86 | 85 | 84 | 68 |
| Jin | 147 | 141 | 136 | 134 | 132 | 106 |
| Zangief | 132 | 132 | 133 | 130 | 129 | 96 |
| Strider | 135 | 135 | 129 | 124 | 124 | 98 |
| Morrigan | 129 | 126 | 126 | 123 | 120 | 96 |
| Mega Man | 91 | 89 | 86 | 82 | 81 | 70 |
| **Worst four** (Venom, Cap Am, Gambit, War Machine) | 649 | 648 | 627 | 609 | 598 | 474 |
| **Typical four** (Jin, Cap Commando, Hulk, Spider-Man) | 633 | 622 | 601 | 588 | 582 | 462 |

Per fighter, the file also keeps the tiles no animation list names (Venom 872, Captain America 1,012: projectiles, props, other object scripts) at full sharpness in every tier. Shrinking them needs the sprite path to name their blocks (open item 2).

## 4. Whole match fit (MODELLED: FIT-TRUTH's stack, fighter rows replaced by the real encoder)

Fixed rows 560 pages carried from FIT-TRUTH (ROM core 215, code 170, common art MVT2 fight set 91, stage 53, partners 31 ESTIMATE). Compact index: 2.4 B a slot of the new files' index slots (worst T0: 33 pages). Gating of intro, win and hyper groups: FIT-TRUTH's -33 worst / -12 typical, scaled by how much of those groups the tier shrinks (a shrunk hyper group is smaller, so gating saves less: T1 is 6 pages worse than T0 for that reason). Totals (T0 reproduces FIT-TRUTH's 1,143):

| Rule | Worst | Typical | Fits 1,024 | Reaches 922 |
| --- | --- | --- | --- | --- |
| all full | 1,143 | 1,148 | no | no |
| T3 mixed 75 (owner rule) | 1,111 | 1,106 | no | no |
| T4 mixed + intro/win/taunt 75 | 1,104 | 1,102 | no | no |
| T3 rare at 50 | 1,062 | 1,058 | no | no |
| T4 rare at 50 | 1,047 | 1,046 | no | no |
| **T5 all 75 (fallback)** | **983** | **986** | **yes, 4 % spare** | no (61 short) |
| T4 rare 50, everyday 85 / 80 | 987 / 960 | 984 / 961 | yes | no |
| T4 rare 50, everyday 75 | 926 | 930 | yes | 4 short |
| T3 rare 50, everyday 72 | 924 | 928 | yes | 2 short |
| **T4 rare 50, everyday 72** | **919** | **924** | yes | **yes (worst); typical 2 short** |
| T4 rare 50, everyday 70 | 903 | 907 | yes | yes |
| all 2/3 | 923 | 928 | yes | 1 short |

Other levers on top (not in the table): 112 frame ROM cache -16 (permatch lane's number to confirm), partners (31 pages) at 75: about -10 (ESTIMATE), tile-granular storage of the shrunk art (block padding: a 2 tile block at 75 still needs 2 tiles; sprite widths are multiples of 8 so a packed texture per frame could drop about 10 more pages: not measured). Fitting 922 with everyday at 75 needs about 4 of those.

## 5. Time share (MEASURED runs of at_tap.lua, MODELLED classification)

Method: `mixed_logs.py` rebuilds per frame state from the at_tap S and G lines (game mode 8, on-point structs from the G pointers; frame pointer, category, animation). Runs replayed: natural = 1P ladder to the boss (127,000 frames, bot on P1, CPU opponents), 1P match win, 2P versus, attract; lab = the 4 final routes (every move once, idle opponent; upper bound for the rare categories per fighter, wrong for everyday). Pair routes and hidden-code routes are select-screen fights and were left out. Bot play uses specials and hypers far more than a person (bot natural: specials 15.3 percent, hypers 9.8 percent of on-point frames; hit reactions 19 percent).

Shrunk categories on screen (fraction of on-point fighter frames whose category the tier shrinks, so frames whose art may be partly shared and still drawn full):

| Fighter | T3 natural | T3 lab | T4 natural | T4 lab |
| --- | --- | --- | --- | --- |
| Venom | 3.7 % | 18.3 % | 8.6 % | 28.8 % |
| Captain America | 23.3 % | 27.2 % | 31.3 % | 29.5 % |
| Gambit | 18.3 % | 14.9 % | 21.2 % | 22.7 % |
| War Machine | 16.5 % | 24.8 % | 20.9 % | 26.2 % |
| Jin | 6.6 % | 22.0 % | 9.0 % | 29.7 % |
| Captain Commando | 18.2 % | 5.1 % | 26.0 % | 12.6 % |
| Hulk | 18.4 % | 21.2 % | 21.7 % | 23.9 % |
| Spider-Man | 27.4 % | 37.3 % | 38.5 % | 37.3 % |
| All fighters, pooled | 25.6 % | 11.3 % | 29.5 % | 15.4 % |

Drawn shrunk (`mixed_share.py`, the frame's blocks): under T3 natural pooled 8.7 percent of frames are drawn with every block shrunk, 10.0 percent with some blocks shrunk, and 25.7 percent of the tile area is shrunk (Mega Man 53.7, Ryu 28.1: their special art is large); per fighter area share T3 natural: Venom 2.7, Captain America 16.5, Gambit 12.6, War Machine 13.1, Jin 0.9, Captain Commando 12.4, Hulk 8.9, Spider-Man 10.7. T4 natural pooled 28.1 percent. Full per-fighter files in `mixed_results`. Caveats: the natural runs cover the fighters the bot and the AI picked (Venom 6,596 frames, Hulk 2,070, Spider-Man 1,491: thin); effect objects (category 24: projectiles, beams) are not fighter structs and are not counted.

## 6. File format: MVT3 (per tile scale flags) and what the sprite path must do

`mixed_build.py` writes `MXnn.BIN`, magic `MVT3`, and `--check` re-reads each file with a host reference reader (Huffman, hrd decode, block table) and compares every tile and every block with the plan: 7 fighters at T3, Venom and Hulk at T4 graded and Venom at T5, all OK. Built sizes agree with the model to the sector (Venom T3 174 pages).

Layout (big endian): MVT2 header, then 48 `btab_off`, 52 `nblocks`, 56 `vtop`, 60 flags (bit 0: index bit 31 is the scale flag). Index entry: 0xFFFFFFFF blank; else `flag << 31 | bit offset << 8 | blob length` (stream under 1 MB, asserted: the biggest file is 0.77 MB). **Flag 1 = the tile belongs to a shrunk block texture**; its code is a virtual code at or above `vtop` (a multiple of 16 above every real code). After the code tables: 16 B scale table (4 x u16 sx, u16 sy in 1/256), then `nblocks` entries of 6 B sorted by key: `u32 key = code << 12 | (nx - 1) << 8 | (ny - 1) << 4 | scale id` and `u16 first virtual slot - vtop`. The block code is the CPS tile code with the bank (as the frame record gives it).

Sprite path rules (the later Saturn lane):
1. For each block of a frame (code, nx, ny from the frame record): binary search the key (11 to 12 steps for the 4,000 block files). Not found: draw as today. Cache the answer in the ROM frame cache entry (a frame is shrunk or not for the whole game).
2. Found: stored width w = round(16 nx sx), tile columns mx = ceil(w / 16), rows my likewise. The stored tiles are `vtop + slot + ty * mx + tx`, fetched through the normal tile path (they are ordinary 128 B tiles; the tile cache sees mx x my tiles, not nx x ny).
3. Draw one VDP1 scaled sprite per stored tile (16 x 16 texture). Destination edges along x: `round(16 i / sx)` to `round(16 (i + 1) / sx)` measured from the block's near edge, clipped to the block's 16 nx; the same along y. For sx = 0.75 that is 21 or 22 pixels, for 0.5 exactly 32. Texels are nearest neighbour (VDP1 scaled sprites are); the texture is index data with the block's CRAM bank, so colours are the original pens (the resample is in the index domain).
4. Pad texels of the last column and row are transparent (pen 0), so the quad may run past the block edge harmlessly.
5. Flip: the texture is stored unflipped. For a horizontal flip measure the quads from the block's far edge (tile i covers `R - e1` to `R - e0` with R = 16 nx and e0, e1 the edges above) and set the sprite's horizontal flip; the same for vertical. Position of the block origin is unchanged (frame record x, y plus the engine's flip arithmetic).
6. Draw order: unchanged (a block is one item in the list); tile quads of one block are adjacent.
Cost: stored tiles are about 0.56 of the full tiles at 75 (fewer quads), the extra work is the table lookup, once per frame record.
Host reference of the draw: `mixed_look.py` (`axis_map`, `draw_block`), the stills use it.

## 7. Look stills (owner's eyes only, never committed; folder `look` in the lane evidence)

MAME captures: everyday poses from the fit lane (Venom high kick, Hulk punch, Captain America kick), specials from new captures of the hunt routes (Venom special 10935, Hulk special 55287, Captain America special 60540). Columns: original, mixed T3 (owner rule), all 75 (fallback), everyday 75 plus rare 50 (fits 922). Where the original cannot show an object (other fighters, effects drawn over) the object render differs from the still: render match against the still on the fighter's own pixels is 0.98 to 1.0 for everyday poses, 0.91 (Venom special), 0.76 (Hulk), 0.61 (Captain America; sparks and the shield effect are drawn over the fighter). Hypers were captured too (Venom, Hulk, Captain America) but dropped: the object render does not reproduce the still (super freeze palette and layout, match 0.19 to 0.76), so they would mislead.
What the stills show (looked at all crops and the contact sheet):
- Venom high kick: T3 column is indistinguishable from the original (only 3 blocks shrunk; the kick is everyday art). All 75: outlines on the tail and the mouth stair step, the white highlight bands on the chest turn blocky, the green slime on the face breaks into dots. Everyday 75 plus 50 looks like all 75 here (everyday art decides).
- Venom special: T3 shows a slightly softer white chest band and tongue on 6 blocks only; the all 75 column shows blocky muscle shading and chunky hand fingers; the 50 column is at the edge, the head and tongue become rough blobs.
- Hulk punch: T3 identical to the original (0 shrunk blocks). All 75: pixel columns doubled on fists and the face highlight, belt and face lose detail, the shadow shading is blotchy but silhouette and colours are right.
- Hulk special (arms up): T3 identical (0 shrunk blocks: its art is shared). All 75: face smeared, fingers merge, belt buckle square. The 50 percent column is clearly chunky: fine face and finger detail is gone, still readable at game size (the crop is 3x).
- Captain America kick: T3 shrinks 3 blocks only (the shield rim), no visible change. All 75: the star on the shield and the stripes on the shorts blur, boot edge stair steps.
- Captain America special (shield throw): T3 and 75 columns are close to the original; at 50 the body turns to large blocks but the shield and silhouette stay recognisable.
Contact sheet: `look/contact.png` (6 rows, 4 columns, 1536 x 1344); per pose 2x PNGs `<fighter>_<pose>_v0..v3.png` and 3x crops `crops_<fighter>_<pose>.png`.

## 8. Proved against inferred, open items

PROVED (HOST/MEASURED): page numbers (real encoder; T0 equals shipped sizes), tile and block round trip of the MVT3 files, zero tile overlap between shrunk and full blocks, twice-stored cost, frame state series from MAME runs.
INFERRED/MODELLED: whole-match totals (FIT-TRUTH fixed rows, gating scaled by a measured ratio 0.66, compact index), time share for human play (bot runs), the category meaning of 4 to 7, 15, 16, 26 to 31 (by name table and play, not documented), VDP1 quad rounding (host reference, not run on Yaba or console).
OPEN: (1) the sprite path and loader change for MVT3 (a later Saturn lane, with the MVT2 loader hook of ARTZ item 1); (2) the 872 to 1,012 unreferenced tiles per file stay full (naming their blocks would save about 12 pages worst); (3) tile-granular texture packing (about -10 pages); (4) hypers could not be shown in stills (render limit); (5) partners at 75 not built; (6) per-character tuning table is empty (a rule for cheap hits: a special everyone plays a lot, for example, could stay full only where it shares art, which it already does); (7) a human play time share (the natural runs are bot driven).

## 9. Tools (all `tools/gfx`, new)
`mixed_rules.json` rule tiers; `mixed_plan.py` block level split, shrunk images, real MVT2 size; `mixed_table.py` per fighter pages; `mixed_fit.py` whole match totals and the scale sweep (`CONFIGS`); `mixed_logs.py`, `mixed_share.py` time share; `mixed_build.py` MVT3 writer and `--check` reader; `mixed_look.py` stills. Env as `fit_scale.py` plus `FIT_ALLAN` (fit lane `allan.pkl`), `AW_ARTCENSUS`, `STG_GFX` for the stills. Run order: `mixed_table.py`, `mixed_fit.py OUT`, `at_tap.lua` runs, `mixed_share.py`, `mixed_build.py --check`, `mixed_look.py`.

## 10. Follow-up: ART75 (2026-11-16)
Owner decision 11-16: all fighter art at 75 x 75 (T5). The complete T5 set, the levers of open items 2 and 3 measured (naming blocks -8.0, tile-granular trimming about -6 unbuilt, partners not shown), a smaller index and block table (MVT4), a pixel coder (MVT5), the final fit (952 / 906 / 862 worst) and the loader brief are in docs/notes/ART75.md.
