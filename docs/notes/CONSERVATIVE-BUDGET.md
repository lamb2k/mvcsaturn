# Conservative budget (no console probe)

2026-11-15. The owner can't run the probe disc on a console ("I can't probe build what we can conservatively"), so
until a console result exists every value the probe was meant to measure takes its worst plausible figure, and every
build passes the static hardware gates instead. Sources: [GATE-1.md](GATE-1.md), [FIT-ASSETS.md](FIT-ASSETS.md),
[FIT-CODE.md](FIT-CODE.md), [NATIVE-INTERP.md](NATIVE-INTERP.md), [PROBE-1.md](PROBE-1.md).

## What AvP measured on a real Saturn

AvP ran on the owner's console, so its console results stand in for the probe (owner 11-15: "Use what we've learned
from AVP"). From AvP's notes (`AVP_PERF_HW_20261112.md`, `AVP_GAMESPEED_20261112.md`, `AVP_PERF_RECONCILE_20261110.md`
in lamb2k/avpsaturn):

- **Memory costs, calibrated against the console once and not fitted:** a 16-byte cache line fill costs about 7 clocks
  from high work RAM and 56 from low work RAM; the cart was ASSUMED at 6 to 10 clocks a 16-bit beat (48 to 80 a line);
  VDP1 VRAM 45 a write. With those costs a patched Ymir (`HW_MODEL=1`, kept in the AvP perf lane folders, outside git)
  reproduced the console's crowded-fight numbers. Stock emulators charge nothing for instruction fetch.
- **The console's slowness was placement, not the game.** 68% of AvP's master instructions ran from low RAM. Moving what
  the master and slave run into high RAM (hot functions, hot stack, the graphics RAM shadow) took the modelled crowded
  fight from 87% busy to 56% and the game tick to 60; the owner then judged the console build full speed. (Correction 2026-11-18, lane avpref: UNVERIFIED. No console TICK reading exists in AvP's notes; the "full speed" remark was about disc fix7n, which AvP's own model puts at about 41 to 48 ticks a second in the crowded fight. AvP has no console proof of a 60 tick or 60 pictures. See docs/notes/AVP-REFERENCE.md section 5.)
- **Game time is the tick clock.** The arcade catches up a late tick in the next frame; the port keeps that logic, so the
  game holds 60 ticks while pictures drop (AvP's console crowd showed 31 to 35 pictures a second, and it shipped). Measure
  ticks, not pictures.
- **VDP1 plotting was never the limit.** The slave's draw time was CPU work (the scroll 1 redraw), with plot waits at 0%. (Correction 2026-11-18, lane avpref: UNVERIFIED, no console reading of plot waits found in AvP's notes; treat as MODELLED.)
  Removing repeated work (a memo of that redraw) beat clever tricks.
- **What broke the first console boot** was static and is now gated on every build: VDP2 access cycles, the 352-wide clock
  change, SMPC command order, misaligned reads, loader corruption.

## Assumptions in place of console numbers

| Unknown | Value used | Source |
| --- | --- | --- |
| Low work RAM | 56 clocks a line fill (8x high RAM) | AvP, calibrated on the console |
| Cart | 80 clocks a line (10 a 16-bit beat), top of AvP's range | AvP, ASSUMED; conservative end |
| Cost model error | +50% on every modelled frame figure, until the frame runs in AvP's HW_MODEL Ymir | the one cross-check read 43% high |
| VDP1 plotting | scaled from AvP: plot waits were 0% on the console (UNVERIFIED, see correction above); MvC draws up to about 2.5 times AvP's sprites | AvP console, MvC FIT-ASSETS |
| Tile unpack | row scheme, 378 cycles a tile (MODELLED) | PROBE-1 |
| Art size | observed worst match, row scheme 0.62 of raw | synthetic tiles so far; codec lane measuring real |

## Rules that follow

1. **No per-frame code outside high work RAM, and the stack and graphics shadow there too** (AvP's fix7p1 placement).
   The placement plan is a gate: zero functions of the busiest frames' 99.9% set in low RAM or the cart.
2. **Busiest frame at most 70% of a 60 Hz frame, modelled, after the +50%.** Today about 48% modelled, so about 72% with
   the margin. The next native rewrites (object list build 0x24748 first) bring it under. Once a build boots, the frame
   runs in AvP's HW_MODEL Ymir, which replaces the +50%.
3. **Game logic keeps the arcade's tick and catch-up.** Pictures may drop in heavy frames, as AvP's did on the console;
   the game never slows. Measure TICK per 60 vblanks.
4. **Static hardware gates on every disc**, as AvP's release ran them: `kit/tools/vdp2_cycle_check.py`,
   `kit/tools/align_gate.py`, `kit/tools/loader_replay.py` with multiplicative sums, SMPC order, boot data addresses.
5. **Remove repeated work first** on the slave's draw (memoise unchanged layers and rows) before anything clever.
6. **Voices at 12 kHz, music as CD audio,** per FIT-ASSETS.

## Memory, worst match

| Region | Size | Holds | Worst case | Room |
| --- | --- | --- | --- | --- |
| High work RAM | 1 MB | hot code (99.9% set) 430 KB, game RAM image 64 KB, stacks, tile decoder, VDP1 snapshot | about 0.6 MB | about 0.4 MB |
| Low work RAM | 1 MB | the match's cold code | 0.5 to 1.0 MB | 0 to 0.5 MB |
| Cart | 4 MB | art (5.4 MB raw x 0.62 = 3.35 MB), ROM tables the logic reads (0.4 MB lower bound, x1.5 = 0.6 MB) | 3.95 MB | about 0 |
| VDP1 VRAM | 512 KB | 3,072-tile cache (384 KB), command lists | about 0.45 MB | small |
| Sound RAM | 512 KB | the match's voices at 12 kHz | under 0.5 MB | small |

**The cart is the gap.** The worst match fills it with nothing to spare. Levers, none needing a console:
- a denser tile codec with the same per-tile decode speed, measured on real tile statistics (next lane);
- art for partners and the shared pool loaded per use from CD into a smaller slot;
- measured ROM table reads per character instead of the 1.5x margin.
Target: worst match at most 3.6 MB in the cart (10% spare).

**Update, 2026-11-15 (lane codec, [TILE-CODEC.md](TILE-CODEC.md), real tiles from MAME; cycles MODELLED):** the cart
gap is closed. On real art the row scheme is 0.70 of raw, not 0.62, which would have put the worst match at 4.53 MB.
The new `hrd` codec (a per-character half-row dictionary, SH-2 assembly decoder) is 0.436 of raw at 323 cycles a tile:
worst match 3.16 MB in the cart including dictionaries, index and 0.6 MB of ROM tables, 0.44 MB under the 3.6 MB target.
Its tables take 84 KB of high work RAM. Decoding runs on the slave SH-2 with the draw, as in AvP, so its worst frame
(334 misses: 22% of a frame, 34% with the margin) does not add to the master's game tick. Still open: hidden
characters and real partner sets; if every tile of four character regions had to be resident it would be 4.13 MB.

## What a console run would change

Any console result replaces its row above, with a dated line. If the owner gets a console run later, the probe disc
is ready (`PROBE-1.md`).

**Update, 2026-11-18 (lane hwmodel2, [RUNTIME.md](RUNTIME.md) section 58; MODELLED-YMIR, not a console):** the frame ran in AvP's HW_MODEL Ymir, so the +50% in the table above is replaced by a measured ratio. Picture work (build plus decode ahead, percent of a tick) in Ymir against dsim (6_v1, margin 1.0): pair_00_01 43.7 and 58.6 against 39.7 (ratio 1.1 and 1.5); pair_32_31 128.0 and 112.5 against 54.9 (2.3 and 2.0); worst four 103.0 against 65.6 (1.6); from the first fight frame the ratios are 1.5 to 3.2. The factor to use is **2.0** (it covers pair_32_31 in the steady window; +50% covered one route of three), and **2.5 to 3.0 from the round start**. Late pictures in Ymir are 1 to 20 percent of the 30 slots against 0.5 to 2 in dsim. Two port faults that this run found and fixed or measured are listed there: the slave's GFS_Init masked the master's vblank (fixed), and ROM longs at 2 mod 4 (fixed); the demand loaded ROM piece cache (24 frames) costs 32 to 67 percent of the game ticks in Ymir (34 to 20 ticks a second of 60 on three routes), 80 frames lose 10 to 18 percent (open).
