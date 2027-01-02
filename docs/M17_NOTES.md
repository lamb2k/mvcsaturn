# M17 development

M17 is the next development build. The [M16 test disc](M16_NOTES.md) remains the public baseline. The M17 work includes compiled SH-2 objects, host comparisons and private guest tests in Ymir. No linked M17 disc or physical Saturn results yet.

## Load for the selected match

Use the confirmed stage, both ordered teams and both assists. The selector reads the opening game RAM snapshot. It never uses a controller history to choose the bank.

| Ordered teams | Assists | Stage | Bank | Game-data keys | Packed bytes |
| --- | --- | ---: | --- | ---: | ---: |
| 18/36 vs 38/40 | 16/56 | 3 | combined | 2,283 | 83,948 |
| 18/36 vs 38/2 | 16/56 | 3 | opening_run | 1,753 | 67,768 |

For any other match, load normally. Recheck the selection, registered entries, stage arena and pool ownership before substitution. Keep the ordinary demand path. One recording with partner 40 still missed 43 of 1,725 ranges. Both plans fit the existing experimental 16/35/7 sector transfer. The selector alone cannot install a bank.

The native C selector matched the Python planner on 11 recorded openings including two fallback cases. The SH-2 selector compiles to 162 bytes of text. Five earlier bank deliveries matched the expected sector hashes. Changing the partner in the opening snapshot rejected all five.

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

## Native stage selection in the slow-drive model

The experimental stage reader now links the C selector. It checks the ordered roster, assists, stage, game mode, prior completion flags and arena state before the seek. Only the bank for partner 2 is installed. Partner 40 has a host plan but must still use the ordinary stage. A mismatch after selecting the substituted view is an error.

The harness places the driver in the first 1,024 bytes of the final reserved arena page at 0x027f9000. The 926-byte text is padded to 928 bytes for installation. The view word at 0x027f93fc clears on use. The last 24 tables grow down to 0x027f9400. Check the table count, reject overlapping data tags before injection, and verify the bytes written. Discard the earlier measurements at 0x027f3c00, where a cached copy of key 1089 overlapped the driver.

At the original gran_poll seek call 0x0600fbde the harness redirects the slave to 0x227f9000. The guest selects the view before calling d_seek at 0x0601e3c0. At 0x0600fc10 use the linked stage_read entry at 0x227f90b0. The SH-2 executes selection, seek, reading, verification and normal fallback. The harness still supplies the temporary disc view, checks registration order and dispatches the other reader and audio hooks. There is no physical layout for both banks yet. Test failure recovery, invalidation and rematches before using this in a playable build.

Run `python -B m17_delivery.py CONTROL TRIAL DRIVE ORIGIN` with the earlier pinned capture for each selected bank and stock for fallback. The bank17.tsv fields are entry field, return field, view ID, next sector, arena top, second team as a big-endian word, code address and tail table count. Use the full match_prediction.py comparison with the passive recordings as well.


| Input | Partner | Earlier → selector | Fight fields | Fields after update 1,500 | Long holds | Held fields | Longest | First music | Effect starts |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 39600 | 2 | pinned 510 → 519 | 6,336 → 6,364 | 4,329 → 4,365 | 19 → 21 | 899 → 947 | 112 → 112 | 1,321 → 1,317 | 314/314 |
| 65000 | 2 | pinned 511 → 520 | 4,910 → 4,913 | 3,187 → 3,186 | 5 → 7 | 210 → 270 | 50 → 50 | 1,016 → 1,017 | 322/322 |
| 65000 | 40 | stock 479 → 521 | 5,343 → 5,399 | 3,267 → 3,269 | 14 → 14 | 552 → 563 | 63 → 64 | 962 → 939 | 321/322 |

All three comparisons matched game state for 4,000 updates and every saved RAM snapshot. No music underruns were recorded. The two selected runs read three stage chunks during fields 7148–7197. The fallback read the original 16 sectors during fields 7173–7190. All 651 observed snapshots through field 10299 retained the adjacent key 1089. Its later use crossed fields 10298–10299 without drive activity.

The selector preserved the pinned game-data read counts (2 and 0), program reads (49 and 10) and tile misses (313 each by the same keys). Upload sets and sound key-on order varied. Fallback misses changed from 293 to 221. Relative to passive inputs 495 and 496, the selected runs reduced long holds from 57 to 21 and 15 to 7. The first still fails the effect-order check at indices 282 and 283. The second passes that comparison. Neither beats the fixed pinned case on long holds. This isolates a working selection mechanism, with no sustained speed win from selection itself.

## One program in the opening transfer

Use the four sectors at ROMD 5412, leaving the data starting at byte 4 unchanged through byte 779. The first word covers the modified block. The program 58 packet occupies 6,136 bytes and its SH-2 adapter occupies 796, leaving 480 bytes. The harness applies the same block to the emulated reader and its reference in memory. The original image is unchanged.

At the first checked rd_go for those four sectors, redirect the transfer and its caller's buffer pointer into the last 8 KiB of program slot zero at 0x202369e0. Verify the owner, original data and all 8,192 transferred bytes again before use. The ordinary keep_load miss at 0x0028e494 for group 58 and slot 0x02797000 is the only eligible call. The enabled path enters m17_program at 0x202384e4, calls the original cache first, checks the packet, decompresses four pages and calls the original relocation routine. Compare all 8,192 bytes before relocation, 7,552 after it, the range pointer and the returned stack. A failed decoder must return a miss so the original disc path can run. The disabled control uses the same block, destination for the opening read and guest stage selector. It leaves the call untouched.

Use `python -B m17_delivery.py DISABLED ENABLED ENABLED_DRIVE ORIGIN --program`. The pg237.tsv columns are event, display field, update counter, enable flag, R0 and stack pointer. The harness records returned only after its byte checks pass. Confirm identical carrier and request timing, and check every transfer overlapping the four original program sectors beginning at OVL 499. Compare all 4,000 updates separately with the passive and pinned cases. The native host decoder test also tried flipping the low bit of each of 6,136 packet bytes individually. Every accepted result matched the source and all output guards survived. A production path still needs lifetime protection for slot zero and revocation across match changes.

| Input | Disabled → enabled | Program reads | Fight fields | Fields after update 1,500 | Long holds | Held fields | Longest | First music | Meter hitch increments |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 39600 | 524 → 522 | 49 → 48 | 6,364 → 6,362 | 4,362 → 4,364 | 21 → 21 | 952 → 960 | 98 → 111 | 1,316 → 1,316 | 810 → 795 |
| 65000 | 525 → 523 | 10 → 9 | 4,908 → 4,921 | 3,182 → 3,190 | 5 → 6 | 208 → 237 | 50 → 45 | 1,016 → 1,025 | 710 → 724 |

**Reject the program 58 change for gameplay.** In both pairs the carrier arrived at field 7066 and demand came at 7298. The disabled run finished reading the program at 7309. With the adapter, the guest decoded and relocated by 7305. The next game update advanced from 7310 to 7306. This local saving did not improve sustained speed. Use the disabled controls because the redirected opening buffer alone affected timing relative to 519 and 520.

All four runs matched the same gameplay and program request sequence for each input, with identical saved game RAM. Effect starts remained 314/314 and 322/322, with no music underruns. The second input had 29 → 30 late effects. Sound key-on order changed in both pairs. Both 39600 runs still fail strict effect order against passive, both 65000 runs pass. Fetches without an upload fell from 313 to 241 on each input. The sets of uploaded graphics changed and visual parity remains unverified.

**Next target.** At update 3,000 on 39600, programs 33, 40, 39, 26, 14 and 43 arrived together in all four traces 510, 519, 522 and 524. Their 32 sectors overlapped 73 of 112 held fields in 519. The host size estimate from program_residency.size_of totals 45,744 bytes with a shared header. This needs a separate memory budget. At updates 3,522, 3,524 and 3,525 program 11 was read three times, overlapping another 52 held fields on 519. Investigate slot competition with 18 and 233 before spending more space on one-use programs. Neither opportunity implies a saving on 65000.

## Giving a small program a cartridge slot

The selected bank has four low RAM execution slots. Program 14 needs 12,048 bytes by the selector and reads 12,288. On input 39600 the ordinary picker gave it 53,248 bytes at update 3,000. With 4 also resident, three programs (11, 18 and 233) kept replacing one another in two slots. Repeated copies cost time even when they avoid the disc.

Use build_m17.py to assemble demand_slot.s as slot17.bin and create stock17.bin for comparison. The stock control replaces only the comparison against group 14 with a comparison against −1. Both run the wrapper on the emulated SH-2. Each passed 2,160 host picker cases. The private recorder installs the 60 bytes at 0x06026b84 after checking all 148 bytes of padding. Only while the partner 2 bank is installed, redirect R3 at the synchronous call 0x0601698e, checking the original 0x060227b4 target. The asynchronous caller stays unchanged. A failed cartridge search can still use the original picker. The recorder checks the returned stack and writes the entry and exit fields, one-based step, group, selected slot and cartridge-path flag to slot238.tsv.

| Input | Disabled → enabled | Program reads | Fight fields | After update 1,500 | Long holds | Held fields | Longest | Meter hitch increments |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 39600 | 528 → 526 | 49 → 45 | 6,365 → 5,881 | 4,359 → 3,875 | 22 → 18 | 955 → 822 | 96 → 86 | 804 → 770 |
| 65000 | 529 → 527 | 10 → 10 | 4,884 → 4,884 | 3,164 → 3,164 | 4 → 4 | 166 → 166 | 50 → 50 | 715 → 715 |

**Keep this candidate for further tests.** At 39600 the first 35 synchronous selections matched. The next call at field 11253 put 14 in cartridge slot 4 instead of low RAM slot 0. From update 3,522 to the end, the three competing groups went from 200 saved-copy restores and three reads to one read of 11. The full fight avoided two reads of 11 and one each of 1 and 209. The wrapper ran 430 → 60 times. The five-update interval starting at 3,522 took 125 → 62 fields. The full 484-field saving includes the time spent copying and relocating programs. Four avoided disc commands alone do not explain it.

Both inputs matched 4,000 game updates, 41 saved RAM samples, game-data requests and missed tile counts by key. At 65000 no call needed group 14. All 11 wrapper calls and the raw recorder streams matched. The control matters. Against the earlier 520 without the wrapper, even this input changed from 4,913 to 4,884 fields and first music moved from 1,017 to 1,032. No speed gain on 65000 is attributed to the new slot assignment.

**Open regressions on 39600.** The placement comparison passes. The strict comparison against passive 495 still rejects the different lookup order. One whole-RAM hash differed at update 3,443. Recorded picture changes fell from 1,251 to 1,220 and uploads changed from 29,859 to 29,635 with different key sets. Require visual review. All 314 effects started in both arms with no music underruns. First music was unchanged at 1,316. Twenty start positions differed, late starts rose from 58 to 59 and total late ticks rose from 1,526 to 1,590. Effect 448 waited 30 → 58 ticks. The first 172 waited 27 → 48 and its second start moved from on time to ten ticks late. On 65000 all 322 effects started and the schedule matched the wrapper control. Test protecting 172 before changing general audio scheduling.

### Possible prefetch of programs 39 and 40

The programs share ten contiguous sectors at OVL 414, in reverse demand order. When slot zero holds 18, the slot has 20,480 unused bytes starting at 0x202341e0, exactly enough for both. This conflicts with the discarded program 58 adapter. A new reader must invalidate its copy on slot reuse, verify both programs, and avoid delaying other requests.

The host screen looks for the rising edge of both 0x440 pad bits, an inactive second fighter and two gauges of at least two on the most recent 100-update RAM sample. Live gauges at the trigger are unknown. The screen checks the slot owner and bounds the first drive gap by the earliest new command or program miss. It uses hindsight to measure opportunity. It cannot decide when the next sound or data request will arrive.

* On 23 partner 2 recordings (495–511, 514–515, 519–520, 524–525), all 12 replays of 39600 signalled at update 2,982 before the 33/40/39 burst at 3,000. The gap ranged from 2 to 23 fields. The other 11 replays used 65000 and showed neither event. These are only two input histories. On 519 the gap was 22 fields and the 72 comparable ten-sector commands took 14–15 fields. On 526 the gap was 19, but the two reads overlapped only nine long-hold fields.
* On six additional partner 40 inputs, 17100 signalled at update 2,235 with only six fields available before the next command. The burst came at 2,255. The signal missed bursts at 1,659 on 23000 and 2,626 on 35000. Inputs 3948, 8240 and 30200 had neither. Keep this hypothetical trigger out of the game.

Run `python -B m17_slots.py IMAGE TRIAL DRIVE ORIGIN --against-control CONTROL CONTROL_DRIVE` for the paired test. Use `--adapter` for the enabled run alone. For the independent check use `python -B m17_slots.py IMAGE RECORDING DRIVE --screen LAST` on the full raw recordings, with 4100 for 17100 and 4000 for the other five.

## Reproduce

From [tools/bench/m16_cache](../tools/bench/m16_cache), use expanded private recordings and the local image. The existing [benchmark notes](../tools/bench/m16_cache/README.md) describe the input origins, recording formats and pinned transfer.

```
python -B build_m17.py PATH_TO_SH_ELF_GCC NEW_PRIVATE_DIRECTORY
python -B m17.py IMAGE --input-39600 PASSIVE_A PINNED_A DRIVE_A --input-65000 PASSIVE_B PINNED_B DRIVE_B
python -B roster_plan.py COMBINED_RUN OPENING_RUN --delivery
python -B -m unittest discover
```

The build compiles the selector, stage and program adapters and both telemetry objects, requiring the M17 label to be the sole telemetry difference. The ordinary maker retains M16 and its release checksums. Run test_m17_meter.c with and without MVC_M17, plus test_m17_bank.c, test_m17_program.c and test_opening_tiles.c as separate host executables.

For the rejected test, add `--opening-tiles tiles.bin` to the pinned match_prediction.py command. Compile opening_tiles.c with the stage_effects.c flags and TRIAL4_OPENING. Link at 0x027f4200 with entry _opening_tiles and extract .text (88 bytes). After the 412-byte stage routine, use offset 512 for the callback. Place 13 sorted big-endian keys with 128-byte records at 0x0274f8cc. This leaves 128 bytes before the next page. Verify stage sum `d12ccb01`. No extra sectors are read relative to pinned.

The private harness redirects all slave fetch calls at 0x060a3706 after the checked stage installation through update 160. The SH-2 runs the normal fetch first, then consults the records only for a missing result. The harness records entry field, return field, update, key, return code and source pointer at 0x060a370a in tile233.tsv. Verify those against slots.bin. Both runs matched all 1,148 and 1,124 calls. Harness dispatch is uncharged. No frame-by-frame visual comparison, listening test, parked report check or physical Saturn measurement is implied.
