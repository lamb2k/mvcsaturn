# FIT-ASSETS: can MvC's graphics and sound fit a Saturn?

Lane `fit`, 2026-11-15. Asset half of the phase 1 first gate. The code-size half comes later (lane `identity` owns phase 0).
Set `mvscur1`, MAME 0.289. Every number is labelled MAME (measured in a capture), MODELLED (computed from MAME
data with a stated model) or ASSUMED (general knowledge or a guess, not measured here). Hardware is UNRUN.

## Verdict (provisional): RISKY, not NO-GO

Assets can fit a 4 MB cart Saturn, but only with offline conversion and a compressed, streamed design. A naive port
(raw tiles resident, one sound set, 60 fps) does not fit.

| Area | Verdict | Why |
| --- | --- | --- |
| Per-frame sprite data | GO | At most 624 unique tiles (80 KB) in a frame; one second of play needs at most 3,307 (423 KB) |
| Character art residency | RISKY | Four heavy characters are 4.6 MB raw (MAME-observed), 6.5 MB if whole regions load; 1.7 MB with a lossless codec (MODELLED). Raw does not fit 4 MB, compressed does |
| VDP1 draw load | RISKY at 60 fps, GO at 30 | 898 solid tiles (230k px) worst frame; 429 objects (ASSUMED fill rate, see below) |
| Scroll layers | GO | 80 to 268 KB of cells per stage after offline dedupe, about 100 KB of maps |
| Palettes | GO, tight | At most 19 sprite palettes in a frame; scroll layers up to 89 banks; 128 banks of 16 colours exist |
| Sound | RISKY | 0.6 to 1.5 MB of QSound samples per fight at 24 kHz 8 bit; SCSP RAM is 512 KB |
| Disc | GO | Data is about 12 to 25 MB; the rest of an 80 minute CD-R is for CD audio |

What flips this to NO-GO: the 68000 code size (not measured here), a slow SH-2 tile decoder, or VDP1 fill below the
assumed rate at 60 fps.

## The 5 key numbers

1. Per frame (MAME, 58,109 fight frames, 42 runs): mean 343 / p99 596 / **max 898** solid 16x16 tiles; **max 624 unique**; max 429 objects.
2. Per character (MAME, observed over 42 runs): **3,118 (Chun-Li) to 10,672 (Venom) unique tiles**, 0.39 to 1.33 MB raw; 6,144 to 14,336 tiles if the whole ROM region loads.
3. Per match, worst four characters (MODELLED from MAME sets): **4.6 MB raw, 1.7 MB lossless-compressed**, against a 4 MB cart.
4. Stage scroll (MAME vram, MODELLED cells): **80 to 268 KB** per stage, three layers, against 512 KB VDP2 VRAM.
5. Sound (MAME QSound key-on log): **0.6 to 1.5 MB per fight** (median 0.92 MB), 5.9 MB of the 8 MB ROM touched across 27 runs.

## Method

Tier is MAME for every capture. Scripts are in `tools/fit/`, outputs in the lane work folder (not in git).

- `probe.lua` drives the pad (Lua input fields only) through coin, 1P start, two character picks, a Special Partner, mode and
  speed menus, then a seeded "mash" bot (walks, jumps, normals, quarter-circle and dragon-punch motions, doubled motions
  for supers, same-strength punch plus kick pairs for partner calls). It dumps the object RAM bank selected by the
  `$8040E0` write, the palette (when changed), scroll VRAM and the CPS-A registers.
- `dumpregions.lua` dumps the 32 MB graphics region and the 8 MB QSound region once; tile decode uses the kit's
  `cps2_tiles.payload` offsets (sprites at 0, scroll at `$800000`). Decode was checked by rendering a frame and a scroll layer.
- Object decode follows MAME's sprite renderer (16-wide tile rows, 2 high bits from the y word). Blank tiles (all pen 15) are dropped, so every count is "solid".
- Runs are deterministic: two runs of the same script gave identical QSound segment sets.
- 15 character runs (`b2`, one per selectable character as P1 point, 1,900 frames of mash), 15 earlier runs (`b1`), 12 stage runs (`sg`), 7 sound runs (`m_*`), 27 sound-logged runs (`q_*`).

DIAGNOSTIC staging (memory pokes, not pad input):
- The stage id byte `$FF4113` was poked 50 to 450 frames before the fight, to reach all 12 stages (values 0 to 11 each gave a different stage; the first attempt for id 7 missed and was redone with repeated pokes).
- Nothing else was poked. Health was not held. The CPU opponent is random per run, so every run also shows an opponent team.

Findings that shaped the method:
- P1 point character draws with palette 0 (effects 1, 2); P2 point with palette 3 (4, 5). Palette index tells the slot, not the character.
- The selectable grid is 3 x 5 (Chun-Li, Ryu, Zangief / Morrigan, Captain Commando, Mega Man / Strider, Spider-Man, Jin / Captain America, Venom, Hulk / Gambit, War Machine, Wolverine), clamped, no wrap. Special Partner is a 4 x 5 grid (20 partners). Confirmed from HUD names in stills.
- Each character's art is one contiguous block of the graphics ROM, so a code range identifies a character.

## 1. Graphics: characters (MAME observed, MODELLED regions and sizes)

One tile is 16x16 4 bpp = 128 B. "Observed" is the union over all 42 runs, in the character's ROM region, so it counts the character as P1, as opponent and as partner. "Region" is the ROM block (1,024-tile granularity, MODELLED boundaries from where the character was seen). zlib is level 6 over the tile bytes, a stand-in for a lossless codec (MODELLED, not a chosen format).

| Character | P1-run frames | P1-run tiles | Tiles per frame, mean / max | Observed tiles / KB / zlib KB | Region tiles / KB / zlib KB |
|---|---|---|---|---|---|
| Chun-Li | 1861 | 2153 | 21 / 36 | 3118 / 389 / 158 | 6144 / 768 / 308 |
| Ryu | 1848 | 2009 | 25 / 81 | 3525 / 440 / 186 | 6144 / 768 / 315 |
| Zangief | 1901 | 4776 | 50 / 122 | 8434 / 1054 / 417 | 11264 / 1408 / 559 |
| Morrigan | 1711 | 2911 | 35 / 125 | 4803 / 600 / 225 | 7168 / 896 / 340 |
| Captain Commando | 1861 | 3509 | 33 / 54 | 6166 / 770 / 314 | 8192 / 1024 / 414 |
| Mega Man | 598 | 1200 | 29 / 43 | 4620 / 577 / 208 | 6144 / 768 / 269 |
| Strider | 1244 | 4082 | 35 / 146 | 7545 / 943 / 371 | 11264 / 1408 / 542 |
| Spider-Man | 1213 | 3411 | 28 / 51 | 5006 / 625 / 265 | 10240 / 1280 / 539 |
| Jin | 1426 | 2486 | 50 / 130 | 5485 / 685 / 273 | 7168 / 896 / 366 |
| Captain America | 1462 | 5444 | 46 / 140 | 6954 / 869 / 322 | 14336 / 1792 / 654 |
| Venom | 1854 | 7390 | 65 / 258 | 10672 / 1334 / 538 | 14336 / 1792 / 708 |
| Hulk | 637 | 3977 | 55 / 94 | 5223 / 652 / 239 | 10240 / 1280 / 464 |
| Gambit | 1798 | 5588 | 42 / 104 | 9587 / 1198 / 405 | 14336 / 1792 / 615 |
| War Machine | 1797 | 5303 | 59 / 247 | 7344 / 918 / 382 | 12288 / 1536 / 611 |
| Wolverine | 247 | 1113 | 30 / 42 | 3705 / 463 / 197 | 6144 / 768 / 322 |
| **Total (15)** | | | | 92,187 / 11.5 MB / 4.5 MB | 145,408 / 17.8 MB / 6.9 MB |

Reading it:
- A single pose is small: mean 21 to 65 tiles, worst single frame of one character 258 (Venom). Tiles in a pose are not the problem; the sheer count of poses is.
- Coverage is not saturated. In the P1 runs the unique count was still growing at the end (for example Venom 5,196 at 1,000 frames, 7,390 at 1,850). Mega Man (598 frames), Hulk (637) and Wolverine (247) lost early to the CPU, so their P1 numbers are low; their "observed" column is better. The true full set per character lies between the observed column and the region column. Ratio observed to region: 49 to 77 percent.
- Not split by move (idle, walk, normals, supers, hurt, KO, intro, win): the mash does not label moves. A per-move census needs the character's action state, which is `identity`'s state-address work. NOT DONE.
- Hidden characters and the final boss were not reached. ASSUMED: Onslaught is one very large sprite set (several thousand tiles); Shadow Lady, Lilith, Orange Hulk and Ken style hidden characters reuse a base character's art with other palettes, plus Roll as new art. Unmeasured, listed in the resume list.

### Assists (Special Partners)

MAME: tile clusters outside the 15 character regions that appear in at most 12 of 42 runs: 27 clusters of 107 to 3,080 tiles (median about 500), 22,282 tiles total. Part of that is stage sprites and boss/effect sets, so treat as an upper bound for about 20 partners: about 0.1 MB raw each (MODELLED, median 64 KB). Partners are a separate pool in the ROM and mostly come in as one short action.

### Always-resident pool (HUD, hit sparks, shadows, super effects)

MAME: 1,076 tiles appear in at least 35 of 42 runs (138 KB raw, 37 KB zlib). Outside the character regions, 2,928 tiles appear in at least 30 runs (0.37 MB raw) and 1,680 more in 13 to 29 runs. Pool plus common effects is about 0.6 MB raw (MODELLED).

## 2. Graphics: per frame and per match

Fight frames only (at least 250 solid tiles drawn), 58,109 frames, 42 runs (MAME):

| Metric | mean | p50 | p95 | p99 | max |
|---|---|---|---|---|---|
| Objects (sprite blocks) | 217 | 211 | 271 | 337 | 429 |
| Tiles incl. blank (object area) | 394 | 376 | 549 | 632 | 950 |
| Solid tiles | 343 | 324 | 495 | 596 | 898 |
| Unique solid tiles | 233 | 221 | 340 | 419 | 624 |
| Sprite palettes in use | 11.3 | 11 | 14 | 15 | 19 |
| Tiles new versus the previous frame | 31 | 24 | 92 | 140 | 334 |

Working set in a sliding window of fight frames (MAME, per run, max over windows): 60 frames (1 s) 1,465 to 3,307 unique tiles; 300 frames (5 s) 3,060 to 7,782; 900 frames 3,083 to 14,314. Whole-run union (about 25 s of mash incl. the opponent and a partner): median 11,571 tiles (1.5 MB raw), max 19,487 (2.5 MB raw); zlib median 0.52 MB, max 0.86 MB (MODELLED).

### Against VDP1 VRAM (512 KB)

MODELLED. VDP1 VRAM holds the command table and the textures. Commands are 32 B; at 898 tiles (tile per command) that is 28 KB, double-buffered 56 KB. That leaves about 450 KB, which is 3,500 tiles.
- A 1 s window peaks at 3,307 tiles, so almost any second of play fits as a pure cache.
- Five seconds peak at 7,782 tiles, which does not fit, so the design is a tile cache in VDP1 fed from the cart.
- Cache simulation, LRU over tile codes on the MAME frames, miss means a copy of one 128 B tile from cart RAM to VDP1 VRAM:

| Cache size (tiles) | KB | Misses per frame, mean | p95 | p99 | max |
|---|---|---|---|---|---|
| 1,536 | 192 | 17.6 | 69 | 108 | 334 |
| 2,048 | 256 | 16.0 | 66 | 106 | 334 |
| 3,072 | 384 | 13.7 | 60 | 100 | 334 |
| 3,584 | 448 | 12.8 | 57 | 99 | 334 |

  Mean 14 tiles (1.8 KB) a frame, worst 334 (43 KB). Even a slow SH-2 or SCU copy handles the mean. The worst frames are the first frames of a new animation burst and of a super.
- Draw load (ASSUMED fill rate, not measured): taking VDP1 at about 14 Mpixel/s for 4 bpp textured sprites, the worst frame (898 solid tiles, 230k px) is about 16 ms, p99 (596 tiles) about 11 ms. So 60 fps leaves no room in the worst frames; 30 fps does. Repacking an object's tiles into one rectangle cuts commands from 898 to 429 but not pixels, and costs dedupe (offline conversion trade). A hardware or emulator-tier VDP1 measurement is needed before the 60 fps claim.
- Resolution: CPS2 is 384x224; Saturn modes are 320 or 352 wide. ASSUMED: crop 16 px each side or scale, a visual decision for the owner.

### Against the 4 MB cart, per match (streaming by character from CD)

MODELLED from the MAME sets above. All four fighters can appear in one match through tags, so all four must be resident at the start. Loading from CD during the fight is not possible (seek time), so the model loads at match start and streams only between matches and rounds.

| Case | Raw | Lossless (zlib stand-in) |
|---|---|---|
| Median whole-run union seen in 25 s (MAME) | 1.5 MB | 0.52 MB |
| Worst whole-run union seen (MAME, Hulk + Venom run) | 2.5 MB | 0.86 MB |
| Four heaviest characters, observed sets (Venom, Gambit, Zangief, War Machine) | 4.6 MB | 1.74 MB |
| Same four, whole ROM regions | 6.5 MB | 2.5 MB |
| Plus always-resident pool and two partners | +0.8 MB | +0.3 MB |

Raw worst case (5.4 MB) is more than the 4 MB cart, and the cart also holds code and data. Compressed (2.0 to 2.8 MB) fits with room, at the price of an SH-2 decoder: the cache simulation says the decoder only needs the miss rate (mean 1.8 KB/frame, p99 13 KB/frame), not the whole set, so a fast LZ is enough (ASSUMED, to be measured). Tile data is 4 bpp planar with no free dedupe: flip dedupe saved under 0.2 percent inside a character region (MODELLED), so there is no cheap data-layout win; the lever is lossless compression.

## 3. Scroll layers per stage (MAME vram, MODELLED conversion)

12 stage ids (0 to 11) staged with the DIAGNOSTIC poke, three vram dumps per stage (start, 700 and 1,300 frames), union of the three. Cells are 8x8 4 bpp (32 B) after the kit's 8x8 split, deduped by content with H/V flip (VDP2 pattern flips). Three layers: scroll 1 is 8x8, scroll 2 is 16x16, scroll 3 is 32x32. The map extents come from the non-blank entries (stale entries from earlier scenes may inflate them a little).

| Stage id | s1 / s2 / s3 unique cells | Cell KB | Palette banks used (s1 + s2 + s3) | s2 extent px | s3 extent px |
|---|---|---|---|---|---|
| 0 | 741 / 4526 / 349 | 175 | 22 + 30 + 4 | 1024x512 | 544x480 |
| 1 | 648 / 3117 / 2898 | 208 | 29 + 32 + 7 | 768x496 | 1760x1024 |
| 2 | 372 / 1695 / 3539 | 175 | 27 + 31 + 31 | 768x512 | 1856x2048 |
| 3 | 488 / 2898 / 2549 | 185 | 6 + 30 + 30 | 768x448 | 1920x1536 |
| 4 | 1373 / 996 / 4752 | 222 | 31 + 19 + 25 | 768x768 | 1792x1024 |
| 5 | 958 / 3921 / 3107 | 249 | 32 + 31 + 10 | 768x512 | 1760x1024 |
| 6 | 990 / 2314 / 4153 | 233 | 32 + 29 + 15 | 768x512 | 1792x1024 |
| 7 | 665 / 1528 / 4123 | 197 | 10 + 29 + 25 | 624x368 | 1792x1024 |
| 8 | 275 / 1695 / 6612 | 268 | 2 + 6 + 10 | 736x416 | 1792x1536 |
| 9 | 503 / 2632 / 2549 | 177 | 6 + 30 + 30 | 768x448 | 1920x1536 |
| 10 | 619 / 11 / 1946 | 80 | 23 + 2 + 10 | 32x48 | 1920x1024 |
| 11 | 230 / 1507 / 6160 | 246 | 1 + 6 + 10 | 736x416 | 1792x1536 |

Against VDP2 VRAM 512 KB: cells 80 to 268 KB (mean 202 KB). Maps with one-word pattern names: scroll 2 about 12 to 24 KB, scroll 3 (up to 1,920x1,536 px) up to about 90 KB in 8x8 cell addressing, less with 16x16 character size. Worst stage (id 8) is about 268 + 100 KB, under 512 KB with room for a fourth layer, line scroll tables and rotation. Twelve stages together are 2.4 MB raw (no cross-stage dedupe). Notes: the stage background also draws sprite objects (included in the sprite sets above); stage scroll rows move, which CPS2 does with line scroll and VDP2 supports. Unknown: stage names for the 12 ids (the game's order was not decoded), whether VRAM is rewritten as a stage scrolls.

## 4. Palettes (MAME)

- Sprite palettes in use per frame: mean 11.3, p99 15, max 19 of 32.
- Scroll layers use up to 32 palettes each (stage union above, 89 banks worst, stage 2). A frame's real total is at most sprite + layer banks: 19 + 89 = 108 of 128.
- Saturn CRAM: 2,048 colours in mode 1 (RGB555) = 128 banks of 16, or 1,024 in mode 0 or 2. So mode 1 is required and has about 20 banks spare in the worst case. CPS2 pen 15 is transparent and the kit maps pens up by one, so each CPS2 palette becomes one 16-colour bank (MODELLED).
- Dynamic palettes: the palette changes nearly every fight frame (591 of about 1,900 frames wrote a new palette in one run). Mean 50 to 64 pens (4 to 5 banks) changed per frame, p95 about 20 pens, max 129 banks (a full-screen fade or flash). Mean CRAM write is about 100 to 130 B per frame; the fade case is the whole 4 KB. Cheap.

## 5. Sound

Method: a Z80-side write tap (0xD000 to 0xD002, the QSound data and address ports) logged every voice register write. A key-on is a write of a voice's end address after its bank (register 0 bank, 1 start, 4 loop length, 5 end). Segment = bank<<16 + start .. end. These register meanings were inferred from the writes, not from the DSP source; spot-check before relying on exact bytes.

MAME numbers (27 runs plus 7 matrix runs, deterministic):
- Samples touched across all runs: 1,570 distinct segments, **5.91 MB of the 8 MB ROM** after merging overlaps. The ROM is nearly all used.
- One whole session (boot, title, select, loading, 1,900-frame fight): 1.29 to 2.16 MB, median 1.60 MB. Of that, the pre-fight part (boot, title, select, load) is 0.92 to 1.18 MB, median 0.93 MB; the fight part is **0.59 to 1.51 MB, median 0.92 MB**.
- Split by differencing the matrix runs (same team across 3 stages, 4 teams on one stage): shared by every run 34 KB (effects are small), stage-specific 92 to 304 KB per stage (BGM instruments plus stage effects, a proxy), team-specific 0.69 to 1.14 MB per fight (two chosen characters plus the random opponent). So roughly 0.2 to 0.35 MB per character for voice, special and super samples (MODELLED split, opponent not separable).
- 8-bit samples at 24 kHz; segments run to 64 KB.

Against SCSP sound RAM (512 KB, shared with the 68000 driver and buffers, so about 400 to 450 KB for samples; MODELLED):
- Raw 24 kHz 8 bit per fight: 0.59 to 1.51 MB. Does not fit.
- At 12 kHz 8 bit (half): 0.3 to 0.75 MB. The median fight fits only just; the worst does not.
- Music as CD audio instead of instruments removes the stage-specific part (0.1 to 0.3 MB) and the title/select songs. What remains is voices plus effects, about 0.7 to 1.2 MB at 24 kHz, 0.35 to 0.6 MB at 12 kHz.
- Saturn has no hardware ADPCM (ASSUMED), so a 4 bit codec needs a software decoder on the sound CPU; not modelled further.
- So sound is RISKY: it needs 12 kHz or lower for most voices, CD audio for music, and per-character loading at match start with drop priorities. Clarity trade-off: owner look and listen.

Music: MAME shows the arcade's music is made of sample instruments and played by the Z80 (not a long stream), so CD audio means rendering each song from MAME, as AvP did. Track count and minutes were **not measured** (sound was off). ASSUMED: about 12 stage themes, plus title, select, versus, continue, ending and boss, so about 30 tracks. With an AvP-style 80 to 100 s loop, 30 tracks are about 40 to 50 minutes.

## 6. Disc

MODELLED, not built. The 80 minute CD-R is 360,000 sectors (kit `disc_budget.py` default), about 4,500 sectors per minute of audio.
- Data, compressed: characters 4.5 MB (observed) to 6.9 MB (regions), partners about 1.2 MB, pool and effects 0.3 MB, stage cells 2.4 MB, QSound samples at 12 kHz about 3 to 4 MB, text and code a few MB. About 12 to 20 MB; raw about 25 to 35 MB.
- At 20 MB that is about 10,000 sectors, so about 77 minutes of CD audio remain. Even with ASSUMED 60 tracks and 6 MB of pregap it fits.
- Verdict: GO. Disc space is not the constraint; cart RAM, SCSP RAM and VDP1 time are.

## 7. What Capcom shipped on Saturn (ASSUMED, general knowledge, unverified here)

- X-Men vs. Street Fighter and Marvel Super Heroes vs. Street Fighter (4 MB RAM cartridge required): the cart is the reason they are the closest comparison. Recollection only, to be checked against hands-on: animation frames were cut (fewer in-betweens, shorter hit and win poses), some background animation and layers were reduced, effects and sparks were simplified, and there were short loads on character changes and between rounds. They kept the two-character tag format.
- Their casts were smaller (about 17 to 18 selectable characters each, with fewer frames each). MvC has art that is larger per character (above) and more assist data.
- MvC itself never shipped on Saturn; the home port was Dreamcast (more RAM).
- The lesson used here: Capcom had to cut animation. The measured per-character sets (3,118 to 10,672 tiles observed, up to 14,336 region) suggest MvC needs a frame-level trim or compression, not a one-to-one copy.

## Risks and what would change the verdict

1. Decoder cost. Compression is what makes the cart fit. A slow decoder makes it RISKY; a fast LZ keeps it GO. To measure on the emulator and then hardware.
2. VDP1 fill at 60 fps. ASSUMED 14 Mpixel/s; worst frame about 16 ms. If measured lower, the port is 30 fps.
3. Coverage. The observed per-character sets grow with play time; the region sizes are the upper bound. A longer or smarter census could raise "observed" by up to about a third.
4. SCSP RAM. 12 kHz voices are a quality trade; one 4 character match is just over the limit.
5. Resolution 384 to 352 belongs to the look and code lanes.
6. Code: 4 MB of 68000 program plus the CPS2 sound driver ports. If lifted code needs more than about 2 MB of cart, art must stay compressed and streamed, which the model above allows.

## Not measured (resume list)

- Per-move tile counts (idle, walk, normals, specials, supers, hurt, KO, intro, win). Needs character action state, from `identity`.
- Hidden characters and the boss; stage names for ids 0 to 11; a second seed per character to improve saturation.
- Music track count and minutes (needs a sound-on render or the sound test).
- VDP1 and SCSP timings on Yaba Sanshiro or hardware; SH-2 decoder speed; sound at lower rates by ear.
- The sound register map against the QSound DSP source.

## Files

Scripts, `tools/fit/` (no game data): `probe.lua`, `mame.sh`, `gen_seq.py`, `dumpregions.lua`, `fitlib.py`, `scan_run.py`, `scan_pal.py`, `scan2.py` (frame metrics and cache model), `scan3.py` (windows), `scan4.py` (P1 slot), `chars.py`, `stages.py`, `qs_parse.py`, and the batch recipes `run.sh`, `batch2.sh`, `stage_batch.sh`, `qs_batch.sh`, `qs_matrix.sh`. They need `FIT_WORK`, `FIT_TOOLS`, `MAME_EXE` and `CPS2SAT_ROMPATH`. Results and evidence stay in the lane work folder (the lane work folder outside git): `chars.json`, `stages.json`, per-run `scan*.json`, QSound logs, seed files and a manifest of deleted dumps.

**Correction, 2026-11-15 (lane stages, [STAGES.md](STAGES.md) section 5.5):** the scroll 1 census above used a wrong 8x8 split. Per-stage VDP2 use is 111 to 392 KB (maps 96 KB plus characters), not 80 to 268 KB. All 12 stages still fit 512 KB; stage 8 has 24 KB free.
