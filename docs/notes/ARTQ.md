# ARTQ: fighter art closer to the arcade at the same or smaller size

Lane `artq`, 2026-11-16, branch `lane/artq-20261116`. Tools and docs only (`tools/gfx/artq_*.py`, `tools/gfx/artq_results`). Labels: HOST (real encoders on the real CH tiles), MEASURED (MAME captures), MODELLED (arithmetic or cycle model). No console or Yaba run. Look images are the owner's eyes only and are not in git.

## 1. Verdict

1. **Full size, lossless, with the art75 levers (MVT4 index, MVT5 pixel coder) is the first thing to ship, and it fits (HOST sizes, MODELLED fixed rows).** Worst four fighters 615.5 pages (MVT4), 560 (MVT5 left), 507 (MVT5 la); the coordinator's 480 guess was low by 27. Whole match worst: MVT4 1,136, left 1,071, **la 1,008 (16 pages under 1,024 with the 33 page gating; 1,041 without gating, which does not fit)**. Typical 1,013 (la). Round trip of every tile checked (0 failures, 24 files).
2. **Near-lossless on top (method A, full size) is the way back toward 922.** With MVT5 la: 3 px / outline exact 953 worst (SSIM 0.973), 4 px 925.6 (SSIM 0.961, 3.6 over 922, under with the ROM frame cache of -16), 4 px wide colour 900. All keep the silhouette exact.
3. **At the same size, near-lossless full size beats plain 75 on every measure** (section 3): the plain 75 fighter art pages are about the same as A at 3 to 4 px, but SSIM 0.867 against 0.96 to 0.97, silhouette mismatch 42 percent against 0.
4. **VDP1 aware shrink (method B) helps a shrink a lot but loses to A.** Selecting each stored texel for the pixels the hardware repeats cuts outline mismatch from 43 to 7 percent and lifts SSIM 0.867 to 0.912 at the same scale, costing +3 pages per fighter. Per block phase gives nothing (0.0 to 0.5 page). Shrink plus near-lossless (C) is dominated by A at equal pages.
5. **The price of ending up near 922 is decode time** (MODELLED): the nibble coder costs about 4,250 cycles a tile at dictionary 256 (MVT4 about 2,100). A dictionary of 1,024 saves 540 cycles for 0.5 page (Venom); 4,096 saves 1,140 for 3.5 pages and 16 KB of RAM. Near-lossless lowers raw halves, so A at 3 to 4 px runs at 2,650 to 3,300 cycles with the same files.

## 2. Table (worst four = Venom, Captain America, Gambit, War Machine; typical four = Jin, Captain Commando, Hulk, Spider-Man)

Fighter art pages are 4 KB cart pages of the real writer (art75_build.build, or the mixed lane MVT2 sizing for the shrink rows marked MVT2). Whole match = FIT-TRUTH fixed rows scaled per format exactly as art75_fit.py, gating -33 / -12 for full size (MODELLED). Error measures are pooled over 60 sampled frames per fighter (worst four mean): mismatch = pen mismatch over opaque pixels, outline = dark outline pixels changed, SSIM on RGB after palette lookup (HOST, palettes from MAME captures).

| Method | Worst art pages | Typical art pages | Match worst / typical (gated) | Mismatch | Outline mismatch | SSIM | Decode, MODELLED cycles a tile |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Full lossless MVT4** | 615.5 | 600.0 | 1,136 / 1,142 (no fit) | 0 | 0 | 1.000 | 2,111 |
| **Full lossless MVT5 left** | 560.0 | 544.0 | 1,071 / 1,076 (no fit) | 0 | 0 | 1.000 | 4,253 |
| **Full lossless MVT5 la** | 507.0 | 491.0 | **1,008 / 1,013 (fits 1,024)** | 0 | 0 | 1.000 | 4,253 |
| A MVT5 la, 2 px, colour 100 | 472.5 | 454.0 | 973 / 976 | 7.1 % | 4.3 % | 0.988 | 3,665 |
| A MVT5 la, 3 px, colour 150, outline and dark exact | 452.5 | 433.0 | 953 / 955 | 12.1 % | 0.0 % | 0.973 | 3,323 |
| A MVT5 la, 3 px, colour 150 | 438.5 | 424.0 | 939 / 946 | 13.7 % | 13.2 % | 0.968 | 3,158 |
| A MVT5 la, 4 px, colour 150 | 425.0 | 411.0 | **926 / 933** (3.6 over 922) | 17.5 % | 16.1 % | 0.961 | 3,007 |
| A MVT5 la, 4 px, colour 250 | 399.0 | 390.0 | 900 / 912 (reaches 922) | 21.4 % | 22.3 % | 0.933 | 2,647 |
| A MVT4, 3 px, colour 150 | 464.5 | 448.0 | 985 / 990 | 13.7 % | 13.2 % | 0.968 | 1,621 |
| A MVT4, 4 px, colour 150 | 447.5 | 429.5 | 968 / 971 | 17.5 % | 16.1 % | 0.961 | 1,570 |
| Plain 75 (area vote), mixed lane MVT2 sizing | 471.2 | 459.9 | 983 / 986 (mixed lane) | 28.0 % | 43.5 % | 0.867 | n/a (MVT2 about 2,050) |
| Plain 75, art75 MVT5 la (art75 numbers) | 350.0 | 338.5 | 862 / 864 | 28.0 % | 43.5 % | 0.867 | about 3,350 (art75 model) |
| B selected 75 (VDP1 aware), MVT2 sizing | 481.2 | 465.0 | about 993 (MODELLED +10) | 18.8 % | 6.8 % | 0.912 | as plain |
| B selected 85, MVT2 sizing | 563.2 | | | 12.7 % | about 4.5 % | 0.941 | as plain |
| C 85 selected + A 4 px, MVT2 sizing | 438.7 | | | 26.4 % | about 18 % | 0.910 | as plain |

Notes: plain 75 error numbers are measured against the arcade frame as drawn by the host reference of the VDP1 stretch (nearest from the `round(16 i / s)` edges); its pages for the MVT5 rows are art75's (name_extras, build) and were not rebuilt here. The B rows are MVT2 sizing (the mixed lane method), not rebuilt in MVT5; the art75 levers would take them down by about the same 25 percent as plain. Per fighter numbers: `tools/gfx/artq_results`. Decode numbers: symbol counts of the real writer's streams (header 8 + dictionary hit 2 + raw 8 nibbles or 4 bytes) at 36.6 cycles a symbol plus 60, the ARTZ.md method, calibrated on art75 (about 2,050 for MVT4); not run on an SH-2 model here. A separate check of the hrd tag decoder (no Huffman, TILE-CODEC) gives 330 against its measured-in-model 323.

## 3. Methods and what was measured

A. Near-lossless (`artq_lossy.py`). hrd half rows (8 pixels) may be replaced by a nearby dictionary entry or by the half above when: the silhouette is unchanged (opaque stays opaque), at most `emax` of 8 pixels change, each changed pixel moves at most `dmax` in palette RGB distance, and protected pixels are exact (silhouette edge on the whole block; with `dark` also dark outline pixels; `line` adds near white highlights). Dictionary by leader clustering over unique halves, 4,096 centres. Output is ordinary hrd/MVT tiles: the decoder, file format and tables are unchanged, so it is offline only (decode cost goes down, not up). Venom MVT2 sizing, 186 pages lossless: 2 px colour 100 sil 163 (SSIM about 0.99); 3 px 150 sil 140 (0.971); 4 px 150 sil 134.5 (0.963); 4 px any colour 117 (0.921). Protecting highlights (`line`) costs 8 to 19 pages for no visible gain and is dropped; protecting dark outlines (`dark`) costs 3 to 10 pages and keeps outline pixels exact (0.1 percent). Dictionary 8,192 is worse (the header grows 16 KB).
B. VDP1 aware shrink (`artq_shrink.py`). Each stored texel takes the pen with the least weighted palette distance over the destination pixels the hardware will repeat for it (exactly known from the edges), edge, dark and highlight pixels weighted 3, 3, 2. Venom 75: 134 pages plain, 137.5 selected, SSIM 0.859 to 0.910, silhouette mismatch 39 to 8 percent, outline 44 to 6.5 percent. Plain at 85 and 90 percent is poor (SSIM 0.79 to 0.82, the area vote does not respect repeated texels) while selected stays 0.94 to 0.96, but only the 90 percent and 85 percent sizes are 87 to 91 percent of full, not enough alone. Phase offsets (4 values per axis, a nibble per block) gave under 0.5 page and no error change: not recommended.
C. Combination (shrink then A on stored tiles): Venom 85 selected plus 4 px 122.5 pages, SSIM 0.910; A alone at 4 px colour 250 is 121.5 pages SSIM 0.933 at full size. C is dominated.
Format note for the shipped option: nothing new on disc. Full size uses the art75 MVT4/MVT5 file with no shrunk blocks (no block table, no scale flag); near-lossless is an encoder option in front of the writer (`artq_full.py --lossy emax,dmax,prot`).

## 4. Look (owner's eyes only; `look` in the lane evidence folder, never committed)

MAME frames: the fit lane's six (Venom idle and high kick, Captain America idle and kick, Hulk idle and punch) plus two specials (Venom tongue, Captain America shield throw). Panels: arcade; plain 75 (art75); full size near-lossless A (3 px, outline exact, 953 worst); near-lossless B (4 px, 926). Files `sheet_game_2x.png` (game size at 2x) and `sheet_zoom_4x.png` (4x crops), strips per pose. What I saw (Venom high kick, Hulk punch 4x, Captain America kick 2x): plain 75 shows stair steps on the tail and body edges, white chest highlights turn chunky, small details (slime, teeth) get blotchy; the silhouette is soft. Near-lossless A keeps every edge and outline crisp and the colours right; the loss is flat patches in smooth shading (Hulk muscle shading and Venom body flatten, horizontal 8 pixel streaks where a dictionary half stands in for a ramp), and a few orphan dark pixels on the thin tail tips. B is the same with larger patches and shows some blue and white mottling on dark areas. At game size (2x) A reads as arcade art with slightly flatter shading; plain 75 reads as stretched. Captain America kick at 2x: A and B are close to the arcade, the 75 panel visibly softer on the star shield. Hulk idle and Captain America idle: the object render matched the capture only 0.52 (other objects overlap); compare the zoom, not those match values. The honest verdict: A removes the pixel stair stepping of the 75 stretch but trades it for flattened shading; which the owner prefers is a look call.

## 5. Recommendation

1. Ship full size lossless MVT5 la (1,008 worst, 16 spare). This needs gating of the intro, win and hyper groups (MODELLED; without gating 1,041 does not fit) and the nibble decoder (about 4,250 cycles a tile at dictionary 256; 3,400 at 4,096 with 16 KB RAM). Decode time is not measured: this is the open risk.
2. If margin or 922 is wanted: add near-lossless 3 px, outline exact (953, 71 spare, SSIM 0.973), and if 922 itself is required 4 px (926; with the ROM frame cache -16 it is 910).
3. Keep plain 75 only as the fallback if the nibble decode cost fails on hardware (MVT4 at 75 is 952 with SSIM 0.867; MVT4 full plus A 4 px is 968 with SSIM 0.961 at 1,570 cycles a tile, a cheaper decode choice that fits 1,024 with 56 spare and looks closer than any 75).
4. Do not use phase choice or shrink plus lossy.

## 6. Not proven, open items

Cycle numbers are symbol counts, not an SH-2 run. Gating at full size (-33 / -12) is FIT-TRUTH's number, not rebuilt. Fixed rows scaled by art75's ratios. Palettes exist for 8 fighters (captures); others only through pen mismatch. The look drawing assumes the VDP1 nearest edge rule. Near-lossless was not checked on the other 7 fighters or partners; the encoder is generic. Hypers, effect objects and the specials of Gambit and War Machine are not in the look set (captured: Gambit 5463, War Machine 40315, not rendered).

## 7. Tools (`tools/gfx`, new)
`artq_lib.py` fighter loader, palettes, metrics (SSIM, outline, silhouette), cycle model; `artq_lossy.py` method A; `artq_shrink.py` methods B and C; `artq_eval.py` frame sample error; `artq_sweep.py` sweeps; `artq_full.py` full size files in the art75 formats with optional near-lossless and symbol counts; `artq_look.py`, `artq_look_run.py` look sheets; `artq_results/` number files. Env as `mixed_plan.py` plus `ARTQ_CAP` (captures), `FIT_CAP`, `STG_GFX`. Captures: `at_routes` hunt routes replayed with `fit_cap.lua` (`FC_CAPS` frames).
