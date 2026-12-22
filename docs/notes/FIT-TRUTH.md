# FIT-TRUTH: are the "walk only" tiles real, and what does the worst match cost?

Lane `fit`, 2026-11-16, branch `lane/fit-20261116` (worktree the lane worktree, the old `fit` folder holds the previous lane). Analysis only, no console run, no Yaba. Labels: HOST (computed from dumps, no emulator), MEASURED (MAME 0.289 run), MODELLED (arithmetic), ESTIMATE (carried or assumed).
Evidence is outside git in the lane work folder (`ft` force runs, `nat` natural runs, `cap` captures, `look` stills). The stills are the owner's eyes only and are never committed.

## 1. Verdict

1. **The walk does not over-reach (MEASURED).** A new force-play run starts every animation of 15 characters through the engine's own list player and checks the sprite builder drew every tile of every frame: 0 incomplete frames in about 150,000 frame shows. 99 to 100 percent of each character's walk tiles were drawn (section 2). Walk-only tiles are real art.
2. **Corrected count.** ARTZ's "seen drawn" used every key of `sets.json`, which includes the `:reg` (whole region) sets, so it counted tiles as seen when they only sit in another region (HOST). With the true observed sets plus 45 natural runs (section 3) most "walk only" tiles are now seen in natural play.
3. **Unknown tiles are small.** Tiles with no run evidence at all (never drawn naturally or forced) cost 0.3 to 47 KB a character in MVT2 form; the worst-match four total 8 KB. Dropping them saves nothing that matters.
4. **Full sharpness does not fit the worst match** even with every lever measured here (section 5). The smallest change that fits the 1,024 page cart with spare is fighter art stored at 75 percent x 75 percent (block mode, measured), on top of split B, MVT2 on the common art and a compact index. It reaches about 941 pages: 8 percent spare, 19 pages short of the 10 percent target.

## 2. Walk only tiles (goal 1)

Method. (a) `fit_anim.py` lists every animation list of a character with its frames and tiles. (b) `fit_force.lua` runs MAME to the live fight (timer ticking), then per animation pokes the state the start routine 0x135be writes (+0x60, +0x61, +0x68, +0x34, +0x38, tick 1), holds each list entry 4 frames and logs the cursor, the frame pointer and the object-list tiles. `an2.py` style check: the frame's expected tiles must all be in the object list 3 frames later. Partners are tagged in first. Six matches cover the 15 fighters (4 old teams plus 2 new menu routes). The fight ended on some lists; the driver restarted after each (skipped lists are lists whose frames do not parse, see below). (c) 45 natural runs replayed with `at_tap.lua` (25 goldens, 4 teams x final/hunt/ko/ko_t/timeover, 6 new `fit_plan.py` "moves" routes with every normal, throw, taunt and assist, hunts for the 2 new teams). (d) `fit_sel.py` scans the 68000 sweep for the 2,474 call sites of the start routines: 2,187 pass constant (category, animation), 257 constant category only, 30 neither.

Force-play result (MEASURED): frames shown of frames in the lists / walk tiles drawn: Venom 675/680, 14,534/14,547; Hulk 511/513, 16,632/16,708; Gambit 591/602, 13,735/13,919; Wolverine 462/480, 12,241/12,686 (incl. 262 tiles of rejected lists); Jin 915/922; Ryu, Chun-Li, Zangief, Strider, Mega Man 100 percent; others 99 percent or more. Non-full frames: 0.
Proved NOT art (MEASURED, weak): lists the walk rejects (Wolverine 5, Venom 28 lists, category 24 object scripts) carry frame pointers like 4 or 0x60035; forcing them ends the fight or draws nothing. Tiles only they reach: Wolverine 262, Venom 5. They are not in the files (ARTZ already skips them).

Per character, tiles of the shipped file set (region + walk), MVT2 KB of the stream (HOST, additive per tile bits from the same encode):

| Character | File tiles | Natural N | Forced only Z | Unknown U | N+Z (real) | Full file KB | Real only KB | U stream KB | Rejected-list tiles |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| War Machine | 12,575 | 11,390 | 1,064 | 121 | 12,454 | 618 | 614 | 5.1 | 0 |
| Captain America | 14,350 | 12,322 | 2,009 | 19 | 14,331 | 618 | 618 | 0.7 | 0 |
| Hulk | 17,776 | 13,506 | 3,215 | 1,055 | 16,721 | 766 | 714 | 46.9 | 0 |
| Wolverine | 12,784 | 11,104 | 1,452 | 228 | 12,556 | 626 | 614 | 11.6 | 262 |
| Gambit | 14,335 | 13,036 | 1,252 | 47 | 14,288 | 612 | 610 | 2.0 | 0 |
| Venom | 15,414 | 14,685 | 723 | 6 | 15,408 | 744 | 744 | 0.3 | 5 |
| Spider-Man | 11,199 | 9,007 | 1,322 | 870 | 10,329 | 560 | 514 | 41.0 | 0 |
| Ryu | 9,049 | 6,003 | 3,027 | 19 | 9,030 | 430 | 430 | 1.0 | 0 |
| Captain Commando | 14,418 | 13,221 | 649 | 548 | 13,870 | 614 | 592 | 19.3 | 0 |
| Chun-Li | 7,268 | 5,663 | 1,567 | 38 | 7,230 | 350 | 348 | 1.8 | 0 |
| Jin | 12,989 | 11,349 | 1,599 | 41 | 12,948 | 588 | 586 | 1.7 | 0 |
| Zangief | 11,316 | 10,067 | 1,108 | 141 | 11,175 | 528 | 522 | 6.3 | 0 |
| Strider | 11,322 | 9,022 | 2,207 | 93 | 11,229 | 538 | 534 | 4.0 | 0 |
| Morrigan | 10,936 | 8,294 | 2,336 | 306 | 10,630 | 514 | 498 | 16.6 | 0 |
| Mega Man | 8,707 | 7,760 | 757 | 190 | 8,517 | 364 | 356 | 6.4 | 0 |

N = in the true observed sets, drawn by any object in a natural run, or in a frame the character's struct showed. Z = drawn completely by the player in force play but in no natural run. U = no run evidence; 98 percent of U is referenced by a structurally valid frame record outside the animation trees (projectiles, props: HOST scan tier), the rest (Hulk 66, Spider-Man 62, Captain Commando 26, others under 6) by none. "Real only" is an exact MVT2 re-encode of N+Z. The "walk only" tiles of ARTZ item 4 (extras beyond the old region): Hulk 7,536 = 5,181 N + 2,305 Z + 50 U; Wolverine 6,640 = 5,504 N + 1,136 Z; Captain Commando 6,226 = 5,905 N + 321 Z; Morrigan 3,768 = 2,389 N + 1,379 Z; Jin 5,821 = 4,953 N + 868 Z (all HOST/MEASURED sums, none unknown except Hulk's 50).
Selection: most Z tiles come from animations asked with constant pairs by 68000 code ("Z-pair"); tiles that only animations no call site asks for draw (Z-none) are Hulk 115, Venom 24, Spider-Man 27, Ryu 34, Jin 19, Morrigan 16, others under 12, under 5 KB each. Table-driven selection is not visible to the scan, so those stay in. Forced play proves the art and format, not that the game selects it.
Rebuilt sizes: real only column above (exact); worst four 614, 618, 610, 744 KB; typical (Jin, CC, Hulk, Spider) 586, 592, 714, 514 KB. Saving against the complete files: 4 KB over the worst four, about 98 KB typical (Hulk and Spider-Man). Verdict: keep the complete files for the worst fighters; Hulk and Spider-Man could drop U (about 12 pages together) but they are not worst-case.

## 3. Fit table (goal 2), 4 KB cart pages

Fixed rows are MEASURED from the permatch Saturn build logs (`build_rd3.log` split k3, `build_rb1.log` split B): cart 1,024 = ROM core 85 + frame cache 130 + code (k3: cart code 205 + overlay window 28; B: cart code 50 + window 120) + common art 192 + pool (k3 384, B 447). The pool holds stage store 53 plus characters. Fighters: MVT2 complete files, HOST (Venom 186, Captain America 155, Gambit 153, War Machine 155 = 649; Jin 147, Captain Commando 154, Hulk 192, Spider-Man 140 = 633). Partners 31 is an ESTIMATE (ARTWALK average; a per-file dictionary would eat the MVT2 gain). Common art MVT2 is HOST measured on the resident set: all 12,867 tiles 137 pages (hrd 184), the 8,573 fight tiles 91 pages (hrd 121).

| Row | k3 worst | k3 typical | B worst | B typical |
| --- | --- | --- | --- | --- |
| ROM core + frame cache | 215 | 215 | 215 | 215 |
| Code (cart + window) | 233 | 233 | 170 | 170 |
| Common art as built (hrd, 192) | 192 | 192 | 192 | 192 |
| Stage store | 53 | 53 | 53 | 53 |
| Partners (ESTIMATE) | 31 | 31 | 31 | 31 |
| Fighters, complete MVT2 | 649 | 633 | 649 | 633 |
| **Total, full sharpness** | **1,373** | **1,357** | **1,310** | **1,294** |
| Common art MVT2, all resident (-55) | 1,318 | 1,302 | 1,255 | 1,239 |
| Common art MVT2, fight set only (-101; title, select, VS loaded at their modes, not built) | 1,272 | 1,256 | **1,209** | 1,193 |
| Short of 922 / of 1,024 (B, fight set) | | | 287 / 185 | 271 / 169 |

Further levers, same base (B, fight set): compact index at about 1.6 B a tile instead of 4 B (MODELLED, decoder change, 56,716 slots worst = -33 pages; typical -33); time gated intro, win, hyper groups (ARTTIER ESTIMATE, not recomputed: -33 worst, -12 typical): 1,209 -> 1,143 worst. Full sharpness stays 221 over 922 and 119 over 1,024.

## 4. Shrinking fighter art (goal 3)

`fit_scale.py`, block mode: every unique block (code, nx, ny) of the fighter's frames is resampled alone (index domain, largest covered area per pen, transparent under half), cut into 16x16 tiles from its corner, identical tiles shared, the whole file set (blocks plus remaining region tiles) sized with the real MVT2 encoder (`fit_mvt2.py`, reproduces the shipped TH sizes: model baseline equals real pages for all 8). Frame-recut mode (composite each frame, resample, recut on a grid) loses block sharing: Hulk baseline 208 pages against 177, Venom 244.5 against 175.5, and 92 percent width makes it bigger; block mode is the better bound and is what the stills show. Pages, complete file x measured ratio (HOST, encoder run on the resampled tiles):

| Fighter | Full | 92% wide | 75% wide | 92% x 92% | 75% x 75% |
| --- | --- | --- | --- | --- | --- |
| Venom | 186 | 182 | 156 | 169 | 124 |
| Captain America | 155 | 152 | 132 | 141 | 105 |
| Gambit | 153 | 149 | 132 | 139 | 104 |
| War Machine | 155 | 150 | 131 | 139 | 103 |
| **Worst four** | **649** | **633** | **551** | **588** | **436** |
| Jin | 147 | 143 | 125 | 132 | 98 |
| Captain Commando | 154 | 150 | 132 | 139 | 105 |
| Hulk | 192 | 188 | 161 | 173 | 127 |
| Spider-Man | 140 | 136 | 118 | 127 | 92 |
| **Typical four** | **633** | **617** | **536** | **571** | **422** |
Ratios: 0.97, 0.85, 0.91, 0.67 of the complete file. Width alone buys little because one tile wide blocks cannot be stored narrower than 16 (VDP1 texture widths are multiples of 8); 92 percent width saves 2.5 percent.

Look stills (MAME fight frames, fighter objects only, stored scale then nearest neighbour stretch back over the real background; renderer checked against the still: Venom, Captain America kick, Hulk punch 98 to 100 percent pixel match, the two idle poses of Captain America and Hulk about 52 percent on pixel match although the crops look the same, shadows and tag overlays are the likely cause). Files in the lane work folder `look`: `contact.png` (6 rows of poses, 4 columns original, 92% wide, 75% wide, 75% x 75%, 1536x1344), per pose 2x PNGs `<fighter>_<pose>_<scale>.png` and `crops_<fighter>_<pose>.png` (3x crop of the four scales). Looked at: the contact sheet, all six crop sheets, and 2x frames by sampling. What they show: 92 percent wide is hard to tell from the original (slight stair steps on thin outlines, e.g. Captain America's shield rim). 75 percent wide shows coarser horizontal edges and doubled pixel columns on arms and leg outlines; shading ramps on Venom and Hulk muscle turn blotchy. 75 x 75 shows chunky blocks, lost fine detail (Captain America's shield star, Venom's tongue and teeth, Hulk's face and fists, speckled shading) but silhouettes and colours stay recognisable at game size.

## 5. Recommendation (goal 4)

Full sharpness cannot fit the worst match at 10 percent spare or at all: the best measured stack (split B, common art MVT2 fight set, compact index, gating) is 1,143 pages. The smallest change that fits the cart: store fighter art at 75 percent x 75 percent (-213 pages worst, block mode) on that stack: about 1,143 - 213 + index/gating overlap ~ **941 pages** (MODELLED sum of measured parts; 82 percent of the cart, 8 percent spare), 19 over the 922 target. The owner decides sharpness from `contact.png`. To close the last 19 pages without more softening: a 112 frame ROM cache (-16, permatch lane's number to confirm) or one narrower fighter set. 75 percent wide alone (-98) is not enough (1,045 on the same stack). Typical match lands near 930.
Needed first for any of this: the loader hook for MVT2 files (ARTZ open item 1), the stored-scale sprite path (VDP1 draws each block as a scaled quad), the title/select/VS loaded per mode, and split B's window proof in Yaba.

## 6. Proved against inferred, open items

PROVED: every walked frame is drawn completely by the real player in force play (MEASURED); true observed vs `:reg` correction (HOST); build log page splits (MEASURED); MVT2 sizes (HOST, encoder equals shipped sizes); block mode ratios (HOST).
INFERRED: game selects Z tiles (static scan only); Z-none tiles are dead; partners 31; time gating and index compaction pages; the 941 sum; look stills use the renderer's own offset (-64,-16) and block scaling, not a Saturn run.
OPEN: scan-tier frames (projectiles) were not force played; hidden/alternate indices not covered; table-driven selection; the two idle poses' low pixel match; a partner per file measurement; run of the stored-scale draw on Yaba.

## 7. Tools (new, `tools/gfx`)
`fit_anim.py` animation tile sets; `fit_force.lua` force-play MAME script; `fit_cap.lua` at_tap plus captures; `fit_plan.py` moves route; `fit_sel.py` call-site scan; `fit_truth.py` classes and sizes; `fit_mvt2.py` MVT2 sizer; `fit_frame.py` frame composite; `fit_scale.py` block and frame shrink; `fit_look.py`, `fit_look_run.py` stills. Evidence drivers (`runforce.sh`, `runmatch.py`, `natrun.sh`, `an*.py`) stay in the work folder.
