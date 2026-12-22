# TILE-CODEC: a denser tile codec that still decodes one tile at a time

Lane `codec`, 2026-11-15. Hardware UNRUN. Every size is MAME (real tiles from the `mvscur1` graphics ROM). Every cycle count is
MODELLED (Yabause `sh2int.c`, flat RAM, no cache, no wait states, the probe lane's method from PROBE-1.md). Nothing here is a
console measurement. Source: `saturn/codec/`, `tools/codec/`. Tiles, blobs and results stay in the lane work folder, never in git.

## Result

**Recommend `hrd`: a per-character half-row dictionary, decoder in SH-2 assembly.** On the real tiles of the worst match it is
0.436 of raw (the row scheme is 0.704 on the same tiles) and decodes in 323 cycles a tile (the row scheme takes 387). Both
numbers beat the row scheme, so there is no trade.

| Worst match (4 heaviest characters + pool + 2 partners, 5.40 MB raw) | Art | Dictionaries | Tile index | ROM tables | Cart total | vs 3.6 MB target |
| --- | --- | --- | --- | --- | --- | --- |
| Row scheme (probe lane, measured on real tiles) | 3.81 MB (0.704) | 0 | 0.13 | 0.60 | **4.53 MB** | +0.93, does not fit 4 MB |
| **hrd, 4,096-entry dictionaries** | 2.35 MB (0.436) | 0.08 | 0.13 | 0.60 | **3.16 MB** | **-0.44, meets** |
| hrw (denser, slower) | 2.16 MB (0.401) | 0.13 | 0.13 | 0.60 | 3.02 MB | -0.58 |

The probe lane's 0.62 for the row scheme was a synthetic figure. On real art it is 0.70 (0.66 to 0.76 per character), which
alone pushes the worst match to 4.5 MB. The codec work is therefore needed, not optional.

Cost in fast RAM: `hrd` tables are 16 KB a character (4,096 x 4 B), 84 KB for the whole worst match (of about 0.4 MB room).
Decoder code: 1.2 KB (asm). Worst frame (334 misses): decode takes 22.4% of a frame modelled, 33.6% with the +50% margin, against
26.9% and 40.4% for the row scheme.

## Method

- Tiles: the kit's tile layout (`kit/tools/cps2_tiles.py`: pen+1, pen 15 to 0, 16x16, 8 B a row, left pixel in the high nibble).
  `tools/codec/realtiles.py` converts the whole 32 MB graphics region (dumped with `tools/fit/dumpregions.lua`) in one pass and
  rebuilds the fit lane's sets: per character the "observed" tiles (union over the 42 fit runs, inside the character's ROM region,
  non-blank), and the whole non-blank region; the pool (outside regions, seen in at least 13 runs, 4,608 tiles); the rest ("rare",
  22,531 tiles, where the partners live). Counts match FIT-ASSETS exactly (Venom 10,672, Gambit 9,587, Zangief 8,434, War Machine
  7,344; pool 4,608). The character boundaries are recomputed by the fit lane's rule (`tools/fit/chars.py`) from its kept `pal.json` files.
- Worst match, as FIT-ASSETS defines it: Venom, Gambit, Zangief, War Machine (4.61 MB raw) + pool (0.59 MB) + two partners of about
  0.1 MB raw each (partner dictionaries are built per contiguous cluster of tile codes, 51 clusters in "rare"). Sizes are decimal MB.
- Tile index: 3 B a tile for every codec (24 bit offset), 42,208 tiles. The row scheme and a raw layout need it too.
- ROM tables: 0.6 MB, taken from CONSERVATIVE-BUDGET.md unchanged.
- Dictionaries are trained offline on the same sets that ship (offline conversion, no recurring cost) and their size is counted in the cart.
- Exactness: Python reference decoders round-trip every tile of every set (`codec.py measure`, 15 characters, observed and region, pool, rare).
  The C and assembly decoders run on the SH-2 model over every tile of every observed set, the pool and rare (119,326 tiles for each
  codec): 0 mismatches, 0 misaligned accesses (the model faults on them).
- Cycles: the decoder source (`saturn/codec/tilecodec.h`, `hrd_dec.S`) is built for SH-2 with the probe's flags (`-m2 -mb -O2`) and run on Yabause's
  interpreter, per-opcode costs, flat RAM. Same harness, same pinned Yabause commit as PROBE-1; `tools/codec/model/driver.c` is derived from the probe's driver.
  It also counts memory reads by region (stream, tables).

## Real statistics that shaped the design (MAME, Venom unless stated)

- Rows of 8 bytes: 26% blank, 5% same as the row above, 1% one solid byte, **68% literal**. The row scheme can only shrink the 32%.
- A dictionary of whole 8 byte rows is weak: half of all rows are distinct, the 1,024 most common cover 45%. Half rows (4 bytes) repeat far more:
  with the zero half and "same as the half above" handled by 2 tag bits, a 4,096 entry dictionary hits 66% of the remaining halves.
- Row repeats at other distances, vertical mirror rows: about 0.5% of literal rows each. Not worth a tag. A raw half never repeats inside its tile (0.1%).
- Ideal entropies, for scale: order 0 over bytes 4.04 bits, over 16 bit words 3.1 bits a byte; with the row above as context 2.25. Whole-set zlib 9 is
  0.29 to 0.37 (sequential, not random access); zlib on one tile at a time is 0.45 to 0.56, with a decode of tens of thousands of cycles.
- The raw halves are where the bytes are: with a 4,096 dictionary 7.6 raw halves a tile still cost 30 of the 59 bytes.
- Why no entropy coder (Huffman or rANS): SH-2 has no variable shift (a shift by n bits is a loop or a multiply), so a decoder is 15 to 20
  cycles a symbol and a tile is 38 to 60 symbols (about 600 to 1,000 cycles). rANS over half rows (ideal entropy estimate, not built) is 0.38 to 0.44
  at N=2,048 because the raw halves still dominate: about the gain `hrw` gets, at roughly twice the decode cost of `hrd`.

## Codecs

All three decode one tile from its own blob (2 byte aligned) to a 4 byte aligned 128 B buffer with no per-stream setup. Shared state is a
per-character table block in RAM (a pointer). Format spec and encoders: `tools/codec/codec.py`. Decoders: `saturn/codec/`.

### row (baseline, the probe lane's scheme, unchanged)

u32 header with 2 bits a row (literal 8 B, blank, same as above, solid byte), then the rows. No table.

### hrd: half-row dictionary (recommended)

- Tile = 32 halves of 4 B (half = row x 2 + side). Header 8 B: plane A (bit per half: has a payload) and plane B (no payload: 0 zero,
  1 same as the half above; payload: 0 dictionary hit, 1 raw), bit 31 = half 0.
- Payload items follow in half order, all 16 bit: a dictionary hit is a u16 byte offset (4 x index) into the character's u32 table; a raw half is two u16.
- Table: up to 4,096 halves a character (16 KB), chosen by use count (at least 3 uses). Table size is a knob (see below); the decoder does not change.
- Decoder: `hrd_dec_asm` in `saturn/codec/hrd_dec.S` (1,236 B, r0 to r3 and r7 only, no stack): one `shll`/`bf/s` pair per tag, B shifted in the delay slot.
  `hrd_dec` in `tilecodec.h` is the C reference (2,660 B), same result, 530 cycles; GCC 9.3 turns the unrolled tag tests into mask tests with a reloaded constant, which is why assembly wins 40%.
- Assembly was kept because it is the measured whole-frame cost: 207 cycles a tile on up to 334 tiles a frame is about 14% of a frame.

### hrw: hrd with word pairs for the raw halves (denser, slower)

- Same header. A raw half becomes two 12 bit indices (3 B) into a 4,095-entry u16 word table (8 KB), index 0xFFF escapes to a raw u16 after the pair. Pairs are a forward
  byte stream; dictionary hit offsets are read backwards from the end of the blob (stored in reverse order, blob length even), so no count is needed.
- Table block per character: 8 KB words + 16 KB halves = 24 KB.
- Decoder: C only (`hrw_dec`, 5.9 KB): 786 cycles a tile (p95 1,524, max 2,085). Not hand tuned. Estimate, not measured: assembly at about 550 to 600, from the 20 to 30 instructions a 12 bit pair needs with byte loads.

## Results on real art

### Size, per character (blob / raw, observed tiles; dictionaries extra, see below)

| Character | Tiles | Raw KB | row | hrd | hrw |
| --- | --- | --- | --- | --- | --- |
| Captain America | 6,954 | 890 | 0.709 | 0.414 | 0.384 |
| Captain Commando | 6,166 | 789 | 0.704 | 0.447 | 0.399 |
| Chun-Li | 3,118 | 399 | 0.728 | 0.457 | 0.429 |
| Gambit | 9,587 | 1,227 | 0.659 | 0.397 | 0.368 |
| Hulk | 5,223 | 668 | 0.755 | 0.414 | 0.389 |
| Jin | 5,485 | 702 | 0.699 | 0.437 | 0.399 |
| Mega Man | 4,620 | 591 | 0.709 | 0.407 | 0.381 |
| Morrigan | 4,803 | 614 | 0.718 | 0.429 | 0.401 |
| Ryu | 3,525 | 451 | 0.762 | 0.473 | 0.435 |
| Spider-Man | 5,006 | 640 | 0.718 | 0.478 | 0.431 |
| Strider | 7,545 | 965 | 0.689 | 0.444 | 0.405 |
| Venom | 10,672 | 1,366 | 0.739 | 0.462 | 0.424 |
| War Machine | 7,344 | 940 | 0.722 | 0.480 | 0.434 |
| Wolverine | 3,705 | 474 | 0.699 | 0.470 | 0.429 |
| Zangief | 8,434 | 1,079 | 0.764 | 0.457 | 0.418 |
| Pool (HUD, sparks, shadows) | 4,608 | 589 | 0.601 | 0.349 | 0.328 |
| Rare (partners, stage sprites), per-cluster tables | 22,531 | 2,883 | 0.646 | 0.425 | 0.410 |

Dictionary tables: 12 to 16 KB a character for `hrd` (0.012 to 0.032 of that character's raw, included in the cart totals above),
19 to 25 KB for `hrw`. Whole ROM regions instead of observed tiles (every non-blank tile): `hrd` 0.40 to 0.48, `hrw` 0.37 to 0.44, row 0.66 to 0.77.

Generalisation (dictionary trained on part of the tiles, applied to tiles it never saw; `codec.py holdout`, HRD N=4,096):
Venom 0.462 trained on itself, 0.460 on 3,664 region tiles never observed, 0.47 two-fold; Gambit 0.397 / 0.423 / 0.41; Zangief 0.457 / 0.469 / 0.467;
War Machine 0.480 / 0.460 / 0.499; Chun-Li 0.457 / 0.479 / 0.497. A tile the census missed costs 0 to 0.04 more, and a held-out half 0.01 to 0.04 more.
The totals above use dictionaries trained on the shipped tiles, so treat 0.02 on 0.436 as the honest error bar.

### Dictionary size (4 heaviest characters + pool, blob only, MAME tiles)

| N halves | hrd blob ratio | hrd tables | hrw blob ratio |
| --- | --- | --- | --- |
| 1,024 | 0.477 | 20 KB | 0.431 |
| 2,048 | 0.457 | 41 KB | 0.417 |
| 4,096 | 0.436 | 79 KB | 0.402 |
| 8,192 | 0.418 | 132 KB | 0.390 |

Each 16 KB of fast-RAM table buys about 25 KB of cart. `hrd` at 8,192 saves 0.09 MB of art for 0.05 MB more table: a reserve if the cart is short and fast RAM is not.

### Decode cost, MODELLED, every tile of all observed sets + pool + rare (119,326 tiles each)

| Decoder | Mean cycles a tile | p95 | max | Exact | Stream B / tile | Table reads / tile |
| --- | --- | --- | --- | --- | --- | --- |
| plain copy of 128 B (reference, one run) | 292 | 292 | 292 | n/a | 128 | 0 |
| row scheme (probe C) | 387 | 415 | 423 | all | 89.4 | 0 |
| hrd, C reference | 530 | 672 | 705 | all | 55.8 | 9.3 |
| **hrd, SH-2 assembly** | **323** | 432 | 463 | all | 55.8 | 9.3 |
| hrw, C | 786 | 1,524 | 2,085 | all | 51.7 | 22.5 |

The row scheme on real tiles costs 387 (378 on the probe's synthetic tiles). A copy is the floor at 292.

### Worst frame: 334 misses of one frame (480,234 cycles), decode only, MODELLED

| Decoder | 334 x mean | % of frame | +50% margin | Cart-stream x3, with margin |
| --- | --- | --- | --- | --- |
| row scheme | 129,356 | 26.9% | 40.4% | 49.7% |
| hrd C | 177,086 | 36.9% | 55.3% | 61.1% |
| **hrd asm** | **107,725** | **22.4%** | **33.6%** | **39.5%** |
| hrw C | 262,430 | 54.6% | 82.0% | 89.9% |

"Cart-stream x3" adds 2 cycles to every read of the compressed stream (CONSERVATIVE-BUDGET.md: data in the cart costs 3x the high RAM cost) if the
stream is read straight from the cart; `hrd` reads 28 stream words a tile against 45 for the row scheme, and 56 bytes against 89. Staging the stream by SCU DMA
into high RAM first removes the penalty; the model cannot tell either way. All figures are decode only, not the copy to VDP1 and not the game's own frame work.

## Recommendation

1. **Ship `hrd` with the assembly decoder, 4,096 entry per-character dictionaries.** Worst match 3.16 MB in the cart against the 3.6 MB target (0.44 MB spare of
   the target, 1.03 MB of the physical 4.19 MB). It is faster than the row scheme, so the 26.9% worst-frame figure improves to 22.4%.
2. Table cost: 84 KB of high RAM for the whole worst match, loaded from the cart at match start (7 tables of at most 16 KB).
3. If the cart ends up tight (for example the measured ROM tables exceed 0.6 MB, or every region tile must be resident), the levers in order of cost:
   - dictionary 8,192 (same decoder, -0.09 MB art, +0.05 MB fast RAM table);
   - `hrw` (-0.19 MB art, +0.04 MB tables, +460 cycles a tile in C; an assembly version is the next piece of work if it is wanted);
   - replacing the 1.5x margin on ROM tables with measured reads (0.6 to 0.4 MB, -0.2 MB);
   - partners and the pool loaded per use from CD into a smaller slot (the pool is 0.21 MB of art, two partners about 0.09 MB, so about 0.3 MB at most).
   Pessimistic case, every non-blank tile of the four regions resident: `hrd` 4.13 MB, `hrw` 3.91 MB (row 6.04 MB). That is over the 3.6 MB target for both,
   but the observed-tile design does not need it. The observed sets are what 42 play runs reached; FIT-ASSETS says true coverage lies between observed and region,
   up to a third more, and tiles the census missed compress about as well.
4. The worst-frame decode share is one more input to the busy-frame gate (CONSERVATIVE-BUDGET.md rule 2 is about the game's own frame work, 48% modelled):
   the 334 miss frame and the busiest game frame do not have to be the same frame, but if they are, the sum is 48% + 22% = 70% before the margin. A slave SH-2
   decoding misses, or decoding the next frame's tiles a frame early, would move that off the main CPU; neither is modelled here.

## Not proven

- Any console figure. The model charges flat costs: no load-use stalls, no branch refill beyond the per-opcode count, no A-bus timing for the cart stream. Real cycles are higher; the +50% margin is the only cover.
- That 334 misses at the mean tile cost is the right worst-frame mix (the first frames of a new animation burst may be heavier tiles: the p95 of `hrd` asm is 432 cycles, 334 x p95 = 144,288 = 30% of a frame).
- Coverage beyond the observed sets (see above), hidden characters, the boss, and the stage sprites that live in "rare".
- Partner sizes: two partners at 0.1 MB raw each is FIT-ASSETS' estimate, the "rare" class is not split into real partner clusters here (51 contiguous clusters by tile code).
- That the 3 B index is enough or the tile-to-offset lookup costs nothing in the miss path (one table read, not modelled).

## Reproduce

```
CODEC_WORK=<work dir> FIT_WORK=<fit lane work dir>
tools/fit/mame.sh <evroot> tools/fit/dumpregions.lua            # with FIT_ROOT=$CODEC_WORK, writes gfx.bin
python tools/codec/realtiles.py                                  # tiles.npy, sets.json
python tools/codec/codec.py measure                              # sizes, Python round trip of every tile -> measure.json
python tools/codec/codec.py export                               # blobs for the decoders
python tools/codec/codec.py sweep ; python tools/codec/codec.py holdout
JO=<Jo Engine root> WORK=$CODEC_WORK bash tools/codec/model_run.sh sh2      # SH-2 ELF (Git Bash)
WORK=<WSL path> bash tools/codec/model_run.sh host                          # Yabause + driver (WSL)
WORK=<WSL path> bash tools/codec/model_run.sh run hrd_asm Venom_obs         # also row, hrd, hrw, pool, rare, <Character>_obs
python tools/codec/budget.py                                     # tables above
```
