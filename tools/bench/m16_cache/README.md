# M16 cache experiments

Development branch only. The release build does not import these tools.

Both SH-2 experiments study the competition between cached program sections and data reads. When a data allocation fails repeatedly, the game can give up a saved program section. If the next move needs it again, another disc read can stall the fight.

* **epoch** restarts the count on the next failed placement after a successful program save or reuse. This affects the allocation failure path throughout a fight.
* **save** clears the failed placement count only when a program save succeeds and four or more failures have already accumulated. It preserves the reuse stamp and leaves ordinary data allocations alone.

## Check the source

Run `python -B tools/bench/m16_cache/cache_trial.py PATH_TO_COMPILER` on Windows with the same compiler root as the M16 maker. This assembles and checks both experiments in a temporary directory. It requires no game data.

For a local benchmark, `cache_trial.experiment(sections, symbols, name, compiler)` takes the original section map and symbol address dictionary from the M16 linker. It returns a separate section map for one experiment. The code checks the original layout, assembled bytes and relevant symbol addresses. The two experiments are mutually exclusive. The assembler fill between routines has no meaning in the linked program and must never replace existing code.

Compare identical inputs, fighter state and read requests before comparing elapsed refreshes. Check the longest holds, their count, sound starts, late sounds, graphics and the fight report separately. Emulator results do not establish physical Saturn performance.

## Reclaimable preload pages

`preload.c` contains the independent reader experiment. Its directory and packed slices share a 35-page budget. A caller must verify the complete immutable block, serialize lookups with changes of ownership and revoke each page before reusing it. A lost directory invalidates the entire block. A partial answer is scratch data. On failure, discard it and use the ordinary reader. The runtime still needs its own ownership and integrity checks.

Run the host test in a temporary directory using a C compiler. For example, in a Visual Studio developer prompt, run `cl /W4 /WX /O2 PATH_TO_TEST_PRELOAD_C` and then `test_preload.exe`. The test constructs its input in memory. It checks slice bounds, compressed references, multi-sector reads, damaged data and page reuse. It does not require a disc or measure gameplay speed.
