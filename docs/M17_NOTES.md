# M17 development

M17 is the next development build. The [M16 test disc](M16_NOTES.md) remains the public baseline. The M17 work includes compiled SH-2 objects and host comparisons. No linked M17 disc or physical Saturn results yet.

## Load for the selected match

Use the confirmed stage, both ordered teams and both assists. The selector reads the opening game RAM snapshot. It never uses a controller history to choose the bank.

| Ordered teams | Assists | Stage | Bank | Game-data keys | Packed bytes |
| --- | --- | ---: | --- | ---: | ---: |
| 18/36 vs 38/40 | 16/56 | 3 | combined | 2,283 | 83,948 |
| 18/36 vs 38/2 | 16/56 | 3 | opening_run | 1,753 | 67,768 |

For any other match, load normally. Recheck the selection, registered entries, stage arena and pool ownership before substitution. Keep the ordinary demand path. One recording with partner 40 still missed 43 of 1,725 ranges. Both plans fit the existing experimental 16/35/7 sector transfer. The selector alone cannot install a bank.

The native C selector matched the Python planner on 11 recorded openings including two fallback cases. The SH-2 selector compiles to 162 bytes of text. Five earlier bank deliveries matched the expected sector hashes. Changing the partner in the opening snapshot rejected all five. The new selector has yet to run in a linked game.

## What still stalls

These are private slow-drive Ymir comparisons on Trial 4, standard cartridge timings, with 4,000 matched game updates per input. The pinned experiment carries three effects with the stage. Long holds are completed picture gaps of at least 30 fields. The game-data column excludes programs, graphics, music and sound effects.

| Input | Experiment | Game-data reads | Fight fields | Long holds | Held fields | Longest | Effect starts | First music |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 39600 | Passive | 128 | 8,678 | 57 | 3,039 | 156 | 313/314 | 1,373 |
| 39600 | Pinned | 2 | 6,336 | 19 | 899 | 112 | 314/314 | 1,321 |
| 39600 | Tile fallback | 2 | 6,340 | 23 | 988 | 90 | 314/314 | 1,322 |
| 65000 | Passive | 31 | 5,367 | 15 | 552 | 63 | 321/322 | 1,057 |
| 65000 | Pinned | 0 | 4,910 | 5 | 210 | 50 | 322/322 | 1,016 |
| 65000 | Tile fallback | 0 | 4,928 | 7 | 274 | 50 | 322/322 | 1,033 |

**Programs.** On the pinned runs, 49 and 10 reads included 20 and one repeats. Program reads overlapped 457 held fields on the first input (277 first, 180 repeat) and 86 on the second (72 first, 14 repeat). In the 7,412-byte ROMD 5412 allowance, program 153 costs 6,744 bytes and overlaps 24 held fields on the first input alone. Program 58 costs 6,136 bytes and overlaps 11 fields on each. Test 58 first across both inputs. These are observed overlaps. Actual savings must include decompression, placement and eviction costs.

**Audio.** All six runs recorded zero music underruns. The pinned run on 39600 changed the order of effects 350 and 311. Both started on their due tick, one tick apart. Keep the strict comparison failed. The deadline model proposed no reversals on these passive and pinned runs. On a separate recording (502), it preferred 611 before 178 at field 8578. The actual 611 request expired at 8602 before its read finished at 8617. Test both deadlines and music lead before adopting this policy. Music start timing and audible parity remain open.

**Graphics.** Reject the tile fallback. Both runs served the 13 target keys once each and removed 53 failed fetches. Another eight keys accumulated 19 additional misses. Total fetches without uploads after update five fell from 313 to 279, but long holds increased on both inputs. On 39600 the effect check order also changed at indices 104 and 105 relative to pinned. The alternative host replay held six more keys while prefetching from the prior owners. All 251 targeted lookups hit on each trace without displacing a previously successful lookup. This assumes immediate successful prefetch and uses the last eligible committed picture in hindsight. A guest test needs a live trigger before the owner is released and must charge all extra work.

## Reproduce

From [tools/bench/m16_cache](../tools/bench/m16_cache), use expanded private recordings and the local image. The existing [benchmark notes](../tools/bench/m16_cache/README.md) describe the input origins, recording formats and pinned transfer.

```
python -B build_m17.py PATH_TO_SH_ELF_GCC NEW_PRIVATE_DIRECTORY
python -B m17.py IMAGE --input-39600 PASSIVE_A PINNED_A DRIVE_A --input-65000 PASSIVE_B PINNED_B DRIVE_B
python -B roster_plan.py COMBINED_RUN OPENING_RUN --delivery
python -B -m unittest discover
```

The build compiles the selector and both telemetry objects, requiring the M17 label to be the sole telemetry difference. The ordinary maker retains M16 and its release checksums. Run test_m17_meter.c with and without MVC_M17, plus test_m17_bank.c and test_opening_tiles.c as separate host executables.

For the rejected test, add `--opening-tiles tiles.bin` to the pinned match_prediction.py command. Compile opening_tiles.c with the stage_effects.c flags and TRIAL4_OPENING. Link at 0x027f4200 with entry _opening_tiles and extract .text (88 bytes). After the 412-byte stage routine, use offset 512 for the callback. Place 13 sorted big-endian keys with 128-byte records at 0x0274f8cc. This leaves 128 bytes before the next page. Verify stage sum `d12ccb01`. No extra sectors are read relative to pinned.

The private harness redirects all slave fetch calls at 0x060a3706 after the checked stage installation through update 160. The SH-2 runs the normal fetch first, then consults the records only for a missing result. The harness records entry field, return field, update, key, return code and source pointer at 0x060a370a in tile233.tsv. Verify those against slots.bin. Both runs matched all 1,148 and 1,124 calls. Harness dispatch is uncharged. No frame-by-frame visual comparison, listening test, parked report check or physical Saturn measurement is implied.
