# Phase 1 first gate: verdict

2026-11-15. Hardware UNRUN. Sources: [FIT-CODE.md](FIT-CODE.md) (code), [FIT-ASSETS.md](FIT-ASSETS.md) (graphics,
sound, disc). Every number there carries its tier; this page only combines them.

**Verdict: RISKY, not NO-GO.** MvC fits a Saturn with the 4 MB cart only as a match-at-a-time design: per-character
overlays for code, data, art and voices loaded from CD at character select, a compressed sprite-tile cache, voices at
12 kHz and music as CD audio. A port that keeps the whole game resident does not fit.

## Against AvP

| | AvP (shipped) | MvC |
| --- | --- | --- |
| Reachable 68000 code | 407 KB | 714 KB |
| Lifted SH-2 code, whole game | 1.83 MB (4.49x) | 3.69 MB (5.17x) |
| Heaviest character art | 3,501 tiles | 10,672 tiles (Venom) |
| Art for one match | about 1 MB (ASSUMED, from its character tile counts) | 5.4 MB raw, 2.5 MB compressed |

MvC is about twice AvP in code and three to five times in art per match.

## One match, modelled (6 MiB = 2 MiB work RAM + 4 MiB cart)

| Item | Size | Where |
| --- | --- | --- |
| Resident lifted core (kernel native) | 0.5 MB | high work RAM (fast) |
| Four characters' code and data | 0.3 to 0.9 MB | high RAM for hot paths, the rest in low RAM / cart |
| ROM tables the logic reads | 0.4 MB (lower bound) | cart |
| Character art, compressed, plus assists and shared | 2.5 MB | cart, decoded into a VDP1 tile cache |
| Voices for the match | under 0.5 MB at 12 kHz | SCSP sound RAM |
| Total in work RAM + cart | about 3.7 to 4.3 MB of 6 MB | |

Space fits. Speed is the risk.

**Correction, 2026-11-15 (lane interp, [NATIVE-INTERP.md](NATIVE-INTERP.md), MODELLED):** the busy-frame figures
below were about twice too high. The lifter gives each function entered by fall-through a copy of everything it
reaches (696 functions, 1.33 MB of the 3.69 MB), and the gate divided that copy's cycles by the few instructions the
function owns. Corrected, the busiest frames are 40 to 41% of a 60 Hz frame before cache fills and 47.5 to 48.2% with
them, all hot code in high RAM (cart 90%, low RAM 98 to 99%). The move-script interpreter is about 2% of that frame,
not 20%; measured in the SH-2 interpreter it is 10,436 cycles, and the corrected model still reads it 43% high, so
the correction is conservative for the one unit checked. Hot code for 99.9% of modelled cycles fits in 427 KB of fast
RAM once the lifter's duplicate tails are removed. Speed is still the main risk, but with room.

## The risks, in order

1. **CPU time.** The busiest frame models at 86% of a 60 Hz frame with all hot code in fast RAM, and over 100% if
   any of it runs from low RAM or the cart. AvP showed slow-RAM code runs 2 to 3 times slower on a console. Ways in:
   native C for the move-script interpreter (20% of the busiest frame) and the top 50 functions (74%), a cheaper
   lifter memory path, and pinning the per-frame code in high RAM.
2. **Fast RAM is 1 MB.** The resident core, the hot per-character code, the tile decoder and the frame snapshot all
   compete for it.
3. **Drawing at 60 fps.** Up to 898 sprite tiles a frame. Fine at 30 fps on the assumed VDP1 fill rate, unmeasured
   at 60.
4. **Sound quality.** Voices at half rate need a listening check.
5. **Coverage.** Only stage 1, 4 routes and 1P were measured. Hidden characters, the boss, other stages and 2P may
   need more code and art. Numbers are lower bounds.

## What would make it NO-GO

Code that must run from low RAM or the cart in a busy frame, a tile decoder too slow for the cache's misses, a VDP1
fill rate under the assumed one, or a later stage or the boss far heavier than stage 1.

## If the owner goes on

Phase 2 starts with the two cheapest risk-reducers, before the full translator:
1. A Saturn timing probe on the emulator, then the console: VDP1 fill for MvC-sized sprites, and the tile decoder.
2. The region-aware cost model from AvP, then the move-script interpreter as native C to measure the real gain.
