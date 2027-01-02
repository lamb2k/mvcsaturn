# M16 cache experiments

Development branch only. The release build does not import these tools.

These SH-2 experiments study the competition between cached program sections and data reads. When a data allocation fails repeatedly, the game can give up a saved program section. If the next move needs it again, another disc read can stall the fight.

* **epoch** restarts the count on the next failed placement after a successful program save or reuse. This affects the allocation failure path throughout a fight.
* **save** clears the failed placement count only when a program save succeeds and four or more failures have already accumulated. It preserves the reuse stamp and leaves ordinary data allocations alone.
* **guard** checks the selected program section just before eviction. If the copy is in low RAM and its last use was at most two program lookups ago, it defers eviction for up to eight failed placements in that period of pressure. A change of reuse stamp resets the counter as usual.
* **cost** runs the same address and age checks but always evicts. Compare it with the original first, then compare **guard** with **cost** on the same inputs. Both variants assemble from `turn.s` and differ by one immediate operand.

## Check the source

Run `python -B tools/bench/m16_cache/cache_trial.py PATH_TO_COMPILER` on Windows with the same compiler root as the M16 maker. This assembles and checks all variants in a temporary directory. It requires no game data.

For a local benchmark, `cache_trial.experiment(sections, symbols, name, compiler)` takes the original section map and symbol address dictionary from the M16 linker. It returns a separate section map for one experiment. The code checks the original layout, assembled bytes and relevant symbol addresses. The variants are mutually exclusive. The assembler fill between routines has no meaning in the linked program and must never replace existing code.

Compare identical inputs, fighter state and read requests before comparing elapsed refreshes. Check the longest holds, their count, sound starts, late sounds, graphics and the fight report separately. Emulator results do not establish physical Saturn performance.

## Reclaimable preload pages

`preload.c` contains the independent reader experiment. Its directory and packed slices share a 35-page budget. A caller must verify the complete immutable block, serialize lookups with changes of ownership and revoke each page before reusing it. A lost directory invalidates the entire block. A partial answer is scratch data. On failure, discard it and use the ordinary reader. The runtime still needs its own ownership and integrity checks.

Run the host test in a temporary directory using a C compiler. For example, in a Visual Studio developer prompt, run `cl /W4 /WX /O2 PATH_TO_TEST_PRELOAD_C` and then `test_preload.exe`. The test constructs its input in memory. It checks slice bounds, compressed references, multi-sector reads, damaged data and page reuse. It does not require a disc or measure gameplay speed.

## Compare two emulator runs

Use `python -B tools/bench/m16_cache/compare.py BASELINE TRIAL` with two unpacked M16 diagnostic directories. Both must come from the same scenario and drive model. This is an offline tool for the instrumented Ymir recorder. The on-disc fight report does not generate these files.

Each directory supplies `step.tsv`, `visible.bin`, `ranks.bin`, `keep.tsv` and `voices.tsv`. The reader expects steps 0 through 4000. For two extended runs, supply `--last 4100`. It verifies all steps and the complete ordered data and program requests, including any extension. A change in pad input, combat columns or fighter hashes stops the comparison.

Elapsed time covers steps 5 to 4000 in refreshes. The second time window starts at step 600. The tool counts closed intervals of at least 30 refreshes between changes of the displayed picture. Cache misses and sound events use the first window, excluding its end. Late sounds started more than one tick after their due time. The output reports clip order and full sound schedule separately. Whole-memory hashes can differ even when the fighter hashes match. A successful comparison does not certify identical graphics or audio.

For each cache, `misses_after_request` counts misses on a key requested before, including earlier hits. The subset `misses_after_miss` counts keys that already missed at least once. Both include warm-up in the history. A data key is the exact starting sector, offset and length. A program key is the section number. Overlapping ranges can have different keys. These are cache outcomes, not counts of physical disc commands.

The change counts compare outcomes at the same request index. The first changed hit or miss uses a zero-based index in the full stream. Requests inside only one timing window count as `window_shifts` and do not contribute to hits gained or lost.

Run `python -B tools/bench/m16_cache/test_compare.py` for synthetic regression tests.
