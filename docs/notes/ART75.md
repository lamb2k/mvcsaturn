# ART75: the complete 75 percent art set, the levers, the fit, and the loader brief

Lane `art75`, 2026-11-16, branch `lane/art75-20261116`. Tools and docs only (`tools/gfx/art75_*.py`, `tools/gfx/art75_results`); no `saturn/*`, `tools/build/build.py`, `rompack.py`, `ovl.py` or `lift68k.py` change. No console run, no Yaba run.
Labels: HOST (computed from the dumps with the real encoder), MEASURED (MAME runs, carried from older lanes), MODELLED (arithmetic on measured parts, or a cycle model), INFERRED. Built art files, stills and logs stay outside git (lane evidence folder); only number files are in `tools/gfx/art75_results`.

Owner decision 2026-11-16 (final): all fighter art stored at 75 x 75 percent (tier T5, MVT3 scale flags), stretched back by VDP1 when drawn; full game kept. Target: the worst match (Venom, Captain America, Gambit, War Machine) at or under 922 of 1,024 cart pages (4 KB pages); the mixed lane left it at 983 MODELLED.

## 1. Verdict

1. **The complete T5 set is built and every file checks (HOST).** 19 files, 15 fighters, indices 0 and 8, the boss (17) and the Chun-Li alternate (21); the other four alternates (18, 19, 20, 22) need no file of their own (all their blocks are in the base file). Every tile and every block of every file decodes and matches the plan (`--check`, 0 failures; `art75_cover.py`: 0 tiles of any file set uncovered).
2. **Three levers cut the file size by 53 pages in the worst four (474 to 420.5 pages, HOST, real encoder).** Naming the blocks of the unreferenced tiles: -8.0. Compact tile index (1 byte a slot plus 1 base per 16, against 4 bytes): -32.7. Compact block table (about 2.1 bytes a block against 6): -14.4. Blank-tile sentinel plus byte-aligned tiles net +3.9 (the byte alignment costs more than the blank tiles save). Section 3 has the ladder.
3. **That is not yet 922.** The worst match is 952 pages (MODELLED fixed rows, MEASURED art rows), 30 over 922, 72 under 1,024 (7 percent spare). Typical 952.
4. **A new pixel coder closes it.** The raw half rows (dictionary misses, 55 percent of the stream) coded nibble by nibble with a Huffman table chosen by the pixel to the left (MVT5 `left`) give **906 worst / 907 typical (fits 922 with 16 pages spare)**; chosen by the left and the pixel above (`la`) **862 worst / 864 typical (60 pages under 922)**. The same coder on the common art and the partners is included (-9 and -20 pages). Cost: decode time per tile, MODELLED +1,300 cycles (about 2,050 to 3,350), not measured on any Saturn run. The owner or the loader lane decides the format (section 6).
5. **Partners at 75 are not a lever I can show.** Per partner frame lists are not found (ARTTIER open item 1); with the structural scan frames the 75 percent stream is 0.97 of the full stream (0.82 to 1.32 across 17 clusters, overlapping block shapes), so no gain is demonstrated. The "about -10" stays unproven. What is measured is the new coder on partner art at full sharpness (-6.5 pages, ratio 0.79).

## 2. Built files (`MXnn.BIN`, nn = character index, decimal; evidence folder `t5` = MVT4, `t5l` = MVT5 left, `t5p` = MVT5 la)

Pages are file bytes / 4,096 (files are multiples of 2,048). Stored = stored tiles (full + shrunk, blank ones included), blocks = entries of the block table. HOST.

| Index | File | Stored tiles | Full | Blank | Blocks | MVT4 bytes | MVT4 pages | MVT5 left | MVT5 la |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 War Machine | MX01.BIN | 11,009 | 1 | 1,186 | 3,201 | 407,552 | 99.5 | 89.5 | 81.5 |
| 2 Captain America | MX02.BIN | 12,075 | 26 | 840 | 3,493 | 411,648 | 100.5 | 92.5 | 84.5 |
| 3 Hulk | MX03.BIN | 14,576 | 16 | 858 | 3,737 | 495,616 | 121.0 | 112.0 | 102.5 |
| 4 Wolverine | MX04.BIN | 11,262 | 8 | 1,023 | 3,664 | 415,744 | 101.5 | 92.5 | 84.0 |
| 5 Gambit | MX05.BIN | 12,384 | 19 | 1,005 | 4,076 | 411,648 | 100.5 | 92.5 | 84.0 |
| 6 Venom | MX06.BIN | 13,168 | 13 | 778 | 3,957 | 491,520 | 120.0 | 110.0 | 100.0 |
| 7 Spider-Man | MX07.BIN | 9,678 | 31 | 676 | 3,096 | 370,688 | 90.5 | 81.5 | 74.5 |
| 9 Ryu | MX09.BIN | 7,748 | 4 | 611 | 2,373 | 286,720 | 70.0 | 62.5 | 56.5 |
| 10 Captain Commando | MX10.BIN | 12,464 | 16 | 1,104 | 3,873 | 411,648 | 100.5 | 91.0 | 83.0 |
| 11 Chun-Li | MX11.BIN | 6,424 | 9 | 489 | 2,170 | 239,616 | 58.5 | 52.0 | 47.5 |
| 12 Jin | MX12.BIN | 11,278 | 9 | 877 | 3,473 | 387,072 | 94.5 | 86.5 | 78.5 |
| 13 Zangief | MX13.BIN | 9,416 | 12 | 568 | 2,615 | 352,256 | 86.0 | 78.5 | 71.5 |
| 14 Strider | MX14.BIN | 9,950 | 11 | 777 | 3,408 | 358,400 | 87.5 | 79.5 | 72.5 |
| 15 Morrigan | MX15.BIN | 9,458 | 15 | 699 | 3,193 | 342,016 | 83.5 | 77.0 | 69.0 |
| 16 Mega Man | MX16.BIN | 7,728 | 11 | 597 | 2,591 | 247,808 | 60.5 | 56.0 | 51.0 |
| 0 attract/other | MX00.BIN | 8,833 | 0 | 488 | 2,691 | 311,296 | 76.0 | 70.0 | 63.5 |
| 8 hidden (Mega Man bank 0) | MX08.BIN | 4,869 | 0 | 445 | 1,920 | 165,888 | 40.5 | 37.0 | 34.0 |
| 17 boss | MX17.BIN | 4,369 | 0 | 279 | 1,392 | 159,744 | 39.0 | 33.5 | 31.0 |
| 21 Chun-Li alternate (delta over MX11) | MX21.BIN | 440 | 0 | 9 | 154 | 22,528 | 5.5 | 4.5 | 5.0 |
| 18 Venom alt, 19 Hulk alt, 20 War Machine alt, 22 Morrigan alt | none | | | | | | | | |

Alternates: a file holds the tiles and blocks the base file lacks. Venom, Hulk, War Machine and Morrigan alternates need nothing (every block key is in the base block table: the alternate loads the base file only); Chun-Li's alternate adds 154 blocks and 440 stored tiles. The loader looks up an alternate's table first, then its base's. Total of the 19 files: 17.3 MB over the three formats (the lane evidence folder holds all three sets; the Saturn lane should use `t5` or `t5l`/`t5p`, whichever format is chosen).

"Full" tiles are the file tiles that no scanned block names (1 to 31 a file, down from 121 to 1,012 before naming). They are stored as plain CPS tiles at their codes.

## 3. The levers, each measured with the real encoder (HOST)

Worst four (Venom, Captain America, Gambit, War Machine), cart pages; every row is built, decoded and compared except where marked.

| Step | Venom | Cap Am | Gambit | War M | Worst four |
| --- | --- | --- | --- | --- | --- |
| T5 as the mixed lane measured (MVT3 writer, 4 B index, 6 B block table, unreferenced tiles full) | 134.5 | 114.3 | 113.3 | 109.6 | 471.7 |
| name the blocks of the unreferenced tiles (MVT3, 0.5 greedy rule) | 131.3 | 110.6 | 112.0 | 109.2 | 463.1 (-8.6) |
| in the final MVT4 format, with and without naming | 123.0 / 120.0 | 103.5 / 100.5 | 102.0 / 100.5 | 100.0 / 99.5 | 428.5 / 420.5 (-8.0) |
| compact tile index (computed from the file parts) | -8.84 | -8.11 | -8.31 | -7.39 | -32.7 |
| compact block table (computed from the file parts) | -3.85 | -3.40 | -3.98 | -3.12 | -14.4 |
| blank-tile sentinel and byte-aligned tiles (residual) | | | | | +3.9 net |
| **MVT4 final file** | **120.0** | **100.5** | **100.5** | **99.5** | **420.5** |
| MVT5 left (pixel coder, 16 tables, dictionary 256) | 110.0 | 92.5 | 92.5 | 89.5 | 384.5 |
| MVT5 la (pixel coder, 256 tables) | 100.0 | 84.5 | 84.0 | 81.5 | 350.0 |

1. **Naming the blocks of unreferenced tiles** (`art75_lib.py`, `name_extras`). Source of the names: the structural ROM scan (`aw_scan_frames.py`, 24,418 valid frame records; the real frame records of projectiles and props), every scanned block whose non blank tiles all belong to the file's set. A greedy cover takes a block only when it covers at least half as many still unnamed tiles as it stores. Result: unreferenced tiles in the file fall from 872 / 1,012 / 416 / 121 (Venom / Cap Am / Gambit / War M) to 13 / 26 / 19 / 1. Gain -8.0 pages worst (the mixed lane's guess was -12). Variants: naming every candidate block makes the files larger (+16 Venom); thresholds 0.25 to 1.0 differ by under 0.6 page. INFERRED part: a tile is dropped from the full store when a scanned block names it; a record the scan missed that draws such a tile in another shape would find nothing. The loader counts misses (section 7, rule 4) so Yaba shows it.
2. **Compact index and compact block table** (MVT4, section 5). The offset and the blob length of the old index (4 B a slot) are both derivable: blob length from the blob header, the offset from a running sum of per slot byte lengths. The block table keeps shape and code delta only; the first slot of a block is the running sum of `mx * my`.
3. **Blank tiles.** 400 to 1,200 stored tiles a file are blank pad tiles of shrunk blocks. They keep a slot and cost 1 byte (length 0). Byte aligned tiles cost about 0.44 B each, so the net of both is a small loss; kept because the byte aligned form makes the index and the loader simple.
4. **Dictionary size (HOST).** MVT3/MVT4 byte coder: the 4,096 entry dictionary is the optimum (2,048: +3.8 KB; 8,192: +3.3 KB, Venom). With the nibble coder the dictionary should shrink: Venom MVT5 la 4,096 / 3,072 / 2,048 / 1,024 / 512 / 256 / 0 entries = 104 / 102.5 / 101.5 / 100.5 / 100.5 / 100.0 / 103.0 pages. The MVT5 files use 256 (1 KB).
5. **Pixel coder (new, MVT5).** Composition of Venom's stream (MVT3 coder, 427 KB): tag planes 59 KB, dictionary references 130 KB, raw halves 238 KB (77,216 raw halves, 25.2 bits each for 32 raw bits). Coding each raw nibble with a static Huffman table chosen by context: ideal entropy per raw half 30.0 (order 0), 21.1 (left), 17.6 (left + above), 16.1 (left + above + above right, 3,821 contexts, not built). Real files: Venom 120.0 to 110.0 (left) and 100.0 (la) pages including the tables (2 KB for 256 tables). A 12 bit code limit is used for the nibble tables.
6. **Tile-granular trimming (-5 to -6 pages worst, measured on Venom only, not built).** Storing each shrunk tile with only the half columns (8 or 16 px) and rows that hold content, with a shorter hrd header, saves 6.7 KB stream = 1.7 pages for Venom (MVT3 coder, estimator on the real symbol streams); the other three scale by stored tiles: about -6 worst. It changes the blob layout (variable header) and the tile decoder; the previous lane's -10 is not reached. Not built; it would also cut VRAM and decode work a little. Not in the fit.
7. **Not levers (HOST):** deduplicating identical shrunk tiles across blocks costs more than it saves (mixed lane, 2 B a slot of table); a bigger or smaller dictionary with the byte coder; naming every scan block.

## 4. Whole match fit (MEASURED art rows, MODELLED fixed rows)

Fixed rows carried from FIT-TRUTH (MEASURED build logs for ROM core + frame cache 215 and the code split B 170; stage 53; common art MVT2 fight set 91 HOST; partners 31 ESTIMATE). For MVT4 and MVT5 the common art and partners rows are scaled by the measured ratio of the new file to MVT2 on a full tile set (resident common art, 12,867 tiles: MVT2 137.0 pages, MVT4 129.5, MVT5 left 118.5, MVT5 la 107.0; partner scan set 23,258 tiles: 273.5, 260.0, 237.5, 216.0): MODELLED (the fight subset and the per partner files are not built). Gating (intro, win and hyper groups out of the resident set, FIT-TRUTH -33 worst / -12 typical, x 0.66 because the groups are shrunk): -21.8 worst, -7.9 typical, MODELLED, as in the mixed lane.

| Row (pages) | Mixed lane T5 (MODELLED) | MVT4 | MVT5 left | MVT5 la |
| --- | --- | --- | --- | --- |
| ROM core + frame cache | 215 | 215 | 215 | 215 |
| Code (split B) | 170 | 170 | 170 | 170 |
| Common art (fight set) | 91 | 86.0 | 78.7 | 71.1 |
| Stage store | 53 | 53 | 53 | 53 |
| Partners (ESTIMATE) | 31 | 29.5 | 26.9 | 24.5 |
| Fighters, worst four (MEASURED, HOST) | 474 | 420.5 | 384.5 | 350.0 |
| Gating | -21.8 | -21.8 | -21.8 | -21.8 |
| Index saving of the old model | -29 | in the files | in the files | in the files |
| **Total worst** | **983** | **952** | **906** | **862** |
| Fighters, typical four (Jin, Captain Commando, Hulk, Spider-Man) | 462 | 406.5 | 371.0 | 338.5 |
| **Total typical** (gating -7.9) | **986** | **952** | **907** | **864** |
| Without gating, worst | | 974 | 928 | 884 |
| Against 1,024 / against 922, worst | 41 spare / 61 over | 72 spare / 30 over | 118 spare / 16 under | 162 spare / 60 under |

Reading: the 922 target needs the pixel coder. MVT4 alone leaves the worst match 30 pages over; adding the ROM frame cache of 112 frames (-16, permatch lane's number to confirm) and trimming (-6) would still leave 8. MVT5 left reaches 906 with the gating model; without the gating it is 928, 6 over. MVT5 la has 60 pages of room and tolerates no gating (884).
The numbers keep per file page rounding out; cart placement at 4 KB granularity adds at most 0.5 page a file (4 fighter files: up to 2 pages) and the two partner files 1.

## 5. File format MVT4 and MVT5 (big endian; writer and reference reader `tools/gfx/art75_build.py`)

Header (64 bytes): 0 magic `MVT4` or `MVT5` | 4 file id (character index) | 8 nseg | 12 nidx | 16 dict_off (64; MVT5: `64 | mode << 16`, mode 1 left, 2 left+above) | 20 seg_off | 24 len_off | 28 grp_off | 32 tab_off | 36 bits_off | 40 file_bytes | 44 ntile | 48 btab_off | 52 nblocks | 56 vtop | 60 btab_bytes.
Then in file order: dictionary (`seg_off - 64` bytes: u32 half rows; MVT4 16,384 B, MVT5 up to 256 entries); segments (nseg x u32 lo, count, first index); length array (nidx x u8); group bases (ceil(nidx / 16) x u32); Huffman tables; block table; padding to 2,048; the bit stream (8 zero bytes after); the file is padded to 2,048.

- **Tile index.** Slots are the index space of the segments (code ranges, gaps under 4 codes merged). Slot i has `len[i]` bytes (0 = blank tile, nothing stored). Its stream byte offset is `grp[i >> 4]` + the sum of `len[(i & ~15) .. i - 1]` (at most 15 adds). Tiles start on a byte. Shrunk tiles have virtual codes `vtop + slot`, `vtop` a multiple of 16 above every real code; **the per-tile scale flag is code >= vtop** (the old index bit 31 is gone). Full tiles (1 to 31 a file) sit at their CPS codes below `vtop`.
- **Tile coding.** As MVT2 (hrd): 8 byte header (planes A then B, 32 half rows: payload / zero or same as 2 earlier; dictionary hit or raw), dictionary hits as u16 `4 * entry` (two bytes), raw half rows as 4 bytes (MVT4) or 8 nibbles (MVT5). Static canonical Huffman, bits LSB first, codes limited to 10 (byte tables) or 12 (nibble tables).
  - MVT4 tables: 8 contexts x (u16 cnt[16], u16 sym[256]) = 4,352 B: 0 plane A bytes, 1 plane B bytes, 2 and 3 high and low byte of a dictionary reference, 4 to 7 the four bytes of a raw half.
  - MVT5 tables: contexts 0 to 3 as above (2,176 B), then 16 (left) or 256 (la) x 8 B of packed 4 bit code lengths (symbol 2j in the high nibble of byte j; canonical code assigned by (length, symbol)). A raw half row is 8 nibbles, high first; the table of a nibble is selected by `left` (the previous nibble of the same row; for the first nibble of a right half: the last nibble of the half before; for the first nibble of a left half: 0), and for `la` by `left * 16 + above` where above is the same nibble of the half 2 before (the row above), 0 on the first row.
- **Block table** (`btab_off`): 16 B scale table (4 x u16 sx, u16 sy in 1/256; entry 0 = 75 percent = 192; the others zero), then `nblocks` entries sorted by (code, nx, ny): a shape byte `(nx - 1) << 4 | (ny - 1)` and the code delta to the previous block (u8; 255 = escape, then a u24). Code includes the character's bank (as the frame record gives it, bank from the table at 0xe5580). Slots: the first slot of block k is the sum of `mx * my` over the blocks before it, `mx = ceil(round(16 nx sx) / 16)`, `my` likewise (rows major, tx fastest; blank tiles keep their slot).
- Alternates: the alternate's table holds only blocks the base file lacks; the loader checks the alternate then the base.

## 6. Decision: which format

- MVT4: simplest (the codec lane's hrd decoder with the new index); worst 952 / typical 952; fits the 1,024 cart with 7 percent spare; **misses 922 by 30**.
- MVT5 left: 16 nibble tables (tiny); worst 906 / typical 907; **fits 922 with 16 spare** only if the gated groups load as modelled.
- MVT5 la: 256 nibble tables (2 KB a file, about 10 KB RAM decode tables); worst 862; 60 pages under 922, and still under with no gating (884).
Decode cost (MODELLED, the artz decoder method of ARTZ.md: about 25 to 30 instructions and 36.6 cycles a Huffman symbol, no variable shift): MVT4 about 2,050 cycles a tile (as MVT2 plus about 100 for the index sum). MVT5 raw halves average 6.2 a tile (Venom, 12,390 tiles), so about 50 nibble symbols replace 25 byte symbols: about +1,300 cycles, 3,350 a tile. Per 33 tile miss event (ARTTIER mean) 77,500 grows to about 120,000 cycles (25 percent of a 477,000 cycle frame, 16 percent today). Not measured. The cheaper way to buy the 922 pages without decode time is none that I found (section 3 item 6 is -6, the ROM cache -16).
The measured size gain is certain; the decode cost needs a Yaba or hardware number before the owner decides. The files for all three are built so the choice costs no tool time.

## 7. Integration brief: Saturn loader and sprite lane

Files on the disc: one `MXnn.BIN` per index in the table above (nn = decimal index, two digits), same name for all three formats (pick one set; the magic tells MVT4 from MVT5). No file for indices 18, 19, 20, 22. Place on the disc in index order, each starting on a 2,048 byte sector (they are multiples of 2,048). Sizes: the four worst files 421 pages MVT4 (1.72 MB), 385 left, 350 la.

**Load order at the VS screen.** (1) Read the match's fighter files, P1 point, P1 partner, P2 point, P2 partner, each whole into the 4 MB cart (page aligned) in one sequential read; an alternate reads its base first then its own file; the boss match reads MX17 plus the team's. (2) Pre-open each file: copy the dictionary, 8 (MVT4) or 4 (MVT5) byte Huffman tables and the nibble tables to the decode RAM, build the block RAM table (below). (3) Special partners and the common art load as today (not part of ART75). The idx 0 and 8 files are for their own modes. Disc time (MODELLED): 4 files, 1.72 MB MVT4, at 2x (300 KB/s) about 5.7 s; MVT5 la 1.43 MB about 4.8 s.

**RAM tables per character (work RAM, MODELLED sizes from the built files, Venom):**
| Table | Source | Size |
| --- | --- | --- |
| block RAM table: key u32 (`code << 12 | (nx - 1) << 8 | (ny - 1) << 4`) and first slot u16, sorted | built from the block table at open | 6 B x nblocks (Venom 3,957: 23.7 KB; worst file 4,076: 24.5 KB) |
| Huffman decode tables (canonical counts and symbols), MVT4 | built from the file tables | 8 x 544 B = 4.3 KB |
| same, MVT5 left / la | 4 byte tables + 16 or 256 nibble tables of (16 counts + 16 symbols) | about 2.7 KB / 10.4 KB |
| dictionary | file | 16 KB (MVT4) or 1 KB (MVT5) |
| tile index (length bytes, group bases) | read in place from the cart | 0 (it lives in the cart file: Venom 13.2 KB + 3.3 KB) |
Four files: about 4 x (24 + 4.3 + 16) = 177 KB for MVT4, 4 x (24 + 15 + 1) = 140 KB for MVT5 la.
The tile cache keeps the scale flag with each cached tile (flag = virtual code, free).

**Sprite draw rule (T5: every fighter block is shrunk).** MIXED.md section 6 applies unchanged; summary and the T5 differences:
1. For each block of a frame record (code with bank, nx, ny): binary search the block RAM table (11 to 12 steps). Cache the answer in the frame cache entry (the whole frame, once). Found: slot s, stored width `w = round(16 nx sx)`, `mx = ceil(w / 16)`, rows likewise, tiles `vtop + s + ty * mx + tx`.
2. Draw one VDP1 scaled sprite per stored tile (16 x 16 texture, pen indexes and the block's CRAM bank as today): destination edges along x `round(16 i / sx)` to `round(16 (i + 1) / sx)` from the block's near edge, clipped to `16 nx`; for sx = 0.75 that is 21 or 22 pixels; the same along y. Nearest neighbour is the VDP1 scaled sprite's. Blank slots (length 0): skip the quad.
3. Pad texels of the last column and row are pen 0 (transparent). Flip: the texture is stored unflipped; for a horizontal flip measure the quads from the far edge (`R - e1` to `R - e0` with `R = 16 nx`) and set the sprite's flip; the same for vertical. Block position unchanged.
4. **Not found (new in T5):** a block that is in no table: if its tile codes are stored full (the 1 to 31 full tiles a file), draw as today; otherwise draw nothing and bump a counter `art75_miss` (the Yaba check for the INFERRED naming: it must read 0 on the routes). Alternates: alternate table, then base.
5. Draw order unchanged; stored tiles are about 0.56 of the full tiles where blocks are 4 x 4 or larger, about 1.0 for the small ones (1 x 1: 1,569 of Venom's 3,957 blocks), so the quad count falls only on large blocks.
6. Frame cache: store per frame the first slot per block and the shrunk or not result; the table search then runs once a frame record.

**Reference host code:** `art75_build.py read()` (tile decode and block table), `mixed_look.py` (`axis_map`, `draw_block`) for the quad rounding.

## 8. Proved against inferred, open items

PROVED (HOST): all 19 files round trip (every stored tile and block compared with the plan, 0 failures in three formats); every tile of every file set is stored full or inside a stored block (`art75_cover.py`: 0 missing); sizes are the real encoder's file bytes; the levers' ladder is built, not modelled, except where marked.
INFERRED / MODELLED: whole match totals (fixed rows from FIT-TRUTH, common art and partner rows scaled by a measured ratio on the resident and scan sets, gating scaled), decode cycles (cost model, not run), naming the unreferenced tiles (assumes the scan finds every record that draws them), the disc read time, RAM table sizes (from file counts; no Saturn build).
OPEN: (1) the loader and sprite change for MVT4/MVT5 (Saturn lane); (2) a decode time number for the nibble coder (Yaba or hardware), which decides MVT4 against MVT5; (3) per partner frame lists (partners at 75 stay unproven; the new coder alone saves about 6.5 pages on them); (4) trimmed tiles (-6, not built); (5) the idx0 and idx8 modes and the boss match's real sets need a route check for `art75_miss`; (6) the common art fight set as an MVT5 file (only the ratio on the resident set is measured); (7) the time gated groups' loader (the 21.8 page gating) is still only modelled.

## 9. Tools (all `tools/gfx`, new)
`art75_lib.py` planner (all indices, alternates, `name_extras`); `art75_build.py` MVT4/MVT5 writer and reference reader (`--check`, `--pix none|left|la`, `--dict N`, `--extras`); `art75_cover.py` coverage check; `art75_partners.py` partner measurement; `art75_fit.py` whole match table; `art75_results/` number files (`build_*.json`, `fit.json`, `partners.json`, `cover.log`, build logs). Env as `mixed_plan.py` (`AW_PROG AW_TILES AW_SETS CODEC_WORK AW_ARTCENSUS FIT_ALLAN`) plus `ART75_SCAN` (`scan_frames.pkl` from `aw_scan_frames.py`, run once in the evidence folder). Run order: `aw_scan_frames.py`, `art75_build.py OUT --check` (and `--pix left --dict 256`, `--pix la --dict 256`), `art75_cover.py`, `art75_partners.py`, `art75_fit.py`.
