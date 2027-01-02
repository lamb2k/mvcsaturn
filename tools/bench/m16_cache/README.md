# M16 cache experiments

Development branch only. The release build does not import these tools.

The next development build is [M17](../../../docs/M17_NOTES.md). Reuse these recordings
as controls. Keep the M16 release inputs and maker checksums intact.

## Fast and slow drive references

Both Ymir profiles use the standard cartridge timings. Fast approximates SAROO with a data rate of 1,275 sectors per second (`DSK_FACTOR=17`) and no added seek delay. Slow requests a 150 ms delay for both seeks and adjacent restarts (`DSK_SEEK=150 DSK_NEXT=150`) at 150 sectors per second. The delay applies once per command. The emulator rounds delays to drive ticks. Neither profile identifies a drive by brand.

For a reference from public Trial 4, use stage 3 at controller origin 8240. Run the command below separately with `--last 4100` for fast and `--last 4000` for slow. Read `runs[0].data_8k_fields`. It counts completed four-sector ROMD.BIN commands starting at or after step 5 and finishing before step 4000, including repeats. Each key is the number of 60 Hz refresh boundaries crossed.

| Profile | Reads | Refresh boundaries crossed (reads) |
| --- | ---: | --- |
| Fast | 105 | 0 (62), 1 (43) |
| Slow | 111 | 11 (6), 12 (89), 13 (16) |

A zero means the read finished within one refresh interval. The slow median spans about 200 ms. Some work runs concurrently with a read. Measure picture holds and sound separately before crediting a saved read with that much time. These recordings share an input origin but differ in fight hashes across drive models. Use a separate matched control within each model for performance comparisons.

## Budget for a fight without disc reads

Count every file, including music, effects and graphics. For a full test, begin before either player can act and end after the last playable update. The retained measurements below cover a fixed interval. They establish that the current build still needs the drive. A zero in a partial trace would not prove a complete fight. Check drive recording continuity, input, presentation, sound and the in-game report independently.

Run `python fight_budget.py IMAGE.iso --run DIR RECORDING.dsk 4000`, appending one `--run` per recording. Supply the expanded step.tsv and ldchk.tsv, original full drive log and matching public Trial 4 image. Use 4100 for 17100 and fast 8240. The default interval includes the field of update 5 and excludes the field of update 4000. Repeat with `--start 600` to exclude the opening. Count drive starts, including cuts and same-field completions, plus earlier starts still active at the left boundary. Count loader responses separately by completion field and take the union of (file, sector) pairs, rounding partial last sectors up. A long command can feed many shorter loader responses. The union measures a possible sector cache, not bytes simultaneously needed. The counts do not include earlier loads retained throughout the fight.

Public stage 3 in Ymir, standard cartridge timing. The two command columns include a single graphics carry-in at step 5 in every slow run and a music carry-in at 600 for slow 8240 and 35000.

| Model and input origin | Commands from 5 | Commands from 600 | Distinct KiB from 5 | Distinct KiB from 600 |
| --- | ---: | ---: | ---: | ---: |
| Slow 3948 | 416 | 365 | 2830 | 2364 |
| Slow 8240 | 310 | 265 | 2104 | 1708 |
| Slow 17100 | 328 | 288 | 2330 | 1966 |
| Slow 23000 | 281 | 225 | 2244 | 1712 |
| Slow 30200 | 232 | 186 | 2006 | 1526 |
| Slow 35000 | 487 | 420 | 3704 | 3306 |
| Fast 8240 | 276 | 230 | 2060 | 1684 |

Union across the six slow recordings of the same team and stage, in KiB.

| Start | Game data | Music | Effects | Program | Graphics | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 1888 | 1452 | 584 | 560 | 246 | 4730 |
| 600 | 1872 | 1452 | 502 | 508 | 34 | 4368 |

Add `--compact` with ranks.bin from each run. For **game data only**, collect every recorded logical cache load, including hits, from step 5 to 4000. Split multi-sector loads, including the 4160-byte piece path. For each logical sector take the smallest interval containing all requested ranges. Compare that interval and the whole sector, each raw or compressed with the existing maker/data/romd_blk.py packer. Validate compressed bytes with an independent decoder, round each payload to four bytes, and budget a 16-byte header and 12 bytes per sector. This is a host sizing experiment. It emits no game data.

The slow union covers 7325 loads including 98 piece loads in 339 logical sectors at 266392 bytes. An independent in-memory replay recovered every requested slice. Adding fast 8240 raises that to 267232 bytes for 8303 loads. Replacing only the slow game-data column gives about 3102 KiB overall. The current game does not allocate a contiguous buffer of that size. Running program slots, fighter graphics, execution scratch, audio buffers, indexes, overlapping transitions and other existing users must still fit. Deduct any proven overlap before assigning a cost twice.

The tighter comparison is against the existing sector cache. At every rk.bin program sample in the measurement window, intersect free page IDs after excluding saved programs. Add the minimum unused tail of the 67-page data arena rounded down to 256 bytes. In input order above this gives 173824, 116480, 120576, 231168, 296704 and 96000 bytes for the slow runs. This replaces current cache space. It does not prove safety between samples. Even the single 35000 profile needs 194620 bytes by this method. The six-run profile exceeds the tightest sampled room by 170392 bytes. The existing 160-entry directory cannot describe 339 windows directly.

**Drawing and memory lifetime.** In these recordings the stage 3 super background is loaded before the measured fight. Its SU00 entry at sector 193 occupies 92 sectors versus 62 for ST03. At 4096 bytes per store page that is a temporary difference of 15 pages. The third layer uses 220032 versus 102528 bytes of character data in VDP2, from the length field at layer offset 0x14. The store returns completed pages through `pre_mark` and the stage load completion path in src/runtime/sat_gfx.c. A different effect could ease staging or change video memory use. Do not add the temporary 60 KiB to the fight cache or count VDP2 bytes as general RAM. Evaluate native drawing changes on the resident data they can actually displace, including their replacement commands, tables and render time.

### How much graphics memory stays occupied?

Run `python fighter_pool.py IMAGE.iso --run DIR LAST` with the six slow runs above, repeating the flag. Each directory needs step.tsv, rkpg.bin, rk.bin and slots.bin. The recorder takes program cache snapshots in pairs. In all 1978 samples in the interval, the same 504 of 691 page positions in each recording had graphics owner codes 4, 5, 8 and 9. Owner 1 (stage store) held none. Owner 2 reached 83 pages in every recording. The five allocations then account for 587 pages, or 2348 KiB. To verify file sizes, compare the actual MX loads against the image directory. These observations do not guarantee ownership between samples.

Read the MVT6 lengths from each pack and sum entries longer than one byte. For the last column, include a length if its numeric key appeared in any lookup, inline hit or fetch on any of the six input histories. This deliberately includes a matching ID in multiple packs. These are encoded tile lengths, excluding headers, indexes, blank slots and rounding.

| File | Pages | Encoded bytes | Bytes with observed IDs |
| --- | ---: | ---: | ---: |
| MX01 | 118 | 448694 | 182548 |
| MX03 | 135 | 512251 | 293791 |
| MX06 | 136 | 520142 | 241516 |
| MX09 | 83 | 308363 | 110958 |
| MX30 | 115 | 419359 | 131604 |
| Total | 587 | 2208809 | 960417 |

Fast 8240 adds 677 IDs, raising the observed total to 978273 bytes. An ID missing from the recordings can belong to an untried move. It is unsafe to strip unobserved tiles. Check the reachable animations and ownership of each proposed replacement, reserve the native drawing data, then compare pixels, command capacity, upload cost and complete loading transitions.

The shortfall for game data alone corresponds to **42 whole 4096-byte pages**. This assumes the current sampled room is reusable and omits decoder and fallback space. It is a threshold for screening proposals, not a solution to all disc traffic. Stage storage is already free in these samples. The better candidates for reducing sustained memory pressure are the five persistent graphics allocations and the audio footprint. Keep the audio processing and game logic intact while testing memory layouts.

### What fits without changing quality?

Run `python sound_plan.py IMAGE.iso --run DIR LAST`, repeating the run option for the seven controls above. Supply step.tsv, voices.tsv and ram0.bin. Count each requested clip ID once, including requests that never started, in the same interval as the effect comparison. Use the original sample lengths rounded to two bytes. The prefix column counts the bytes from the start of each required file through the last requested sample in it. The packed column assumes random placement without gaps and no other clips. This models a static preload specific to these inputs. It does not measure peak playback memory.

| Slow origin | Distinct effects | Packed bytes | File prefix bytes |
| --- | ---: | ---: | ---: |
| 3948 | 64 | 422392 | 2820110 |
| 8240 | 47 | 290408 | 2416064 |
| 17100 | 55 | 354660 | 2681736 |
| 23000 | 54 | 368994 | 2470680 |
| 30200 | 54 | 365164 | 2398794 |
| 35000 | 66 | 430152 | 2451392 |
| Union | 89 | 581680 | 3019428 |

Fast 8240 adds no new IDs. In the streaming layout, SCSP addresses 0x20 through 0x67fff provide 425952 bytes for effects. Keep 4096 bytes of slack and the minimum 32768-byte demand ring, leaving 389088 bytes before other preload constraints. The union exceeds that by **192592 bytes**, or at least 48 whole 4096-byte pages if stored unpacked elsewhere. Even devoting the entire effect region to these clips leaves a gap of 155728 bytes. The union includes sounds loaded before play, so do not add it to the drive sector count. A second store would need its own transfer budget, address metadata and protection for playing samples. Other inputs and other matchups may request more sounds.

The graphics census also counts duplicate encoded spans within each of the five packs using the group offsets in `maker/link12/src/cw_saturn/codec/mvt6.c`. Identical spans after the first occurrence account for 1522, 61, 224, 88 and 1094 bytes in MX01, MX03, MX06, MX09 and MX30 respectively. Even the sum of 2989 bytes is less than one page before indexing costs. The count gives no credit for page reclamation. Treat native drawing as a way to replace complete resident allocations only after verifying move coverage, replacement cost and picture fidelity.

### How much of each game-data load did the game ask for?

The read entry point `mvc_rfx` takes an address and length. The fallback path can fetch 1024, 2048 or 4160 bytes for a much smaller request. Test a lookup **before** expanding that request. Keep all four original ROMG tables and every fighter move. Size only the extra 64-byte units seen at this entry point.

Run `python granule_budget.py IMAGE.iso --run PROBE 4000 --control PUBLIC 4000`. Repeat each argument for every recording. Use 4100 for slow 17100 and fast 8240. Probes need step.tsv and gran67.tsv from granule_probe.inc. Original controls need step.tsv, residency25.bin, rkpg.bin, rk.bin and ranks.bin. Use complete, matched recordings. The script checks the event format and the memory layout. Verify recording identity and completion separately.

* Collect from the opening up to the field of step 4000. The probe records only first use per starting key and access class, so dropping opening observations could hide later uses. Keep both keys for a crossing. Reject accesses over 64 bytes. Compare every original ROMG key against its ROMD data. The 3817 slots contain 3362 distinct keys.
* For each logical 2 KiB group, concatenate the additional units in address order. Use the existing sector compressor only when smaller. Allow 12 bytes per group for its ID, presence mask, page, offset and size. Place the directory first, then use best fit by descending payload length with four-byte alignment. Read back the serialized directory and compare every decoded unit to the original. Budget 16 header bytes, 64 page addresses, two 128-byte return buffers and another page for two 2048-byte decode buffers.
* Intersect whole pages in the original controls from step 0 through the field before step 4000. Include field ownership changes and program transitions. Exclude saved programs. The result would displace cache entries. It does not establish that those pages can be reserved across a transition or that the reader can keep returned pointers valid.

| Stage 3 probe histories | Distinct keys | Additional keys | Groups | Occupied bytes before scratch | Whole pages including scratch |
| --- | ---: | ---: | ---: | ---: | ---: |
| Public slow 35000, 8240, 17100 | 3163 | 1637 | 242 | 64916 | 17 |
| Add slow 3948, 23000, 30200 | 3772 | 2189 | 268 | 84464 | 22 |
| Add fast 8240 | 3772 | 2189 | 268 | 84464 | 22 |

The added observations come from earlier stage-slot experiments with matching game histories. They are proxies for these inputs. At slow 17100 the original and changed stage table produced identical key sets. At slow 3948 and fast 8240 the stage and fighter substitutions agreed. This does not guarantee agreement on other inputs. The budget always uses the original tables. Leaving out one slow history at a time loses 234, 36, 167, 53, 39 and 151 additional keys in order 3948, 8240, 17100, 23000, 30200, 35000. Keep a fallback for unseen accesses.

The seven original controls share 23 whole pages (831–848 in the pool and logical arena pages 1012–1016). The model uses 22, or 90112 bytes. The old 266392-byte estimate covers expanded loader requests and a different interval. Of the 7325 logical loads from step 5 in the slow controls, only 736 have every necessary unit in this smaller set including original preloads. With fast 8240 the count is 871 of 8303. Even these counts assume the original tables remain accessible. They include cache hits and do not measure avoided disc commands.

**Host sizing only.** A runtime trial needs a separate lookup on the slow path ahead of `gl_fill`, protection against eviction, safe pointer lifetimes across interrupts, and ordinary fallback for unknown data and other entry points. Check decompression work, fallback reads, sound starts, image delivery, transitions and the in-game report on held-out inputs. Music, effects, graphics and program reads remain separate costs.

### Native sparse reader and decoded cache

`sparse_read.c` is a freestanding C candidate. It has been cross-compiled for big-endian SH-2 and executed as a Windows library. It is **not linked into a game build**. The Windows tests exercise the same source with an optional decompression counter. No audio or graphics changes.

The reader takes the original address and size before expansion to a fill. It returns a short, aligned view only when every needed 64-byte unit is present. A zero return requires the ordinary slow path. Do not register these bytes as complete 1024-byte runs in `fl_own` or use them for `fl_held`. The two contexts each have a 2048-byte decode buffer, an aligned output and a staging buffer for boundary crossings. A miss preserves the previous output. A successful read replaces that context's output. The caller must guarantee that the previous pointer is dead and that no nested call reuses the same context.

Keep both sides of crossing reads unless the last original ROMG mappings place them side by side. Also retain keys observed at attributed fills even if they appear in an original table. This added 49 keys to the six-history estimate. The new directory entry uses ten bytes, with page and offset represented by a single four-byte-unit index. The 408-byte prefix includes 32 SH-2 page addresses. The full profile has 2238 keys in 269 groups and occupies 85968 bytes before scratch and decoded cache. Only 48 bytes remain in its 21 payload pages. Include any future changes to the directory or payload before allocating pages.

The original controls above share mask `0xfe00` on logical arena page 1011, seven contiguous 256-byte units. Use `granule_budget.py` with all seven controls to reproduce this. The smaller cache uses this 1792-byte tail. Each of four sets keeps four main-task units and two interrupt units with separate FIFO replacement. The larger cache doubles the sets and reserves another page. Total modeled data with the tail cache is 91904 bytes, leaving 4096 bytes of the sampled 96000. This would replace most of the existing data cache. Code, stack and installation costs are separate. The SH-2 object built with `-m2 -mb -Os -ffreestanding -fno-builtin -fstack-usage` contains 1344 bytes of text and no unresolved symbols. The largest static call chain from sparse_read through cached and lookup totals 132 stack bytes before caller and interrupt costs.

#### Reproduce the host replay

Build the reader as a native shared library in a fresh scratch directory. For example, use `cc -O2 -shared -fPIC -DM16_SPARSE_COUNT sparse_read.c -o reader.so` on Linux. On Windows use MSVC x64 with `/O2 /DM16_SPARSE_COUNT /LD` and `/link /EXPORT:sparse_read`. Use a trusted local library. Set `M16_SPARSE_LIB` to its absolute path for the native unit tests. From this directory run `python -B -m unittest discover`.

Run `python sparse_replay.py IMAGE.iso LIBRARY --cache tail --train DIR LAST --check DIR LAST`. Repeat the training and check pairs as needed. Supply step.tsv, gran67.tsv and answers.tsv. Use the same last steps and probe histories as above. Every replay checks presence and absence for all 65536 keys and compares the bytes of every returned request with the original. An eligible fill has a validated matching answer and an attributable small request from step 5 up to the field of step 4000. The opening, ambiguous events and later fields are reported separately. The 4160-byte fallback path has no fill answer.

Training on the original slow 35000, 8240 and 17100 recordings produced 1682 keys. On the three different input histories with the earlier stage-slot change, this served 849/1064, 699/910 and 419/452 eligible fills respectively at 3948, 23000 and 30200. That leaves 459 uncovered. The six-input profile served all 5931 eligible training fills. Those histories excluded 54 opening, 69 ambiguous and 31 later events. The following check trains six times, omitting exactly the indicated slow history from each profile. Keep fast and additional variants out of training.

| Omitted input | Served | Eligible |
| --- | ---: | ---: |
| 35000 | 1551 | 1692 |
| 8240 | 934 | 961 |
| 17100 | 796 | 852 |
| 3948 | 980 | 1064 |
| 23000 | 881 | 910 |
| 30200 | 439 | 452 |

These are recorded fill calls including cache hits. Coverage does not predict the number of drive commands saved. A different reader will also change later requests.

#### Repeated reads

Train on all six slow histories. Append `--sequence DIR LAST` for each earlier stage-slot experiment with reads68.tsv and step.tsv. These files contain only the returns into the stage table. Skip requests whose units are all in the original four tables. Start each recording cold and submit the remaining reads in order as a single context. Compare the same calls with only the last decoded group, with the additional 4096-byte cache and with the smaller tail cache. Use the counted host build. All three served the same 332967 requests and returned matching bytes.

| Stage-slot recording | Calls | Group expansions alone | With full page | With tail | Peak expansions per step, alone / full / tail |
| --- | ---: | ---: | ---: | ---: | ---: |
| Slow 3948 | 94304 | 13771 | 573 | 921 | 142 / 8 / 9 |
| Slow 23000 | 32559 | 6044 | 136 | 219 | 62 / 5 / 5 |
| Slow 30200 | 34145 | 7076 | 160 | 232 | 36 / 5 / 5 |
| Fast 8240 | 88220 | 14734 | 746 | 1058 | 65 / 11 / 12 |
| Slow 17100 | 83739 | 12802 | 676 | 927 | 66 / 8 / 8 |

The tail cache brings expansions from 54427 to 3357 on this subset while preserving a page for fallback. This omits intervening accesses outside the stage table and cannot establish the actual replacement order, instruction cost or frame rate. Before enabling a runtime trial, prove the pointer lifetime at each caller, reserve the pages through transitions, verify loaded bank identity and reset tags on changes. Test the ordinary fallback with the reduced space. Compare the resulting game against a matched control including audio starts, report and all drive traffic.

### First SH-2 reader trial in gameplay

Use the public Trial 4 image, stage 3, slow model, standard timings and input origin 3948. Train only on the earlier slow 35000, 8240 and 17100 probes with the small decoded cache. The held-out control uses the unmodified program. Insert `sparse_consumers.inc` after the granule probe in the private Ymir recorder. It samples the master at the long path, the common fill path and the whole-piece path. The long path is also used for hits in other stores. In this build the common fill path has saved PR at stack offset 68 and the address in R8. Compare all pre-existing logs including the full drive trace with the original recording. They matched byte for byte.

After update 159 the control showed 25507 long-path entries, 1960 visits to the common fill path and 35 piece-path entries. Of the 1960 visits, 1569 were non-interrupt calls with an immediate byte or word load of the requested width from R0 on return. Leave other calls, including four-byte reads through helpers, on the original path. The first load identifies a consumer. It cannot prove the pointer is never used again.

Assemble `sparse_adapter.s` for big-endian SH-2. Use the reader compilation above without the host expansion counter. Link adapter then reader at 0x02751000 with entry cold. The combined text is 1432 bytes. The recorder supplies an in-memory bank built from the three training recordings, with 17 payload pages starting at 0x0273f000, one decode page and the code page. Put the smaller cache at code page offset 2048. Fill the page pointer table at header offset 16. This requires **19 pool pages** together, so it cannot be installed unchanged on the tightest 18-page recording.

This is a private placement and timing experiment. At the first eligible jump from 0x060156c4 with a one-based step of at least 161 and no pending loader handshake, verify the pool map and program spans. Require pool indices 620 through 638 to be free and map to physical pages 831 through 849. Reserve them with owner 0xfd, install the bank and module in emulator RAM, and redirect R0 for this indirect jump. Use the uncached cold entry once and the normal entry thereafter. Verify the reserved pages at every dispatch. Check restored arguments, return PC and stack pointer at each adapter exit. On a hit compare every returned byte against the original data. Misses tail-call the original long path. The SH-2 executes the lookup, decompression and fallback. The host supplies caller filtering and placement for free. Disc loading of the bank, real allocation, cache invalidation across fights, interrupt safety and release on transitions remain open.

Run `python sparse_trial.py CONTROL TRIAL` against the expanded recordings. Supply consumer84.bin in both and sparse85.tsv in the trial alongside the usual step, RAM, loader, visible, tile, sound and cache records. Use fight_budget.py separately for total drive commands. The live meter checks do not exercise the end-of-fight report screen.

The byte and word reader first ran at update 279, field 7653. It served 238860 calls across 555 keys and fell back 3581 times. Elapsed fields fell from 9287 to 9170 and total drive commands from 416 to 372. The two recordings matched on game state, sampled fighter RAM, program request order and the tile fetches without uploads by key. Both lacked the first starts of effects 422 and 611. **Reject this version.** After step 1500 the fight took 6005 fields against 5896 originally. Late sound starts rose from 47 to 50 and meter hitch increments from 943 to 1085.

Of 238859 successive pairs of hits, 209157 used the same 64-byte key. The old fill path would normally put whole runs into the fast lookup tables. The sparse reader leaves those tables alone, so even repeated accesses can return to the long path. The additional direct cache in `sparse_front.s` keeps eight 64-byte units in the code page. A hit returns a pointer into the unit. A miss calls the reader for one aligned unit. Crossings go to the original game. Keep the same callers and place eight 32-bit tags at offset 1664, data at 1792 and the small decoded cache at 2304 in the code page. This adapter is non-reentrant and for verified, immediate main-task consumers only. Log the full-reader return at afterread as field, one-based step and R0 in full86.tsv. Add `--front` for this variant.

### Testing the small cache and four-byte loads

Keep the same training inputs, 1682 keys, 66260 packed bytes and 19 physical pages, including scratch and code. Repeat the slow 3948 run. Assemble the front adapter with `sh-elf-as -big --isa=sh2` for both the small cache alone and the helper trial. The linked module occupies 1524 bytes. Only the recorder changes which callers can use it.

For `--front --helpers` admit additional four-byte calls outside interrupts with a start offset of at most 60 within a 64-byte unit. Check for the instruction sequence 6403 D0xx 400B 0009 at return, resolving the PC-relative pointer, or 4A0B 6403 using R10 as the target. Require an aligned target matching all 60 bytes of the immediate read helper at 0x0603e4bc. This rule is specific to this image. The recorder checks each returned byte. The benchmark includes no SH-2 cost for recognizing these callers.

For `--front --helpers --split` add `--defsym CROSS=1` to assembly. The module is 1568 bytes. Also allow the verified four-byte helper at offset 62 when all four bytes lie within the data region. On a crossing, send the exact request to the existing reader, which stages the first part before looking up the second. Leave the eight direct slots alone. Record field, one-based step and R0 at aftersplit in split88.tsv. On success check the pointer at bank offset 144 plus the low two address bits, along with every returned byte and the normal exit checks.

The following results are **one matched Ymir run per variant** with standard timings. Count closed picture holds of at least 30 refresh intervals between updates 5 and 4000. Commands include carry-in and cut reads. A repeat miss means that the same request missed earlier, including warm-up. Late starts are delayed by more than one field. The meter counts hitches independently of the long picture holds.

| Metric | Trial 4 | Byte and word | Eight slots | With helpers | With split reads |
| --- | ---: | ---: | ---: | ---: | ---: |
| Elapsed fields | 9287 | 9170 | 8852 | 8513 | 9063 |
| Fields after update 1500 | 5896 | 6005 | 5733 | 5620 | 6323 |
| Picture changes | 1365 | 1414 | 1355 | 1368 | 1426 |
| Long holds | 67 | 65 | 61 | 50 | 37 |
| Fields in long holds | 3350 | 3021 | 2967 | 2184 | 1821 |
| Worst hold in fields | 172 | 164 | 165 | 133 | 165 |
| All drive commands | 416 | 372 | 373 | 332 | 302 |
| Game data | 193 | 149 | 155 | 119 | 82 |
| Repeat data misses | 24 | 16 | 20 | 11 | 5 |
| Late effect starts | 47 | 50 | 50 | 51 | 49 |
| Total late fields | 857 | 970 | 894 | 988 | 1175 |
| Live meter hitch increments | 943 | 1085 | 994 | 1021 | 1155 |

Run `sparse_trial.py` with the indicated switches and inspect `music_lead`. Times are loader completion fields from update zero. The last column measures the first music key-on on that same clock. These are startup events, not listening tests.

| Variant | Header | Ten sectors | Next two sectors | Gap between batches | Key-on |
| --- | ---: | ---: | ---: | ---: | ---: |
| Trial 4 | 935 | 953 | 1069 | 116 | 1071 |
| Byte and word | 915 | 932 | 1039 | 107 | 1040 |
| Eight slots | 908 | 928 | 1112 | 184 | 1114 |
| With helpers | 1039 | 1060 | 1076 | 16 | 1077 |
| With split reads | 1022 | 1042 | 1059 | 17 | 1061 |

The eight-slot trial served 226638 of 238860 hits directly. Its first batch finished 25 fields earlier than the control but six effect reads, three program reads and a data read completed between the batches. The control had three effect reads, three program reads and one data read there. With helpers there were no intervening completions, but the header itself was 104 fields later. Measuring only the first read misses this difference.

### What still reached the drive

Run `python sparse_gaps.py IMAGE.iso TRIAL --train DIR1 4000 --train DIR2 4000 --train DIR3 4100` with expanded training recordings in the order above. Use the trial's gran67.tsv, answers.tsv, ranks.bin, step.tsv, visible.bin and ldchk.tsv. Join the fills to the small cache requests in order and match each miss overlapping the longest closed hold to a unique data completion. Whole-piece requests are outside this attribution. The tool only repacks in memory. The extra keys are selected **after** the run, so these costs cannot establish savings on new inputs.

With helpers, 110 of 119 data misses came from small requests. Of these, 65 needed at least one absent unit and 45 were already covered. In 38 of the 45 the four-byte value started at offset 62. This motivated the split trial. The other nine data misses used the whole-piece path.

During the 133-field hold at updates 1404 to 1406, eight overlapping data transfers moved 65536 bytes for six two-byte requests and two one-byte requests. One request started just before the hold. All eight units were missing from the training set. Repacking them would take 66708 bytes, up 448. Adding all 63 absent units from the 65 small misses would take 69328 bytes, still within 17 payload pages on this input. No additional keys were used in the split trial.

With split reads there were no remaining small misses with both halves covered across a boundary. The reader served 3554 split calls and declined 2916 across 152 distinct starting addresses. There were 323704 direct hits and 39542 whole-unit fills. The first eligible call now occurred at update 160 instead of 279, so the comparison with helpers combines the new path and an earlier installation. The longest hold overlapped nine data transfers for 16 requested bytes. The 302 commands comprised 82 game data, 114 music, 64 effects, 33 program and 9 graphics reads.

**Keep all variants experimental.** Game state, opening RAM, 41 fighter RAM samples, program request order and missed tile fetch counts by key matched the control. Upload sets differed. All lacked the same first starts of effects 422 and 611. No run establishes visual or audio equivalence, report-screen behavior or physical Saturn performance. The helper trial was fastest overall but increased hitches and late starts. The split trial cut long-hold time by 45.6% yet used 7.2% more fields after update 1500 than the control. Before testing more inputs, hold the installation point fixed and measure repeated lookup costs separately from avoided drive reads.

### Matching the start and measuring short hitches

Repeat the split test with the extra offset-62 helper admitted only **after** installation. This keeps the original helper eligibility rule for the first call. Compare the complete step rows through update 279 and the first two sparse85.tsv records against the helper run. Both entered at field 7639, one-based step 280, with the same stack and first request. Moving the installation from update 160 to 279 changed elapsed fields from 9063 to 9067, with 82 data reads on both. The later slowdown persisted.

The live meter in `maker/link12/src/speed/tele/meter.h` counts gaps of at least three fields when a new picture is sampled. The long-hold threshold in compare.py is 30. The cadence counts below use adjacent changes within the visible recording. They need not match the meter exactly because sampling and interval boundaries differ.

#### Reuse space at the end of the last payload page

Keep the same 1682 training keys and the same 19 reserved pages. This profile ends at byte offset 744 in the last payload page. Mode `main` in sparse_replay.bank requires all payloads on that page to end by offset 768. When that check fails, the layout does not fit. Set header version 4 and point table entry 18 at page 16 plus 768, with pages numbered from zero. Zero those 3328 spare bytes on installation. The six-way decoded cache uses 3072 bytes for 48 units, 192 for tags and 8 for replacement indices. Use page 17 for scratch. The code page holds the 1460-byte module, 32 tags at offset 1792 and 32 direct slots at 2048. Recheck all addresses and code length on every build. The version 4 reader rejects interrupt contexts. Interrupts still use the original game path.

Compile sparse_read.c with `-DM16_SPARSE_MAIN` for this version and assemble sparse_front.s with both `--defsym CROSS=1` and `--defsym WIDE=1`. Keep the delayed eligibility rule above. Verify every direct return at code offset 2048 plus the low 11 bits of the address. Split returns still use the separate buffer. The earlier version uses the same 19 pages but 8 direct and 16 main-task decoded slots.

Build counted host libraries for both variants with M16_SPARSE_COUNT, adding M16_SPARSE_MAIN only for the second. Set M16_SPARSE_LIB and M16_MAIN_LIB respectively for the test suite. Run `python sparse_front_replay.py IMAGE.iso TRIAL LIBRARY --train DIR1 4000 --train DIR2 4000 --train DIR3 4100 --verify-front` with the original three training histories. Add `--wide` for the main-only library. Supply sparse85.tsv, full86.tsv and split88.tsv in TRIAL. Use `--verify-front` only for the matching variant. Replay tests all 65536 keys then starts cold and checks the recorded hit or miss at each call. It does not model CPU time.

Replaying the fixed-start split stream on the two libraries reduced whole-unit fills from 39542 to 15000 and group expansions from 11124 to 3135. The original had 970 expansions before update 1500, the wider cache 288. The unchanged request stream includes 3553 split hits and 2782 split misses.

#### Matched slow 3948 results

| Metric | Trial 4 | Helpers | Split at 279 | Wider cache at 279 |
| --- | ---: | ---: | ---: | ---: |
| Game data reads | 193 | 119 | 82 | 82 |
| Total drive commands | 416 | 332 | 302 | 283 |
| Fields from update 5 | 9287 | 8513 | 9067 | 7679 |
| Fields after update 1500 | 5896 | 5620 | 6331 | 5036 |
| Picture changes after 1500 | 995 | 1004 | 1062 | 979 |
| Gaps of 1 or 2 fields | 426 | 349 | 253 | 329 |
| Gaps of 3 fields | 345 | 349 | 334 | 376 |
| Gaps of 4 or 5 fields | 334 | 374 | 391 | 374 |
| Gaps of 6 to 9 fields | 83 | 142 | 294 | 127 |
| Gaps of 10 to 29 fields | 109 | 103 | 117 | 84 |
| Gaps of 30 or more fields | 67 | 50 | 39 | 42 |
| Fields in long holds | 3350 | 2184 | 1824 | 1884 |
| Worst closed gap | 172 | 133 | 119 | 151 |
| Live meter hitch increments | 943 | 1021 | 1161 | 993 |
| First music key-on from update zero | 1071 | 1077 | 1059 | 1048 |
| Late effects | 47 | 51 | 50 | 49 |
| Total late ticks | 857 | 988 | 1146 | 1127 |

The two split recordings agreed on 369764 dispatched calls through one-based step 4000, including step, hit or miss, interrupt state, address and width. The wider run reproduced the predicted 15000 fills, 348246 direct hits and 183 whole-unit misses. Its replay counted 3135 expansions. The SH-2 timing includes the reader and fallback, with the same free host installation and caller filtering as before. Wider code also specializes the reader for the main task, so this comparison cannot isolate associativity alone.

The wider run used 82 data, 95 music, 64 effect, 33 program and 9 graphics commands. A shorter fight segment also changes the duration of streaming music. It recorded 1333 picture changes versus 1365 on Trial 4. The game columns, 41 sampled fighter RAM regions, program request order, 305 effect requests and missed tile counts by key matched. Upload sets differed. The four recordings in the table had zero measured music underruns. In all four, every late effect had its first check on time with its sample unavailable.

**Reject the wider version for integration.** It still recorded more hitches and lost the first start of effect 623 in addition to the two existing misses. Run `python effect_wait.py DIR 623 1` with phase.tsv, voices.tsv and step.tsv, then inspect ldchk.tsv. At update 1648 the control started it after 14 audio ticks and the fixed-start split run after 12. The wider run first checked at field 10268. The request occupied slot zero with no lower slot ahead at the service entry at 10290. Cancellation came at 10299, age 31. The two-sector SND12.BIN read at offset zero completed at 10301. All 14 later requests for 623 had data ready on the first check. This is a first-use delay, far from the recording boundary. Keep the existing expiry rule. Check retention or earlier loading of the first sound sectors separately from any further data-cache changes.

The three training traces used effect 623 three, ten and five times respectively. The two other slow histories at 23000 and 30200 did not request it. Test both demand and no-demand cases before reserving space for it. No other input has been qualified with the wider reader, and it still needs one more pool page than the tightest history.

### Alternate fighter sound plans

Trial 4 uses the 64-byte character map in the compact MVA4 table to choose the sound files to preload. See `maker/snd/snd_mk.py` and `match_plan` in `maker/link12/src/speed/audio/mvc_audio_m7.c`. For this selection the recorded pick words in RAM order are 18, 36, 38 and 40. Only 18 has a mapped file. The other three map to 255. Use the base indices in `maker/tools/gfx/artz_cover.py` as a hypothesis for **preload order only**. They do not identify the speaker on a given sound request. Roster IDs are twice those indices.

| Unmapped pick | Base pick | Preload file | Requests for that file in slow 3948 |
| --- | --- | --- | ---: |
| 36 | 12 | SND12 | 45 |
| 38 | 6 | SND06 | 23 |
| 40 | 2 | SND02 | 62 |

Run `python sound_plan.py IMAGE.iso DIR --last 4000` on expanded public recordings with step.tsv, ram0.bin, voices.tsv and phase.tsv. Repeat with `--aliases`. Use 4100 for slow 17100 and fast 8240. This reads the table metadata, replays the density ordering and compares the resulting file prefixes with historical effect requests. A plan can be incomplete at first use. A request outside the plan can still hit the demand ring or use a pinned sound. The coverage counts below do not measure avoided reads.

| Input origin | Requests | Original plan | With hints | Newly covered | Displaced |
| --- | ---: | ---: | ---: | ---: | ---: |
| Slow 3948 | 305 | 140 | 200 | 73 | 13 |
| Slow 8240 | 309 | 134 | 218 | 94 | 10 |
| Slow 17100 | 348 | 165 | 272 | 115 | 8 |
| Slow 23000 | 283 | 160 | 194 | 54 | 20 |
| Slow 30200 | 260 | 140 | 181 | 55 | 14 |
| Slow 35000 | 317 | 152 | 223 | 86 | 15 |
| Fast 8240 | 309 | 134 | 218 | 94 | 10 |

The planner charges up to 128 KiB after exemptions. The original planned 158384 bytes from SND00 and 45286 from SND18 for the final roster. With hints the predicted prefixes in load order are 113022, 27000, 22594, 8874 and 30128 bytes in files 00, 18, 06, 12 and 02 respectively. The ring for on-demand clips grows from 218112 to 220160 bytes. These numbers do not include the separate music buffer.

#### Selection changes the opening workload

In the original stage 3 test script ART_OWN requests 34 and 36. The recorded picks changed from 34, 36, 38, 40 to 18, 36, 38, 40 before update zero. The original public slow 3948 recording loaded SND34 in three batches before update zero. A new plan then loaded sectors 0 through 22 of SND18 in twelve batches during play. All six slow controls and the fast control sampled file 17 in the second plan and file 9 in the third.

For a separate public control use ART_OWN 18 and 36 from the start. Leave the other picks, helpers, origin, stage and drive settings unchanged. SND18 loaded in three batches before update zero and no third plan was seen. Music first started at field 7367, 579 fields from update zero, compared with field 8013 and 1071 fields respectively on the original control. **Do not combine the two controls.** Opening RAM differed at 22 bytes and the fight hash differed on 1629 of 4001 steps. A separate wide-cache attempt stopped at the placement check at update 279. Physical pages 831 through 833 were unavailable. No timings from that attempt qualify. This setup difference does not diagnose the cause of a player's music delay.

#### Isolating the hints on the original setup

Keep the original forced selection and wider cache. Add `sound_hints.inc` ahead of the consumer probe. At field 6803 of this one recording, after the initial selection load and before the roster change, the recorder sets three previously empty entries in the in-memory character map. It retains the neighboring bytes and verifies the map pointer, table layout and each write. The original game chooses sizes, performs disc I/O and plays sounds. There is no change to the disc, game sound requests, effect expiry rule or sample bytes. The host supplies the map edit for free. This experiment is limited to one fight and does not exercise cleanup or rematch.

Use `python sound_plan.py IMAGE.iso DIR --aliases --verify --last 4001` to check the hint log, observed ring base and the address of every observed start of effect 623 in the diagnostic traces below. The sound tool accepts 4001 as a final index only when the last two updates share a field. The normal gameplay comparison still rejects this length.

The hints alone increased the planned transfers from 12 to 24 with the two-sector limit. The first transfer began before update zero. The run recorded 4002 rows because updates 4000 and 4001 shared the last field. **Excluded by the recording length check.** In the first 4001 rows, all 15 requests for effect 623 started, but music started 1386 fields after update zero. Use this only as a diagnostic.

#### Larger reads for the new plan

For a separate test add `sound_batches.inc` alongside the hint hook. At slave PC 0x0249a7d8 on Trial 4 the limit for the active plan is in R12. Check the instruction words, plan number 3, active load and file count before raising the limit from two sectors to eight once updates begin. Leave the opening read at two. This leaves demand reads and later music refills unchanged in code. They still compete for drive time. The recorder supplies the checks and register change for free. Use `python sound_plan.py IMAGE.iso DIR --aliases --verify --batches --last 4001` to reconcile the plan log and verified loader responses. The common file already covers its shorter prefix. The remaining files require 14, 12, 5 and 15 sectors respectively.

An earlier test raised the limit immediately, including the read at field 6806. The recorder saw seven transfers covering those 46 sectors. Update zero moved from 6942 to 6918. The opening RAM differed and effect requests changed from 305 to 383. Exclude this earlier test from speed comparisons. The checked-in hook and verifier require the original two-sector opening.

**Diagnostic only.** With the two-sector opening, update zero again fell on field 6942. The recorder reported 4002 rows because updates 4000 and 4001 shared field 14923. The recording failed the normal length check. The eight planned transfers, including the opening one, were verified against the disc. Compare only the logged events within the original window. Opening RAM, 41 fighter RAM samples, gameplay columns through 4000, program order and 305 effect requests agreed with Trial 4. Update times began differing at 45. This does not meet the normal unchanged-opening check through reader activation either.

| Slow 3948 | Trial 4 | Wider reader | Wider with sound changes, diagnostic |
| --- | ---: | ---: | ---: |
| Drive commands | 416 | 283 | 273 |
| Game data | 193 | 82 | 82 |
| Effects | 64 | 64 | 50 |
| Music | 117 | 95 | 99 |
| Program and graphics | 42 | 42 | 42 |
| Music start from update zero, fields | 1071 | 1048 | 803 |
| Missed effect starts | 2 | 3 | 2 |
| Late effects | 47 | 49 | 44 |
| Total delay of late effects, ticks | 857 | 1127 | 1079 |
| Fields from update 5 to 4000 | 9287 | 7679 | 7667 |
| Holds of 30 or more fields | 67 | 42 | 39 |
| Fields in those holds | 3350 | 1884 | 1838 |
| Longest hold, fields | 172 | 151 | 136 |
| Gaps of 6 to 9 fields | 83 | 127 | 143 |
| Hitch increments | 943 | 993 | 1000 |

All 15 starts of effect 623 used the predicted address 162648. The first starts of 422 and 611 were still missing. No music underrun was recorded. The counts of tile fetches without uploads changed from 293 to 221, with different upload sets. After update 1500 the hitch count rose from 669 to 730. The 113 fewer data commands relative to Trial 4 were already present with the wider reader. The sound changes saved no further data commands.

**Keep out of the build.** The opening and length differences, higher hitch count, increased total late-effect delay and different tile events still need attention. These measurements are from a slow Ymir model. They do not verify actual audio playback, pixel equality, the full report or physical Saturn speed.

#### Shorter gaps after update 1500

For each recording take consecutive picture changes from `compare.picture_changes` in the measurement window. Keep pairs whose first change falls strictly after the field of update 1500 and whose second change is six to nine fields later. Count a drive command from `drive_overlap.commands` when it ends after the first change and starts before the second change. Include cuts and commands carried into the interval.

| Slow 3948 | Gaps | No command overlapping | Only music overlapping |
| --- | ---: | ---: | ---: |
| Trial 4 | 47 | 23 | 21 |
| Wider reader | 83 | 46 | 29 |
| Wider with sound changes, diagnostic | 92 | 51 | 31 |

The matched wider reader produced 36 more gaps in this range, of which the count without an overlapping command grew by 23. A shorter gap could also be a longer freeze that improved. These are distributions, not a one-to-one pairing of frames or hitch counter events. Compare CPU work and drawing on matched game updates in the no-command group before attributing the extra gaps to the drive.

#### Matching elapsed time on the same game updates

Use `python update_windows.py IMAGE.iso WIDER CONTROL` with each recording directory beside its original .dsk file. The reference here is the wider reader on slow 3948 and the comparison is public Trial 4 with the passive recorder. Supply step.tsv and visible.bin. Verify opening RAM, sampled fighter RAM and gameplay in the standard comparison first. The window tool checks the gameplay columns again.

For the 46 gaps with no overlapping command above, take the last logged game update at or before each picture boundary. Compare elapsed fields between those two update numbers in both runs. Include all updates in a field when choosing the boundary. Drop an empty range and report it separately. Check drive activity again over the resulting update spans on **both** runs. Each update range is fixed using the wider recording. Neither the pixels nor the picture boundaries in the other recording are assumed to match.

| Overlap on either update span | Ranges | Wider fields | Trial 4 fields | Trial 4 shorter / equal / longer |
| --- | ---: | ---: | ---: | ---: |
| None | 27 | 181 | 142 | 22 / 3 / 2 |
| Some | 19 | 136 | 257 | 6 / 4 / 9 |

No range was empty. The wider reader removed time in the second group and added time in the first. This selection targets a symptom specific to the wider recording. Use the full run to assess overall speed.

#### Retain two expanded groups

Compile `sparse_read.c` with both `M16_SPARSE_MAIN` and `M16_SPARSE_PAIR` for an optional two-entry cache of expanded groups. Keep the same version 4 bank, helpers, split reads, wide assembly and activation at update 279. Each half of the existing scratch page stores one expanded group of up to 2048 bytes. The second uses the tag at offset 10 and the last-used index at offset 212 in the unused interrupt output buffer. Both tags start clear. The previous group remains available when the reader switches back after accessing a second one. Failed expansion invalidates the victim before writing. IRQ callers are still excluded. No extra pool pages are allocated. The SH-2 module is 1568 bytes and ends before the direct tags at offset 1792.

Use `M16_SPARSE_COUNT` for the host build and point `M16_PAIR_LIB` at that library for the tests. Run the wide host replay above on the original wider trace with each library. Append one `--window START STOP` per clear range from the comparison, for example `--window 2656 2658`. Calls use one-based update numbers. Each window counts calls for zero-based updates from START up to but excluding STOP. The 27 ranges had 236 expansions with one group and 162 with two. The full replay went from 3135 to 2566, with 288 and 251 before update 1500. Both returned the same requested bytes in the host checks, with the same direct hits and fallback decisions. Counts alone do not establish a timing improvement.

#### Matched slow 3948 with two expanded groups

Run `sparse_trial.py` with `--front --helpers --split` against Trial 4 and against the wider reader. Repeat `update_windows.py` with the same WIDER reference and the two-group recording as comparison. Of the 27 ranges above, two now overlap a drive command. On the other 25 the combined elapsed fields were 135 for Trial 4, 171 for the wider reader and 160 with two groups. That local saving did not carry through to the full comparison.

| Metric | Trial 4 | Wider | Two groups |
| --- | ---: | ---: | ---: |
| Fields from update 5 to 4000 | 9287 | 7679 | 7686 |
| Fields after update 1500 | 5896 | 5036 | 5042 |
| Drive commands | 416 | 283 | 283 |
| Game data commands | 193 | 82 | 82 |
| Picture changes | 1365 | 1333 | 1337 |
| Holds of at least 30 fields | 67 | 42 | 38 |
| Total fields in those holds | 3350 | 1884 | 1803 |
| Worst hold | 172 | 151 | 179 |
| Hitch increments | 943 | 993 | 994 |
| First music from update zero | 1071 | 1048 | 1048 |
| Missing effects | 2 | 3 | 3 |
| Late effects | 47 | 49 | 49 |
| Late effect delay in ticks | 857 | 1127 | 1083 |

The 4001 gameplay records matched in the game columns, along with opening RAM, 41 fighter samples, program order, 305 effect requests and counts by key of the 293 tile fetches without uploads. Upload sets differed. The two wide variants agreed on update, result, interrupt state, address and width for 369764 reader calls. Both lost the first start of 623 in addition to 422 and 611. Neither recorded a music underrun.

Use `--detail 1398 1414` with the two wide variants. Both had 13 overlapping drive commands with identical types, positions and lengths including nine game data commands. The first music read moved ahead of the second data read. The update interval shrank from 195 to 192 fields. But the three picture changes occurred at 9542, 9577 and 9728 in the original wide run, and at 9541, 9548 and 9727 with two groups. The middle change came 29 fields earlier while the last barely moved. This accounts for the longer visible freeze without an extra read. The observation does not isolate the cause of that presentation timing.

**Reject for integration.** On this input the longer maximum hold, existing missing sound and lack of a sustained speed gain outweigh the reduction in expansions. These are private Ymir timing results with free installation and caller filtering. No physical Saturn, full performance screen or audio and pixel fidelity acceptance is implied.

### Choosing a preload from the matchup

Run `python partner_preload.py IMAGE.iso --roster 18 36 38 40 --stage 3`. Arguments are P1 lead, P1 partner, P2 lead, P2 partner and the zero-based stage. The planner reads the ROMG tables in the order in `maker/data/data11.py`. It models a fresh arena with the common data first, both leads, both partners and then the stage, as in `gl_want` in `maker/link12/src/speed/rt/rt.c`. It charges 278528 bytes of capacity and up to 320 page tables. An entry too large for the remaining space falls back to demand loads. This sizing model omits retained selections, demand tables already allocated and optional loads. A real match must check the actual entries present.

| Roster | Stage | Cold bytes used | Skipped | Bytes for one deduplicated table covering all six entries | Pages indexed by that table |
| --- | ---: | ---: | --- | ---: | ---: |
| 12 20 8 6 | 0 | 231040 | None | 230144 | 181 |
| 6 10 12 2 | 0 | 244992 | None | 244032 | 198 |
| 18 36 38 40 | 3 | 252160 | 36 and 40 | 527360 | 475 |

A complete catalog still may lack pieces needed in gameplay. Conversely, the catalog can include pieces never used in a given fight. Fit of the two stage 0 selections is a host result, with no new gameplay run on either. For stage 3 the measured load order was entries 63, 18, 38 and 51. The two partners alone have file sizes of 154944 and 212288 bytes. The existing allocation leaves only 26368 bytes free.

#### Testing a partner supplement

In the wider slow 3948 recording, all nine game data misses around updates 1403 through 1405 involved keys listed for partner 36. Eight also appeared in entry 12. This motivated a targeted test. Although training the wide reader excluded 3948, this input informed the new policy and is no longer an independent test of it.

Add `--train DIR35000 DIR8240 DIR17100` with the original slow training inputs for the wide reader. Exclude all keys already in the loaded tables or in the unchanged 1682-key bank. For each skipped partner in player order, intersect its key list with the corresponding base fighter list. Accept the first complete remainder that fits by replacing only entire duplicate runs in the stage table with a single earlier owner. Keep the original sorted table length and limit the combined key lists to 295 pages. If no complete remainder fits, keep the original table. The host model assumes known fighters and stages. It cannot decide when selection is final.

For this match the first partner's remainder falls from 491 to 272 keys with the wide bank. This reuses 17408 bytes of stage entries with no increase in disc transfer size. The original stage contained 314 replaceable keys. The new lists cover 285 distinct page numbers. This policy predicts eight of the nine misses. Replaying eligible fill ranges from the other two slow histories at 23000 and 30200 adds zero covered ranges beyond the wide bank. The selected team alone does not predict which partner actions will occur.

Use the fight-only stage substitution and registration checks described under sharing game data, with the original wider reader at update 279. Apply the computed key list only to the fight load of the 32000-byte stage table. Keep all other disc bytes and selection reads unchanged. The host supplies the decision and substitution without timing them. Add `--verify DIR` for the 3948 candidate with the normal step, RAM and loader logs plus map68.tsv and reads68.tsv. This checks the roster, loader checksum reconstructed from the plan, registration and addresses of observed stage reads. Never replace a common stage file globally.

#### Which combinations exceed the budget?

Run `python matchup_budget.py IMAGE.iso`. Enumerate the 7315 unordered sets of four distinct fighter entries among IDs 2 through 44 in steps of two. Include the common table and one of ten stage entries each time. This is an inventory of file sizes and page index counts. It ignores selection restrictions, ordering and mirrors. These counts cannot be used as player frequencies. Alternate IDs here are 36, 38, 40, 42 and 44 as identified in `maker/tools/gfx/artz_cover.py`.

| Alternates | Sets with stages | Fit original tables | Fit only after ideal deduplication | Still exceed a limit |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 23800 | 23623 | 64 | 113 |
| 1 | 34000 | 21 | 436 | 33543 |
| 2 | 13600 | 0 | 0 | 13600 |
| 3 | 1700 | 0 | 0 | 1700 |
| 4 | 50 | 0 | 0 | 50 |

Deduplication here models a single sorted table, with its header and aligned index, and still charges a page table for each distinct page number. To show the cost of dropping alternate-specific data, the second calculation includes only keys shared with each alternate's base version. That partial layout would take 171648 bytes in the tested stage 3 fight. **Do not substitute those partial tables.** The 3948 control accessed keys outside them. For example, the original table for entry 38 has 2761 keys and only 327 in common with entry 6. The experiment below retains the original mappings.

#### Filling short gaps

Add `--gaps` to consider intervals of one to four missing keys between adjacent additions. Remove keys already in the original tables or wide bank. Take the shortest gaps first, breaking ties by more entries in the partner list and then lower address. Skip the reserved title key and never split a gap or a retired stage run. This increases the supplement to 312 keys, or 19968 bytes. The two additional slots that could theoretically be freed are left alone. This rule was motivated by new misses in the first test, so both variants need independent validation.

Run `partner_preload.py` with the stage 3 arguments above, `--verify TRIAL --against CONTROL`, and the matching gap option. Compare with the passive public control and the original wider reader separately. Both stage probes register at update zero and use the same wide bank from update 279. The analysis checks the selection reads, opening RAM, fighter samples, gameplay, program and effect request order. It reports when the first full step record changed. A change ahead of update 279 fails the unchanged opening requirement for a reader-only comparison. Use these traces to study a combined stage and reader intervention. Do not count them as isolated reader changes.

#### Slow 3948 observations

Use `update_windows.py` with `--detail 1398 1414` to inspect all drive commands overlapping this update range, including carry-in. Use `fight_budget.py` for all commands from the field of update 5 up to the field of update 4000. Keep the original training inputs, stock cartridge timings and unmodified public image. These are Ymir diagnostics for this particular scripted fight.

| Metric | Trial 4 | Wide | Wide + partner | Wide + partner and gaps |
| --- | ---: | ---: | ---: | ---: |
| Game data commands around the burst | 9 | 9 | 3 | 2 |
| Fields from update 1398 to 1414 | 200 | 195 | 87 | 65 |
| All drive commands | 416 | 283 | 276 | 275 |
| Game data commands | 193 | 82 | 76 | 76 |
| Fields from update 5 to 4000 | 9287 | 7679 | 7557 | 7561 |
| Fields after update 1500 | 5896 | 5036 | 5024 | 5057 |
| Picture changes | 1365 | 1333 | 1336 | 1337 |
| Holds of at least 30 fields | 67 | 42 | 32 | 40 |
| Total fields in long holds | 3350 | 1884 | 1489 | 1742 |
| Longest hold | 172 | 151 | 116 | 118 |
| Hitch increments | 943 | 993 | 997 | 994 |
| Music start from update zero | 1071 | 1048 | 1054 | 1069 |
| Missed effect starts | 2 | 3 | 2 | 2 |
| Late effects | 47 | 49 | 49 | 49 |
| Total late delay in ticks | 857 | 1127 | 1132 | 1117 |

Both new recordings passed checks for all 4001 gameplay rows, opening RAM, 41 fighter samples, program order, 305 effect requests and selection reads. Both verified 3817 mappings at field 7204 with 286 tables allocated. The checksums of the fight load were `b1ea264b8967a9b5` and `11960c43ac712c68`. The partner test returned 13957 requests beginning in 67 of the 272 additional keys. With gaps these figures were 14481 and 75 of 312. Each restored effect 623 but still missed the first starts of 422 and 611. Neither recorded a music underrun.

**Do not promote either experiment.** Full step rows began differing at updates 46 and 45 respectively, well before the sparse reader switched on. Both changed tile uploads. The partner variant matched the original 293 missed fetches by key, while the gap variant had 221. Neither demonstrates picture or audio fidelity. Both still incremented the live hitch counter more often than Trial 4. Adding gaps improved the targeted interval but increased total time in long holds relative to the partner-only test. These measurements exclude the cost of building and choosing the new table on a Saturn.

Both longest holds now surround updates 3026 to 3034. Of seven attributed data misses at update 3026 (one-based reader count 3027), three keys occur in entry 40, one in 36 and three in none of the standard ROMG lists. Membership is evidence for preload selection, not proof that a particular fighter caused the request. Test budget sharing between both partners and common data before spending more space on gaps for the first partner.

#### What belongs to the stage and the fighters?

Run the command below on the four passive Trial 4 slow-model recordings. The membership counts preserve overlapping labels. Point covers the two starting fighters, partner covers both reserves, common is entry 63 and stage is entry 51. Outside means absent from these six tables. Each eligible fill request gets one label combination, or mixed if it crosses between combinations. Fills include cache hits and repeated requests. They cannot be treated as drive commands.

```
python match_reads.py IMAGE.iso --roster 18 36 38 40 --stage 3 --check DIR3948 4000 --check DIR23000 4000 --check DIR30200 4000 --check DIR39600 4000
```

| Input | Observed stage keys | Also in fighter tables | Partner-only fills | Outside fills | Mixed fills | All eligible fills |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | 400 | 391 | 1288 | 585 | 20 | 1901 |
| 23000 | 402 | 393 | 815 | 269 | 21 | 1116 |
| 30200 | 414 | 405 | 342 | 240 | 24 | 618 |
| 39600 | 419 | 410 | 79 | 547 | 28 | 682 |

Only nine observed stage keys in each recording have no fighter label. To test attribution, keep 3948 fixed and change just the last partner from 40 to 2. Both lineups retain the same four cold tables. Separately change the original lineup's stage to 0. Predict the combined change before inspecting its recording, and count whole requests, including both halves of crossing reads. These are proposed controls. The four histories above all use the original team.

#### Predicting one unseen partner and stage combination

The four passive Ymir recordings below use the same controller input at origin 3948 and helpers 16/56. Confirm the opening roster and stage in RAM. Changing one selector can change the fight, so compare performance only within the same lineup, stage and input.

| Role | Fighters in RAM order | Stage | Distinct keys | Eligible fills | Small misses |
| --- | --- | ---: | ---: | ---: | ---: |
| Original | 18 36 38 40 | 3 | 2491 | 1901 | 160 |
| Partner change | 18 36 38 2 | 3 | 2555 | 1848 | 240 |
| Stage change | 18 36 38 40 | 0 | 2101 | 1072 | 124 |
| Combined, held out | 18 36 38 2 | 0 | 2142 | 772 | 59 |

For each complete range of 64-byte keys, take the count from the partner change and add any increase between the original and the stage change. Rank by predicted misses per key, using fill frequency to break ties. Leave original entries intact and require the entire additional range to fit. This estimates demand for a specific replay. For the combined fight, **11 of 59** small misses were unseen in all three controls, 20 appeared in all three and 12 appeared only in the stage change. The 59 exclude another 35 whole-piece misses of 4160 bytes.

Run from this directory against expanded traces and the unmodified Trial 4 image. Omit `--score` to predict without reading a combined recording. The output digest covers sorted extra keys as big-endian unsigned 16-bit values. The overlap code has one bit per control in argument order. For example, 001 means only the stage change included this key or request range.

```
python match_transfer.py IMAGE.iso ORIGINAL PARTNER STAGE --extra-stage-step --limit 320
python match_transfer.py IMAGE.iso ORIGINAL PARTNER STAGE --extra-stage-step --limit 320 --score COMBINED
python match_transfer.py IMAGE.iso ORIGINAL PARTNER STAGE --extra-stage-step --score COMBINED --verify TRIAL --budget 24
```

The stage-only capture had one extra update at the final field. Its strict length check failed. Use `--extra-stage-step` only for this diagnostic prefix. It requires the two final fields to match, all 41 samples, no store errors and no game-data events beyond step 4000. The partner-only capture ended on entry to a cache store at the excluded final field. The fill check accepts this single trailing store only after checking its number and timestamp. All load pairs are required. This capture also has an open picture interval of at least 30 fields at a boundary. Do not use it for a hold comparison.

The first two plans were fixed before inspecting the combined recording. The last row was selected afterwards to test the effect of leaving room for demand loads.

| Extra keys | Cold table limit | Predicted fill coverage | Predicted small miss coverage | SHA-256 prefix |
| ---: | ---: | ---: | ---: | --- |
| 24 | 320 | 67/772 | 9/59 | 50c01af240e77135 |
| 210 | 320 | 270/772 | 32/59 | eb3606735436a779 |
| 210 | 305 | 316/772 | 32/59 | 6b04555b7071a6aa |

**The cold page limit missed a live allocation.** Page 551 was indexed by a fill during loading. Both full-limit 210-key runs reached the 320-table ceiling and registered only 4074 of 4077 keys. Reject those layouts. The default limit of 305 keeps 15 tables free before counting early fills. The verifier also counts live allocations and rejects any missing or incorrect mapping.

For this private experiment only, at the first common-table registration point after selection, supply an in-memory view of stage 0 at ROMG sector 835. Update its directory size in the model and let the native loader read and register the whole table. Preserve all 534 original keys. The 24 additions fit in 18 sectors with a 1152-byte header. The 210 additions require 24 sectors with a 1536-byte header. The six extra sectors temporarily overlap the next entry in the test image. A disc implementation would need separate storage and a real directory change. No selection, rematch or other-stage use of that temporary view is qualified.

With 24 additions, all 3891 entries registered using 306 tables. The checked stage reader returned data starting in 13 new keys on 7365 calls. Only two game-data commands disappeared overall (94 to 92). Seven small misses went away and five appeared. Whole-piece misses stayed at 35. Fight time fell from 6570 to 6552 fields, with 30 long holds in both and the longest increasing from 124 to 125. Four additional tile fetches went without upload on keys that already missed, all through update 125. Programs, gameplay, fighter samples and effect order matched. Effects 422 and 611 still failed to start. This is a slow-drive model with a 150 ms seek and 150 sectors/s, standard cartridge timing and no sound preload. No physical Saturn, pixel, listening or report-screen acceptance.

#### Leaving room for in-fight requests

Keep the 210-key plan at the revised cold limit of 305. Both tests registered all 4077 entries with 306 live tables, including page 551. The first input was used to choose the limit. The second uses controller origin 39600 on the same combination. All results here are slow-drive Ymir diagnostics.

```
python match_transfer.py IMAGE.iso ORIGINAL PARTNER STAGE --extra-stage-step --origin 3948 --score PASSIVE --verify TRIAL --budget 210 --extra-trial-step --drives PASSIVE.dsk TRIAL.dsk
python match_transfer.py IMAGE.iso ORIGINAL PARTNER STAGE --extra-stage-step --origin 39600 --score OTHER --verify OTHER_TRIAL --budget 210 --drives OTHER.dsk OTHER_TRIAL.dsk
```

On 3948, the test recorded an extra update in the final field. The strict harness rejected it. The diagnostic comparison checks 4001 step rows through update 4000, retaining all return records. Both effect 612 requests started at field 9373 on the passive run. In the trial the last queue check for either came at 9316 and the SND06 transfer covering bytes 14214 through 16417 finished at 9326. Neither started. Upload counts differed, though tile misses matched by key.

The second passive recording ended during a long hold. The ordinary comparison still rejects that boundary. The paired diagnostic lists both open edges separately and counts only closed intervals in the hold columns. The minimum includes the observed part of any open edge already at least 30 refreshes long. A longer recording is needed for its final duration.

| Input and layout | Fields from 0 | Fight fields | Fields from 600 | Data commands | Long holds | Held fields | Minimum including edges | Missed starts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 passive | 6925 | 6570 | 5578 | 94 | 30 | 1434 | 1434 | 2 |
| 3948 revised | 6703 | 6334 | 5385 | 86 | 32 | 1441 | 1441 | 4 |
| 39600 passive | 11325 | 10970 | 9871 | 240 | 74 | 3966 | 4138 | 8 |
| 39600 revised | 10933 | 10564 | 9516 | 215 | 76 | 4158 | 4158 | 5 |

The revised plan shortened both fights. On 3948, the longest closed hold fell from 124 to 87 fields but two extra effects failed to start. On 39600, 109 of 215 eligible small misses covered ranges absent from the three training miss lists. The plan covered 79 requests. Repeat data misses fell from 97 to 77. Program commands increased from 66 to 68, and whole-piece data misses rose from 25 to 32. This explains why predicted coverage alone is a poor release criterion.

On 39600, the passive capture stops 172 fields into a hold starting at update 3992. The revised run has a 183-field closed hold starting on the same update. Do not infer the change in peak duration from that pair. The latter interval, fields [17523, 17706), contains seven ROMD, four OVL and two music transfer completions in ldchk.tsv. In both recordings, keep.tsv shows program groups 33, 40, 39 and 26 missing on update 3992. Groups 33 and 40 had earlier requests. On the passive run the first three program reads finish just before the last visible hold begins. Compare the same update as well as the displayed interval when investigating this burst.

**Do not promote this layout.** Both trials added two closed long holds. The worst in-game meter reading increased from 346 to 363 in both tests. Music had no recorded underruns. With each matched input the opening, gameplay columns, 41 fighter samples, program and effect request order and tile misses by key agreed. The different uploads and missed starts still require visual and sound checks. No game build changed.

#### Combined program and data read

Run `python action_trial.py IMAGE.iso CONTROL TRIAL --logs CONTROL.dsk TRIAL.dsk --origin 39600` from this directory on expanded paired recordings. Use the original trial 4 image. The program recreates a temporary transfer in host memory for verification. It writes no disc files. The 39600 pair uses 4100 updates and follows pending starts and picture holds across the 4000 boundary.

The private slow-drive Ymir adapter waits for a request for 14 after 207 on the same update. At a normal low slot lookup it checks capacity, temporarily supplies a duplicate extent at OVL sector 246, and requests 19 sectors on the original seek. The adapter restores the original mapping after the transfer. A real disc would need separate space for the combined extent. This test does not include the change to disc placement.

The first six sectors contain 14, the next nine contain 209, then the seven half sectors in ascending order and a KiB reserved for the test. In that last KiB two short SH-2 routines call keep_copy on the slave. The first returns the byte count to the program reader so the original program check and relocation still run. The second services a normal cache miss in the next eight updates, returning success only after copying the requested KiB. Eligibility, address selection, dispatch and independent byte verification run on the host without a time charge. The drive transfer and copies run in the emulator. Standard cartridge timing, unchanged audio scheduling and no new permanent cache reservation.

Check the combined read against the original program and game data, the recorded transfer digest, the drive command and the source and destination slots. Match the separate in-slot delivery of 209 to its program call. Verify each data return against the cache call and a byte-checked fill answer. The program cache lookup for 209 still misses. Count physical commands in the emulated drive log separately from lookups.

For the stage 3 training histories, use `--origin 3948`, `--origin 8240` and `--origin 35000` on 4000-update recordings without a follow-up tail. Require the same controller input, gameplay, fighter samples, ordered program calls, data requests including update and range, and effect order. The action column is the elapsed field count across eight updates from the trigger. The later column spans the rest of the fight through the start of update 4000. Each pair has identical time before the action. Holds last at least 30 fields.

| Input | Action | Later | Total from 5 | Commands | Repeat data misses | Long holds | Held fields | Peak |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 39600 | 246 → 116 | 8870 → 9057 | 10970 → 11027 | 528 → 533 | 97 → 101 | 75 → 83 | 4140 → 4429 | 174 → 212 |
| 3948 | 267 → 174 | 6738 → 6737 | 9287 → 9193 | 416 → 409 | 24 → 22 | 67 → 66 | 3350 → 3315 | 172 → 129 |
| 8240 | 227 → 98 | 6344 → 6348 | 8077 → 7952 | 310 → 306 | 26 → 30 | 42 → 44 | 1975 → 1856 | 137 → 79 |

The first 107 commands from update 5 up to the new read match at 39600. The drive transfers the 19 sectors in 18 fields. Program 209 copies in one observed field. All seven data deliveries match the original bytes. Even so, the 989 matched cache requests gained 37 hits and lost 37. Sector 2644, normally carried with 2127, missed on the same update. Sector 310 needed another read at 943. A program copy became a disc read for 18 at 1734, 209 at 2103 and 233 at 3842. The original 130-field saving was smaller than the later loss of 187 fields. Reject this layout for release.

At 3948 and 8240 the action was shorter and the later window changed by at most four fields. The 8240 fight still had two more long holds. Neither lost an effect start, though total late delay rose from 857 to 868 and 720 to 728 ticks respectively. At 39600 the first start of 502 returned. Across these three comparisons tile misses by key agreed, uploads differed, the worst in-game reading was unchanged and there were no music underruns. Visual and listening checks remain open.

The fourth input, 35000, fails the effect order check. Of 317 requests the zero-based positions 241 and 242 switched from 18 then 611 to 611 then 18. Both runs missed only the first start of 422. Exclude the timing pair.

#### Keeping the neighbours in two reads

Add `--full-blocks` to the same comparison. Instead of servicing individual ranges, extend both program reads with the exact original four-sector blocks starting at 3996, 4788, 4812, 4500, 7268, 8888 and 4408 in ROMD.BIN. The seven blocks contain 29 distinct sectors. If the first slot has room for 53248 bytes, attach five blocks to 14 and two to 209. Otherwise attach three and four. Check the actual capacity of both slots. This uses 26 + 17 sectors or 18 + 25 sectors.

On a request for one of those blocks, the private adapter checks the source slot and the eight-update window. The SH-2 copies the whole 8192 bytes to the normal buffer. The game runs the original block checksum, decode, answer and cache insertions, including the neighbours and their ordering. The copy routine uses unused padding outside each program's declared size. Cache misses still count even when this replaces a drive command. Compare program and data drive commands separately. The same temporary mapping and host timing limitations apply.

On the same slow-drive model, the three matched inputs kept every cache hit and miss in place across 989, 1958 and 987 data requests respectively. Every program came from the same source as in its control. The same action and fight windows apply as above.

| Input | Action | Later | Total from 5 | Data commands | All commands | Long holds | Held fields | Peak |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 39600 | 246 → 158 | 8870 → 8959 | 10970 → 10971 | 240 → 233 | 528 → 522 | 75 → 80 | 4140 → 4266 | 174 → 175 |
| 3948 | 267 → 191 | 6738 → 6810 | 9287 → 9283 | 193 → 187 | 416 → 410 | 67 → 66 | 3350 → 3183 | 172 → 114 |
| 8240 | 227 → 140 | 6344 → 6271 | 8077 → 7917 | 117 → 110 | 310 → 301 | 42 → 42 | 1975 → 1770 | 137 → 101 |

At 39600 and 8240 the action needed no separate data commands. At 3948 six blocks served the action and one other data command remained. The later window had exactly as many data and program reads as before in all three pairs. At 39600 it had one more music command and one more effect command. The sum of drive command durations in that later window rose by 30 fields while elapsed time rose by 89. The difference needs further study because drive and game work overlap. The five additional long holds rule this version out for release.

First music time, zero music underruns, tile misses by key and the worst in-game report reading matched within each pair. Uploads varied. The first start of effect 502 returned on input 39600. No other starts were gained or lost. Total late delay changed from 1313 to 1330, 857 to 807 and 720 to 721 ticks respectively.

Input 35000 again failed the ordered request check. In both experiments the game checked 611 and 18 together at update 2972, reversing the check order seen across 2971 and 2972 in the control. The recorded starts still put 18 first with zero delay and 611 second with 28 ticks of delay in all three runs. Keep both timing comparisons excluded. These tests have no physical Saturn or visual and listening acceptance.

#### Can the action data survive from setup?

Run `python action_preload.py IMAGE.iso DIR` on a **passive** expanded recording. Use `--last 4100` for the extended control. The default checks space for the 19-sector candidate. Add `--blocks` for the alternative below. The tool only reads the inputs and reports numbers.

For each fixed low RAM slot, track the resident in every keep.tsv sample and each new load destination from update zero. Allow the larger of its declared program budget from CART.BIN and its whole-sector read size. Invalidate a fragment at the first overlap, even if a later resident would leave enough space. This screen excludes the slot extensions tested above.

* In the 19-sector design, put five sectors in each of slots 0 and 1 at byte offsets 43008 and 33552. This requires splitting 14 across them. Its sixth sector is followed by the data and metadata. Put 209 separately in slot 2 on stage 3 or slot 3 on stage 0. The slot 0 boundary has **zero** spare bytes after its largest observed program.
* For the data-only design, retain the original seven packed blocks without storing repeated payloads twice. The 47 entries contain 29 distinct sectors. A 1024-byte directory plus 33004 bytes of data fits in fragments of five, five and seven sectors with 52, 52 and 684 bytes spare. The host reconstructs and checks each complete 8192-byte block against the image, including the header, original order, padding and block sum. No stored item straddles two fragments. This would still require the program reads.

Both plans cleared the action windows in the four passive comparisons. On stage 0 at 39600 the third fragment would be overwritten by group 18 at update 1059, after the action at 845. The same team on stage 0 at 3948 did not trigger the move. Stage 3 also cleared the window at 1259 when changing the second partner to 2. These are retrospective bounds on observed program writes. A runtime preload still needs to pay for setup, check slot use and integrity before each reuse, invalidate before overwrites, and fall back to disc on a miss. The following experiment times the data-only layout.

#### Paying for the preload before the fight

The private adapter uses the ordinary four-sector read at ROMD 8196 during setup. It temporarily maps a copy of the 17-sector package immediately after it. The first KiB holds the directory. The last 640 bytes hold an SH-2 reconstruction routine and padding. The first two fragments go into slots 0 and 1. The last goes into slot 3 on stage 0 or slot 2 on stage 3. The adapter restores the image view after the last transfer. A real disc would require a new layout. Retaining the existing seek is an assumption of this model.

Build `action_stage.c` twice per stage with the project's big-endian SH-2 GCC and `-mb -m2 -Os -ffreestanding -fno-builtin -fno-stack-protector -fno-strict-aliasing`. Define STAGE as 0 or 3. Link the entry _entry first, then the rest of .text and .rodata, and extract that section in binary form.

| Stage | SETUP defined, 88 bytes | Reconstruction, 344 bytes |
| --- | --- | --- |
| 0 | 0x20249ab0 | 0x202584c0 |
| 3 | 0x202546a0 | 0x2024e260 |

The harness borrows 88 bytes of the fourth slot at offset 24000, saving and restoring the contents. At d_read_via it redirects the reader to the setup routine. The guest issues the original read, then three more reads of five, five and seven sectors. All four calls return through the original loader. The harness checks the slot bases, budgets and bytes. It withdraws the package on the first overlapping program load. Unavailable data takes the normal disc path.

After the same 207 then 14 trigger, the guest can reconstruct a requested block into the original buffer. The adapter supplies the index at entry, checks every output byte and leaves the game to validate and decode the complete block. The modeled drive and SH-2 pay for the reads and reconstruction. Installing the setup routine, choosing the package and block, checking ownership, dispatching and verifying bytes on the host are uncharged. This probe aborts on corrupt transfers. A runtime implementation would need its own checks and recovery.

Run `python action_stage.py IMAGE.iso COPY.bin TRIAL TRIAL.dsk --origin 39600` to check the setup transfers, program history, slot lifetime, cache misses and reconstructed answers. COPY.bin is the extracted reconstruction code for that stage. Use 3948 or 8240 for a 4000-update recording. Add `--control PASSIVE PASSIVE.dsk` to compare with a recording that loaded the same package without using it. Add `--lifetime` for reuse beyond eight updates. The paired check still requires the same initial field, setup transfer history, opening RAM, gameplay, sampled fighter state, program calls, data demands and effect order. An individual audit alone does not qualify a timing comparison.

##### Results with the preload in both recordings

All three extra commands finished in 13, 13 and 14 fields, respectively. Compare with an unused preload that issues exactly the same commands and leaves the same bytes in the same slots. This isolates the cost of using the data. It does not measure an improvement over the public disc. Use `--lifetime --extend-window` with the eight-update recording as control to isolate the extra uses after the initial move.

| Stage / input | Reuse | Blocks served | Eight updates | Fight fields | Data commands | All commands | Long holds | Held fields | Peak | Late ticks |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 / 39600 | Unused | 0 | 218 | 10155 | 214 | 492 | 79 | 3860 | 146 | 1269 |
| 0 / 39600 | Eight updates | 7 | 110 | 10074 | 208 | 485 | 83 | 3996 | 136 | 1332 |
| 3 / 3948 | Unused | 0 | 267 | 9479 | 200 | 424 | 80 | 3811 | 160 | 797 |
| 3 / 3948 | Eight updates | 6 | 182 | 9408 | 194 | 417 | 75 | 3635 | 115 | 755 |
| 3 / 3948 | Until expiry | 15 | 182 | 9308 | 185 | 407 | 73 | 3589 | 143 | 779 |

Times cover updates 5 through the start of 4000. The 39600 pair includes a 100-update observation tail. Among 1069 requests one cache hit appeared and two were lost. The package expired at 1872. The longest remaining hold at 3947 overlapped seven data reads, a program read and music. For 3948 all 1958 hit decisions matched. Keeping the fragments until expiry served nine more reads through update 2825. At 1403 a 101-field hold became 143 fields. In both recordings the hold overlapped six data commands, but music command overlap rose from 14 to 43 fields. Overlap alone does not prove cause.

Within each matched set, program sources, effect starts gained or lost, first music time, tile misses by key and worst in-game reading were unchanged. No music underruns were recorded. Uploads and hitch counts varied. In the table order the in-game hitch increments were 872, 881, 939, 930 and 940. Input 8240 served seven blocks, but the unused control produced an extra update 4001 in the same field as 4000. The harness rejected it. No timing comparison for that pair.

##### What changed before the move

The setup intervention itself changes the opening. The following diagnostics compare the public disc recording with the paid setup. The strict paired check excludes this comparison.

* On stage 0 the first recorded update shifted from 6802 to 6871. On both 39600 and 3948 the initial RAM differed at 93 bytes. At update 1 the game counters and first random value diverged. The original 3948 input never triggered the move. With the preload it triggered at 1259, served six blocks and expired at 1260.
* On stage 3 at 3948 the first update moved from 6942 to 6966 and update 5 from 7256 to 7279. Gameplay columns, opening RAM, fighter samples and the 1958 requests matched. The unused preload gained seven cache hits and lost fourteen. Its first music key-on moved from 1071 to 1155 fields after the first update. The first ten-sector music transfer began at 1053 instead of 938, after seven intervening effect, program and data reads. The following two-sector transfer finished at 1153 instead of 1069. Both key-ons followed that transfer by two fields. Reuse starts later and cannot recover this delay.
* The public 3948 recording reached update 4000 at field 16543, the unused preload at 16758 and the longest reuse at 16587. The 171-field saving against the unused control left the last run 44 fields behind the public recording. Reject this placement. A follow-up needs to preserve opening demand and the initial music fill before measuring any in-fight reuse gains.

Slow-drive Ymir only. No physical Saturn, visual or listening acceptance.

#### Does one less music read help the fight?

**Keep this experiment off.** In four matched slow-drive Ymir replays the first music key-on came earlier. Three inputs spent more fields on pictures held at least 30 fields. No pair changed which game-data requests missed. The music change alone leaves the main stutter problem in place.

Trial 4 starts MUS2D with a one-sector header, ten sectors and then two. The experiment reads three sectors synchronously, commits the first 4096 payload bytes and reads ten sectors in the background. Both wait for 24576 bytes before key-on. The drive spent only 10 to 12 fewer fields on the startup commands. The larger savings came from avoiding a wait behind other requests before the last read.

| Stage / input | Header to first sampled key-on | Intervening nonmusic commands | Fight fields | Long holds | Held fields | Peak | Meter hitches | Late effect ticks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 / 3948 | 147 → 32 | 7 → 0 | 9287 → 9325 | 67 → 73 | 3350 → 3562 | 172 → 173 | 943 → 941 | 857 → 882 |
| 0 / 39600 | 83 → 58 | 3 → 2 | 10970 → 10943 | 75 → 78 | 4140 → 4251 | 174 → 174 | 933 → 914 | 1313 → 1335 |
| 3 / 8240 | 47 → 33 | 0 → 0 | 8077 → 7965 | 42 → 41 | 1975 → 1907 | 137 → 153 | 923 → 918 | 720 → 705 |
| 3 / 35000 | 121 → 33 | 5 → 0 | 10615 → 10654 | 81 → 87 | 4468 → 4621 | 228 → 229 | 855 → 881 | 803 → 746 |

Each cell goes from stock to probe. Fight time covers updates 5 to 4000. Holds count by onset and include the full duration. Stage 0 continues through 4100 to close the final hold. The key-on counter can trail the guest return by one field. Late ticks sum observed effect delays over one tick. No music underruns appeared. One previously unresolved effect (502 on 39600) started 41 ticks late. Other unresolved occurrences stayed unresolved. The meter's worst value stayed at 346 on stage 0 and 266 on stage 3. Missed tile counts agreed by key, but upload histories differed. These are single comparisons with no physical Saturn, listening or visual acceptance.

Run `python stream_lead.py IMAGE.iso STOCK TRIAL --logs STOCK.dsk TRIAL.dsk --origin 3948` with the two recorder directories. Other origins are 39600, 8240 and 35000. The comparison checks matching header onset, transfers against the image, opening RAM, gameplay, fighter samples, program and data demand and effect order. The trial needs `lead189.tsv` with event, field, update and count. In order record read and header (3 sectors), commit, copy and lead return (4096 bytes), commit and copy (20480), then key return (24576). The private adapter aborts on a byte mismatch in the bounce buffer or the sound RAM ring. The log alone cannot prove ring contents.

The timing probe changes the sector count at the first fight header read and dispatches `stream_lead.c` at 0x202ff5b0 after the driver's disc-end call. The guest pays for the drive, helper and copies. Host installation, dispatch and verification are uncharged. These replays used the original disc image. The separate source experiment in the link12 audio driver requires `MVC_STREAM_LEAD=1` and only targets fight track 0x2d. Its SH-2 code sections grew by 224 bytes. With the switch omitted the object matched 7449bbd byte for byte. The enabled object has no link or placement qualification.

From a scratch directory in a Visual Studio developer shell, compile `cl /std:c11 /O2 /TC /DMVC_STREAM_LEAD=1 path/to/test_stream_driver.c` and run `test_stream_driver.exe`. Repeat with the switch set to zero. The host test uses synthetic data to check the full initial buffer, key-on threshold, reopening after another load, short reads, invalid headers and failed rewind.

#### Which sectors should stay after the first read?

Use spare low RAM in two program slots as a second cache. Both regions are 10240 bytes, starting at 0x2369e0 and 0x2414f0. Keep a packed sector only when the normal loader has already read it, including as a neighbour. Each sector costs its original whole number of 256-byte units plus an eight-byte tag and checksum. The recorder watches the slot bases, residents and load destinations and disables a region on conflict. The paired analysis rejects conflicts. These addresses only apply to the Trial 4 layout.

Train on the passive recordings of 18/36/38/40, stage 3, inputs 35000, 8240 and 17100. Rank a sector by the number of routes with packed misses after an earlier packed offer, then completions in long holds, total misses and sector ID. Require two routes and a consistent storage tag. Fill the two regions in order. Count only complete packed reads through update 3999. New copies can be saved as early as update 0. The ordering of the original offers can change once a read disappears.

Run the following from this directory with expanded recordings. Omit all four comparison options to reproduce only the plan.

```
python retain_sector.py IMAGE.iso --train DIR35000 DIR8240 DIR17100 --control STOCK --trial TRIAL --logs STOCK.dsk TRIAL.dsk --origin 3948
```

The private adapter calls the 192-byte `retain_sector.c` SH-2 probe through 0x202ff5b0 on return from the first selected packed rk_put and subsequent matching single-sector rk_load calls. It restores the borrowed bytes on each return. The guest copies and sums each saved item. On an ordinary miss the guest verifies the copy and runs the original rk_whole and rk_out. On ordinary hits the helper returns success directly. No disc layout, preload, cartridge timing, sound plan or meter changes. Host selection, dispatch, ownership checks and verification are uncharged. A missing or corrupt expected copy aborts the trial. A real implementation would need its own dispatch, slot invalidation, cache lifecycle and safe fallback.

The comparator verifies every hit in verifiedHits.bin against the original raw sectors in ROMD.BIN and checks the event sequence in retain193.tsv (save, pass or hit, then field, one-based step, cache call number, sector, tag, slot address, source or packed offset and length, destination). Save uses zero destination. It also checks opening RAM, gameplay, fighter samples, program order, game-data requests and effect order. Tile differences, unresolved voices, meter results and timing must be assessed separately.

##### Retaining sectors from update zero

The 18 selected sectors occupy 10056 and 9544 bytes. Inputs 3948, 23000 and 30200 were excluded from ranking. Input 8240 contributed to ranking. Each pair uses the original public Trial 4 disc in the slow Ymir model. Compare updates 5 to 4000. Count closed picture gaps of 30 fields or more. Served counts include repeated accesses that would have hit the original cache, so use the drive log to assess savings.

| Input | Served | Game-data commands | All commands | Fight fields | Long holds | Held fields | Peak | Meter hitches | Late effect ticks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | 37 | 193 → 179 | 416 → 402 | 9287 → 9241 | 67 → 80 | 3350 → 3659 | 172 → 143 | 943 → 949 | 857 → 709 |
| 23000 | 2 | 108 → 109 | 281 → 283 | 6877 → 6950 | 37 → 36 | 1884 → 1893 | 208 → 209 | 629 → 635 | 884 → 887 |
| 30200 | 2 | 85 → 83 | 232 → 229 | 6226 → 6129 | 31 → 28 | 1408 → 1370 | 142 → 162 | 682 → 651 | 849 → 757 |
| 8240 | 77 | 117 → 96 | 310 → 284 | 8077 → 7720 | 42 → 43 | 1975 → 1903 | 137 → 139 | 923 → 907 | 720 → 736 |

**Reject the opening intervention.** All four stock histories read block 6556 at update zero. It contained both 1419 and 477. At update 15 the original read of block 6116 supplied 1419 then 477. The saved copy served 1419, but the game immediately issued a new read of 4152 for 477. Across all four pairs the first 160 updates changed timing and tile events. Fetches without upload fell from 293 to 242, with 33 additional misses and 84 fewer by key. The first music starts relative to update zero were 1071 → 1017, 945 → 945, 893 → 896 and 934 → 934 fields in table order. The worst meter value stayed at 266. No additional effect failed to start and the music never underran. The extra time spent in long holds on 3948 and the changed graphics misses rule out promotion.

##### Accounting for the other sectors in each skipped read

Use `--pairs` to follow cache insertions from packed reads to later requests. Count only actual insertions using the driver's store counter. When omitting a read, exclude all its offers from later saves. Charge one exposure for each distinct sector a later cache hit used from that insertion without a saved single-sector answer. A multi-sector request is exposed even if a sector was saved. The screen assumes otherwise unchanged ownership and demand. It cannot predict the evictions and extra reads of a new gameplay run.

Try adding exposed sectors seen on at least two training routes, removing a sector or swapping one. Also try pairs offered earlier and used together in the same update on all training routes. Prefer the highest minimum omissions minus exposures across training routes, then highest total, fewest exposures and smallest item count. Stop when no tested move improves the score. Fit the larger items first. Without a start restriction this selected 17 sectors including 1419 and 477, occupying 19336 bytes. This layout only ran on the host.

##### Starting after music key-on

Add both `--after-music --pairs` to the paired command above. The guest probe is unchanged. The private adapter now waits until the first music key-on counter is positive and uses the plan trained on offers at or after the first sampled key-on. The plan uses 9784 and 10072 bytes. This changes both the eligibility time and the selected keys. The results below measure their combined effect against unmodified Trial 4. The comparator additionally requires the same first sampled key-on field and identical loader and sound logs before it.

| Input | Served | Game-data commands | All commands | Fight fields | Fields after 1500 | Long holds | Held fields | Peak | Meter hitches | Late effect ticks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | 23 | 193 → 181 | 416 → 402 | 9287 → 9139 | 5896 → 5763 | 67 → 65 | 3350 → 3271 | 172 → 179 | 943 → 928 | 857 → 846 |
| 23000 | 0 | 108 → 108 | 281 → 282 | 6877 → 6926 | 4511 → 4561 | 37 → 40 | 1884 → 2010 | 208 → 192 | 629 → 633 | 884 → 878 |
| 8240 | 64 | 117 → 104 | 310 → 294 | 8077 → 7851 | 5297 → 5128 | 42 → 38 | 1975 → 1837 | 137 → 137 | 923 → 915 | 720 → 735 |

3948 and 23000 were held out. 8240 was used in training. On 3948 the worst hold started around update 1628 in both recordings. The overlap with music commands grew from 14 to 29 fields and the overlap with game data from 107 to 109. The overlap with effect commands fell from 12 to 2. These intervals do not establish causation. Reproduce using `drive_overlap.py DIR DRIVE.dsk IMAGE.iso --last 4000`.

All three pairs in the table matched the first 160 updates in field timing and tile events. The missed tile counts matched by key throughout. Upload sets still differed. The first key-on was unchanged at 1071, 945 and 934 fields after update zero respectively. No music underruns appeared, the unresolved requests matched and the worst meter value stayed at 266. On 23000 ten sectors were saved and none served. The changed schedule added one music command. The screen correctly predicted no eligible reads on this input.

**Reject for production.** Both held-out inputs have regressions. The remaining training replay at 35000 also fails the strict comparison. Both recordings had 317 effect requests with identical occurrence counts, but effects 18 and 611 exchanged order around updates 2971 and 2972. Both still played, with delays of zero and 28 ticks respectively. Its longest hold was 246 fields against 228 in the control. Treat these observations as diagnostic only. All results are modeled timings without pixel, listening, report-screen or physical Saturn acceptance.

##### Can a normal opening read carry additional data?

Run `python retain_padding.py IMAGE.iso --train DIR35000 DIR8240 DIR17100 --test DIR3948 DIR23000 DIR30200` on the six original passive recordings. The host builds a candidate block only in memory. All six loader histories include ROMD block 5412 at update zero. Its single entry for 1089 copies three 256-byte units at offset 12. The last 7412 bytes are zero. Retain all bytes at offsets 4 through 779, replace part of the padding, recompute the original checksum and check the 8192-byte result. This does not change the number of sectors in the read.

Consider 1024-byte packed misses after the music starts. Require the window on at least two training routes. Exclude a window if a successful insertion from one of its reads supplied any later hit on a different range in training. Pack each remaining half independently with the existing maker codec, using raw bytes if shorter or equal. Fit whole windows including metadata, maximizing total route votes, then observed misses, then unused bytes. The block stores 17 windows in 6892 bytes including the header and per-entry lengths. The 520 spare bytes and the two program slot gaps are different budgets.

| Input | Matching reads | Distinct windows | Reads supplying another range |
| --- | ---: | ---: | ---: |
| 35000 | 18 | 14 | 0 |
| 8240 | 23 | 15 | 0 |
| 17100 | 17 | 13 | 0 |
| 3948 | 14 | 11 | 2 |
| 23000 | 7 | 7 | 2 |
| 30200 | 3 | 3 | 0 |

Compile `retain_copy.c` using `cl /LD /O2 /std:c11 /TC retain_copy.c` in a scratch directory and add `--library path/to/retain_copy.dll` to the host command. The native host decoder returned the original bytes for every selected window and rejected an absent key, all 6892 byte truncations and four malformed streams. The caller must validate the whole block before using the decoder and only publish the scratch output on success. Compiling separately with `-m2 -mb -Os -ffreestanding -fno-builtin -fno-stack-protector` and linking SH-2 text at 0x202ff5b0 gave 408 bytes, leaving 112 bytes by size. This excludes integration code. The helper has not been installed in the block or executed on the SH-2.

Skipping an original read also skips the normal cache insertions. The four exposed reads in the held-out inputs and changes in later evictions could reduce or reverse savings. The host experiment above only estimates opportunities. The following experiment measures them in emulation.

##### Does the same packet work when the lineup changes?

Append `--transfer PARTNER STAGE BOTH` to the `retain_padding.py` command. Use the passive origin 3948 directories described in the partner and stage comparison. Keep the original three training inputs and all 17 entries fixed. Each capture must show the four-sector read at update zero and enough room in slot zero. The stage-only extra update and partner-only terminal store use the same checked exclusions as the earlier diagnostic.

| Last partner | Stage | Eligible packed misses | Matching misses | Distinct entries needed | Bytes of 6884 entry bytes | Exposed reads |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 40 | 3 | 139 | 14 | 11 | 4868 | 2 |
| 2 | 3 | 225 | 22 | 11 | 4868 | 2 |
| 40 | 0 | 96 | 5 | 5 | 1884 | 0 |
| 2 | 0 | 48 | 4 | 4 | 1516 | 0 |

The stage 3 inputs used exactly the same 11 entries. Three entries (2136, 4959, 5528) matched all four configurations. Keeping the original matchup and varying the input across 3948, 23000 and 30200 gave a different intersection (1489, 1518, 2166). No single entry matched all six test recordings. Keep both stage and move coverage in the selection tests. Changing the stage or a partner can change which moves are played. These are host counts of original misses after music onset, with each needed entry charged once including its metadata and alignment. Only a gameplay comparison can measure the net reads saved.

##### Serving first-use data from the opening read

The next slow-drive Ymir experiment uses the same 17 windows for all three held-out inputs. The private adapter substitutes the checksummed block in memory before the game reads it. The original four-sector read at 5412 completes once at field 7032. The guest copies 7412 bytes after the original insertion at field 7033. The packet occupies the end of program slot zero in low RAM, which remained available on these recordings. The benchmark rejects an ownership conflict. Production would also need invalidation on reuse or a new match and fallback on failure.

Compile `retain_guest.c` with the SH-2 flags above plus `-fno-strict-aliasing`. Place `.pad_entry` first, followed by text and read-only data at 0x202384cc. The linked decoder and wrapper use 484 of the remaining 520 bytes. After the first music key-on, the slave checks normal cache results for aligned 1024-byte loads. On a miss it scans the packet, decodes a match into separate scratch space and uses the original output routine. A miss in both paths falls through to the original read. Guest read, checksum, copy, lookup, decode and output time are included. Emulator dispatch, ownership guards and verification are outside guest time.

Run `python retain_trial.py IMAGE.iso lead.bin STOCK TRIAL --train DIR35000 DIR8240 DIR17100 --origin 3948 --logs STOCK.dsk TRIAL.dsk` with unpacked capture directories and the corresponding linked binary. Substitute the other input origins and logs as needed. Use `--modes stock control` for the installation alone or `--modes control active` to compare with serving enabled. The latter requires identical pre-music loader and sound histories and the same first key-on. The comparator checks all returned cache bytes and matches packet answers by load order. It reports a single extra update only if recorded on the final refresh, keeping the comparison through update 4000. This happened on both 3948 copy runs. Both exited normally but missed the launcher's exact row-count check. The raw traces are unchanged.

The table covers updates 5 to 4000. Long holds are closed gaps of at least 30 fields between displayed pictures.

| Input | Served | On stock misses | Game-data reads | All commands | Fight fields | Fields after 1500 | Long holds | Held fields | Peak | Meter hitches | Late effect ticks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | 61 | 14 | 193 → 181 | 416 → 403 | 9287 → 9222 | 5896 → 5918 | 67 → 63 | 3350 → 3160 | 172 → 146 | 943 → 957 | 857 → 808 |
| 23000 | 10 | 7 | 108 → 100 | 281 → 272 | 6877 → 6789 | 4511 → 4495 | 37 → 33 | 1884 → 1681 | 208 → 209 | 629 → 628 | 884 → 868 |
| 30200 | 4 | 3 | 85 → 79 | 232 → 225 | 6226 → 6135 | 4098 → 4019 | 31 → 30 | 1408 → 1365 | 142 → 146 | 682 → 672 | 849 → 758 |

On 3948 the other 47 answers replaced ordinary hits. The changed insertion history gained 25 hits and lost 13 across all loads, saving 12 reads overall. The copy-only control still had 193 reads. Its first music key-on shifted from 1071 to 1076 fields after update zero and its held fields rose from 3350 to 3536. Enabling serving with this same opening reduced held fields to 3160 but increased meter hitches from 949 to 957. These are whole-run scheduling effects. The copy itself began and ended in the same field.

**Keep experimental.** The other inputs shifted music onset from 945 to 948 and 893 to 890 fields. All three changed the early tile schedule versus stock. Missed tile counts by key, unresolved effect requests and worst meter value (266) matched. No underruns were logged. The longer peak holds on two inputs and slower sustained section on 3948 rule out adopting this version. Pixel, listening, meter display and physical Saturn checks remain open.

##### Loading straight into slot zero

Repeat the same command with the direct probe and matching logs. Compile with `-DPAD_DIRECT` and link at 0x202387d8. At the original read for sector 1089 the emulator redirects the destination and saved pointer to 0x202369e0 before the guest starts the four-sector transfer. The stock checksum, first answer and insertion read from there. The packet starts at offset 780. No second copy runs. The adapter verifies the whole block at insertion and the comparator requires the miss for 1089, the correct insertion address and the same delivery and ownership checks. The two 3948 captures again ended with an extra update on the final field.

All three active runs and the installation-only control reproduced the copied variant's step logs, launch fields and displayed picture serials. Two other counters in the visible log differed. The direct and copied paths had identical results for every metric in the table, including the regressions. Direct delivery removed a copy but did not recover the original opening schedule in this model. Keep the trial out of the game.

#### Which blocks are safe bets for a matchup?

Run `python match_blocks.py IMAGE.iso A B C D E F` with the passive stage 3 recordings for team 18/36/38/40 at origins 35000, 8240, 3948, 17100, 23000 and 30200. The first 4001 controller samples must be distinct between recordings. Each row leaves out one recording, chooses up to seven complete blocks using the other five, then counts opportunities in the omitted recording. The 17-sector limit includes the directory and 640 bytes for code. Reconstruct each selected block byte for byte. The probe supports up to eight entries per block.

Count complete packed misses from update 5 through the start of 4000. Withdraw the entire package at the first observed slot conflict. That happened at 1699 and 2622 in the last two recordings. Allow a copy on **any** matching read while resident, including before the move. For each cell the first number is eligible reads and the second is completions during closed holds of at least 30 fields. The fixed move list came from prior analysis of these inputs. Only the other two columns use leave-one-out selection.

* Common requires demand in every training history. Maximize the lowest eligible count, then the total, then prefer fewer blocks.
* With `--holds`, require demand in at least four of five training histories and use the same ranking on completions during long holds.

| Input | Packed reads | Fixed move list | Common | Target holds |
| --- | ---: | ---: | ---: | ---: |
| 35000 | 170 | 21 / 18 | 8 / 3 | 11 / 7 |
| 8240 | 111 | 13 / 10 | 11 / 4 | 10 / 7 |
| 3948 | 149 | 14 / 12 | 6 / 4 | 7 / 5 |
| 17100 | 106 | 6 / 5 | 10 / 5 | 7 / 4 |
| 23000 | 84 | 0 / 0 | 7 / 4 | 6 / 4 |
| 30200 | 68 | 0 / 0 | 6 / 6 | 3 / 3 |
| Total | 688 | 54 / 45 | 48 / 26 | 44 / 30 |

The opening RAM and loader history through the original setup read were identical across these six recordings. They offer no signal for choosing between the two zero-use cases and the 21-use case at that point. The common lists covered every input but reached fewer completions during long holds. Reweighting for holds only partly recovered that loss. Completion during a hold does not establish that the read caused the hold. These are host counts on unchanged histories, with no timing prediction or physical test.

#### Keeping programs from the first read of a move

Run `python burst_retention.py IMAGE.iso CONTROL TRIAL --logs CONTROL.dsk TRIAL.dsk --groups 33 40` or supply only the tested group. Both recordings need 4101 step rows through update 4100. The control repeats the stage 0 passive run with partner 2 at input 39600. Its steps, fighter samples and visible serial stream reproduce the earlier recording through its cutoff. Use `--focus 845` or `--focus 1059` to examine earlier stalls.

In a private Ymir adapter on trial 4, use the first return from keep_again for each selected program after play setup begins. Check the slave entry PC 0x0601eb40 against the symbol, the return PC 0x0028e550, stack pointer and zero result. Log field, one-based step, group, return PC and old result in first152.tsv and change that result to one. The ordinary SH-2 code performs the checked save and relocation. The adapter decision is uncharged. No extra reads at setup, stage layout changes or cartridge timing changes.

Measure fields and commands from update 5 to the start of 4000. Charge each long hold by its onset and follow the display for another 100 updates to observe its end. The earlier 172-field lower bound closes at 174. Follow effects first requested in the window through that tail too. Four control starts previously counted as missing occur there. Verify the full gameplay sequence and 42 fighter samples. Require all program calls before 4000 to balance with verified transfers or resident sources. Ignore later program calls consistently, since a nested call can remain open at 4100.

| Kept | Fields | Data misses | Repeated | Program misses | Long holds | Fields held | Peak | Update 3992 fields | Meter worst |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Neither | 10970 | 240 | 97 | 66 | 75 | 4140 | 174 | 131 | 346 |
| 33 | 11074 | 247 | 102 | 65 | 85 | 4566 | 160 | 117 | 346 |
| 40 | 11104 | 248 | 107 | 67 | 84 | 4496 | 174 | 117 | 349 |
| Both | 11342 | 259 | 114 | 68 | 85 | 4734 | 186 | 101 | 349 |

**Reject all three.** Each chosen group survived until 3992. Keeping both saved two reads there but replaced five earlier copies with disc reads and gained one copy elsewhere. Group 18 went back to disc twice, 209 twice and 11 once. The net change was two extra program misses plus 19 extra game-data misses. Keeping 33 alone changed just one program source and reduced peak duration, yet it added seven data misses and ten long holds. No variant improved total fight time.

All four slow-model runs agreed on opening RAM, selection loads, gameplay, fighter samples, 512 outer program calls before the cutoff and 304 effect requests in the measurement window. Music had zero recorded underruns. All trials recovered the first start of effect 502. Keeping 40 alone lost the second start of 611. Only 33 alone matched the control tile misses by key. All three changed uploads. This is emulator evidence without physical Saturn, visual or listening acceptance.

#### How much does the matchup predict?

Run `python match_reads.py IMAGE.iso --roster 18 36 38 40 --stage 3 --train DIR35000 DIR8240 DIR17100 --check DIR3948 4000 --check DIR23000 4000 --check DIR30200 4000`. Use the passive 3948 recording and the two earlier stage-slot recordings. Without training the tool can inspect other four-fighter lineups. Supply the recorded stage. The tool checks the roster against opening RAM and uses the cold model for placement. It counts distinct observed 64-byte keys through the field before update 4000. Each key is assigned once in order of precedence, even if several tables contain it.

| Slow history | In cold load | Only in skipped entries of this lineup | Elsewhere in ROMG | Absent from ROMG | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3948 | 1016 | 868 | 303 | 304 | 2491 |
| 23000 | 973 | 434 | 104 | 220 | 1731 |
| 30200 | 1167 | 271 | 84 | 274 | 1796 |

For this team, use the 272-key stage change for 36 without gaps. From the intersection of 40 and 2, remove anything already loaded, in the changed stage or in the 1682-key trained bank. Keep all 517 remaining keys. Neither partner loses any previous coverage. No chosen key depends on the order of actions in the check recording. The 3948 results did inform the decision to try this policy.

| History | Eligible fill requests | Outside wide supplement | Outside wide plus 36 | Outside wide plus both | Unique keys still missing with both and original tables |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3948 | 1901 | 243 | 194 | 114 | 243 |
| 23000 | 910 | 211 | 211 | 93 | 155 |
| 30200 | 452 | 33 | 33 | 25 | 64 |

The request columns count a fill only when its entire requested byte range is present in the supplement, then subtract that count from eligible fills. No credit for joining disjoint stores, no simulated eviction and no timing estimate. The final column instead counts individual keys missing from all planned stores. Of those, 84, 80 and 48 respectively were absent even from the complete ROMG catalog. Keep demand fallback for new actions.

#### Two-partner memory test

Use `dual_partner.py` for this one layout. The expanded bank takes 83848 bytes for 2199 keys including its directory and alignment. Version 5 uses 21 payload pages with 2048 bytes for decode scratch in the upper half of the last page. Keep the decoded cache in a separate page. Compile sparse_read.c with `-DM16_SPARSE_MAIN -DM16_SPARSE_SHARED` and add `--defsym SHARED=1` to the wide split adapter build. Link at 0x02750000. The module takes 1484 bytes before the tags at offset 1792. Only main-task calls are eligible. Build a separate host library with both defines and `-DM16_SPARSE_COUNT`. Set M16_SHARED_LIB to its path for the unit tests. Run sparse_front_replay.py with the three original training pairs, `--both-partners --verify-front` and that library.

The private Ymir probe takes pool pages 831 through 848 inclusive, 17 payload pages plus the code page. Before copying the rest to 0x027f4000 through 0x027f8fff, check the arena top at 252160 and raise it to 274432. This reserves arena pages 62 through 66 and leaves the last 4096 bytes alone. The reserve also removes space from normal disc caching through RA_FREE in romd_block.h. Check ownership and the adjusted top on dispatch and verify every returned byte. Host placement and caller filtering are free in this model. It does not model loading the bank from disc, runtime selection, transition cleanup or a second fight.

Compare against the same stage substitution and original wide bank (one partner) using `sparse_trial.py ONE BOTH --front --helpers --split`. Also run the original `partner_preload.py --verify` comparison against the passive public recording. Count sectors in fight_budget.py from verified loader responses by file and logical sector, each occurrence after the first between updates 5 and 4000. Drive commands can request multiple sectors.

| Slow 3948 | Public Trial 4 | One partner | Both partners |
| --- | ---: | ---: | ---: |
| All drive commands | 416 | 276 | 268 |
| Game data commands | 193 | 76 | 69 |
| Repeated game data sectors | 129 | 22 | 22 |
| Game data commands in updates 3023 to 3037 | 4 | 7 | 5 |
| Fields in that interval | 103 | 154 | 105 |
| Total fields | 9287 | 7557 | 7556 |
| Fields after update 1500 | 5896 | 5024 | 5020 |
| Picture changes | 1365 | 1336 | 1334 |
| Holds of at least 30 fields | 67 | 32 | 37 |
| Fields in long holds | 3350 | 1489 | 1536 |
| Longest hold | 172 | 116 | 74 |
| Hitch increments | 943 | 997 | 1023 |
| First music from update zero | 1071 | 1054 | 1056 |
| Late effects | 47 | 49 | 50 |
| Late delay in ticks | 857 | 1132 | 1118 |

Both partner probes installed at field 7645, update 279, with the same initial stack and request. The complete step prefix matched between them. The earlier difference at update 46 relative to Trial 4 remains. Gameplay columns, opening RAM, 41 fighter samples, program order and 305 effect requests passed. All 3817 registrations checked at field 7204 and the stage checksum stayed `b1ea264b8967a9b5`. Both missed the same first starts for effects 422 and 611. Neither had music underruns. The same 293 tile fetches lacked uploads by key count but upload sets differed.

Only 100 of the 517 additional keys were starting addresses of eligible calls in the new recording. Dispatches increased from 371808 to 395535. Cold host replay reproduced all 371771 direct hits, 17335 fills, 94 whole-unit misses and 3630 of 6335 successful split reads. Group expansions went from 3218 to 3623. These are different request streams, so this does not isolate the cause of the extra work. The new longest hold spans updates 1701 through 1713. The earlier burst around update 3026 lost two reads for keys shared between entries 2 and 40.

**Keep this as a diagnostic.** The worst freeze got shorter, but time in long holds and hitch counts rose relative to the one-partner probe. No sustained speed gain, fidelity sign-off, report-screen test or physical Saturn result. Test which partner data needs a direct mapping before allocating a larger compressed supplement.

#### Which data merits direct access?

Keep the same keys across the original tables, two partner supplements and wide bank. Change only the placement rule. In the three slow training histories, group adjacent keys whenever a sampled read or eligible fill crossed their boundary. Score each group by total eligible fills divided by its number of keys. Prefer lower addresses on ties. Admit a group only if all keys are in the trained bank and none are already loaded. Stop at 314 replaceable stage slots and 294 distinct pages in the resulting lists. This reserves room for the extra registration table observed in this probe.

The result uses all 314 slots. Move the previous 272 partner keys to the compressed bank alongside the second partner's 517. The bank now holds 2157 keys in 269 groups and 83508 bytes. Reuse the same 18 pool and five arena pages and version 5 reader. This rule changes the stage registration pattern as well as the lookup path. It leaves the team, training inputs and union of available data unchanged.

Compare `partner_slots` with `frequent_slots` in match_reads.py. Subtract outside_supplement from eligible to count fill requests that the extra direct slots alone could cover. On the earlier 3948, 23000 and 30200 histories these were 49 to 1034 of 1901, 0 to 105 of 910 and 0 to 54 of 452. These are coverage counts on fixed streams. They exclude other direct reads and cannot predict the timing of a live run.

Use the three original training inputs in order. Add `--direct` to partner_preload.py with `--verify TRIAL --against PUBLIC` and to sparse_front_replay.py with `--both-partners --verify-front`. Both version 5 replays require residency25.bin, rk.bin and rkpg.bin. Check the opening roster and stage in ram0.bin, then check for a reserved arena, ownership of pool indices 620 through 637 and absence of overlapping program slots on recorded changes and cache samples through update 4000.

| Slow 3948 | Partner slots | Frequent slots |
| --- | ---: | ---: |
| Stage returns starting in added keys | 13957 | 138415 |
| Distinct starting keys among additions | 67 | 242 |
| Sparse dispatches | 395535 | 272385 |
| Expansions in host replay | 3623 | 1967 |
| Drive commands | 268 | 267 |
| Game data commands | 69 | 72 |
| Repeated game data sectors | 22 | 22 |
| Fields from update 5 to 4000 | 7556 | 7173 |
| Fields after update 1500 | 5020 | 4635 |
| Picture changes | 1334 | 1278 |
| Hitch increments | 1023 | 921 |
| Holds of at least 30 fields | 37 | 36 |
| Fields in long holds | 1536 | 1554 |
| Longest hold | 74 | 96 |
| First music from update zero | 1056 | 1042 |
| Late effects | 50 | 51 |
| Late delay in ticks | 1118 | 1160 |

The new stage checksum was `751cfb61fae1b87b`. All 3817 mappings checked at field 7204 with 295 tables. Reservation checks passed on 83 recorded changes and 190 program samples. All 4001 gameplay rows, initial RAM, 41 fighter samples, program and effect request order matched the passive public control. The full step records first differed at update 45. The stage now serves the four-byte request at address 2790144 directly at update 279. The compressed reader first ran at update 331, field 7681. This fails the update-279 comparison. The direct diagnostic checks this different start separately. Compare the combined changes only.

The longer freeze near update 1403 now overlaps four data commands, up from three. The longest hold grew despite a 5.1% reduction in total fields relative to partner slots. There were 56 fewer picture changes. No music underruns occurred. First starts of 422 and 611 were still missing, the tile upload sets changed and missed fetches fell from 293 to 221. No evidence yet of equal image or sound quality. The smaller raw hitch count also reflects a different number of pictures and elapsed fields. Keep the experiment private. A follow-up should test a mixed allocation that leaves room for the partner burst while serving frequent reads directly, then compare independent inputs.

#### Mixing partner coverage with frequent reads

Use `--mixed` in place of `--direct` for partner_preload.py and sparse_front_replay.py. Reserve all 272 keys from the partner 36 plan, then use the remaining 42 slots for complete groups ranked by training fills per key. Charge the 272 keys against both the slot and page limits before ranking. Reject incomplete plans. The compressed bank keeps the other 2157 keys in 270 groups, using 82248 bytes. No extra memory, timing changes or keys were added relative to the previous two placements.

On the 3948, 23000 and 30200 streams in match_reads.py the mixed slots alone cover 523, 48 and 27 eligible fills. Of the three layouts, mapping the frequent fills alone covers the most requests on each recording.

| Slow 3948 | Partner slots | Frequent slots | Mixed slots |
| --- | ---: | ---: | ---: |
| Game data commands | 69 | 72 | 69 |
| Game data commands at updates 1398 to 1414 | 3 | 4 | 3 |
| Fields at updates 1398 to 1414 | 88 | 108 | 88 |
| Repeated game data sectors | 22 | 22 | 22 |
| Fields at updates 5 to 4000 | 7556 | 7173 | 7432 |
| Fields after update 1500 | 5020 | 4635 | 4890 |
| Picture changes | 1334 | 1278 | 1312 |
| Hitch increments | 1023 | 921 | 963 |
| Long holds | 37 | 36 | 39 |
| Fields in long holds | 1536 | 1554 | 1685 |
| Longest hold | 74 | 96 | 94 |
| Host replay expansions | 3623 | 1967 | 2955 |

The mixed stage registered 3817 mappings in 295 tables with checksum `6e856e174b19b452`. There were 65726 stage returns starting in 107 of the added keys. Complete step records first differed from Trial 4 at update 45. The bank activated at update 279. Checks passed for opening RAM, gameplay columns, 41 fighter samples, program and effect order, 85 ownership changes and 190 program samples. Tile uploads differed and 221 fetches lacked uploads. The first music start was 1064 fields after update zero with no underrun. Effects 422 and 611 missed their first starts. The 51 late effects accumulated 1171 ticks. Although the target burst improved, total time in long holds increased. Keep this experiment out of the build.

The earlier selection read of the same ROMG entry is a separate operation. In the 3948 control, field.tsv shows the request for stage sector 880 (command 0x4370) at field 5963 in mode 4 with destination 0x027eb880. The second request was at field 7174 in mode 8 with destination 0x027ebc00. The latter followed entry registrations 63, 18 and 38 as recorded in gran67.tsv. Only the second layout has the measured prerequisites here. In rt.c, gl_done can also be set after a failed or refused read. Selecting the alternate stage by that flag or stage number alone is unsafe.

#### Which misses could an existing preload serve?

Pass `--audit-misses` to sparse_front_replay.py with the direct or mixed options above. Join every observed small fill in gran67.tsv to its checked loader answer and ordered cache result. Count misses whose answers begin in the measurement window. Exclude whole-piece requests of 4160 bytes. Report uncertain origins and pre-installation requests separately. A crossing requires all its keys in a single store. The audit checks membership only. It cannot prove adjacent addresses, safe pointer use or the time an actual change would save.

In the frequent placement at 3948, the 67 small misses included one before installation, one crossing stores, 19 missing pieces from the lineup, 13 with missing pieces listed only elsewhere and 19 with at least one piece outside ROMG. **Fourteen** requests already had all their keys in the compressed bank. Of these, 12 came from one non-interrupt four-byte caller. Those 12 answers accumulated 163 fields of waiting. The mixed plan saw 11 such requests and 164 fields. These wait sums can overlap other work and are not predicted savings.

#### Other slow-drive inputs with the same four fighters

Keep the frequent layout unchanged. Use the original three training inputs for selection. Replay two other inputs twice each, once with a passive Trial 4 recorder and once with the direct layout. All four runs use the public image and the 150 ms, 150 sectors/s Ymir model. Use `--origin 23000` or `--origin 30200` with `--direct --verify TRIAL --against CONTROL` in partner_preload.py. The pad column in the control must match the earlier recording for that origin across all 4001 rows. Check the trial against that control. These inputs were outside training but earlier coverage observations were available. These are two more action sequences on one team and stage.

| Metric | 23000 public | 23000 frequent | 30200 public | 30200 frequent |
| --- | ---: | ---: | ---: | ---: |
| Game data commands | 108 | 32 | 85 | 24 |
| Repeated game data sectors | 29 | 1 | 4 | 0 |
| All drive commands | 281 | 189 | 232 | 159 |
| Fields from update 5 to 4000 | 6877 | 5652 | 6226 | 5231 |
| Fields after update 1500 | 4511 | 3787 | 4098 | 3413 |
| Holds of at least 30 fields | 37 | 19 | 31 | 16 |
| Fields in long holds | 1884 | 810 | 1408 | 641 |
| Longest hold | 208 | 79 | 142 | 64 |
| Picture changes | 1457 | 1422 | 1386 | 1350 |
| Hitch increments | 629 | 621 | 682 | 658 |
| First music from update zero | 945 | 922 | 893 | 852 |
| Late effects | 41 | 40 | 37 | 39 |
| Total late delay in ticks | 884 | 895 | 849 | 1049 |
| Missing effect starts | 1 | 1 | 3 | 3 |

Both candidates passed the gameplay, opening RAM, 41 fighter sample, program order and effect order comparisons. Their full step records first changed at update 45. Both registered all 3817 entries with 295 tables. The reader started at updates 291 and 248 respectively. Cold replay reproduced the front cache with 1212 and 741 group expansions. Reservation checks covered 12 and 5 field changes plus 48 and 20 program samples. The same missing effect starts remained on each pair. Tile uploads changed and the fetches without uploads fell from 293 to 221 on both comparisons. A smaller count does not prove fidelity.

**Reject this configuration for release.** The 23000 trial added one stream underrun. Both public runs and the 30200 candidate recorded zero. Run `python music_window.py IMAGE.iso TRIAL DRIVE.dsk` with the expanded output and matching drive trace. On 23000 the audio counter increased at field 9641, update 1711. Both reported stream positions were 475136. This is a status sample, not a measurement of audible silence.

Verified music load completions were 165 fields apart at 9476 and 9641. Five program commands and four effect commands started between the earlier completion and the next music read. Three of the program commands were repeats and two effect reads were cut. No ROMD command started during that interval. The next music transfer ran from 9619 through 9633 and the loader logged completion eight fields later. Program 227 had loaded at update 1652, lost its slot to 157 by update 1676, then required a repeat at update 1699. Investigate the program slot decision and refill completion latency before changing global audio priority. This overlap does not establish a single cause.

#### Test one inline four-byte read

Repeat the frequent layout at input 3948. Change only admission to the compressed reader after activation. At the master dispatch, check for a non-interrupt, even-address four-byte read with return PC 0x060815f4 in the Trial 4 image. Reject addresses past 0x003ffffc. The return site in f_251a6 tests the alignment of the pointer and consumes the value inline. Check the aligned load and the branch to the two-word path at 0x06081746. Leave odd addresses, other functions and the original fallback alone. Verify the program instructions at runtime before admitting the caller.

Use the same byte verification on each success. Record the expected big-endian four-byte value, update, stack and source address at the reader return. Reject another lookup from that caller while its result is pending. At the merge at 0x06081600 check the same stack and update, and require R0 to hold the expected value. Log field, one-based update, source address and stack to inline106.tsv. Add `--inline` to the direct sparse_front_replay.py command to check one consumption record per hit. Use sparse_trial.py on the two frequent runs with `--front --helpers --split` to check their common opening. As before, host dispatch checks do not add SH-2 cycles.

At input 3948 on the same slow-drive model, all 11165 successful calls passed the consumption check, including 291 crossings. Another 138 calls missed. The stage registered all 3817 mappings with the same checksum as the frequent placement. Activation remained at update 331. The opening, gameplay, fighter samples, request order and reservation checks passed. The remaining 55 small misses included two fully covered by the bank and none from the tested inline caller.

| Metric | Frequent | Frequent with inline reader |
| --- | ---: | ---: |
| Game data commands | 72 | 58 |
| Repeated game data sectors | 22 | 5 |
| All drive commands | 267 | 250 |
| Fields from update 5 to 4000 | 7173 | 7004 |
| Fields after update 1500 | 4635 | 4516 |
| Holds of at least 30 fields | 36 | 26 |
| Fields in long holds | 1554 | 1231 |
| Longest hold | 96 | 100 |
| Picture changes | 1278 | 1304 |
| Hitch increments | 921 | 945 |
| Group expansions | 1967 | 2204 |

The worst hold moved to updates 2883 through 2896. Both runs started music after 1042 fields with zero recorded underruns and missed the first starts of effects 422 and 611. Late effects went from 51 to 50 and total delay from 1160 to 1097 ticks. Both logged 221 fetches without uploads, but the uploaded keys differed. The worst hold and hitch count increased despite the drop in total time in long holds. This separate experiment has no result on input 23000. It cannot clear the earlier audio regression. The model still supplies the extra bank without charging disc time. No physical console or visual acceptance check was performed.

#### Deliver the frequent layout with the fight stage

This is a host contract for a future loader. The Ymir comparisons still install the bank from host memory. The stock ROMG file ends at sector 1030 relative to its start. The next file already occupies the following disc address. Appending data needs a rebuilt layout.

For the cold second stage 51 request only, consider a duplicate stage followed by the compressed bank and reader. Keep the original stage for selection and all other matchups. Require the roster (18, 36, 38, 40), stage 3, mode 8, actual earlier registrations 63, 18, 38, expected destination, a free pool range and exclusive ownership during the transfer. A repeated request or a changed layout needs the original path.

| ROMG sector | Sectors | Destination | Contents |
| --- | ---: | --- | --- |
| 1030 | 16 | 0x027ebc00 | Frequent stage, existing 32000-byte header and payload |
| 1046 | 35 | 0x0273f000 | 17 packed pages and one sector for the reader |
| 1081 | 7 | 0x027f4000 | Remaining packed bytes and padding |

In delivery_plan.py use `segments(stage, cold)` with the checked direct stage bytes from partner_preload.verify and the unmodified result of dual_partner.install. Feed the three responses to `receive(chunks, (stage, cold))`. The model zeroes the omitted sector after the reader and the last three sectors in the arena, and requires byte equality before returning either result. The measured 1484-byte adapter and 83508-byte bank round-tripped. Each of 58 possible shorter whole-sector responses failed. Unit tests also change one byte in each response. A real loader needs integrity checks, cache invalidation and a clean fallback on failure.

Run `python delivery_plan.py DIR` on the expanded frequent-layout recordings at 3948, 23000 and 30200 and the separate inline run at 3948. At field 7173 the arena top was 220160. The original stage raised it to 252160. Through reader activation there were 31, 31, 29 and 31 ownership observations respectively, including the preceding field state. None conflicted with pool indexes 620 through 637 or the proposed five arena pages. Reserving through byte 274432 covers 16 existing cache tags above the logical stage. Fourteen overlap the five pages directly. No request for those 14 keys began before activation in that interval. Retire overlapping tags before use and guard against new allocations. The extra pool reservation is 18 pages. Including the gap above the logical stage, the reservation increases by 96000 bytes.

In gran_poll, the proposed three reads would use one open, one seek and a single close. Pass only the stage to gl_finish_read and gl_enter. At 150 sectors/s the 42 marginal sectors take 280 ms of transfer time if read-ahead continues. This excludes extra starts, verification, contention and any scheduling overhead. The traces describe the old schedule. They do not test this transfer, the lifetime of the reservation across rematches or physical hardware.

#### Keep programs selected from the opening loads

Supply `--opening-programs` alongside `--direct --verify TRIAL --against PUBLIC --origin 23000` in partner_preload.py. Use the same training recordings as for the frequent layout. To isolate a single admission, also pass `--only-program 29` or `--only-program 232`. An individual program must be in the trained set. For the unused prediction comparison substitute origin 30200.

In each training fight, find the cartridge programs loaded from disc during update zero that were read again from update 5 to just before 4000. Intersect across the three distinct controller histories. Only 29 (8632 bytes) and 232 (12004 bytes) qualify. Each takes three 4096-byte pool pages. The 23000 recording motivated this test. These admissions save first loads that already happen during setup. They do not add speculative reads or change the slot selector.

In the private Ymir adapter, intercept the slave return from keep_again at 0x0028e550 only on that first update and only for the selected group or groups. Require the same stack pointer and a zero return. Record field, one-based update, group, return address and old result in first107.tsv. Return one to exercise the existing checked save, relocation, ownership and in-place execution paths. The SH-2 performs that work. The host decision and initial supplemental bank delivery are uncharged. No music threshold change.

A saved program can bypass keep_load. Match the full outer ovl_group sequence, including nested calls, against the paired run. Check every ordinary miss against a verified OVL transfer and require a matching saved entry on bypass. Reject any change of source except a verified disc read replaced with in-place execution of a predicted group at the same update. Check the new pool positions at admission and on subsequent requests. The ordinary comparison still requires the original lookup sequence.

Input 23000, slow-drive Ymir, stage 3. The frequent column uses the same layout without early program retention. All four runs matched opening RAM, gameplay, 41 fighter samples and effect order. The three new comparisons first differed from public at update 1. Use both timing windows to include any extra setup time. The outer audit counted 51 full-trace requests per run. The only substitutions were 232 at update 674 and 29 at 1699 when selected. The later read of program 227 still occurred.

| Metric | Frequent | Keep 29 | Keep 232 | Keep both |
| --- | ---: | ---: | ---: | ---: |
| Drive commands | 189 | 187 | 188 | 185 |
| Program commands | 27 | 26 | 26 | 25 |
| Game data commands | 32 | 32 | 32 | 32 |
| Fields from update 0 to 4000 | 5966 | 5934 | 5935 | 5873 |
| Fields from update 5 to 4000 | 5652 | 5619 | 5619 | 5556 |
| Fields after update 1500 | 3787 | 3756 | 3767 | 3704 |
| Holds of at least 30 fields | 19 | 17 | 17 | 15 |
| Fields in long holds | 810 | 808 | 821 | 709 |
| Longest hold | 79 | 123 | 104 | 120 |
| Hitch increments | 621 | 632 | 626 | 614 |
| First music from update zero | 922 | 923 | 924 | 925 |
| Stream underruns | 1 | 0 | 0 | 0 |
| Missing effect starts | 1 | 2 | 1 | 3 |
| Total late delay in ticks | 895 | 884 | 927 | 903 |

Every new variant moved the worst hold from update 1699 to 1659. All missed the first start of effect 422. Keeping 29 alone also lost 329. Keeping both also lost 301 and 329. Keeping 232 alone preserved the starts but increased peak freeze and total late delay. All variants changed tile uploads. This is insufficient for visual acceptance.

**Negative control at 30200.** Both programs were saved, neither replaced a disc read. The effect comparison correctly rejects this recording. Two adjacent requests changed order, the second 221 and first 570. All 260 requests were present but missing starts rose from three to five. Exclude this pair from speed comparisons. Keep all three changes out of the build.

#### Timing the supplemental stage read on the SH-2

The first native loader trial keeps the existing Trial 4 file positions. In the private Ymir fixture a temporary view of ROMG sectors 880 through 937 supplies the frequent stage and two parts from delivery_plan.segments. This tests the proposed consecutive reads without building a larger image. The original selection read is unchanged. The following 42 sectors are restored after the call. This fixture is for a single cold fight only. A disc build would need separate storage such as the append above.

Compile stage_read.c for big-endian SH-2 with `-m2 -mb -Os -ffreestanding -fno-builtin -fomit-frame-pointer -DTRIAL4_EXPECTED=0x58b4b472u`. Link the text at 0x027f3c00 with entry _stage_read. The 540 bytes fit in the 1024-byte gap after the sector-rounded stage and before the arena supplement. The constant covers the three read buffers in order using a one-bit rotate then addition of each big-endian long, starting at zero. It is specific to this layout and adapter. Compile test_stage_read.c on a host with assertions enabled to exercise short reads, corruption, overlapping program copies, invalid pool maps, existing claims and a second activation.

At the slave gran_poll call at 0x0600fc10 check the original target 0x024d293c, sector 880, destination 0x227ebc00 and 16 sectors. Require mode 8, stage 3, roster 18/36/38/40 in RAM order, previous registrations 63/18/38, 271 tables and arena top 252160. The fixture supplies the routine in the gap and dispatches it through the uncached alias. The SH-2 checks the pool, reserves the space, retires overlapping data tags, performs all three d_read calls, clears the omitted bytes and verifies the result. A failed transfer releases the extra reservation and reports failure to gran_poll. The fixture stops on failure. Error recovery was exercised on the host only.

The original close, completion handshake, master purge and stage registration still run. Before activating the sparse reader the fixture checks every bank word in place. It no longer writes that bank into memory. Fixture dispatch, instrumentation and host verification remain uncharged. Standard cartridge timing, no early program retention or extra inline caller. No changed disc published.

Use `python stage_transfer.py DIR DRIVE.dsk` with each expanded recording. delivery110.tsv records adapter entry field, return field, ending relative sector, earlier entry IDs packed in order and final arena top. Match the three loader checks to one drive command. Check the preceding and following cache snapshots for exact overlap removal. Run partner_preload.py and sparse_front_replay.py as for the frequent layout, with the respective control and input. The presence of delivery110.tsv moves reservation checks back to the loading interval.

The adapter entered at field 7173. The drive began at 7174. The three reads completed at 7191, 7205 and 7208. The adapter returned at 7223. The drive advanced 96 sectors before close, 38 beyond the 58 delivered. The last 15 fields include checking and initialization while read-ahead continued. The ordinary path registered the stage at 7204 and the delivered version at 7237. This 33-field increase includes 17 fields for the extra reads. All 3817 mappings registered in 295 tables. Of 142 data tags, 34 overlapped the combined stage and reservation. The other 108 survived in place.

The following comparisons use the 150 ms, 150 sectors/s model, with one team and stage. The full window includes the extra reads. Counts of drive commands and long holds use the usual update 5 to 4000 window. A hold covers at least 30 refreshes.

| Metric | 3948 public | Delivered | 23000 public | Delivered | 30200 public | Delivered |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fields from update 0 to 4000 | 9601 | 7480 | 7191 | 6027 | 6540 | 5549 |
| Fields from update 5 to 4000 | 9287 | 7134 | 6877 | 5681 | 6226 | 5203 |
| Fields after update 1500 | 5896 | 4644 | 4511 | 3807 | 4098 | 3387 |
| Game data commands | 193 | 72 | 108 | 32 | 85 | 24 |
| Repeated game data sectors | 129 | 22 | 29 | 1 | 4 | 0 |
| All drive commands | 416 | 266 | 281 | 190 | 232 | 157 |
| Long holds | 67 | 32 | 37 | 20 | 31 | 15 |
| Fields in long holds | 3350 | 1407 | 1884 | 883 | 1408 | 605 |
| Longest hold | 172 | 97 | 208 | 105 | 142 | 63 |
| Picture changes | 1365 | 1272 | 1457 | 1420 | 1386 | 1349 |
| Hitch increments | 943 | 918 | 629 | 624 | 682 | 660 |
| First music from update zero | 1071 | 1107 | 945 | 959 | 893 | 887 |
| Late effects | 47 | 51 | 41 | 38 | 37 | 37 |
| Late delay in ticks | 857 | 1226 | 884 | 887 | 849 | 990 |
| Missing effect starts | 2 | 2 | 1 | 2 | 3 | 4 |

All three pairs passed opening RAM, controller, gameplay, 41 fighter samples, program order and effect request order. Each first changed a complete step row at update 1. The delivered runs passed 102, 31 and 20 field changes and 200, 58 and 28 program ownership samples respectively. Cold replay reproduced 1967, 1212 and 741 expansions. All six runs showed 293 fetches without uploads, with equal counts by key. Upload sets differed. None reported stream underruns. The meter was active and its worst counter rose from 266 to 298 in each pair. There was no report screen, pixel, listening or console qualification.

**Do not promote.** Compare voices.tsv with the file and sector spans in sound_plan.metadata and verified completions in ldchk.tsv. On 23000, effect 329 first waited at field 9506, with no sample address on its final check at 9691 (91 ticks late). SND20 sectors 83 through 90 completed at 9697. On 30200, effect 301 first waited at 11588 and still lacked an address at 11772. No corresponding six-sector transfer at SND02 offset 5 completed. Effect 570 was also waiting and its five sectors at offset 10 completed at 11744. Their union covers ten consecutive sectors. Investigate sharing that read while preserving both cache allocations and playback order. These observations do not establish that a longer single read would meet both deadlines.

The adapter gap also needs protection. Before dispatch the recorded cache contains a tag covering bytes at 0x227f3c00. The fixture writes the stub before the SH-2 checks pool eligibility. The successful path retires overlapping tags. A caller that continues after an early rejection could still have a valid tag over changed data. Keep the stub outside live cache space or retire the overlap before the first write. The current fixture aborts on failure.

#### Matchup preload with the inline caller and three sounds

Combine the charged stage transfer, extended opening read and inline four-byte consumer described above. The same 2157-key compressed bank and 314 extra mappings serve all four inputs. Dispatch and the stub installation guard remain external to the SH-2. These are slow Ymir recordings of Trial 4 with standard cartridge timing. Input 39600 was outside the three layout training recordings. It had already been examined in earlier experiments.

Run `python match_stalls.py IMAGE.iso COUNTED_SHARED_LIBRARY STOCK TRIAL --train DIR35000 DIR8240 DIR17100 --origin 3948 --logs STOCK.dsk TRIAL.dsk`. Repeat at the other origins. The tool checks the stock timing of first use of effect 611 to distinguish early, later and absent requests. A later request gets no credit for an opening start. It requires every inline hit to have a checked consumer, including when the total is zero but misses are recorded. It also checks the packed bank, ownership, stage mapping, controller, game state, fighters, program calls, effect order and missed tile counts. A completed program call may return on the terminal field. Both returns on 39600 belong to the last group 18 call. No updates or program rows were dropped in these four recordings.

| Input | Full fields | Fight fields | Fields after 1500 | Game-data reads | Repeated data sectors | Long holds | Held fields | Peak | Meter hitches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | 9601 → 7395 | 9287 → 7022 | 5896 → 4546 | 193 → 58 | 129 → 5 | 67 → 31 | 3350 → 1331 | 172 → 93 | 943 → 952 |
| 23000 | 7191 → 6009 | 6877 → 5636 | 4511 → 3761 | 108 → 32 | 29 → 1 | 37 → 21 | 1884 → 947 | 208 → 127 | 629 → 640 |
| 39600 | 8880 → 7100 | 8566 → 6727 | 5911 → 4550 | 132 → 28 | 108 → 4 | 61 → 30 | 2984 → 1369 | 139 → 113 | 836 → 802 |

Full fields include setup from update zero. The fight interval is update 5 to 4000. Inline hits and misses were 11165/138, 0/46 and 793/174 respectively. Compared with the extended opening alone, 3948 saved 14 further reads and 323 held fields. On 23000 the inline path served nothing and the altered timing lost two sounds that played in the extended version. At 39600 the longest hold overlapped 73 fields of program reads, 29 of music and one of effects. No game-data read overlapped it. Overlap does not prove causation.

First music shifted from 1071 to 1095, 945 to 964 and 1199 to 1144 fields. No stream underruns were logged. All 305 requested effects started on 3948. The first 301 and 329 on 23000 and the first two 623s on 39600 failed to start. On 39600 their final checks at fields 12413 and 12429 were each 31 ticks late with no sample address. SND12 sectors 0 and 1 completed at 12430. Check `voices.tsv`, `ldchk.tsv` and `sound_plan.metadata` for these events. All three regained effect 422. The worst meter value increased from 266 to 325. Tile miss counts matched by key but uploads changed.

**Reject this combination.** The fourth comparison at 30200 also fails the strict effect order check. Effects 221 and 570 reversed near updates 3346 and 3347. All 260 starts were recorded, with 22 game-data reads and 530 fields held. Treat that run as diagnostic only. These tests do not qualify visuals, listening quality, the report screen or physical performance.

##### Six effects in a single opening command

Repeat the previous comparison with `--six`. This is a retrospective test on the same four inputs. It only changes the opening sound plan. The stage transfer, inline reader and training recordings stay fixed. The private harness temporarily presents 22 contiguous sectors starting at SND06 sector 2. The first eight contain 481, 422 and 611, the next seven contain 301 and 623, and the last seven contain 329. All samples use their original lengths with even alignment. The harness restores the original view before play. It checks the addresses and all 41810 transferred bytes in sound RAM. Host dispatch, installation and checks are outside the timing.

The SH-2 runs `match_opening.c` in the retired stage helper space. Three reads return at fields 7237, 7240 and 7243. The first request triggers one 31-sector command, cut after 22 sectors. Opening takes 21 fields (7223 to 7244), six fewer than the three-effect version despite delivering ten more sectors. Five clips enter the ordinary ring. Reserving 2096 bytes at its upper end for 623 reduces capacity from 218112 to 216016. The comparator rebuilds the payload checksums from the image, checks every subsequent ring snapshot through update 4000 and records when each initial slot first changes.

| Input | Full fields | Fight fields | Fields after 1500 | Game-data reads | Repeated data sectors | Long holds | Held fields | Peak | Meter hitches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | 9601 → 7366 | 9287 → 6999 | 5896 → 4525 | 193 → 58 | 129 → 5 | 67 → 32 | 3350 → 1360 | 172 → 93 | 943 → 936 |
| 23000 | 7191 → 6037 | 6877 → 5670 | 4511 → 3793 | 108 → 32 | 29 → 1 | 37 → 14 | 1884 → 725 | 208 → 128 | 629 → 637 |
| 30200 | 6540 → 5540 | 6226 → 5173 | 4098 → 3359 | 85 → 22 | 4 → 0 | 31 → 15 | 1408 → 624 | 142 → 64 | 682 → 676 |

On 3948 and 30200 all 305 and 260 requested effects started, respectively. First music moved from 1071 to 1084 fields and 893 to 897. Summed late ticks rose from 857 to 981 and 849 to 893. Each had 72 fewer missed tile fetches, no extra misses by key and changed upload sets. The worst meter value rose from 266 to 316 on both. These results compare the entire experiment to stock. Adding three sounds to the previous experiment alone made holds on 3948 **29 fields longer in total**.

On 39600, protection restored both timed-out 623 starts at updates 3205 and 3218 with zero delay. All 314 effects started, but 18 moved ahead of 308 around updates 1890 and 1891. The strict comparator rejects that input. Its 28 data reads and 1400 held fields are diagnostic only.

The preload needs a lifetime for each clip. On 39600, 329 left its slot at update 3004 and was first requested at 3015. On 3948, 301 was displaced at 1562 before use at 1702. On 30200 it was displaced at 2660 before use at 3357. All three required a fresh fetch.

On 23000, 301 and 329 arrived in time for their first uses at 1664 and 1674. Both started without delay from their initial addresses. All 283 effects started. Summed late ticks fell from 884 to 808 and first music moved from 945 to 952. Tile misses and the worst meter value changed by the same amounts as on the other two matched fights. No stream underruns occurred on any of the four recordings.

**Keep this as a benchmark.** The changed effect order, later music and higher worst meter reading need investigation. There is no independent validation, pixel comparison, listening test, rematch test, report screen check or physical Saturn measurement here. The setup still depends on temporary host substitutions.

Program group 43 overlapped a long hold in all four controls and experiments at updates 1259, 1659, 2622 and 3000 in input order. Each overlap was 12 or 13 fields. The preceding groups varied (209, 26, 5 and 14). All four experiments read ROMD 5412 at field 7032. Consider carrying 43 there if it can replace the earlier 17-window packet, survive slot reuse and be decoded more cheaply than the avoided read. No gain from this substitution has been measured.

##### Finish the fighter sound load in three reads

Repeat the preceding slow-model test with `--six --batches`. Keep all six opening effects and the same game-data bank. In the private recorder insert `match_batches.inc` in the tracer after masking the PC. For plan 3 with two files, only raise the slave's R12 limit at 0x0249a7d8 for file index 1 after updates begin. The uncharged host hook checks the instruction words and plan state. All ordinary game checks and disc transfer times remain. This is specific to the late change of roster on these recordings.

The shared file still finishes with three two-sector reads at 72, 74 and 76. For SND18 the game loads the same 45286-byte prefix with reads of 8, 8 and 7 sectors instead of twelve calls. One 86-sector read-ahead command spans those three deliveries, then gets cut. The comparator checks the original sound table and response checksums, order, service limits, drive command and addresses at key-on for all planned clips. The table compares stock with the full experiment.

| Input | First music, fields | Music update | Fight fields | Fields after 1500 | Game-data reads | Effect commands | Long holds | Held fields | Peak | Meter hitches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | 1071 → 801 | 446 → 338 | 9287 → 7034 | 5896 → 4533 | 193 → 58 | 64 → 49 | 67 → 23 | 3350 → 1141 | 172 → 109 | 943 → 951 |
| 23000 | 945 → 779 | 399 → 324 | 6877 → 5655 | 4511 → 3768 | 108 → 32 | 49 → 37 | 37 → 17 | 1884 → 827 | 208 → 122 | 629 → 648 |
| 30200 | 893 → 784 | 403 → 324 | 6226 → 5191 | 4098 → 3381 | 85 → 22 | 47 → 33 | 31 → 13 | 1408 → 590 | 142 → 64 | 682 → 695 |

Relative to the six-effect opening alone, music started 283, 173 and 113 fields earlier. Game-data command counts stayed fixed. Held fields changed by −219, +102 and −34. Summed late effect ticks changed from stock by +147, −136 and +35. All 848 effects started across these three comparisons. No stream underruns occurred. Each recording had 72 fewer missed tile fetches by key with no new misses, but uploads changed. The first music key-on measures timing only.

On 39600 the timing change at updates 1890 and 1891 persists. In stock, effect 18 was born at 1889 and 308 at 1891. Both started at field 10423, 308 first. With either six-effect variant, their birth updates stayed the same and both were ready with zero ticks of delay. Effect 18 now started at update 1890 before 308 at 1891. **Exclude 39600 from timing comparisons.** All 314 effects started but the strict request order differs.

The displayed MAX includes setup. `meter_peak` brackets the first final maximum with changes in `meter.last_shown` and checks the closing gap against the meter's own sample count. On all four controls the previous change is at field 7021 during update zero. The maximum is recorded during update 15 at field 7290 (266). It moves to 7350 (325) with three opening effects and 7343 (316) with either six-effect version. The 30-field hold columns use the separate picture trace from update 5. **Keep this experimental.** The earlier music start still leaves extra hitches, the order discrepancy and outstanding visual, audio and physical checks.

##### Fit the observed matchup reads before adding speculative partner keys

Keep the three original training inputs, the direct stage table and its 314 extra slots. Add the **stock** histories for 3948, 23000 and 30200 when choosing compressed entries. Take the union of observed 64-byte keys outside the final mappings. Keep original duplicates when selected by the traces, and include both sides of a crossing if they are not contiguous in the final direct mapping. This removes 567 keys from the old supplement and adds 337. The result uses 1927 keys, 255 groups and 74068 bytes against 83508 previously. It retains the entire 21-page reservation including shared scratch. No freed memory is assumed.

Run `python match_working_set.py IMAGE.iso COUNTED_SHARED_LIBRARY --module READER_MODULE --training DIR35000 DIR8240 DIR17100 STOCK3948 STOCK23000 STOCK30200 --dispatch BATCH3948 BATCH23000 BATCH30200 BATCH39600 --rotate STOCK39600`. Use the six-effect recordings with the larger fighter reads and original bank. The host checks all 65536 key positions against ROMD and replays the recorded dispatches through the C reader. The three newly included inputs gained 3557, 166 and 90 served calls. Input 39600 gained only 18. No formerly served call was lost in these four traces. A served call can replace a cache hit.

For the larger fighter reads, match the previous bank's dispatch misses to confirmed small fills with `recurring_fills.history`. The candidate covers the missing parts of 52/52, 30/30 and 21/21 such triggers on the newly included inputs, and only 4/25 on 39600. The last input was excluded from key selection but had already been inspected. These are coverage counts on fixed traces. Removing a fill can uncover another request.

Rebuild the stage reader with the expected value from `delivery_plan.stage_sum` on the actual 16, 35 and 7 sector buffers. The previous constant 0x58b4b472 rejected this layout at field 7223 in the first attempt. Preserve those failures and do not use them for timing. The new constant is 0x944606ef. Use `delivery_plan.verify_rebuild` on the old and new 540-byte functions. Only the last four bytes should change.

Repeat the selection with each fourth input omitted. The three original histories always set the stage layout. The table counts 64-byte keys and calls on fixed traces. Exposed calls were hits in the original compressed bank. Restoring groups spends the remaining page space on whole groups of previously present keys, starting with the lowest cost per restored key. It never removes a newly selected key.

| Omitted | Old miss triggers covered | Uncovered keys | Previously covered keys lost | Exposed calls | Keys still lost after restoration | Calls still exposed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | 24/52 | 211 | 81 | 11106 | 20 | 3701 |
| 23000 | 23/30 | 46 | 16 | 1778 | 10 | 1090 |
| 30200 | 10/21 | 37 | 0 | 0 | 0 | 0 |
| 39600 | 4/25 | 84 | 0 | 0 | 0 | 0 |

Restoration is a host model only. The stock histories exercise different actions despite matching fighters and stage. Keeping a fallback is essential.

##### Gameplay with the smaller bank

Use the same `match_stalls.py` command with `--six --batches --working STOCK3948 STOCK23000 STOCK30200`. The preceding batch and this one use identical sound plans, input, stage table, number of sectors and page reservation. Only the compressed entries and required checksum changed. All timing here is from the private slow-drive Ymir model. Compare the smaller bank against the preceding batch to isolate its contribution. Stock is included for scale.

| Input | ROMD commands, stock → previous → smaller | Fight fields | Fields after 1500 | Long holds | Held fields | Peak | Meter hitches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | 193 → 58 → 3 | 9287 → 7034 → 6313 | 5896 → 4533 → 4006 | 67 → 23 → 11 | 3350 → 1141 → 503 | 172 → 109 → 80 | 943 → 951 → 986 |
| 23000 | 108 → 32 → 2 | 6877 → 5655 → 5371 | 4511 → 3768 → 3496 | 37 → 17 → 12 | 1884 → 827 → 600 | 208 → 122 → 102 | 629 → 648 → 698 |
| 30200 | 85 → 22 → 1 | 6226 → 5191 → 4841 | 4098 → 3381 → 3080 | 31 → 13 → 7 | 1408 → 590 → 269 | 142 → 64 → 64 | 682 → 695 → 696 |

On 30200 the only remaining game-data read is ROMD 6116 at update 15. No ROMD command overlapped the rest of the fight after reader activation. The drive still serviced 13 program, 9 graphics, 33 effect and 62 music commands. Program reads occupied 117 of the 269 fields held. The earlier first key-on at 777 fields comes with 34 late effects totaling 896 ticks. All 260 effects started.

On 39600 the small bank covered only four of the previous 25 identified triggers. Game-data commands fell from 28 to 24, including 23 after activation. All 314 effects started with no stream underruns. The 18/308 order check still failed. No speed credit for that input.

On 3948 and 23000 all 305 and 283 effects started. First music was at 801 and 778 fields. Late ticks totaled 1005 and 853. All three matched inputs had zero stream underruns and zero repeated ROMD sectors. Their worst meter reading remained 316 and their tile misses were 72 lower than stock with changed upload sets. Short hitches still warrant investigation.

Use `drive.data_reads` and `demand.identified_sites` to locate the remaining calls. All three inputs read 6116 at update 15 before installation. On 3948, data was in the compressed bank for both remaining fills. At update 643, address 710484 returned to 0x0279bf76 with instruction 0x4c0b. The current dispatcher checks the register-10 form 0x4a0b, while this code calls through register 12. At 1403 the two-byte read at 530546 returned to 0x00251bf6 with 0x54e8. Neither matched the existing dispatch paths. On 23000, update 1659 requested four bytes across the 64-byte boundary at 1850174 from interrupt context. Both keys were mapped. The shared reader excludes interrupts. Membership alone cannot establish pointer lifetime or permit a new caller.

**Benchmark only.** All three successful inputs influenced selection. The fourth illustrates the risk of relying on these actions alone. Keep the original fallback, the effect-order check and the meter. Resolve the remaining caller and interrupt cases and test independent inputs before considering integration.

##### Two more inputs with frozen contents

Use the preceding smaller-bank command with `--origin 45000` or `--origin 55000`. Neither input was used for placement. Both are disjoint portions of the same controller recording, on the same matchup. Keep the six training inputs, stage 3, fighters 18/36/38/40 and assists 16/56 fixed. The host checker now also requires the registration order 63/18/38/51. This guards analysis only. Any runtime selector needs to check confirmed picks before substituting data and fall back on a mismatch. Changing only the last fighter to 2 gave the same registration list but left 413 of 2555 observed stock keys uncovered, compared with 0 of 2491 on the original 3948 input.

* **45000** passed the request-order check. Stock → smaller bank in the slow-drive model gave 236 → 51 ROMD commands, 280 → 5 repeated sectors, 10229 → 7066 fight fields and 7125 → 4705 after update 1500. Closed holds of at least 30 fields fell from 80 to 31 (4349 → 1568 fields). The worst closed hold grew from 139 to 172. The latter started at update 2716 with 85 fields of ROMD, 30 music, 25 program, 12 effects and 20 outside commands.
* Both runs requested 296 effects. The probe restored 422 but lost 612 at update 284, the third 611 at 2077 and 434 at 2860. Their final checks still had no sample after 31, 31 and 91 ticks. Late ticks increased from 983 to 1152. Music started at 848 versus 1301 fields, with zero underruns. No extra missed tile fetches were recorded, but the upload sets differed. The meter maximum rose from 266 to 316. Reject this trade.
* **55000** reversed the requests for 471 and 311 around updates 964–966. The strict comparison rejects it even though all 253 effects started on the probe. No speed credit.

`drive.display` separates adjacent displayed changes from the live meter. The meter counts increments for gaps of at least three ticks, including long holds. Closed gaps of 3–9 fields occupied 3032 → 3822 fields on 3948, 1898 → 2535 on 23000, 2248 → 2508 on 30200 and 3066 → 3495 on 45000. Both open edges are separate. `comparison.paired_windows` partitions updates 500–4000 in groups of ten. An overlap or a command starting in either run counts, including cuts. Across the three original comparisons, the 292 windows with neither drive active took 3166 → 3382 fields (+6.8%). On 45000 the 64 quiet windows took 779 → 844. This measures elapsed fields on matching updates. CPU time, picture count and cause cannot be inferred from drive inactivity alone.

##### Can the nine observed inputs fit together?

Run the following with the original counted version 5 library and stock histories.

```
python match_working_set.py IMAGE LIBRARY --training TRAIN35000 TRAIN8240 TRAIN17100 STOCK3948 STOCK23000 STOCK30200 --combine STOCK39600 STOCK45000 STOCK55000
```

The six-input plan left 84, 152 and 159 observed keys uncovered on the last three inputs. Combining all nine took 87552 bytes including directory and padding, exceeding 21 pages less 2048 bytes of scratch by 3584. Trade one supplemental direct key for one compressed key on an existing mapped page at a time. Recompute each group's byte cost, skip original mappings, duplicates and both sides of known crossing reads, and stop at the first placement that actually packs. This retained 484 stage entries and all observed keys in 84 swaps, with 290 mapping pages and 2283 compressed-bank keys occupying 83948 of 83968 bytes. The host checked all 65536 possible aligned reads against source data or the expected miss.

Of 6607 distinct address and size pairs from sample and fill logs, 3000 mapped directly. The host reader returned the expected bytes on the other 3607, including noncontiguous crossings. This checks coverage independent of dispatch eligibility.

This is a retrospective fit. All nine inputs now inform placement. Match-start selection, executable delivery and performance are untested for this layout. The outgoing keys accounted for 1774 recorded request starts versus 554 incoming, counting both sample and fill logs. That can increase reader work. The unused space in the six-input plan is spent here and cannot also hold a program.

The same command counts how many histories touched each of the 2283 selected keys and how many actually needed its packed copy under this direct layout. A read crossing two keys needs both packed unless the last direct mappings place them consecutively in the same table. Count repeated samples and fills once per key per history.

| Histories | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Keys touched | 0 | 786 | 228 | 325 | 335 | 350 | 153 | 22 | 28 | 56 |
| Packed copy needed | 1 | 794 | 226 | 324 | 338 | 350 | 152 | 22 | 24 | 52 |

Keep key 45628 for now. It alone had no range requiring a packed copy, but the 17100 history includes a two-byte fill at 2920230 served by the direct map in this model. These observations explain why discarding rare keys is risky even with the lineup fixed. They cannot establish coverage of unplayed moves. For a transfer test, freeze the prediction before trying 18/36/38/2 with helpers 16/56 on stage 3 at origin 39600. This changes one partner from the stage 3 training case while retaining the same controller input. Keep unknown lineups on their ordinary load path.

##### Changing one partner on stage 3

Freeze the prediction before running the two passive tests. The target is 18/36/38/2 with assists 16/56. Use three recordings, in order.

* Stage 3, last partner 40, input 39600.
* Stage 3, last partner 2, input 3948.
* Stage 0, last partner 2, input 39600.

Run `python match_prediction.py IMAGE LIBRARY CONTROL1 CONTROL2 CONTROL3` with the counted version 5 host reader. Use the union of sampled reads and attributed fills. Keep the original direct tables covered and replace 314 redundant stage entries. First assign 40 slots by fill frequency, then rank groups by bytes saved per new direct slot, counting alignment and directory entries. Recheck crossings against the final table order. The 484-entry stage maps 294 distinct pages together with the preceding tables. The 2114 packed keys use 83940 of 83968 bytes. The host checked every aligned key and 2839 packed ranges out of 5263 distinct training ranges. Both key lists are pinned by their hashes in the checker.

Add `--score PASSIVE --origin 39600` or use 65000. The original Trial 4 slow Ymir recordings used the same assists, stage and lineup. Input 39600 tests transfer across matches. Input 65000 had no part in selecting these lists. Count each complete byte range once in the first column, including requests that cross keys. The other columns count events.

| Input | Distinct ranges covered | Eligible fills covered | Confirmed misses covered | Fields waiting on uncovered misses | Of those, in closed holds of 30+ fields |
| --- | ---: | ---: | ---: | ---: | ---: |
| 39600 | 2321/2321 | 681/681 | 125/125 | 0 | 0 |
| 65000 | 1664/1723 | 255/277 | 24/28 | 51 | 12 |

These are coverage estimates on fixed requests. Miss windows are the intervals between the cache call and its answer, which can include other work. Exclude hits and the seven opening misses in each run. The reader cannot automatically intercept every covered request. Across the 59 uncovered ranges on 65000, 53 keys were absent, including 46 missing from the entire catalog. Neither partner table supplied any of the 53. A separate look at stage 3 with partner 40 and the same input found all 59 exact ranges there. That recording was outside the frozen prediction.

##### Running the frozen prediction

**Keep this experiment private.** Two paired slow-drive Ymir runs show fewer long freezes. Both add missed tile fetches by key and increase cumulative late sound ticks. The independent input also records more meter hitches. The test does not verify visible parity, audible parity, the parked report screen or physical Saturn performance.

Use the stage-only version 5 reader without changes to the sound plan or cartridge timing. The private harness checks both teams, assists and stage at activation and at the read site. Replace the second stage 3 read in memory only. Load the proposed direct and compressed data through the existing 16/35/7 sector adapter with expected sum `0x0f991f20`. The SH-2 reads and verifies the bytes, while routing and harness checks are uncharged. On both recordings the last preceding cache snapshot was at field 7121. The transfer ran at 7148–7197, the next cache snapshot confirmed retirement of exactly 34 tags, and all 3817 registrations checked at field 7211. The reservation appeared at 7149 after the last ordinary allocation snapshot at 7009. Account for 295 live mapping pages at registration.

Add `--trial TRIAL --logs PASSIVE.dsk TRIAL.dsk` to the scoring command. The diagnostic prints both streams before the strict comparison. Check all 4001 gameplay rows, opening RAM, 41 fighter samples, program order, drive commands, effects and meter. Control and trial use the same 150 ms seek and 150 sectors per second. Fight duration runs from update 5 through 4000. Update 5 itself arrived 31 fields later in both trials.

| Input | Game-data commands | Program commands | Fight fields | Fields after 1500 | Closed holds ≥30 | Held fields | Longest | Meter hitches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 39600 | 128 → 6 | 52 → 49 | 8678 → 6510 | 5975 → 4495 | 57 → 26 | 3039 → 1129 | 156 → 98 | 811 → 782 |
| 65000 | 31 → 6 | 10 → 10 | 5367 → 4980 | 3241 → 3234 | 15 → 5 | 552 → 231 | 63 → 63 | 705 → 717 |

* On 39600 the strict comparison rejects the first-check order of effects 311 and 350 at positions 282–283. They started together on the control and one field apart on the trial. Both had zero recorded delay. All four runs lacked the first start of 422 and recorded zero music underruns. Late ticks rose from 1370 to 1587 and from 628 to 747. First music moved from 1373 to 1340 and from 1057 to 1052 fields after the start.
* On both inputs missed fetches fell from 295 to 241. Counting differences by key gives 73 fewer and 19 extra. The meter maximum rose from 313 to 343 in both pairs. The strict comparison on 65000 completes but that alone cannot qualify the change.
* Both runs fetched four bytes at 1938372 at update 15 before the compressed reader was active. After activation the five remaining requests on 39600 were all present in the bank. Three came through caller `0x060815f4`. Investigate dispatch eligibility there before spending more memory. On 65000 the five remaining requests were absent, including a one-byte read at 1681854 that did not trigger a confirmed miss on the passive stream. Simply adding the partner-40 history at 65000 to the frozen placement costs 86448 bytes. A retrospective attempt grouping crossings and ranking marginal savings reached 84212 bytes, still 244 over budget. The subsequent within-page exchange found no fit with crossings protected. This does not establish a lower bound.

##### Reading the same match bank from one more caller

Replay the same two inputs, this time enabling the existing four-byte consumer at 0x060815f4 with the frozen prediction. Use `--inline` in the preceding trial command. Keep the ordinary sound plan, standard cartridge timing and the same 16/35/7 sector transfer. No compressed read from interrupt context. On each hit the probe checks all four bytes and the value, update and stack at the join at 0x06081600.

On 39600 the caller hit 538 times including six crossings, and fell back 177 times. Three of the six remaining game-data commands disappeared. Compared with the frozen trial the fight took 6408 fields instead of 6510, all 102 fields saved after update 1500. Closed holds of 30 or more fell from 26 to 20 and their combined duration from 1129 to 935. The longest rose from 98 to 99, hitches from 782 to 794 and late ticks from 1587 to 1719. There was no change in missed tile fetch counts by key. The first-check order changed at positions 104–106. The 65000 run never called this site. Its 6338 consumer records, gameplay, visible stream, voices, dispatches and loader replies matched the frozen trial byte for byte.

Three four-byte requests remained on 39600. At update 15 address 1938372 was packed but the reader was inactive. At 3000 the interrupt read at 1850174 crossed from key 28908 in table 63 to key 28909 in table 38. Both keys were mapped but their bytes were not consecutive in one table. At 3868 address 710436 came from a different indirect caller at 0x02787f76.

##### Filtering the bank by stage

Use `--fourth PARTNER40_65000` with the same three controls. This is a retrospective experiment informed by the first two test runs. The additional recording uses the same input as one test. Exclude only whole stage 0 samples whose keys belong exclusively to catalog entry 48, never occurred on any of the three stage 3 inputs and never appear in a stage 0 fill. This leaves two of the 445 stage-exclusive keys protected by fills. Keep requests spanning an omitted key and a protected one. Move keys 11100 and 30287 into direct slots in place of 1294 and 26216, which move into the bank. The interrupt path stays unchanged.

All 5063 retained training ranges fit. The 1753 packed keys use 67300 bytes. Checking every directory extent shows one free sector at the end of the pool payload and seven contiguous sectors in the arena before scratch. These sectors are already transferred and reserved. The reservation and transfer length stay fixed. The counted host reader also covered every distinct range in both original passive recordings. The stage adapter sum is `1368a9aa`.

Reproduce the comparison using the original passive recording for each input. Repeat with 65000 and its corresponding files. For the unfiltered comparison omit `--fourth` and use the matching inline trial and drive log.

```
python match_prediction.py IMAGE LIBRARY CONTROL1 CONTROL2 CONTROL3 --fourth PARTNER40_65000 --score PASSIVE --origin 39600 --trial FILTERED --logs PASSIVE.dsk FILTERED.dsk --inline
```

The following slow-drive Ymir results compare the frozen prediction with the extra caller against the filtered bank with the same caller. Both filtered runs matched their passive controls at all 4001 gameplay updates, opening RAM, 41 fighter samples and program order. Each cleared 34 stale tags, checked all 3817 registrations and used 295 mapping pages. Update 5 remained 31 fields later than on the passive recordings.

| Input | Game-data commands | Fight fields | Fields after 1500 | Closed holds ≥30 | Held fields | Longest | Meter hitches | First music | Late ticks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 39600 | 3 → 3 | 6408 → 6376 | 4393 → 4400 | 20 → 23 | 935 → 1038 | 99 → 98 | 794 → 772 | 1340 → 1360 | 1719 → 1764 |
| 65000 | 6 → 1 | 4980 → 4910 | 3234 → 3182 | 5 → 6 | 231 → 253 | 63 → 63 | 717 → 708 | 1052 → 1087 | 747 → 722 |

* Both inputs still wait at update 15. The drive now serves address 652086 instead of 1938372. The original trace already showed a fill at 652086. On 39600 the interrupt crossing remains and the last command moves to 710464, the next 64-byte key. The reader activates at update 246. There are also 49 program, 74 music, 78 effect and nine graphics commands.
* On 65000 no game-data commands remain after activation at update 308. The fight still has ten program, 58 music, 49 effect and five graphics commands. The first request for effect 611 at update 1172 started after 24 ticks with the frozen bank. With filtering it waited behind 178 and expired at field 8602, before the read finished at 8617. Later requests started. This loss occurs well before the end of the recording.
* Both inputs went from 241 missed tile fetches to 329. Counting by key gives 114 more and 26 fewer. The passive count was 295. All four runs lacked the first start of 422 and recorded zero music underruns. The filtered 39600 comparison rejects the changed first-check order at positions 104–105 and 282–283 against passive. The 65000 comparison returns diagnostics even with the lost start.

**Reject the filtered trial.** Both inputs spent more time in long holds and started music later than the inline comparison. The filter and direct slot changes were tested together. Separate them before attributing any regression. These are private emulator experiments and do not establish visible or audible parity or physical Saturn speed.

##### Isolating the opening requests

Use the four-input command above with `--variant filter_only` to retain the original direct table. The default with four inputs remains `targeted`. Use `--variant opening_run` to start from targeted and place 10188 through 10196 together in the direct table. These keys cover the observed opening sequence on the second sector. Move 8283, 9499, 24632, 25266, 46358, 46366, 53273, 55474 and 59428 into the compressed bank. The choices are retrospective. Both layouts preserve all 5063 training ranges and use 1753 packed keys.

| Placement | Packed bytes | Ranges needing packed support | Unused pool sectors | Unused arena sectors | Stage sum |
| --- | ---: | ---: | ---: | ---: | --- |
| Filter only | 67264 | 2489 | 1 | 7 | `d52c90f1` |
| Targeted | 67300 | 2486 | 1 | 7 | `1368a9aa` |
| Opening run | 67768 | 2488 | 0 | 7 | `341dbb56` |

On the slow Ymir model, restoring the original direct table with the same stage filter removed the increase in missed tile fetches on both inputs. Both returned to 241, identical by key to the unfiltered inline comparison. On 65000, 611 still lost its first start. The direct slot changes alone therefore cannot explain that loss. On 39600 the strict effect order check still rejects positions 104–105 and 282–283 against passive.

| Input | Placement | Game-data commands | Program commands | Fight fields | Fields after 1500 | Holds ≥30 | Held fields | Longest | Meter hitches | First music | Late ticks |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 39600 | Filter only | 3 | 49 | 6406 | 4388 | 22 | 1008 | 84 | 784 | 1341 | 1763 |
| 65000 | Filter only | 1 | 10 | 4895 | 3158 | 3 | 147 | 63 | 709 | 1053 | 754 |
| 39600 | Opening run | 2 | 49 | 6395 | 4389 | 21 | 956 | 98 | 773 | 1330 | 1687 |
| 65000 | Opening run | 0 | 10 | 4881 | 3162 | 4 | 166 | 50 | 721 | 1032 | 715 |

**The opening wait disappeared in both runs.** On 65000 all 31 passive game-data commands between updates 5 and 4000 disappeared. The remaining 122 commands were ten program, 58 music, 49 effect and five graphics reads. On 39600 the passive count of 128 game-data commands fell to two, at updates 3000 and 3868. These two accounted for 23 fields in closed holds of at least 30 fields. Program reads overlapped 451 such fields. Against targeted, time in long holds fell by 82 fields but total fight duration grew by 19. Update 5 itself still began 31 fields later than on passive.

**Reject both layouts for release.** The opening run recorded 313 missed tile fetches on each input, 21 more and three fewer by key against passive. On 65000 effect 611 still missed its first start and meter hitches exceeded the passive count of 705. On 39600 the strict comparison rejected the changed sound order at positions 282–283. All four runs matched gameplay and program request order, lacked the first start of 422 and showed zero music underruns. None establishes graphics, sound, performance report or Saturn hardware parity.

##### Leaving room for the next program

On the busier input at update 3522, the loader saved a 7996-byte copy of program 152 with nine free pages. This left seven. The following 36456-byte program 11 needed nine pages. Every existing copy was within the 12-lookup protection interval. Saving 153 took three more pages. Two more reads of 11 followed at 3524 and 3525 before the cache could save it. This sequence recurred with the frozen, inline, targeted and filter-only layouts. Count unowned pages minus all extents of saved copies. The actual store result determines whether the allocator found usable runs.

Run `python program_admission.py OPENING TRIAL OVL.BIN --histories CONTROL1 CONTROL2 CONTROL3 PARTNER40_65000` on expanded recordings. Look for a program with exactly two lookups, both misses immediately followed by the same other miss in that update. The second program must recur later. Require two agreeing histories and reject conflicting reuse. Only 152 followed by 11 qualified. The stage 3 partner 40 and stage 0 partner 2 histories had 69 and 118 lookups of 11. Both replayed input 39600, so this does not test independence from player actions. Neither of the other inputs exercised the pair.

The private test changes only the second return for group 152 from `keep_again` on the slave. At entry 0x0601eb40 save the group, return address and stack. At 0x0028e550 with matching stack, require results 0 then 16777216 and return zero on the second. Record field, one-based step, group, return address and original value in admit231.tsv. This bypasses the pin and save decision for that one copy. The host condition has no guest charge. Check each ordinary lookup and verified disc response, the two override records, the copy extents and the order of group requests separately from the timing comparison. Compare the sequence of outer entries separately. Some nested returns are absent from this capture, so entry order does not verify return balance.

The two opening-run recordings at 39600 matched all 447 outer entries, 433 lookups, 4001 gameplay updates, opening RAM and 41 fighter samples. Only the source of 11 changed at updates 3524 and 3525. The trial saved it at 3522 across pages 613–619 and 638–639. No room remained for 153, which had no further lookup. Program commands fell from 49 to 47 and fight fields from 6395 to 6372. All 23 fields were saved after update 1500.

* Update 3522 to 3527 took 125 → 75 fields. Two long holds of 63 and 40 fields became one of 65. Later, one hold of 32 fields became two of 37 and 33. The additional hold overlapped program 51 and a sound read. Both fights ended with 21 long holds totalling 956 fields, longest 98.
* Music first appeared at 1330 in both with zero recorded underruns. Cumulative late effect ticks fell from 1687 to 1635, with no change of effect order or lost starts against the opening run. Meter hitches rose from 773 to 774. The missed tile counts matched by key, while uploads fell from 28883 to 28876.

**Keep the admission change experimental.** It removed both local rereads but did not reduce total long-hold time. The comparison against passive still fails sound order and adds missed tile fetches. No release change or physical Saturn test.

##### Carrying two effects with the stage

The quieter input lost the first start of effect 611 at update 1172 with the opening-run placement. At field 8562 the cache already showed a reservation for 178. The first check of 611 was at 8562 and its queue entry appeared in the next snapshot. The read of 178 completed at 8573 and the three sectors for 611 arrived at 8596. The earlier targeted experiment had both pending before choosing 178. Reordering pending requests alone cannot reliably fix both cases.

Use the same four inputs and `--variant opening_run --inline` with `--stage-effects effects.bin` in the match prediction command. Put the original reader module.bin beside the counted library. Build the private stub in a scratch directory with the existing big-endian SH-2 compiler.

```
sh-elf-gcc -mb -m2 -Os -ffreestanding -fno-builtin -fomit-frame-pointer -DTRIAL4_OPENING -c PATH/stage_effects.c -o effects.o
sh-elf-ld -Ttext=0x027f4000 -e _stage_effects -o effects.elf effects.o
sh-elf-objcopy -O binary -j .text effects.elf effects.bin
```

The checker requires seven unused sectors in the arena and unchanged scratch. Put the 348-byte routine at offset zero. Reserve the first 1024 bytes for code and alignment, then use 10352 bytes for effects 422 and 611 including padding. The original SND06 offsets are 9226 and 22594. There are 2960 bytes left in that transfer. Check all three read hashes and stage sum `81b12843` before calling the routine from the verified close at 0x0600fc42. The private harness dispatches to 0x227f4000 and checks every byte in sound RAM on return, including the padded final byte. Record start, return, step, cursor and addresses in effects232.tsv. The SH-2 performs the close, checks and copies. Harness dispatch and comparison time are uncharged. The ordinary demand path remains available if installation is declined.

Both slow-drive Ymir recordings delivered the same 16, 35 and seven sectors. The stage returned at field 7197 and the effects were installed at 7198. Both 422 and 611 started on their first check with no delay. On 39600, however, the first two requests for 623 went unanswered at updates 3205 and 3218.

For the second test, rebuild with `-DSTAGE_PIN_623` and add `--pin-623` to the comparison. Use the first 2095 bytes of SND12 followed by a zero. The 412-byte stub reduces the 217600-byte ring to 215504 and puts 623 immediately above it at 423888. This leaves 864 bytes in the transfer after code alignment and the three samples. Stage sum `eacc6a99`. Verify the extra address in pinned232.tsv, each ring snapshot, every request and key-on of 623, and the loader checksums. Both versions of test_stage_effects.c passed with synthetic data. Recompiling both SH-2 routines reproduced the measured bytes.

| Input | Placement | Game-data reads | Fight fields | After 1500 | Long holds | Held fields | Longest | Hitches | First music | Effect starts | Late ticks |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 39600 | Opening run | 2 | 6395 | 4389 | 21 | 956 | 98 | 773 | 1330 | 313/314 | 1687 |
| 39600 | Two effects | 2 | 6373 | 4365 | 22 | 983 | 112 | 797 | 1321 | 312/314 | 1630 |
| 39600 | Three effects | 2 | 6336 | 4329 | 19 | 899 | 112 | 799 | 1321 | 314/314 | 1567 |
| 65000 | Opening run | 0 | 4881 | 3162 | 4 | 166 | 50 | 721 | 1032 | 320/322 | 715 |
| 65000 | Two effects | 0 | 4914 | 3186 | 6 | 240 | 50 | 720 | 1017 | 322/322 | 681 |
| 65000 | Three effects | 0 | 4910 | 3187 | 5 | 210 | 50 | 716 | 1016 | 322/322 | 691 |

Each new recording matched the passive opening RAM, 41 fighter samples, program request order and 4001 gameplay updates. The fixed 16/35/7 delivery retired 34 tags and verified all 3817 registrations on 295 pages. Update 5 arrived at field 7263, one later than the opening run. The three-effect test on 39600 recorded 49 program, 71 effect, 74 music, nine graphics and two game-data commands. All four starts of 623 had zero delay. On 65000 it was unused. There were still 123 drive commands on that input. No stream underruns were recorded. The first starts of 481 and 466 still waited 89 and 67 ticks.

**Keep both tests private.** Despite the restored starts, the three-effect comparison against passive at 39600 rejects the swapped first checks of 311 and 350 at positions 282–283. They started together on passive and one field apart here, both on time. On 65000 the longer total time in holds versus the opening run and increased hitches versus passive still matter. No listening test, rematch, parked report, visible parity or physical Saturn result is established.

##### Which missed tiles had reached the drive buffer?

Run `python match_carry.py MX09.BIN CONTROL TRIAL --delivery-only --also MX17.BIN MX32.BIN MX33.BIN`. Match both MX09 loads, verify every chunk against the file, then join the final byte of each nonblank tile to the second load's completion field. Compare this field with the fetch, including when a later lookup reveals the miss. The reported bytes are counted once per key within each file. Alternative sources can use different dictionaries.

With either sound change, both inputs still had 313 fetches without uploads, all before update 160 and identical by key to the opening run. For 108 of them, the drive had returned the chunk containing the last byte of the tile on an earlier field. Those 85 keys occupy 3152 encoded bytes in MX09. The remaining 205 misses had no nonblank entry in MX09. A returned chunk does not prove a usable tile. In src/runtime/sat_gfx.c, chr_step sets up the MVT6 page map and marks the character ready only after the whole load completes.

Compared with passive there were 21 more and three fewer misses by key. The 21 extra events cover 13 keys. MX09 has eight of them (342 bytes), MX17 has two (98 bytes) and MX33 has three (73 bytes). The last five also occur in MX32. Against filter-only, all 72 extra misses have entries in both MX17 and MX32 and none in MX09. Speeding up MX09 alone therefore leaves a separate opening graphics problem. Compare actual pack lifetimes and tile sources before changing publication timing.

##### Gameplay with the nine-input preload

Use the smaller bank command with both `--working STOCK3948 STOCK23000 STOCK30200` and `--combine STOCK39600 STOCK45000 STOCK55000`. Keep `--six --batches`, the original three training inputs and the standard version 5 reader without borrowing. This rebuilds both key sets. The checker requires all three changed transfers (16, 35 and 7 sectors), the unchanged selection load and exact stage contents. The stage sum is `25941c9d`. The runs use the private slow-drive Ymir model with standard cartridge timings. They do not qualify hardware performance.

| Input | ROMD commands, stock → nine | Fight fields | Fields after 1500 | Closed holds ≥30 | Held fields | Longest | Meter hitches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | 193 → 4 | 9287 → 6310 | 5896 → 4004 | 67 → 14 | 3350 → 609 | 172 → 80 | 943 → 981 |
| 45000 | 236 → 3 | 10229 → 6297 | 7125 → 4064 | 80 → 16 | 4349 → 660 | 139 → 68 | 907 → 899 |
| 65000 | 31 → 5 | 5343 → 4985 | 3267 → 3219 | 14 → 5 | 552 → 215 | 63 → 65 | 728 → 756 |

On 3948 the larger plan added a read before installation at update 149, sector 4900. Compared with six inputs the total changed by just three fight fields, while long holds increased from 11 to 14. Both later reads at 643 and 1403 still bypassed the packed reader. All 305 effects started with 981 late ticks. First music was at 814 fields.

On 45000 the six-input bank needed 51 data commands and the nine-input bank needed three. The latter read sector 6116 at update 15, then 4348 and 4208 at 1424 and 2475 despite having their data. Music started at 812 fields. Of 296 effects the larger plan restored 422 against stock but lost 612, 350 and 553. The last two were different losses from the six-input test. Total late ticks rose from 983 to 1124. The meter peak on both trained inputs increased from 266 to 316 during updates 0–15. Time with neither drive active in matching ten-update windows still increased, 1030 → 1106 fields on 3948 and 818 → 877 on 45000. No extra missed tile fetches or stream underruns were observed on these two inputs. Neither tile identity nor audio parity follows from those counters.

**65000 was held out.** Its 4001 pad values are from another disjoint stretch of the same recording. On the stock trace 38 of 1484 observed keys were outside the combined mapping, 37 of them absent from all preload lists. Four of the probe's five data commands followed installation and were for unlisted keys. They read sectors 6224, 4940, 4428 and 8092. Music started at 770 versus 962 fields. All 322 requested effects started, recovering 422, with no underruns and no extra missed tile fetches. Late ticks increased from 493 to 499, the worst meter reading increased from 266 to 316, and 116 quiet windows grew from 1287 to 1335 fields. This is a partial gain. The largest closed hold grew by two fields and the meter recorded more hitches.

The inline caller at `0x060815f4` never ran on 65000. The checker reports this site as unexercised and requires zero dispatches to that site, zero recorded consumptions and no matching return address in either caller stream from step 1 through the terminal field at 4001. The streams contain 36034 and 6119 records. A missing or partial caller record fails the check. Other origins still require the existing inline validation.

Across the three probes, programs occupied 619 of the 1484 fields in closed holds of at least 30 fields. Data reads occupied 108. The longest 45000 hold began at update 367 with 50 of 68 fields spent on program reads. On 3948 repeat program reads covered 45 of 80 fields at update 1259. All three probes shared a 65-field hold starting at update 15. These are overlaps. Some shorter gaps and time outside holds also include disc work.

The combined report's `drive.opening_reuse` checks a specific eviction. At update 15 program 58 took cartridge slot 8 from 234. At 44 the program loader fetched 234 from OVL sector 1440 for eight sectors and replaced 89 in slot 11. At the first choice both slots were inactive and 89's slot state stayed unchanged across all 32 observed picker snapshots. All seven stock comparisons (3948, 23000, 30200, 39600, 45000, 55000 and 65000) and the three combined probes had this pattern. The reload overlapped 14 held fields in each stock run and 15 in each probe. Selecting slot 11 for 58 instead would leave the same groups resident after 44 with different addresses. That remains a hypothesis. Recheck live slot eligibility, active stacks, relocation and subsequent reads before attributing any savings.

##### Checking effect losses

`comparison.trial.missed_starts` joins each unstarted request to its last check, most recent slot loss and next matching whole-sector response. The response can belong to a later request. Neither reservation nor delivery proves that a voice started. On 45000 with six input histories, slot 2 changed from 611 to 172 on the first check of the third 611 at field 10586. Its next matching response came 12 fields after the last check. For 612 and 434 the corresponding gaps were 10 and 1. With nine histories the same 611 started on time. Responses for 612 and 350 followed the final checks by 7 and 12 fields. The request for 553 waited behind other sounds and left the queue at field 7984. The next matching response was much later, at 9763.

##### Protecting 611 and 612 within the same 22 sectors

For the nine-input plan only, compile `match_opening.c` with `M16_PIN_PAIR` and the original `TRIAL4_OPENING` ABI. Run the synthetic C test both ways. Add `--pin-pair` to the combined comparison. The SH-2 routine grows from 616 to 668 bytes. The first transfer's 1716 spare bytes hold the beginning of effect 612. The second transfer's spare space holds the final 487 bytes plus one zero. This keeps all six previous effects, including 329. Pin 612, 611 and 623 immediately above the 208448-byte ring. The original six-effect probe had a 216016-byte ring. Validate the three transfer checksums, the new slot addresses and the pinned addresses through every check and start. The emulator also compares both fragments against the delivered sound RAM before returning.

Compare the **same nine-input data plan** with the original sound handling on the left and protected pair on the right. All times here are slow-drive model observations.

| Input | Data reads | Fight fields | Fields after 1500 | Long holds | Held fields | Longest | First music | Late ticks | Missing starts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 45000 | 3 → 3 | 6297 → 6295 | 4064 → 4066 | 16 → 16 | 660 → 641 | 68 → 70 | 812 → 795 | 1124 → 1172 | 3 → 0 |
| 3948 | 4 → 4 | 6310 → 6315 | 4004 → 4002 | 14 → 11 | 609 → 527 | 80 → 78 | 814 → 813 | 981 → 1052 | 0 → 0 |
| 65000 | 5 → 5 | 4985 → 4968 | 3219 → 3203 | 5 → 6 | 215 → 244 | 65 → 63 | 770 → 771 | 499 → 512 | 0 → 0 |

On 45000 the first two requests for 612 started on time. The first 350 and 553 recovered at 30 and 64 ticks late. They took 14 and 37 ticks on stock. The sum of late ticks only counts effects that started, so read it alongside missing starts.

Across the three comparisons with stock, two of which influenced data placement, all 923 requested effects started on the probe versus 919 on stock. No music underruns or extra missed tile fetches appeared. Data reads fell from 460 to 12, long holds from 161 to 33, and fight fields from 24859 to 17578. After update 1500, fields fell from 16288 to 11271. The held-out input contributed only 64 of those later fields saved. Its longest hold remained 63 fields against stock.

**Still experimental.** The meter remained active with 2578 → 2644 hitch increments and the same setup regression to 316 from 266. On ten-update windows with neither drive working, time grew from 3252 to 3451 fields. Late ticks totaled 2333 → 2736. Most drive commands that remain are outside ROMD. Keep addressing short gaps, program selection and sound timing. Check pixels, audible playback and the report screen separately before considering a physical test.

##### Retaining program 234

**Reject this change on its own.** The slow-drive Ymir model shortened update 44 from 18 fields to one on all three inputs. Long holds across the three fights rose from 33 to 35, with 1412 → 1414 fields held. Meter hitch increments rose from 2644 to 2670. Gameplay and effect request order matched. All 923 effects started with zero music underruns. Extra tile misses rule out graphics clearance.

Use the protected pair and the nine-input plan above. The private emulator experiment changes only the return value of the master program picker once. At its return to 0x06016992 on step 16 for group 58, require the usual lineup, a return of 8, resident 234 at 41512960 and 89 at 41562112, both slots idle across all 18 contexts, both sizes 16384, both kinds 1 and program need 7808 of kind 1. Return 11 and let the game perform the actual load. Log field, step, group, original and replacement slots, bytes needed, group and slot kinds and return address as one decimal row in early225.tsv. This override charges no SH-2 decision cost. It does not patch the disc.

Add `--retain-234` to the comparison against stock for each input. The verifier checks the one changed picker result, load destination, resident address, refreshed timestamp, outer requests and lookups. No active stack was sampled for 234 at update 44. A timestamp cannot by itself establish execution. For input 65000 the trial ends on step 4000 before the next call. Check all 6118 caller records, the exact terminal call and the last dispatch on the final field. The other 65000 comparisons still require the step 4001 witness.

The table compares the **protected pair** to the **same preload with the picker override**, both at standard cartridge timings. The elapsed interval starts at update 5. Long holds are closed picture intervals of at least 30 fields.

| Input | Program reads | All commands | Fight fields | Fields after 1500 | Long holds | Held fields | Longest | Meter hitches | First music | Late ticks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 45000 | 37 → 34 | 182 → 177 | 6295 → 6240 | 4066 → 4032 | 16 → 18 | 641 → 665 | 70 → 63 | 905 → 913 | 795 → 786 | 1172 → 1183 |
| 65000 | 10 → 9 | 108 → 107 | 4968 → 4975 | 3203 → 3218 | 6 → 4 | 244 → 167 | 63 → 63 | 753 → 761 | 771 → 759 | 512 → 481 |
| 3948 | 31 → 31 | 174 → 174 | 6315 → 6341 | 4002 → 4036 | 11 → 13 | 527 → 582 | 78 → 92 | 986 → 996 | 813 → 802 | 1052 → 946 |

The normal reload of 234 also leaves a four-page copy at pool index 687. On 3948 that copy satisfies the request at update 1615. With the override the loader reads the same eight sectors then and keeps the program at index 657. On 45000 two reads of program 5 also disappear. All three trials finished MX09 with one fewer drive command. The changed timing let the transfer from sector 70 continue past sector 80.

##### Keeping graphics between selection and the fight

Run `python match_carry.py MX09.BIN CONTROL TRIAL` on each matched pair above with the local pack and expanded trace directories. Both loads deliver all 166 sectors in 17 pieces with matching recorded checksums. In the original preload the last piece arrives at field 7489, update 113. With retention it arrives at 7463, update 100. Each input has 293 → 296 tile fetches without an upload. By key, 36 misses appear and 33 disappear. MX09 contains nonblank data for 35 of the extra misses and 26 of those that disappeared. These counts alone cannot tell which pictures a player saw.

The selection copy reaches 83 pages under owner 2 at field 4058. The owner drops to zero pages at 5775, later reaches 45 pages for a different allocation, then drops to zero at 6832. Do not pin that owner. Only 48 of the original positions coincide with the later MX09 allocation. From the end of the first delivery through 6832, 117 pool pages were free of allocator and saved-program claims across 80 recorded observations per run.

One candidate uses indices 574–619 and 638–674 temporarily, leaving the reader's 620–637 untouched. Place the final 35 data pages at 574–608. At the observed transition at 6832 the remaining 48 destination pages are available, including 0–7 for the contiguous header. Moving those 48 pages costs 196608 bytes of copying, in addition to preserving the first copy. Rebuild runtime pointers and verify the encoded bytes and page order before exposing the pack. Test the transition by live ownership and confirmed team identity, never a hardcoded field. Keep the original read as fallback. The samples cannot exclude transient writes or caches that use unowned pages. The additional copies, setup time, alternate matchups, visible output and physical Saturn performance remain untested.

##### Carrying MX09 through selection on the emulated SH-2

**Keep this in the bench.** The repeated 166-sector load disappeared in all three runs. Missed tile fetches fell from 293 to 84 on each input with no new misses by key. The full route took longer on all three. The meter recorded more hitches, and music started later. These are private slow-drive Ymir comparisons at standard cartridge timing. They do not establish physical Saturn performance, pixel fidelity or audible parity.

The control is the nine-input protected pair without the program 234 override. An observation run at 45000 matched its step and visible logs byte for byte. Despite free allocator entries, page checks changed at indices 655 through 674 during the transition. At field 4092 the game-data cache already listed pages 673 and 674. The experiment therefore used 574–656 temporarily, including the future reader space. Copying ends before the stage takes that space. Avoiding the reservation during the transition would instead overlap more live game-data pages in the proposed layout above.

The private probe calls `carry_pack.c` only on the observed route. Compile with big-endian SH-2 GCC using `-mb -m2 -Os -ffreestanding -fno-builtin -fomit-frame-pointer -ffunction-sections`. Link each entry first in its own text section at 0x027f3c00, collect remaining text and constants, align to four and discard unused sections with `--gc-sections`. The two images were 360 and 536 bytes. The ordinary host test is `test_carry_pack.c`, covering the page contents and fallback paths.

* At the slave call to pool_release at 0x0601e650, check slot zero, ready region 1, stage 3 and picks 34/36/38/40. Invoke carry_save through R1 at 0x227f3c00. It checks owners and program reservations, invalidates overlapping game-data entries, reserves 83 pages under owner 236, copies the pack and releases the original slot. The first copy ran from field 5774 to 5793.
* At the slave call to chr_step at 0x06023c60, require slot zero requesting region 1, idle loader, stage 3 and the final 18/36/38/40. Invoke carry_restore through R0 at the same temporary code address. It moves 48 pages, keeps 35 in place and opens the decoder with the new page table. The second copy and decoder setup ran from 6848 to 6860. The ordinary loader handles failure. The emulator supplies the entry routing and code placement. Only the helper execution is charged. A real build still needs guarded placement, cleanup on cancelled selections and other lineups, and timing for that integration.
* At each call and return verify 83 owned pages and all 339968 bytes against the local pack in logical order. Log phase 0–3, field, step, PC, mode, stage, both packed team words, page and byte totals, loader slot, state and region as one decimal row in carry227.tsv. The comparison checks temporary ownership and the final positions through update 4000. All 18 reader pages are free at the field before the stage call and reserved by the field after it. The first cache snapshot after the sound helper returns occurs at 7307. It is adjacent to the entry snapshot and confirms 30 retired entries. No ROMD transfer occurred in the gap.

Run `python carry_trial.py IMAGE.iso ORIGIN CONTROL TRIAL --logs CONTROL.dsk TRIAL.dsk` with the expanded recordings. Include the same in-game meter and the original 4000-update stop. Compare all 4001 gameplay rows, 41 fighter samples, lookup order, effect requests, reader reservation, stage and sound transfers. The diagnostic reports the four differing bytes of opening RAM explicitly. The recorder takes this snapshot before resetting the frame counter and random words, which cover 0x448b and 0x4494–95. The difference at 0x442d remains unexplained. Keep the ordinary exact opening check for qualification.

| Input | Fight fields | Fields after 1500 | Long holds | Held fields | Longest | Meter hitches | First music | Late ticks | Extra fields through finish |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 45000 | 6295 → 6347 | 4066 → 4120 | 16 → 20 | 641 → 732 | 70 → 72 | 905 → 919 | 795 → 814 | 1172 → 1026 | 78 |
| 65000 | 4968 → 4971 | 3203 → 3202 | 6 → 4 | 244 → 151 | 63 → 43 | 753 → 773 | 771 → 795 | 512 → 447 | 29 |
| 3948 | 6315 → 6307 | 4002 → 4006 | 11 → 10 | 527 → 436 | 78 → 81 | 986 → 1002 | 813 → 832 | 1052 → 946 | 18 |

Update 5 came 26 fields later on all inputs. Measured fight commands fell from 464 to 447. Game-data reads remained at 12, and program reads at 78. The seven MX09 drive commands per run counted from the save include four outside the fight interval. All 923 effects started with no music underruns. The changed timing moved SND18 into setup, where the plan read 2, 8, 8 and 5 sectors with four separate drive commands. The control used 8, 8 and 7 sectors in one command. The three extra commands and the cost of copying are separate targets. This comparison cannot attribute the slower music or additional hitches to either one alone.

##### Starting SND18 eight sectors at a time

**Rejected.** In the same slow Ymir setup, keep both MX09 copies and change only the SND18 limit at the first eligible service. At slave PC 0x0249a7d8 use R12 = 8 for plan index 1 even before the first update. Retain the roster and instruction checks. The ten-sector buffer cannot take all 23 sectors at once. The three replies at fields 6960, 7035 and 7123 match the original 8/8/7 sectors. Other files interrupt the first two drive commands. The reservation changes from free at stage entry (7164) to fully claimed at 7165.

Run the preceding comparison against the original protected pair with `--early-eight`. The previous carry experiment remains a separate control. Its opening RAM and copy records matched the new experiment byte for byte. The original protected pair still has the four opening RAM differences described above.

| Input | Commands for SND18 prefix | Finish field | Fields after 1500 | Long holds | Held fields | Longest | Meter hitches | First music | Late ticks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 45000 | 4 → 3 | 13682 → 13615 | 4120 → 4069 | 20 → 16 | 732 → 637 | 72 → 71 | 919 → 918 | 814 → 799 | 1026 → 1135 |
| 65000 | 4 → 3 | 12306 → 12285 | 3202 → 3200 | 4 → 4 | 151 → 150 | 43 → 43 | 773 → 781 | 795 → 773 | 447 → 429 |
| 3948 | 4 → 3 | 13642 → 13631 | 4006 → 3991 | 10 → 14 | 436 → 599 | 81 → 96 | 1002 → 1001 | 832 → 791 | 986 → 1032 |

These columns compare the previous carry with the earlier eight-sector limit. Update 5 moved from 7335 to 7311 on each input. Against the original protected pair the finishes were still 11, 8 and 7 fields later. Hitches totaled 2700 against 2644. The fights still issued 78 program and 12 game-data commands combined. All 923 effects started and no stream underruns were logged.

Two checks prevent acceptance. On 45000 the runner rejected an extra update 4001 in the same final field. The diagnostic window ends at 4000 with no excluded program rows. On 3948 the strict comparison stops at the effect order check. To reproduce the last row separately, use `carry_trial.metrics` on each scoped recording and compare `effect_delays.effects` in sequence. At zero-based positions 7 and 8 the first checks changed from 201 then 18 to 18 then 201. Clip 18 still started first. Clip 201 waited 26 game ticks against 17. Keep the strict check. These runs do not establish visual equivalence or physical Saturn performance.

##### Removing one full-line copy

This is a separate private slow-drive test with the six-input bank unchanged. Build the version 5 C reader with `M16_SPARSE_MAIN`, `M16_SPARSE_SHARED` and `M16_SPARSE_BORROW`. Add `M16_SPARSE_COUNT` only on the host. Use the same wide shared crossing adapter. Pass the counted library to the earlier `match_stalls.py` command and add `--borrow`. Set `M16_BORROW_LIB` to that library for tests. The SH-2 module grows from 1484 to 1516 bytes and the stage sum becomes `ff27a026`.

Only a complete aligned 64-byte read can return a cache line. The adapter copies it immediately into the direct slot before another call. No other caller can rely on the pointer surviving a lookup. Split and partial reads still return the header result. Replay checks the host line tag, bytes and exact SH-2 slot or miss at each recorded refill, including the update number. The standard reader still requires the original header address.

| Input | Fight fields, copy → borrow | After 1500 | Long holds | Held fields | Longest hold | Meter hitches | Late ticks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | 6313 → 6208 | 4006 → 3923 | 11 → 12 | 503 → 544 | 80 → 82 | 986 → 966 | 1005 → 1055 |
| 23000 | 5371 → 5306 | 3496 → 3472 | 12 → 11 | 600 → 546 | 102 → 114 | 698 → 692 | 853 → 906 |
| 30200 | 4841 → 4830 | 3080 → 3067 | 7 → 7 | 269 → 266 | 64 → 64 | 696 → 689 | 896 → 904 |

All three matched probes started every requested effect with zero music underruns, no extra missed tile fetches against stock and the same 316 meter peak. On the 390 ten-update windows quiet in both reader versions, fields fell from 4565 to 4532. This small difference leaves the larger quiet-window gap against stock open. The longest hold increased on two inputs and late ticks increased on all three.

On 45000 the probe reversed 471 and 311 at update 3329. The third 611 started 31 ticks late, and 612 and 434 still failed to start. Reject the comparison. Do not promote the change on the strength of aggregate timing alone.

#### Selecting the first sound read by matchup

Use `python opening_effects.py IMAGE.iso --train DIR_35000 4000 --train DIR_8240 4000 --train DIR_17100 4100 --test DIR_23000 4000 --test DIR_3948 4000 --test DIR_30200 4000`. Supply the three slow training recordings from the granule budget and the three delivered runs above. Use the expanded ram0.bin, voices.tsv and step.tsv. The tool requires identical opening RAM. Check the stage and distinct input origins independently.

Consider each effect's first observed check from update 5 to before 120. Exclude effects in the standard prefix plan and those with a sample address on that check. Intersect the remaining IDs across training runs. Select one read of up to ten sectors in a single file covering the largest number of complete shared effects. Break ties by sectors, sample bytes, bank and starting sector. Test recordings contribute no selection data.

All three training openings identified 422, 481 and 466. **SND06 sectors 2 through 6** cover 481 and 422 together. Store 9304 word-aligned sample bytes in two slots from a 10240-byte transfer. Effect 466 lives in SND18. In all three test runs 422 first appeared at update 30 and never started. Effect 481 appeared at 47 and started 90 ticks late. Effect 466 appeared at 86 and started 67 ticks late. These are observations of the original sound policy. The shared opening may explain the agreement even with different later inputs.

The request snapshots show 422 and 481 together from field 7397 through 7469. MX09 reads continued through 7470. The first SND06 response at 7485 delivered only sectors 2 through 4. Grouping at that point is too late for 422. Test the five-sector read after the sound plan initializes its ring and before the opening graphics transfers. Charge startup, protect playing samples, retain the normal demand fallback and compare later evictions, music and gameplay before adopting it. No preload or timing improvement is established here.

A separate instrumented replay of 30200 sampled the eight request slots, clip addresses, bounce capacity and cache directory on entry to step_demand at slave PC 0x0028e844. The step, opening RAM, sound, voice, visible, delivery and loader check logs matched the delivered recording byte for byte. At field 7473 only 481 and 466 were queued, with the demand cache empty. At 11732 slots 1 and 2 held 570 and 301, both without addresses and with no partial read. Their ten sectors exactly fit the 20480-byte buffer. All 24 sample slots were occupied. The original 570 started 89 ticks late against a limit of 90. A combined read would need a second safe slot and could put that start at risk. Test the opening preload separately.

#### Reading two opening sounds on the SH-2

This private experiment adds a separate seek to the delivered matchup bank above. Build opening_read.c with the same SH-2 flags as stage_read.c, replacing the checksum definition with `-DTRIAL4_OPENING`. Use the following linker script with entry _opening_read and extract .text as a flat binary. The combined allocation is 544 bytes for the padded stage routine plus 404 for the sound routine, within the 1024-byte gap.

```
SECTIONS { . = 0x027f3e20; .text : { *(.text*) *(.rodata*) . = ALIGN(4); } }
```

At the verified stage gate the fixture first checks and clears the one tag overlapping the gap (logical key 1089, units 0x33dc to 0x33df exclusive). Abort on an unexpected layout. This fixture step and dispatch are uncharged. Upon a successful delivery at update zero, intercept the slave's final gran_poll close at 0x0600fc42. Check the instruction pair 0x410b and 0x0009, R1 equal to 0x0601f080, and R8 and R9 both zero. Redirect R1 to 0x227f3e20 for this one call. The adapter executes the original close, checks the standard empty demand cache and uses the game's snd_open, snd_seek, snd_read, snd_close and scsp_copy on the unchanged sound file. The normal disc, sample transfer and CPU costs occur inside the measured interval. No new audio command or change to the playback deadline.

On return at 0x0600fc46 require success and the original stack pointer. Check both entry IDs and compare all 9304 SCSP bytes to the bounce buffer starting at byte 814, with zero at relative byte 4315. Write opening113.tsv with the dispatch field, return field, one-based step, cursor and addresses for 481 then 422. Run `python stage_transfer.py DIR DRIVE.dsk --opening` to check the transfer and both timely starts in addition to the stage read. Compile test_opening_read.c with assertions enabled to check the guards, failed reads, padding and publication order using synthetic data. The private harness stops on rejection. A shipping version would also need to keep normal demand loading available on any failure and qualify rematch transitions.

The five-sector transfer began at field 7223, completed at 7236 and returned at 7237. The first update moved from 7259 to 7272. Stage registration moved from 7237 to 7250. The snapshot of 108 surviving tags now comes on return from the extended close. The first two effects (422 then 481) started on time at 7375 and 7409. Their previous delays were a missing start and 90 ticks. The third (466) fell from 67 to 49 ticks late. All timing here is on slow-model Ymir, with the same stage and one team.

Compare the delivered stage alone (left) with the same stage plus the two opening sounds (right). Full elapsed time and total drive commands include setup from update zero. Fight measures use the existing update 5 through 4000 window.

| Measure | 3948 diagnostic | 23000 | 30200 |
| --- | ---: | ---: | ---: |
| Full elapsed fields | 7480 → 7534 | 6027 → 6031 | 5549 → 5564 |
| Total drive commands | 285 → 285 | 209 → 212 | 176 → 177 |
| Fight fields | 7134 → 7175 | 5681 → 5672 | 5203 → 5205 |
| Fight game-data reads | 72 → 72 | 32 → 32 | 24 → 24 |
| Fight effects reads | 64 → 62 | 49 → 51 | 46 → 45 |
| Holds of 30 fields or more | 32 → 37 | 20 → 19 | 15 → 14 |
| Fields in those holds | 1407 → 1539 | 883 → 865 | 605 → 599 |
| Longest hold | 97 → 96 | 105 → 95 | 63 → 64 |
| Picture changes | 1272 → 1286 | 1420 → 1417 | 1349 → 1339 |
| Hitch increments | 918 → 927 | 624 → 623 | 660 → 677 |
| First music from update zero | 1107 → 1083 | 959 → 946 | 887 → 888 |
| Late delay in ticks | 1226 → 1021 | 887 → 815 | 990 → 939 |
| Missing starts | 2 → 1 | 2 → 0 | 4 → 3 |

The 3948 trial produced updates 4000 and 4001 on field 14476. The strict harness rejected this extra update. For diagnostic comparison only, verify 4002 consecutive updates with step_records(raw, 4001), require the last two fields to match, then omit the last step row in memory and keep all other inputs intact. The capture stays unqualified. The other two trials ended at update 4000.

Through update 4000 all three comparisons matched opening RAM, input, gameplay, 41 fighter samples, program order and effect request order. Replay reproduced 1967, 1212 and 741 expansions respectively. No music underruns were logged. Fetches without upload went from 293 to 221 with no additional misses by key, though uploads differed. The meter remained active and its worst counter rose from 298 to 312. The report screen, rendered pixels, audible result and physical Saturn remain unchecked.

**Keep the two-sound preload experimental.** On 23000 all 283 requested effects started, including 329. On 30200 the lost start of 301 came back, but the third occurrence of 611 was lost. The recording shows cancellation at field 8026 before the SND06 response at 8030. The existing stage-only comparison had two missed 611 starts. On 3948 the first 611 was still missing, and time in long holds increased by 132 fields. All three paid more elapsed time including setup. No game-data read was removed by this sound change.

#### Extending the opening read for effect 611

This is a targeted diagnostic on 30200, selected after observing the third missed start. Build both opening_read.c and its host test with `-DOPENING_EXTENDED` as well. Move the sound routine and its dispatch address back four bytes to 0x027f3e1c and 0x227f3e1c. The 540-byte stage routine and the 484-byte sound routine use the entire gap. The adapter copies the first two samples before reusing the buffer for sectors 7 through 13. It publishes all three only after the second transfer succeeds. There is no additional open or explicit seek between the reads. The retained samples take 14668 bytes and three demand slots.

Check all bytes in SCSP RAM against the original SND06 file at offsets 4910, 9226 and 22594, including zero padding for samples 481 and 611. Use opening117.tsv with the additional address 217176 for effect 611. Verify with `python stage_transfer.py DIR DRIVE.dsk --extended` on the 30200 recording.

The extra drive command started at 7237 and finished at 7250. The drive log marks it as sequential. The entire operation still took 27 fields. The first cache snapshot after return must have the exact three entries and cursor. Effects 422, 481 and 611 started on time at fields 7389, 7423 and 7984. All 13 requests for 611 started without delay. Of 260 requested effects, all started, 33 late. Effects 570 and 301 started 70 and 79 ticks late. The first music came 893 fields after update zero, the same as the original control. No stream underruns were logged.

Compared with the stage-only experiment on 30200, long holds fell from 15 to 12 and the time in them from 605 to 550 fields. The fight took 5193 fields instead of 5203. Setup raised the full cost from 5549 to 5566 fields. The meter counted 639 hitch increments versus 660, but its worst counter rose from 298 to 325. Game-data reads stayed at 24. The opening, 4001 updates of gameplay and input, 41 fighter samples, program and effect request order matched the original control. All 3817 mappings registered. Cold replay matched the 741 expansions. Tile misses by key matched the original, while uploads still differed.

For another input that never requests 611, use `--extended --unused-611` only after independently checking that absence on its control. This mode requires the correct loaded entry and fails on any request for 611.

#### Matched results for the three-effect preload

Each recording below passed the strict length, opening RAM, controller, gameplay, fighter sample, program and effect order checks. All used standard cartridge timings and the same stage 3 team. Compare the delivered stage alone to the delivered stage plus the three sounds. The full window includes startup. The fight window and long hold threshold are the same as above.

| Measure | 3948 | 23000 | 30200 |
| --- | ---: | ---: | ---: |
| Full elapsed fields | 7480 → 7567 | 6027 → 6011 | 5549 → 5566 |
| Total drive commands | 285 → 285 | 209 → 212 | 176 → 177 |
| Fight fields | 7134 → 7194 | 5681 → 5638 | 5203 → 5193 |
| Fight game-data reads | 72 → 72 | 32 → 32 | 24 → 24 |
| Fight effects reads | 64 → 61 | 49 → 51 | 46 → 44 |
| Holds of 30 fields or more | 32 → 38 | 20 → 19 | 15 → 12 |
| Fields in those holds | 1407 → 1654 | 883 → 852 | 605 → 550 |
| Longest hold | 97 → 91 | 105 → 104 | 63 → 64 |
| Picture changes | 1272 → 1305 | 1420 → 1400 | 1349 → 1340 |
| Hitch increments | 918 → 936 | 624 → 629 | 660 → 639 |
| First music from update zero | 1107 → 1095 | 959 → 962 | 887 → 893 |
| Late delay in ticks | 1226 → 946 | 887 → 909 | 990 → 856 |
| Missing starts | 2 → 0 of 305 | 2 → 0 of 283 | 4 → 0 of 260 |

All 848 requested effects started, 121 late by more than one tick. The first 611 on 3948 started on time at 7939. On 23000 no request ever used that third sample. All three runs registered the stage at 7264. Cold replay reproduced 1967, 1212 and 741 expansions. Tile misses matched the original controls by key, with different uploads. No stream underruns were logged. The meter stayed active and its worst counter rose from 298 to 325 in all three.

**Keep this off the release path.** Total time in long holds increased from 2895 to 3056 refreshes. The hardest recording accounts for the regression despite a shorter single worst hold. Full elapsed time rose by 88 refreshes across the three runs. These are slow-drive model measurements of specific inputs. They leave pixel fidelity, listening, the report screen, different teams, rematches and physical hardware unverified.

#### Can a better match preload remove the remaining data reads?

Hold the direct stage mappings, transfer length and memory reservation fixed. Use only the stage preload with the normal sound path. Start from the 2157-key compressed bank and 314 additional direct mappings. Train the original bank on 35000, 8240 and 17100. Use the previous stage-only recordings at 3948, 23000 and 30200 to select changes. Reserve 39600, a disjoint controller range from the same recording and matchup, for validation.

The first variant adds nine 64-byte keys. Match each reader miss by field, update, address, width and return address to the attributed fill, loader answer and cache outcome. Count a trigger at most once per input. Require at least two inputs per missing key, including other observed gaps in the same sector's fill windows. This identified triggers for 19 of 128 game-data commands across the three selection runs. The nine additions removed only five commands in aggregate.

On input 3948 at one-based reader step 3027, a two-byte miss at address 1506360 used sector 1102. Adding its key let the first three calls through. A four-byte read at 1506368 still needed the same sector on the same update. Earlier fills can hide later requests from the reader log.

The second variant also includes first-use keys inside the selected windows from gran67.tsv. The 24 additions need 84160 aligned payload bytes and overrun the final page's scratch boundary by 236 bytes. Consider removing only a whole group absent from the source selection, direct mappings, observed keys and dispatches. Order by fewest keys, shortest payload, then group number. Group 511 removes six speculative copies (16377 through 16381 and 16383). All remain available on demand. The resulting 2175 keys take 83780 bytes, with 156 usable bytes before scratch and 32 scattered. The original and nine-key payloads take 83508 and 83768 bytes.

Build the same stage_read.c adapter with `-DTRIAL4_EXPECTED=0xebd9cae8u` for nine or `-DTRIAL4_EXPECTED=0x471d2104u` for 24. Retire the overlapping tag for key 1089 before writing the adapter. Keep the original 16/35/7 sector split. Run the following on expanded captures with the shared reader library. For the 24-key variant use `--layout follow` and append `--follow` to the replay.

```
python stage_transfer.py TRIAL DRIVE.dsk --layout recurring
python sparse_front_replay.py IMAGE.iso TRIAL LIB --train DIR35000 4000 --train DIR8240 4000 --train DIR17100 4100 --both-partners --direct --verify-front --audit-misses --recurring BASE3948 BASE23000 BASE30200
python partner_preload.py IMAGE.iso --roster 18 36 38 40 --stage 3 --train DIR35000 DIR8240 DIR17100 --direct --verify TRIAL --against PASSIVE --origin 39600
```

Use the actual controller origin for the paired check. The first three inputs below contributed to selection. Only 39600 was held out. The 150 ms seek, 150 sector/s Ymir model uses standard cartridge timing. The SH-2 performs the transfer and verification against an in-memory overlay. Host dispatch and the initial tag guard are uncharged. Count fight fields and drive commands from update 5 up to update 4000. Holds cover at least 30 refreshes.

| Input | Preload | Total fields | Fight fields | All commands | Data commands | Holds | Held fields | Longest | Hitch increments | Missing starts |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3948 | Passive | 9601 | 9287 | 416 | 193 | 67 | 3350 | 172 | 943 | 2 |
| 3948 | Base | 7480 | 7134 | 266 | 72 | 32 | 1407 | 97 | 918 | 2 |
| 3948 | Nine | 7496 | 7150 | 266 | 72 | 34 | 1439 | 83 | 940 | 2 |
| 3948 | 24 | 7435 | 7089 | 261 | 68 | 33 | 1380 | 92 | 922 | 2 |
| 23000 | Passive | 7191 | 6877 | 281 | 108 | 37 | 1884 | 208 | 629 | 1 |
| 23000 | Base | 6027 | 5681 | 190 | 32 | 20 | 883 | 105 | 624 | 2 |
| 23000 | Nine | 5898 | 5552 | 183 | 28 | 14 | 688 | 114 | 625 | 3 |
| 23000 | 24 | 5903 | 5557 | 180 | 25 | 14 | 693 | 114 | 640 | 2 |
| 30200 | Passive | 6540 | 6226 | 232 | 85 | 31 | 1408 | 142 | 682 | 3 |
| 30200 | Base | 5549 | 5203 | 157 | 24 | 15 | 605 | 63 | 660 | 4 |
| 30200 | Nine | 5567 | 5221 | 158 | 23 | 16 | 675 | 74 | 664 | 5 |
| 30200 | 24 | 5530 | 5184 | 154 | 21 | 16 | 642 | 63 | 659 | 3 |
| 39600 | Passive | 8880 | 8566 | 359 | 132 | 61 | 2984 | 139 | 836 | 1 |
| 39600 | Base | 7128 | 6782 | 233 | 31 | 29 | 1316 | 100 | 809 | 6 |
| 39600 | Nine | 7071 | 6725 | 233 | 31 | 30 | 1367 | 113 | 789 | 2 |
| 39600 | 24 | 7123 | 6777 | 233 | 31 | 30 | 1451 | 98 | 807 | 3 |

For the three selection inputs, the 24-key plan cut game-data commands from 128 to 114 and long-hold time from 2895 to 2715 fields. The four small misses on sector 1102 disappeared. Timing still regressed in places. The longest hold rose from 105 to 114 on 23000 and total hold time rose by 37 fields on 30200. Effect 301 returned on 30200 with 57 ticks of delay. No additional sound preload was used.

The six selection replays matched opening RAM, all 41 fighter samples, gameplay, input, program order and effect order against their respective passive controls. Tile misses matched by key, though uploads varied. Cold replay reproduced 2032/1240/748 expansions with nine keys and 2047/1365/755 with 24. Each replay also checked all 65536 keys before starting cold.

Treat all three preload results on 39600 as diagnostics. The base and 24-key logs each end with the first group and load entries of update 4001 for program 11 on the final field. Confirm the preceding 866 load records form 433 pairs through update 4000 and exclude only those two trailing entries in memory for comparison. The unmodified strict program checker rejects the partial tail. The nine-key and 24-key runs matched gameplay but both reversed the order of effects 18 and 308 around updates 1890 and 1891. Both started on time. The strict effect comparison rejects this change.

Only seven of the 31 small misses on the held-out base recording had an identical sector, offset and length in any of the three selection recordings. Just two appeared in all three. To reproduce, take the active misses from compare.requests on ranks.bin between the fields of updates 5 and 4000, exclude length 4160, and compare each tuple with the three base sets. These are misses after preloading. They do not describe every request made during the fight.

**Keep both variants experimental.** On 39600 all three banks produced 390 cold expansions and the same count of data commands. The 24-key plan added 135 fields in long holds relative to the base preload. It missed three effect starts versus six for the base and one for passive Trial 4. Music first appeared at 1199, 1170, 1171 and 1171 fields respectively for passive, base, nine and 24. No stream underruns were recorded. The worst meter counter rose from 266 to 298 with the preload. Rendered pixels, listening, the report screen and physical Saturn performance remain unverified.

## Disc activity during long pauses

Run `python drive_overlap.py DIR RECORDING.dsk IMAGE.iso --last 4000` from this directory with the expanded recording, its full drive log from boot and its matching 2,048-byte sector image. Check the recording and image identity separately. Use 3600 for A. For the retained cg4 and Trial 4 traces use `--last 3000 --updates`. Those recordings lack the presentation counter.

Count gaps of at least 30 refreshes from step 5 through the final step, capped at 4000. The default counts closed gaps between changes of the displayed picture counter. The update option counts gaps between game steps. Compare like metrics only. Drive intervals use the recorded start field up to, but excluding, the end field. A command starting and finishing in the same field contributes zero. The tool rejects overlapping commands and accounts separately for cut transfers. A repeat requires an earlier completed command with the same disc address and sector count anywhere in the log, including boot. A first command may still cover sectors seen as part of a different request.

These are Ymir slow-drive recordings with standard cartridge timings. The two overlap columns combine ROMD.BIN and OVL.BIN only. Music, effects, other files and time outside drive commands account for the balance. Overlap measures concurrent activity. It cannot predict the saving from a cache hit.

| Recording | Gap measured | Refreshes in long gaps | First reads | Repeat reads | Longest gap |
| --- | --- | ---: | ---: | ---: | ---: |
| cg4 A | Update | 1436 | 480 | 450 | 82 |
| Trial 4 A | Update | 1326 | 460 | 380 | 79 |
| cg4 B | Update | 1361 | 559 | 246 | 114 |
| Trial 4 B | Update | 1484 | 579 | 247 | 88 |
| Public M16 A | Picture | 2103 | 668 | 599 | 101 |
| Public M16 B | Picture | 2239 | 927 | 336 | 144 |
| Public M16 stage 3, origin 35000 | Picture | 4468 | 1597 | 910 | 228 |

The longest stage 3 hold at update 2666 included 86 refreshes overlapping repeated program reads and 60 overlapping repeated game data reads. The longest B hold at update 704 had no overlap with repeats of either kind. Investigate first use as well as eviction. The four retained fast-drive recordings had no update gaps reaching the threshold.

Append `--also DIR2 LOG2 --also DIR3 LOG3 --also DIR4 LOG4` for four different input histories of the same image and duration. The shared table counts the commands whose first completed read overlapped long holds in at least the indicated number of histories. The common list gives the file, relative sector, length and overlap in each recording. Transfer sizes include all packed neighbours and sector padding.

For the public stage 3 fight below, use the default controller origin, then 23000, 30200 and 35000. The four recordings had 217 distinct first data and program commands overlapping long holds. Of these, 21 appeared in long holds across all four recordings. They transferred 166 KiB per recording and overlapped 1002 refreshes across the four fights. Including commands in at least three recordings brings the totals to 46 commands, 390 KiB and 1853 refreshes. These sizes describe the original disc transfers. Measure the cost of retaining the needed slices separately.

## Waiting for packed game data

The master waits in `fl_iox` in `src/runtime/rt.c` while the other processor handles `fill_poll` in `maker/link12/src/art/sat_gfx.c`. To isolate one part of this wait, run `python fill_waits.py IMAGE.iso --train DIR1 LOG1 --train DIR2 LOG2 --train DIR3 LOG3 --train DIR4 LOG4 --check DIR5 LOG5`. Add more check pairs as needed. Use the same public image and full drive traces as above, with step.tsv, visible.bin, ranks.bin, ldchk.tsv and answers.tsv in each directory. Match each fill answer to its lookup, including hits. The separate 4160-byte piece path has no fill answer. Multi-sector fills are checked for order and excluded from packed misses.

A counted command must fit between the missed lookup and verified loader completion, inside a single fill request. `wait` measures from entry to the recorder's answer, `drive` counts the command interval inside that window and `held` counts its intersection with long picture holds. These overlap. The first count excludes any wait before the slave sees the request. None of the three predicts time saved. The test uses the first completed read of the same address and length since boot to distinguish first commands.

In six stage 3 histories on the slow model, first packed commands during those waits accounted for 4326 of the 5175 refreshes where first data commands overlapped long holds. The count includes the default input and origins 23000, 30200, 35000, 8240 and 17100. Train on the first four only. Give each block one point per drive refresh plus one per refresh in a long hold. Keep up to 32 blocks seen in at least three training histories, breaking ties by lowest sector. Repeated reads count for time but each recording gets one vote per block.

| History | Packed reads | In selected set | Drive refreshes for selected reads | Of those in long holds |
| --- | ---: | ---: | ---: | ---: |
| Default | 149 | 40 | 480 | 392 |
| 23000 | 84 | 35 | 418 | 310 |
| 30200 | 68 | 32 | 384 | 310 |
| 35000 | 170 | 47 | 570 | 469 |
| 8240 | 111 | 20 | 241 | 143 |
| 17100 | 106 | 20 | 244 | 146 |
| 8240 fast | 105 | 18 | 9 | 0 |
| A slow | 134 | 5 | 60 | 36 |
| B slow | 130 | 7 | 85 | 59 |

The same list covers few reads outside this team. A shipping loader would need a team-specific plan, a way to tell whether the drive benefits, and normal reads when the plan is absent or the drive cannot support it.

### CD controller experiment

Private Ymir test only. Assemble `park_read.s` big endian for SH-2 at 0x06026b84. Require 144 bytes and SHA-256 `f690fca5c76f6fe68a05520f7d3268d20680f3af67cbbb52d150b6a5e8f518de`. Use a fresh recorder process for each run. Insert the bytes as a comma-separated list at ADAPTER60 in `park_probe.inc` and include it before the slave instruction trace dispatch. Verify the original public M16 image SHA-256 `61b36d981d8927eb544aeab83c2601c9fdb87321fa966acfe03725e31b539748` and ROMD.BIN start at logical sector 46220. Set PRE60 to off for a control and on to test the list.

At the first recorded lookup the host places 32 complete blocks into partition 1, using 128 of the model's 200 sector buffers. Regular streaming continues on partition 0. After a cache miss and the normal disc suspension, the host dispatches selected reads. The SH-2 requests four sectors without deleting them (0x61), transfers 4096 words, ends the transfer and checks the returned count. The recorder checks every transferred byte against the original block. The existing verifier, decoder and cache writes still run. A failed transfer stops this diagnostic. No extra host copies are supplied to the game during play.

This measures guest transfers with a prepared partition and free host lookup. It omits preparation and recovery. A contiguous copy would take 256 KiB on disc per list. For scale, the existing boot log at 8240 has three 128-sector seeks taking 61 to 62 refreshes on the slow model and two taking six refreshes on the fast model. Those are separate reads. The proposed preload has not been timed.

The disabled control at origin 17100 reproduced 4101 step records, 478 drive records and 10418 voice records. The first version used the partition immediately, including warm-up. To reproduce that case in the probe, set `ready` to true. The first substitution was block 4528 at update 0. All three trials changed the data request count and lost the start of effect 481 at tick 47.

| Origin | Public requests | Immediate use | Missing effects on public | Missing with immediate use |
| --- | ---: | ---: | --- | --- |
| 17100 | 909 | 914 | 422, 612 twice | 422, 481 |
| 8240 | 987 | 992 | 422 | 422, 481 |
| 35000 | 1756 | 1760 | 422 | 422, 481 |

At 17100, sector 1879 changed from a miss to a hit. Two extra sectors, 1872 and 1881, then entered the fill ring before update 1. Later requests began using different slots and lengths. Reject immediate use even where the total time fell.

The checked-in probe defers substitution until the first music key-on, using word 21 of `mvc_audio_sstat`. Run `python park_check.py PUBLIC TRIAL SECTORS --last 4000` with the comma-separated sectors in ascending order from `fill_waits.py`. Use 4100 at 17100. Supply the usual comparator files plus ram0.bin, ldchk.tsv, answers.tsv, snd.tsv and the trial's park60.tsv. The check verifies the opening through the first music start, then compares ordered disc completions, partition reads and gameplay. Check music continuity, tile placement and the performance report separately.

### Reading from the partition after music starts

The three slow-model comparisons passed the opening and ordered request checks. All used standard cartridge timings. Each paired fight had identical initial RAM, measured game columns, game-data hit decisions and program hit decisions. The first music key-on stayed at 706, 620 and 655 refreshes from update 5 respectively. No music underruns were recorded. Timing runs through update 4000, with a longer comparison through 4100 for 17100.

| Origin | Partition reads | After update 1500 | Elapsed | Refreshes in long holds | Longest hold | Picture changes per 1000 refreshes | Late effects |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 35000 | 42 | 27 | 10615 → 9984 | 4468 → 3788 | 228 → 205 | 129.2 → 135.6 | 53 → 56 |
| 8240 | 17 | 10 | 8077 → 7830 | 1975 → 1827 | 137 → 131 | 149.9 → 152.0 | 37 → 39 |
| 17100 | 17 | 11 | 8284 → 8017 | 2311 → 2103 | 133 → 134 | 149.7 → 151.6 | 48 → 50 |

Across these runs 53 transfers started and finished in the same refresh and 23 crossed one boundary. From update 1500 to 4000 the elapsed time fell by 410, 128 and 224 refreshes. The same clip occurrences failed to start as on the public build. Request order changed at 35000 and playback order changed in all three. Total lateness rose from 803 to 814, 720 to 778 and 827 to 910 ticks. At 17100 effect 282 went from 7 to 37 ticks late. Its wait included a music refill and two sound reads. The timing checks cannot establish pixel or audible equivalence. Reject this version for release.

The 32 blocks occupy 25 disjoint runs on the public disc. Concatenating whole blocks in ascending sector order gives SHA-256 `e65f6ed49ac8d0e9c14f8dc105d2ff7527b6c6746336068461373a1d2ec607ae`. In all six slow histories block 6116 was never needed after the first music key-on. Exclude it when measuring alternatives. In particular, check the cost of serving short cold effect reads from the freed four sectors.

### Fast drive capacity check

The first fast-model attempt stopped at the setup check. At refresh 5294, 74 buffers were occupied, leaving only 126 free. The updated probe retries setup on subsequent lookups while the existing disc path keeps running. At refresh 5302 only 61 were occupied and the full set fit. The three slow comparisons above used the initial setup check, which passed on the first attempt.

At origin 8240 on the fast model, 16 partition reads included nine after update 1500. All 4001 steps passed the gameplay check, with one data request crossing the timing boundary. Music started 316 refreshes after update 5 on both runs. No sound starts were missing or music underruns recorded. Late effects fell from 35 to 33. There were no long holds in either run. The longest gap fell from 21 to 19 and elapsed refreshes fell from 5743 to 5723, but picture changes per 1000 refreshes fell from 234.5 to 233.4. There is no clear case for enabling this on a fast drive.

### Replacing one block with short effect reads

Reject the sound substitution. At 35000 it removed six drive requests but added 208 refreshes in long holds compared with the same reader in data-only mode. The first occurrence of effect 282 went from 11 to 41 ticks late. A music refill and two SND06 reads crossed the wait. Data and program hit decisions were unchanged. A shorter total fight does not establish smoother playback.

| Slow origin | Reader | Elapsed refreshes | In holds of 30 or more | Longest | Late effects | Total late ticks |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 35000 | Public | 10615 | 4468 | 228 | 53 | 803 |
| 35000 | Data only | 9985 | 3603 | 209 | 55 | 786 |
| 35000 | Data and effects | 9953 | 3811 | 206 | 56 | 808 |
| 17100 | Public | 8284 | 2311 | 133 | 48 | 827 |
| 17100 | Data and effects | 7982 | 2026 | 134 | 49 | 880 |

The two mixed Ymir runs matched 4001 and 4101 game steps respectively against public controls. No extra missing starts or music underruns were recorded. Playback order changed. The 8240 run produced 4002 records instead of 4001 and failed the length check. Exclude it. The older 144-byte reader gives a different distribution of holds, so use only the same 148-byte reader to isolate the effect substitution.

For the private recorder, apply `park_effect.patch` to a copy of the probe from the repository root. Supply `park_mixed.s` in place of `park_read.s` at the same address (148 bytes, SHA-256 `ea2c5b0dcf83eabaf6972f649e2413b3638b5836f81be6eb46f5d04031e1b0d0`). Keep PRE60 on. EFFECT63=on replaces slot 15 with the first four sectors of SND12.BIN at LBA 13794. Only complete two-sector demand reads in this range after music starts qualify. The host still prepares the partition and checks every returned byte. Run `python park_effect.py PUBLIC TRIAL SECTORS --last 4000` with the original list, the same files as park_check and effect63.tsv. Use 4100 for 17100. With EFFECT63 off, pass `--data-only`. This verifies the dispatch and completion logs separately from the emulator's byte checks.

### Measuring a 256 KiB transfer through the emulated drive

The earlier probes supplied a prepared partition. This separate loader test issued the commands on the SH-2, with no host writes to the CD state. It used the original disc, standard cartridge timings and stage 3 at origin 8240. At the first idle four-sector packed request, it requested 128 consecutive sectors starting at ROMD offset 5412 (FAD 51782), checked the endpoints and reconnected the normal filter. The recorder compared all 128 sectors against the image twice. It also checked the last and first four-sector transfers, the empty partition after release and the next ordinary read at offset 6556. The probe stops on error and has no production recovery path.

| Ymir model | Public request | Fill | Through release | Step 5 shift | First music key shift | Step 600 shift |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Slow | 12 | 62 | 62 | +64 | +66 | +65 |
| Fast | 1 | 6 | 7 | +4 | +2 | 0 |

Units are refresh boundaries. The shifts are relative to the same public replay, measured from step 0. The initial RAM and compared game columns matched through all 601 records. All 104 slow and 93 fast fill answers matched. The slow first key moved from field 7876 to 7942, with step 5 moving from 7256 to 7320. Most of the delay happened before step 5. Starting a stopwatch at step 5 would hide it.

Reject this insertion point. The 128 sectors here were a contiguous test range, not the 25 runs selected for play. This test releases the partition immediately. It measures loading and restoration only. A full test must pack the selected blocks together, load before the timed opening, retain them through the fight and account for both the extra loading screen time and any delay to music. No Saturn hardware measurement was made.

For the same private Ymir recorder, insert `stage_probe.inc` in place of `park_probe.inc`. Supply the original 144-byte `park_read.s` as ADAPTER60. Compile `stage_probe.c` with sh-elf-gcc -mb -m2 -Os -ffreestanding -fno-builtin -fno-stack-protector. Link at 0x202f04f8 with entry _entry and `.text` holding `*(.start) *(.text*) *(.rodata*)` in that order. Extract .text as a binary and insert its byte list as STAGE64 (760 bytes, SHA-256 `03d106a2a911fbdbcad10f2efdae1114ed39ab300510959a10e76f133c1828f2`). This borrows the tail of the transfer buffer only during the one call. Use the exact Trial 4 layout above. Require start, two fetches, return, ordinary and resumed in stage64.tsv and a completed 128-sector command in the drive log. Check all ldchk.tsv and answers.tsv results against the original data.

### Loading and retaining the selected blocks before play

The private recorder used the 32 selected blocks in ascending order. After verifying the original image and the zero-filled 150-sector track padding, copy each 8192-byte block from LBA 46220 plus its ROMD offset into the in-memory test track at LBA 55392 plus four times its index. Check the concatenated hash above. This virtual extent models a contiguous file. No on-disc path or filesystem entry was added. A physical build would need a real file, a way to select the right list and a fallback.

Use `stage_fight.inc` in place of `stage_probe.inc`. Compile `stage_load.c` exactly as for the one-shot test. Insert its bytes as STAGE65 (620 bytes, SHA-256 `7f692ca670dd4d430483b196309fd88107b97d4ade333fbdb0abe3ac6165afb5`). Assemble `stage_lookup.s` for big-endian SH-2 and link at 0x0600f150 with entry lookup. Supply .text as LOOKUP65 (112 bytes, SHA-256 `2cbc681b9c4126568ce3fdcd0e009dce8c864a130cba8cb65b6685371ba2b34f`). Use park_read.s for ADAPTER60. Check the original code addresses and blank space before dispatch. Start one fresh process per run.

At the close of MX01.BIN after 236 sectors, the recorder redirects the return through the loader. The SH-2 reads 128 sectors from FAD 55542, restores filter 0 and keeps partition 1. The host checks every byte at load, at the first lookup and at every retained read. USE65=on dispatches packed requests through the guest lookup. The SH-2 searches the list only after the first music key-on. The probe checks each route and copied block independently. USE65=off loads the same data and reserves the same controller space while keeping the original reader. Neither case measures cleanup between fights.

Run `python stage_report.py PUBLIC TRIAL TRIAL.dsk --last 4000` with the park_check inputs and stage65.tsv. Use 4100 at 17100 and add `--load-only` for the control. Check absolute time to the first music key and time from step zero separately. The command fails closed if the opening RAM, gameplay or request checks fail. Inspect any failed recording separately without treating its elapsed time as a matched result.

#### Isolating the cost of keeping the buffer full

At origin 8240 on the slow model all 114 drive commands through the character load matched. The new transfer occupied fields 6723 to 6785. Step zero moved from 6942 to 7003. The first music key moved from 7876 to 7971, a delay of 95 fields overall and 34 relative to step zero. Both staged cases had the same delay.

| Origin 8240 | Elapsed after step 5 | Fields in long holds | Longest | Late effects | Late ticks | Music underruns |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Public | 8077 | 1975 | 137 | 37 | 720 | 0 |
| Load only | 8178 | 2196 | 138 | 38 | 758 | 0 |
| Load and use | 7879 | 1769 | 139 | 40 | 807 | 0 |

The **load only vs load and use** comparison matched 4001 game records, 992 data requests, 182 program requests and their hit decisions. Use load only as the first directory in stage_report for this comparison. Using the partition served 20 requests including 12 after step 1500. Elapsed time after 1500 fell from 5389 to 5232 fields. Late effect 438, occurrence 19, went from 6 to 30 ticks late. Its next occurrence went from on time to 16 ticks late. Both waits included the same five-sector effect read. Both runs missed the first 422 and recorded 309 sound requests. Reject this version. Playback order changed, and the stricter opening comparison found differences even before the first transfer, including a one-field shift at update 93. Loader completions and sampled music counters matched through the first key.

The public recording is a reference only. Its data request count differed. In ranks.bin the 32nd cache operation stored sector 1879 at slot address 13168 in all three recordings. At operation 34 the public reader rejected that copy at field 7190. Both staged readers hit at 7234. The address corresponds to ROMG game-data arena offset 0x37000. In residency25.bin the first field showing the end of the reserved ROMG space growing from 0x35c00 to 0x3d900 was 7174 on public and 7248 with staging. ROMG offset 880 completed at fields 7190 and 7265 respectively. The extra opening requests were sectors 1872, 1881 and 1884. This ordering changes before any partition substitution. Never force a hit on space already claimed by the ROMG loader.

Two more histories showed the same ordering change at sector 1879. The staged runs served 41 retained requests at 35000 and 20 at 17100. The first music key shifted from 7962 to 8062 and from 7911 to 8006 respectively. At 17100 the staged run reached step 4000 three refreshes later than public despite using 84 fewer refreshes between steps 5 and 4000. This is why the opening must be counted.

All four runs matched their public controls on the measured gameplay columns and sampled fight RAM. They passed the loader byte, placement, performance report and music continuity checks. No extra missing effects were observed. All four failed the public request count comparison. These are Ymir timings, with no listening, pixel equivalence or physical Saturn result.

## Sharing the game data already loaded for a fight

ROMG.BIN stores 64-byte pieces of the program's data view. ROMD.BIN supplies data on demand. The two use part of the same cartridge memory. The arena boundary in the preceding experiment tracks ROMG allocations. It does not measure sprite or tile memory.

This private diagnostic is specific to stage 3 and the tested teams. In the public recordings ROMG entries 63, 18, 38 and 51 arrived in that order. Their tables at relative sectors 991, 194, 458 and 880 contain 159, 413, 2761 and 484 keys. Of the 484 stage keys, 455 matched both the key and every byte in entry 38. Whole adjacent runs accounted for 314 replaceable keys (20096 bytes). Keep the mixed runs intact so that a read spanning two pieces stays together. A different roster may need every original stage key. Do not replace a shared stage file globally.

Use the original Trial 4 image and standard cartridge settings. Insert `granule_probe.inc` before the recorder's slave trace dispatch. Keep js.n as the one-based record count. At the master slow reader record the data address and requested length. At each fill record page, starting granule, slot, bytes, caller, previous slow read and allocator state. Match these to the ordered loader answers. Run `python granule_profile.py TRAINING ROMG.BIN` with step.tsv, answers.tsv and gran67.tsv. Both instrumented public controls at origins 35000 and 8240 reproduced their original step, drive, answer, cache, voice, music and visible traces.

Train only on slow origin 35000. Of 1718 fill calls, exclude nine before step 5 and 17 with ambiguous boundary attribution. Give each exact key range one point per occurrence plus its observed wait. Skip ranges already partly resident. Use at most 295 pages in the combined key lists to leave room for demand tables. Keep 484 sorted stage keys and the original header, 1024-byte data offset and 32000-byte length. Each key k selects 64 bytes at ROMD offset `6144 * (k // 64) + 64 * (k % 64)`. The payload including header has SHA-256 `d3fb7e0cddabaa5655f202663cf7cd5c757f02680b337b17466d2f3ac7d002ff`. The in-memory experiment serves that range at ROMG offset 880 sectors. No extra read, reserved CD partition, or runtime code change. The 314 new keys covered 1267 observed training fills and 644 of 980 at 8240. Coverage alone cannot predict how many reads will go away because changing the fill ring also changes later requests.

A global replacement failed before the first update. The selection screen already loaded the stage table at field 5994 on the slow model. Even though entry 36 contained all 314 displaced pieces, the opening moved from 6942 to 6908, the initial RAM differed in 85 bytes at origin 8240 and both slow held-out fights diverged at step zero. The fast opening moved by one refresh with different initial RAM. The slow training run recorded 4002 instead of 4001 rows. Exclude all four comparisons.

For the second test use a host reader around the unmodified public track. Return the original bytes up to the first callback with a nonzero js.n. From then on substitute only the intersection of each read with the 32000-byte range above. Change the reference for the loader check at the same instant. This simulates choosing a different table for this fight. It does not implement a table switch in the Saturn build.

Append `granule_read_check.inc` after `granule_probe.inc`. At the end of stage registration it checks all 3817 mappings including duplicates. During the fight it compares the bytes of observed mvc_rfx returns pointing into this stage allocation against ROMD. Check all ROMG loader result hashes separately against the appropriate image for each phase. The recorder hashes for the full 16 sectors are d4cc290ff0356fcd and 80835d7553ae879b.

Run `python granule_report.py PUBLIC EXPERIMENT TRAINING ROMG.BIN` on expanded directories. Use `--last 4100` at origin 17100. Require the same selection reads, first field, opening RAM, gameplay columns including the fight hash at every step, sampled fighter RAM and program requests. The data request sequence can change when the table supplies a read. Keep the strict equal-request check in compare.py for ordinary cache experiments. Time steps 5 to 4000 and separately count from 1500 to 4000. Long gaps are closed picture intervals of 30 refreshes or more. All times below are refresh counts from Ymir, with standard cartridge timing.

| Model and input origin | Elapsed | After 1500 | Data misses | Repeat misses | Long gaps | Fields in long gaps | Worst | Late effects | Missing starts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Slow 8240 | 8077 → 7303 | 5297 → 4833 | 117 → 90 | 26 → 16 | 42 → 46 | 1975 → 1908 | 137 → 88 | 37 → 42 | 1 → 1 |
| Slow 17100 | 8284 → 7785 | 5853 → 5470 | 110 → 94 | 19 → 12 | 51 → 45 | 2311 → 2122 | 133 → 137 | 48 → 51 | 3 → 4 |
| Slow 35000 (training) | 10615 → 8973 | 7096 → 5971 | 220 → 157 | 50 → 27 | 81 → 75 | 4468 → 3496 | 228 → 132 | 53 → 58 | 1 → 2 |
| Fast 8240 | 5743 → 5546 | 3871 → 3747 | 111 → 89 | 23 → 18 | 0 → 0 | 0 → 0 | 21 → 18 | 35 → 34 | 0 → 0 |

Each pair shows public then experiment. A repeat requires a previous miss for the same data request. An effect is late above one tick. The two slow held-out histories saved 9.6% and 6.0% of elapsed time. Displayed picture changes per 1000 refreshes rose from 149.9 to 156.8 and 149.7 to 151.4 respectively. After step 1500 the second rate was essentially flat at 141.8 versus 141.7. The game progressed faster while showing fewer distinct pictures in these windows.

On the slow model at 8240 the extra keys supplied 85240 observed calls across 168 distinct starting keys. Long gaps starting before step 1500 accounted for 853 fields versus 748 originally. Later they fell from 1227 to 1055. The first request for effect 5 was born at step 612 in both. It waited 4 ticks in public and 26 with sharing. In the latter, a music read was already running at the first check, the effect read began 16 fields later and a data read followed before playback. Late starts where a music command overlapped the wait rose from 3 to 9. Overlap identifies where to inspect the scheduler. It does not prove the music command accounts for the entire delay.

**Reject for gameplay.** On the slow model at 17100 the first effect 279 was requested at update 2301 in both fights. Public started it 23 ticks late at field 11144 after reading SND00 sector 769. In the experiment all 92 checks reported an unavailable sample, ending 91 ticks late at field 11073. No read started at that sector and there was no key-on even through step 4100. The stale cutoff is 90 ticks in mvc_audio.c. The drive did other work including music, program, game data and two other sound banks. Check pending clip age and service order at this transition before changing preload size again.

In training the checks for clips 18 and 611 arrived in reverse order. Clip 611 born at step 2972 started 28 ticks late in public and never started in the experiment. The three slow tests matched the number of tile fetches without an upload by key. The fast model had 285 tile fetches without an upload versus 276 and the missing counter ended at 320 versus 311 from the same initial 16. Presentation changed, so these counters cannot establish which differences would be visible. The first music key moved by -4, +1, -18 and +1 fields in table order. No music underrun increment was observed. The performance report remained active. These are recorder checks, with no physical Saturn test or claim of identical graphics or audio.

To check portability, run inventory with just the common table and one nonempty fighter table before each stage. Across the 22 possible single fighter entries the maximum removable whole-run counts for stages 0 through 9 were 1, 193, 0, 320, 561, 7, 568, 153, 3 and 814. At stage 9 all 814 pieces matched entry 34. This is a byte comparison only. It does not establish that both tables fit, that those fighters appear on the stage, or that the earlier mapping is still live. Preserve an ordinary stage table for unverified combinations and for selection.

### Waiting sounds in the third slot

Recheck the faster stage 3 model above. The master scans eight request slots from the start to find the first hole. The slave also starts at the front unless it can resume a partial read. During an outstanding read or a run of higher priority work the lower slots can become vacant and fill again. A sound in a higher slot may wait through several arrivals.

Use `python effect_wait.py DIR 279 1 --last 4100` at origin 17100 and `python effect_wait.py DIR 611 2` at 35000. This joins voice checks and starts to phase.tsv snapshots at request (0x060a5a78) and step_demand (0x0028e844). Each queue snapshot is for a clip, which may serve several voices. A lower slot at service entry does not by itself prove that clip was read. Check drive and loader records too.

* At 17100 the slave saw 279 in slot 2 behind 219 and 178, then 178 alone. By the end of field 10919 both lower slots were free. Two music reads and a burst of game and program reads followed. When the slave resumed sound demand at 11040 it saw 612 and 172 ahead of 279. Both were newer. Their reads started at 11040 and 11059. The master cancelled 279 at 11073.
* At 35000 the second 611 sat in slot 2 behind 372. When the next service began, 553 had taken slot 0. Cancellation of 611 came in that same field, 14642, at age 31. An earlier cached copy of 611 at sound RAM address 316270 had lost its slot at 13301. A later allocation for 520 at 14231 overlapped that old range, before the new request at 14611. More directory slots alone could not recover that copy with the same placement sequence.

Append `effect_queue_probe.inc` after the mapping probes and set QUEUE70=on in the private recorder. At 0x060a5b06, after the master chooses a vacancy, the host changes the index only when a request occupies slot 2 or higher, a hole would jump ahead of it and a slot after the last request is free. Check `python effect_queue.py DIR/queue70.tsv --deep-only`. This is a host intervention with zero guest instruction cost. No sound assets, deadlines, cartridge timings, or music thresholds change. Compare with the same fight-only preload, then with public Trial 4.

**Reject this queue change.** The game, program request order and initial RAM matched. Checks of the pre-intervention phase, music service, voice, loader and drive logs matched the preload-only run through the field before the first changed insertion. This does not establish identical presentation. The in-game performance counters continued to run.

| Slow model | Changed insertions | Elapsed | Fields in long gaps | Longest | Missing starts | Total late ticks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 17100 | 5 of 51 | 7785 → 7788 | 2122 → 2010 | 137 → 137 | 4 → 7 | 951 → 969 |
| 35000 | 1 of 61 | 8973 → 8987 | 3496 → 3550 | 132 → 132 | 2 → 2 | 919 → 927 |

At 17100 the first change at field 11016 put 612 after 279. The read for 279 began at 11040 and the sound started 81 ticks late at 11053. Four more requests for 612 failed to start, born at steps 2320, 2325, 2326 and 2327. At 35000, 553 went behind 611 at field 14634. The read for 611 began at 14642 and finished at 14653, after cancellation. The delay for 553 doubled from 14 to 28 ticks. At 8240 neither the slow nor fast runs changed any index (38 and 36 insertions). The original trace files matched byte for byte. Keep the ordinary queue in the next test.

### Keeping both halves of a read in the preload

In the original sharing test at 35000, key 45249 was present. At field 8693 a two-byte request at address 2895978 returned from the new table. A four-byte request at 2895998 in the same field needed both keys 45249 and 45250. Only the first was in the preload. The slow path filled a larger range. Later, the same two-byte request required fills at fields 9191 and 14540. See mvc_rfx, gl_fill, fl_enter and fl_take in rt.c. When the fast mapping is not contiguous, a fill can replace both entries in the index. Removing that temporary range need not restore the original preload mapping.

Run `python granule_spans.py TRAINING ROMG.BIN` on the same passive 35000 recording. Use the key events including fast hits. Link adjacent keys whenever a read of at most 64 bytes crossed their boundary. Form whole chains, omit chains touching earlier data, the original stage list or the title key, and rank by the sum of (wait + 1) per key in the chain. Preserve the 295-page limit. The new table changes 44 of the previous 314 additions. Its 32000 bytes hash to SHA-256 `47f118519e2a7eaac136ed5152721d372f879ceca45b4193e8b00841f0cd685f`.

A split counts an observed boundary with just one side in the new keys. It may have an older mapping on the other side. On the training input, 37 of 372 observed boundaries were split before and zero after. Coverage rose from 1267 to 1281 of 1692 eligible calls. At 8240, splits fell from 28 to 2 of 309 but coverage fell from 644 to 610 of 961 eligible calls. Those are host counts. Run `granule_report.py` as above with `--spans` for the new Ymir recording. The expected full loader hash changes to 5570bd3bc36da5c2. The ordinary sound queue stays in place.

Public Trial 4 → paired preload. Each comparison starts with the same opening, recorded game state and program request order, with picture gaps measured from step 5 to 4000. Use matching full logs for each pair. The late column counts starts more than one tick late. A missing start means no recorded key-on within the measurement window.

| Model and origin | Elapsed | After 1500 | Data misses | Repeat misses | Long gaps | Fields in long gaps | Worst | Late | Missing |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Slow 8240 | 8077 → 7234 | 5297 → 4807 | 117 → 84 | 26 → 14 | 42 → 42 | 1975 → 1716 | 137 → 85 | 37 → 39 | 1 → 1 |
| Slow 17100 | 8284 → 7714 | 5853 → 5442 | 110 → 88 | 19 → 9 | 51 → 39 | 2311 → 1942 | 133 → 136 | 48 → 50 | 3 → 2 |
| Slow 35000 (training) | 10615 → 8827 | 7096 → 5967 | 220 → 146 | 50 → 20 | 81 → 71 | 4468 → 3360 | 228 → 134 | 53 → 58 | 1 → 1 |
| Fast 8240 | 5743 → 5520 | 3871 → 3732 | 111 → 84 | 23 → 17 | 0 → 0 | 0 → 0 | 21 → 22 | 35 → 33 | 0 → 0 |

In slow table order, fields spent in long gaps starting at or after step 1500 fell from 1227 to 1040, 1712 to 1536 and 2958 to 2309. Picture changes per 1000 refreshes over that interval went from 155.9 to 163.1, 141.8 to 142.4 and 139.8 to 157.9. Across the measured windows fewer pictures were shown over fewer refreshes. The performance report remained active. The first music key moved by +1, -7 and -16 fields. No increase in the music underrun counter was recorded. The slow runs had 221 tile fetches without upload each versus 293 on public. Counts do not establish visual parity.

The training run no longer made any eligible fill entirely covered by the 314 new keys (35 in the earlier experiment). On the two slow inputs excluded from training the corresponding counts fell from 32 to 2 and 27 to 4. Clip 611 born at step 2972 started 25 ticks late on the training run versus 28 on public. Its check still swapped order with clip 18. All three slow runs accumulated more late ticks than public (774 vs 720, 933 vs 827, 1037 vs 803). **Keep this experimental.**

At slow 17100 the step-2301 request for 279 started 33 ticks late versus 23 in public. The preload without paired keys never started it. Effect 612 born at step 2317 started 30 ticks late here and missed in both earlier recordings. The read of SND00 sector 769 now preceded the refill at MUS2D offset 92.

The worst hold still starts around step 2294. In the paired run, between fields 10687 and 10823, four first reads of packed data began (ROMD offsets 4788, 4820, 4496 and 8560). The fill traces requested keys 18282, 18514, 15963 and 56339. None was a recorded fill key in the 35000 training run. At 35000 three of those packed blocks did show up in long pauses, but other keys in them were needed. For example, the read from block 4788 at field 8133 served sector 856 for key 18281. At field 10732 in the paired 17100 recording, the same sector was needed for 18282. Count coverage of actual reads on separate input histories before selecting a profile.

The first fast experiment recorded both step 4000 and step 4001 at refresh 10850. It failed the exact-length check. Do not trim it. Record both fast arms again with the same recorder to step 4100, enabling the alternate table only on the experimental arm. Both produced 4101 rows, with the shorter traces reproduced as prefixes. Use `--last 4100 --spans` for this fast comparison as well as slow 17100. The fast music key moved four refreshes earlier and both recorded 309 sound starts. The tile counter increased by 295 versus 304 in the experiment. All increments were in the opening through step 83. There were 276 versus 285 fetches without upload, with 21 new and 21 disappearing tile IDs in that set. This needs visual inspection. The small change in elapsed time does not guarantee smoother presentation.

**Layout check only.** Run `python granule_layout.py IMAGE.iso RECORDING.dsk` with the original Trial 4 image and one or more full drive logs. An alternate 16-sector table could start at ROMG relative sector 1030. This would require relocating MX80.BIN and MX81.BIN from ISO sectors 37781 through 37802 to 38011 through 38032. The latter are outside all file extents and read as zero. The tool checks for drive commands touching either range and writes nothing. None touched either range in the eight recordings in this table. An actual build must keep selection and unmatched teams on the original table, verify the resident fighter data, update the file layout and directory, and retest the relocated files as well as the new read position. The emulator substitutions above do none of that.

### Keeping the stage slots and page order

In the previous fast experiment, the drawing pass starting at update 68 on public and 69 on the paired preload had 24 and 33 tile fetches without uploads. The first extra data key had already returned by then. Test whether keeping the opening data in place avoids that change.

Run `python granule_slots.py ROMG.BIN S35000 S8240 S17100`. These are three passive slow-drive recordings of public Trial 4, through updates 4000, 4000 and 4100. Check each against the uninstrumented control. For 17100 the step, loader, drive, RAM, answer, cache, picture, slot and sound recordings matched. Build the union of observed boundaries. Exclude new keys observed through update 160, including the ends of crossing reads. For each recording divide the sum of wait plus one by the number of eligible calls, then divide by chain length. Add the three scores. Pack whole chains by descending score into the shortest available runs of redundant stage slots. Only use pages already indexed before the stage.

The 314 additions occupy six runs of 10, 2, 282, 2, 8 and 10 slots. The 170 retained keys keep their addresses. Page count stays at 275 in the four original tables combined. In the stage the same five slots open the same pages. The result is intentionally unsorted. The runtime walks slots in order in `gl_enter`. Keep the original sorted input checks. The 32000-byte replacement has SHA-256 `c918d50d784044f41d68c23a41c006af4c9d440d15df84c28260f6361aba12bd`. Use the same host-only fight substitution as above. Keep the normal sound queue, standard cartridge timing and Trial 4 program.

Run `python granule_report.py PUBLIC TEST S35000 ROMG.BIN --slots S8240 S17100` and `python preload_tiles.py PUBLIC TEST`. Add `--last 4100` to both commands for the fast comparison and slow 17100. Compare steps 5 to 4000. The tile check uses step.tsv, slots.bin, scope.bin and picture.bin. It checks per-field fetch and write totals, compares all tile events from the field of step 5 up to the field of step 160, then compares fetches without uploads by key for the full measurement window. A missing counter increment and a fetch without an upload are different observations. Neither proves a missing onscreen sprite.

Each pair below has the same recorded gameplay, sampled fight RAM and program request sequence. All 3817 original entries checked after mapping. Entries in the music column give the change in refreshes to the first music key-on, positive for later. Holds are closed gaps of at least 30 refreshes. All times are in refreshes except the effect counts.

| Model and origin | Elapsed | After 1500 | Data misses | Repeat misses | Holds | Fields in holds | Worst | Music | Late effects | Missing starts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Slow 3948 | 9287 → 8383 | 5896 → 5342 | 193 → 156 | 24 → 11 | 67 → 53 | 3350 → 2804 | 172 → 150 | +55 | 47 → 51 | 2 → 2 |
| Slow 23000 | 6877 → 6626 | 4511 → 4377 | 108 → 91 | 5 → 3 | 37 → 34 | 1884 → 1707 | 208 → 134 | −20 | 41 → 36 | 1 → 2 |
| Slow 30200 | 6226 → 5937 | 4098 → 3938 | 85 → 75 | 1 → 1 | 31 → 25 | 1408 → 1205 | 142 → 120 | −9 | 37 → 36 | 3 → 1 |
| Fast 8240 | 5743 → 5481 | 3871 → 3699 | 111 → 79 | 23 → 12 | 0 → 0 | 0 → 0 | 21 → 15 | +4 | 35 → 35 | 0 → 0 |
| Slow 17100 | 8284 → 7651 | 5853 → 5385 | 110 → 83 | 19 → 7 | 51 → 46 | 2311 → 2125 | 133 → 123 | +4 | 48 → 50 | 3 → 1 |

Only the first three input histories were held out. Elapsed time fell by 9.7%, 3.6% and 4.6% respectively. Their picture changes per thousand refreshes after step 1500 rose from 168.8 to 175.6, 231.2 to 238.1 and 235.0 to 239.0. Fast 8240 fell slightly from 224.2 to 223.8. All 309 requested effects started on fast. On slow 23000 clip 612 lost a start. On slow 30200 clip 611 gained two. At 3948 total late ticks rose from 857 to 895. **Reject for release.** Improvements in total time cannot compensate for a lost effect or music starting almost a second later.

Slow 17100 was a training history. The gap starting at step 2294 fell from 133 to 103 refreshes. Keys 18282, 18514 and 15963 returned directly at field 10733. Reads of ROMD sectors 4788, 4820 and 4496 disappeared from this gap. Sector 4824 appeared and 8560 remained. The longest gap now starts at step 2255 with 73 of 123 refreshes overlapping six first program reads. Program misses fell from 46 to 45 overall. The later picture rate dropped from 141.8 to 138.7 changes per thousand refreshes. Both previously missing 612 starts returned.

The fast runs both had 276 fetches without uploads with identical counts by key and 295 missing counter increments. The earlier increase of nine was gone, though timing and uploaded keys still differed. On the three held-out slow runs fetches without uploads fell from 293 to 221 and counter increments from 313 to 241. The field of step 45 changed from 7362 to 7361 on all three, before the first added key returned. At 3948 the first different processor sample came at field 7204 when registration finished. A 96-sector MX09 read ended one field earlier, at 7343.

Excluding new keys touched in the opening still moves old reads. Among the 314 replaced keys, 300 occurred in recorded key ranges by step 160 across the three training histories. Of those, 296 appeared between the start of stage registration and step 160. Reads of these keys can now resolve to the earlier fighter copy. This is a possible source of the timing change. Protecting those 296 addresses leaves only three slots in whole redundant runs. Protecting all 300 leaves none. A separate experiment can test reusing the earlier copies that the stage later replaces, provided no intervening request needs them. Keep the stage, roster and original fallback constraints above.

### Reusing the earlier fighter copy

The stage overwrites 455 fighter keys on this matchup. Instead of moving the stage entries, keep the original stage and replace only fighter slots that the stage will overwrite. Run `python granule_fighter.py ROMG.BIN S35000 S8240 S17100` on the passive public recordings above. Keep the first slot opening each page and protect all observed keys through the start of the last stage registration pass. This leaves 409 candidate positions. Try the same 314 additions as the stage-slot experiment, placing complete chains only after their pages are open. The last candidate is slot 2414. Some required pages open later. The result uses 251 additions and preserves the original page activation sequence.

In the private Ymir probe substitute 182272 bytes at ROMG sector 458 after the first recorded update starts, before the fight load. Keep selection and the stage file unchanged. Use 2761 keys, data offset 5568 and the same ROMD address rule as above. Require SHA-256 `fe0f712f4f7f96417ae10a6bcba83542ee0885ca798cc4d314e9cc9e8f2cd94c`. Log every master data lookup before the final stage registration pass as field, one-based step count, address and length in early76.tsv. Record fighter returns using the slot check above, with table base 0x027bf400. Use `--fighter S8240 S17100` instead of `--slots` in granule_report.py. Both tests verified the full mapping and every observed direct return. None of 666 slow or 652 fast early reads used a changed key. This cannot establish safety for a different input or stage selection.

| Model and origin | Elapsed | After 1500 | Data misses | Repeat misses | Fields in holds | Worst | First music field | Late effects |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Slow 3948 | 9287 → 8760 | 5896 → 5574 | 193 → 173 | 24 → 15 | 3350 → 3073 | 172 → 170 | 8013 → 8068 | 47 → 48 |
| Fast 8240 | 5743 → 5532 | 3871 → 3733 | 111 → 83 | 23 → 14 | 0 → 0 | 21 → 18 | 5647 → 5647 | 35 → 33 |

Gameplay and program requests matched within each model. Neither test changed the set of effect starts or the counts of failed tile fetches by key. Uploaded keys and drawing event sequences still differed. **Reject for release.** On slow 3948 the first differing update time moved from 45 to 294 but the music delay remained 55 refreshes. The header finished at field 7843 instead of 7877. The first ten-sector payload started at 8028 instead of 7880. Eleven intervening effect, program and data commands used the drive. Inspect the actual drive trace before attributing a delayed start to the rendering path. A different table address alone cannot resolve this case.

## Preloading the common sectors

Three of the 21 commands above read program groups 43, 58 and 95. The other 18 transferred 138 KiB in total per recording and overlapped 856 refreshes across all four recordings. They comprised one raw sector (1107) and 17 packed blocks. Pair the relative sector numbers with the first requested keys in `holds.py` for packed blocks.

Run `python first_use.py DIR1 DIR2 DIR3 DIR4` on the same stage 3 recordings in the order above. For each packed primary in `first_use.txt`, omit its first recorded offer of neighbours. Count a subsequent request for an omitted neighbour until another retained block offers it. Further requests for that sector do not count until a new omission. This screen found 22, 21, 20 and 17 requests respectively, covering 26 additional sectors. An earlier copy may still be available.

To reproduce the size test, use a separate disposable copy of the 3840 original ROMD sectors for each list. Run `python maker/data/romd_blk.py COPY LIST` from the repository root. The maker appends blocks in place. Never substitute these lists for the game's normal map. The 18 primary sectors in `first_use.txt` packed into three blocks (24 KiB). Adding the 26 neighbours in `first_use_neighbours.txt` took seven blocks (56 KiB). Both decoded to the original bytes. This excludes the three programs and runtime bookkeeping. A real preload must preserve cache ownership, avoid extra mid-fight reads, fall back on eviction and be tested on inputs outside this set.

## Does the preload survive?

Run `python preload_replay.py DIR ROMD.BIN --last 4000` with the original packed file and expanded traces containing step.tsv, rk.bin, rkpg.bin, ranks.bin and residency25.bin. Use 4100 for the recording at controller origin 17100. The replay scores through update 4000, beginning at update 5. Use `--cold` to start without the captured tags.

The two lists above start at physical pool page 831. Each pair of pages holds one complete 8 KiB block. A claim on either page withdraws that block for the rest of the replay. The staged model sets aside three additional arena pages for the reader and scratch buffers. The fixed model gives those three pages back but still reserves the preload against ordinary data writes. The reclaim model also lets a regular insertion take any preload page immediately. All models respect the sampled graphics and program claims. Only requests within a single sector can use the preload.

These are logical cache misses. The model keeps the original request stream and ownership changes, including any changes that a real cache hit could have prevented. It models the 160-entry directory, packed neighbours in insertion order, cursor and eviction. It retires copies eagerly on claims, assumes valid warm tags and omits checksum failures, drive latency and changes to program eviction. Compare the two rightmost columns to the replay without a preload. The measured column is a check on the size of the modeling error.

| Controller origin and drive | Recorded misses | Replay without preload | 56 KiB staged | 56 KiB reclaimable |
| --- | ---: | ---: | ---: | ---: |
| Default, slow | 193 | 187 | 221 | 180 |
| 8240, slow | 117 | 118 | 165 | 119 |
| 8240, fast | 111 | 115 | 159 | 118 |
| 17100, slow | 110 | 114 | 171 | 104 |
| 23000, slow | 108 | 109 | 90 | 93 |
| 30200, slow | 85 | 85 | 59 | 59 |
| 35000, slow | 220 | 228 | 305 | 218 |

All 14 pages stayed free of sampled program and graphics claims in these recordings. The staged version still took space from other game data. At origin 17100 it added 87 misses and avoided 30. In the final thousand updates misses rose from 34 to 91. Reclaiming pages avoided that increase, but at origin 8240 it still added misses on both drive models. Neither preload is ready for the game.

## Copying whole blocks

Run `python block_trial.py DEFAULT S23000 S30200 S35000 S8240 F8240 S17100` with expanded stage 3 directories. Use the same four fighters, helpers and cartridge timing as the placement test below. The first four recordings select the blocks. The others test different inputs. Each needs the ownership records above and ldchk.tsv. The default slow recording here includes the same pad history as the earlier default with ownership logging enabled.

Select packed sectors read before update 1000 in at least three of the four training inputs. Sort by descending median first use, with the later requests at lower addresses. In these recordings the game often fills higher addresses first. This gives ten original blocks on pages 820 through 839, occupying 80 KiB including their neighbours. Keep the game-data cache free to overwrite any of them. Stop counting a block at the first observed owner, active tag or write on either page. The screen found 9, 8 and 10 potentially covered transfers on the last three inputs. These counts depend on the original history.

`block_copy.s` is an SH-2 benchmark helper for this layout. Assemble big endian with `--isa=sh2`, link at 0x06026b84 with entry point `entry` and extract .text. The 80 bytes have SHA-256 `f7d28d14e6171b436f6ce0c50475341b662753a7537047220999e8496da35689`. Its caller must provide verified copies, invalidate unavailable entries with 0xffff, and serialize access. Use it only at the four-sector call from rb_read after disc_suspend. It dispatches on the relative sector in r4, copies to the normal bounce buffer in r5 or calls rd_go on a miss. The original block checksum, demand copy and neighbour insertion still run.

The private Ymir test stages the ten blocks and code from the host at the first cache request. The host checks the recorded pool mapping, artwork and program ownership, current data tags and exact block contents before dispatch. It also checks all 8192 output bytes after each successful guest copy. A control runs the same recorder without the adapter. The measurements exclude preload time and the cost of implementing ownership checks on the Saturn. The public image remains unchanged.

### Whole-block results

Three matched stage 3 runs on the Ymir slow-drive model with standard cartridge timing. Origins 17100 and 8240 were held out of block selection. Origin 35000 was used for selection and contains the worst previously measured hold. Each pair shows public M16 followed by the private test. Count ROMD.BIN commands starting from step 5 up to step 4000. Timing is in refreshes. Long holds are completed picture gaps of at least 30 refreshes.

| Origin | Data reads | Elapsed | Elapsed from 1500 | Long holds | Time in long holds | Longest hold | Late effects | Total lateness |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 17100 | 110 to 100 | 8284 to 8119 | 5853 to 5794 | 51 to 46 | 2311 to 2112 | 133 to 139 | 48 to 48 | 827 to 878 |
| 8240 | 117 to 108 | 8077 to 7888 | 5297 to 5236 | 42 to 41 | 1975 to 1899 | 137 to 121 | 37 to 37 | 720 to 682 |
| 35000 | 220 to 212 | 10615 to 10479 | 7096 to 7098 | 81 to 82 | 4468 to 4387 | 228 to 229 | 53 to 54 | 803 to 840 |

With the adapter disabled, origin 17100 reproduced all 4101 step records, drive commands and loader records exactly. With the adapter enabled, initial RAM, fighter hashes, ordered data and program demands, cache hit decisions and requested clip order matched in all three pairs. Each avoided drive command corresponded to a verified copy. The last copies occurred at updates 1376, 1458 and 894 respectively. The same effect requests lacked starts in each pair (3, 1 and 1). Track order matched and the underrun counters stayed flat. Sound start order and some later RAM hashes changed. No hardware, listening or pixel comparison was performed.

The origin 17100 segment from step 2240 to 2272 took 222 then 215 refreshes. Two long picture gaps of 124 and 32 became one of 139. At origin 35000 the burst from step 2663 to 2674 took 534 then 539 refreshes. Both runs issued the same 33 commands there, with two adjacent commands trading places. During the longest gap both read program groups 18 and 5 twice each. All copies had been withdrawn by update 1637 in that run.

Keep this out of the release. The ten blocks helped early in this matchup. The largest stall survived and sound timing regressed on two inputs. In the other A and B fights, only sector 4368 of the ten occurred in the measured windows. A requested it four times on slow and three on fast, B twice on slow and once on fast. Those are existing drive requests, before testing whether any copy would survive.

## Cartridge slot sizes

`program_slots.trial(sections, symbols, lengths)` takes the stock link sections, symbol addresses and 240 unrounded OVL.BIN payload lengths. Use the original link without shared cartridge homes. Run the standard startup checks after preparing each private copy. Keep all low RAM slots and the first six cartridge slots unchanged. Split the remaining 32 KiB into 24 and 8 KiB. Group 233 needs 20800 bytes of budget and reads 20480 bytes. Its new cartridge slot is the only one large enough. The test changes one group kind, one starting address and two sizes. The runtime can still redirect slots to pool pages.

Four private Ymir trials used standard timing. In A the measured reads of group 233 fell from five to one on the slow model and nine to one on the fast model. B slow stayed at two. Stage 3 slow at origin 35000 went from two to one, with late effects increasing from 53 to 57. These are diagnostic counts only. All four trials differed in initial RAM. Stage 3 also differed in fighter state through update 1442. Both A runs and B failed the data request comparison. Reject the layout for release.

## Which program actually left memory?

Run `python slot_pressure.py DIR OVL.BIN 2663 2674` on expanded stage 3 traces at controller origin 35000. Supply the unmodified program file for its sector directory. The interval starts at the first update's field and excludes the final update's field. Use short intervals without speculative low RAM selections or incomplete reads. The tool requires a one-to-one sequence of slot decisions and saved-program lookups. It checks the four low RAM addresses, the selected victim's active count, the resulting resident list at the next selection, and disc completions for the requested groups. A saved-program hit still replaces a resident. Cartridge choices are outside this count.

In public M16, slots 1 and 2 held groups 4 and 14 throughout. Slots 0 and 3 initially held groups 233 and 5. The next 28 low RAM loads cycled through 18, 5 and 233, starting with 18 replacing 5. Group 5 was displaced ten times, 18 and 233 nine times each. The saved-program cache served 22 loads. Six went to disc, three for 5, two for 18 and one for 233. Three other program transfers went to cartridge slots. The earlier whole-fight group 14 layout below reduced the low RAM sequence to a single read of 18 in place of 209.

This is a particularly bad local conflict. Across six public stage 3 recordings (default, 8240, 17100, 23000, 30200, 35000) on the slow model, the drive overlap test above found 15396 refreshes in long picture gaps. Repeated program commands overlapped 789 of them. First game data commands overlapped 5175 and repeated game data commands 1396. Use 4100 for the recording at origin 17100 and 4000 for the others. These measurements include all program classes and do not assign causation.

### Program reads in one update

Run `python program_bursts.py DIR RECORDING.dsk IMAGE.iso` for the six public slow-drive stage 3 recordings above. Use `--last 4100` at 17100. Group consecutive completed OVL.BIN commands by the last update recorded at or before each command's starting field. Exclude commands ending at or beyond update 4000. A cut or any other file breaks a run. Same-field order within an update is limited by the field resolution. Inspect the corresponding `load 0` rows in keep.tsv for destination and capacity.

| Groups in drive order | Origins and updates | Program sector offsets | Recorded command time |
| --- | --- | --- | --- |
| 95, 58 | All six at 15 | 681, 499 | 25 refreshes |
| 33, 40, 39 | 17100 at 2255, 23000 at 1659, 35000 at 2626 | 384, 419, 414 | 36–37 refreshes |
| 59, 60 | 3948 at 1551, 17100 at 3347, 23000 at 701, 35000 at 1172 | 503, 507 | 24–25 refreshes |

The 17100 stage-slot experiment inserted an effect read between 33 and 40. Groups 40 and 39 still arrived together in reverse sector order. They occupied two separate 16384-byte slots. The two parts total 17880 bytes before sector padding. Groups 95 and 58 also exceed one slot at 17488 bytes. Neither pair fits a single destination.

The more promising pair for a combined read is 59 and 60. Their 6304 and 9620 bytes fit with 460 bytes to spare. The existing disc layout spans nine sectors (18432 bytes), so simply extending the first read would overrun the slot. A packed experiment would need to respect both parts' checksums, preserve the second part until its own destination is selected and apply fixups separately. It could avoid only one startup in each of four fights. These command times include transfers and concurrent work. They are not predicted time savings.

### Can a program carry the next one in its slot?

Run `python slot_followers.py IMAGE.iso 33 40 --run DIR 4000` and repeat with `14 209`. Supply additional `--run DIR LAST` pairs for other recordings. Use 4100 for the stage 3 run at 17100. The input is an expanded recording with complete program calls. Use the same six stage 3 histories as above. The additional check uses team 18/36/38/2 on stage 0 at origin 39600, both passive and with the 210-key layout. These last two share controller input.

Match each outer program call to its verified transfer, saved copy or in-place execution. For each disc load of the first group during updates 5 through 3999, check the preceding call and whether the **very next call** on that update needs the other group from disc. Inspect the two actual lookup addresses and capacities. The group entry address can refer to an earlier mapping. An intervening data or sound read does not change program call order.

| Sequence | Stage 3 | Stage 0 at 39600 |
| --- | --- | --- |
| 232 → 33 → 40 | 2 occurrences, at 2626 and 1659 | Both runs at 3992 |
| 207 → 14 → 209 | 3 occurrences, at 516, 987 and 1259 | Both runs at 845 |

Extending every load of 33 would waste space at update 3120 on stage 3 and at 1746 on stage 0. Restricting the extension to a preceding 232 on the same update would also skip one useful pair at 2255, where the previous call was 51 on a different update. At 2255, 14 followed 26 and did not lead to 209. These are retrospective observations from a small sample.

* **33 → 40** — Five sectors leave 6144 bytes at the end of 33's 16 KiB slot. The existing ROMD packer compresses 40 into five independent chunks of 1363, 728, 1716, 1791 and 291 bytes. Four-byte alignment and a four-byte descriptor per chunk bring that to 5912 bytes. This leaves 232 bytes for other metadata. A combined read would take eight sectors instead of two reads of five each.
* **14 → 209** — Six sectors leave at least 30704 bytes in the observed slots. Even nine raw sectors fit. Seven sectors suffice with packing. Group 14 was still present but inactive at the following lookup, so recheck ownership before use.

The host decoder recovered every padded sector. The original group was still in a separate slot in all the observed pairs, with 33 active at each lookup of 40. These samples cannot prove uninterrupted ownership. A runtime implementation needs a generation check, bounds and integrity checks, normal relocation and a disc fallback. No combined read has been timed or shipped.

### Predicting data from the move

Run `python action_window.py IMAGE.iso T35000 T8240 T3948 CHECK39600` on the expanded slow Ymir recordings through update 4000. The first three directories use stage 3 with 18/36/38/40. The last uses stage 0 with 18/36/38/2. Use the passive target first, then the 210-key target with the same input.

Look for a disc load of 14 immediately after 207 on the same update, followed by a disc load of 209. Start at the return of 14. Count exact 1024-byte cache misses before the field of update +8, requiring a matching verified answer by that boundary. Reject other program lookups in the source slot during that interval. Select ranges seen on at least two distinct training inputs. The trigger and window were chosen after inspecting the traces. This is a retrospective fit check, with no independent timing claim.

The three triggers at updates 516, 987 and 1259 agree on sectors 748 and 856 at offset 0 and sectors 310, 864, 2127 and 2793 at offset 1024. Two also include sector 714 at offset 1024. All seven occur at the stage 0 burst starting at 845. The 210-key layout changes demand. Only three predictions match its four misses, and it needs sector 2644 instead.

Group 14 takes six sectors and 209 takes nine. The seven ranges plus a proposed 1024 bytes for metadata take another four sectors. **19 sectors fit with 4080 bytes left in the smallest observed slot.** The passive target used nine distinct reads for those two programs and seven ranges. One combined command is a design estimate. It would still be a fight read unless staged earlier. Verify the lifetime of the first slot, the checksums and relocations, and the effect of losing the other sectors of the original packed blocks before judging a runtime trial. No gameplay code changes here.

## Fighter program placement

`small_fighter.patch` tests a single program group in the standard 4 MiB layout. Apply in a disposable LF maker tree using `git -c core.autocrlf=false apply`. Fighter ID 36 maps to group 14. Its 11,700 bytes transfer in six sectors and the linker allows 12,048 bytes. The test gives it access to the eight 16 KiB cartridge slots instead of the four large low RAM slots. There is no additional memory or pinned slot. Cartridge execution can cost more and the smaller slots can evict other groups.

The private Ymir experiment changed the group kind in the existing linked table, recomputed the normal boot sums and kept the other groups, data, music and report unchanged. The source patch was applied separately and the decision checked against all 240 table entries. A full maker rebuild with the patch has not been qualified.

Run `python compare.py BASELINE TRIAL --placement --last 4000` on expanded traces. Require identical initial RAM and controller history separately. This mode checks the same gameplay fields and data requests as the default. An execution slot hit skips the saved program lookup, so the mode reports differences in lookup order and counts instead of assuming paired lookups. Read counts use successful OVL.BIN payload completions in ldchk.tsv from step 5 up to but excluding 4000. They exclude the directory. Check every payload against the disc separately. The default comparison still rejects mismatched program requests.

Stage 3, fighters 18/38/36/40, helpers 16/56, cartridge setting 58. At controller origin 35000, updates 2663 through 2673 took 534 refreshes on public M16 and 295 in the experiment. Program transfers there fell from nine to four. Group 5 went from three reads to none. Across the measured fight, program reads fell from 49 to 39, data misses from 220 to 204, elapsed refreshes from 10615 to 9925 and elapsed after step 600 from 9429 to 8739. The longest closed hold moved from 228 at update 2666 to 226 at update 516. Late effects increased from 53 to 57. Both runs missed one request for clip 422. Two adjacent clip requests changed order. At origin 30200 the fighter program was never loaded, yet the longest hold rose from 142 to 160 and the first recorded music start moved from field 7835 to 7846. Keep this experiment out of releases.

At origin 8240 we recorded 4100 updates and measured the same 5 to 4000 interval. The slow-drive runs matched all 4101 gameplay records and all 978 data requests in that interval. Elapsed refreshes fell from 8077 to 7602, longest hold from 137 to 115 and program reads from 31 to 27. This is diagnostic only. A cache write was unfinished at update 4100, and the final picture gap at that boundary was open. The fast-drive pair matched gameplay but data requests differed, including two half-sector reads replaced by full-sector reads. The strict comparison rejected it. Do not attribute a timing gain to that pair.

### Testing a change on demand

In Ymir, apply `demand_pick.inc` to the private instruction recorder for the unmodified M16 image. At master PC 0x060145d4, the slot selector has read the required size and memory kind. The return address 0x06016992 identifies the demand caller. For group 14 only, change the kind in r6 to 1 with `DEMAND57=on`. Leave the group number, size, original table, asynchronous picker and all other registers alone. Leave the setting off for a control. This measures the placement decision with zero guest cost for the extra condition. It is a different test from changing the group table for the entire game.

Use the same stage 3 lineup and standard cartridge setting as above. Compare with `compare.py --placement` on the Ymir slow model. Use 4100 updates at origin 17100 and 4000 elsewhere. All timing windows run from step 5 to 4000. For picture changes per thousand refreshes, divide the length of `compare.picture_changes` by the elapsed refreshes and multiply by 1000.

| Origin | First demand | Program reads | Data reads | Elapsed | From step 600 | Time in long holds | Longest hold | Picture changes per 1000 | Late effects | Missing starts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 35000 | 517 | 49 to 39 | 220 to 204 | 10615 to 9916 | 9429 to 8730 | 4468 to 3818 | 228 to 177 | 129.2 to 138.1 | 53 to 56 | 1 to 1 |
| 8240 | 988 | 31 to 27 | 117 to 94 | 8077 to 7637 | 7167 to 6727 | 1975 to 1863 | 137 to 137 | 149.9 to 157.9 | 37 to 39 | 1 to 1 |
| 17100 | 2256 | 46 to 43 | 110 to 108 | 8284 to 7903 | 7430 to 7049 | 2311 to 2251 | 133 to 124 | 149.7 to 153.4 | 48 to 48 | 3 to 1 |

The selector changed once per input. Initial RAM, prior step records, prior drive commands, fighter hashes and data request order matched. Each trial loaded group 14 into a 16384-byte slot instead of a 42992-byte slot. At origin 35000 the 2663 to 2674 interval took 300 refreshes, with one low RAM replacement and four program reads in total. Its longest overlapping picture hold fell from 228 to 95. The worst remaining hold was at 2626. The final thousand updates still took 1891 refreshes against 1805 in the original. Counts of displayed picture changes over the whole window fell slightly on all three inputs despite the higher rates.

Keep this experimental. Track order matched and the underrun counter did not increase. Clip 612 regained two starts at origin 17100. At origin 35000 clips 18 and 611 traded request order, and summed lateness rose from 803 to 910. The first request for clip 125 at update 543 waited 48 game ticks instead of seven. Its five-sector read at SND06 sector 13 started at field 8400 instead of 8332. In the trial, music sector 63, two game data reads and a different sound read all moved ahead of it. This identifies a scheduling difference. It does not prove that delaying music would be safe. No listening, pixel comparison or physical Saturn test was performed.

With the switch off at origin 35000, all 4001 step records, all drive commands and all original recorder streams matched. At origin 8240 the trial made no saved-program stores. The optional store log was absent. Both the binary cache log and the text lookup log confirmed zero stores and 46 paired lookups.

### Does preserving the order of sound requests help?

In `mvc_audio.c`, `request` publishes a clip to the first vacant position in an eight-entry queue. The synchronous `step_demand` scans from the front unless a partial read takes precedence. When a low position opens, a new request can pass an older request in a higher position.

For a private Ymir comparison with the demand-only selector above, insert `order_probe.inc` beside `demand_pick.inc`. Keep `DEMAND57=on`. Use `ORDER58=on` for the trial and leave it unset for the control. At the write in the master's request path the probe substitutes a vacant index after the last occupied position when the original choice would overtake a request. If the last position is occupied, keep the original choice. Existing queue entries, cancellation, partial reads, music priority and refill thresholds are unchanged. This tests the choice without charging guest cycles for the extra scan.

Run `python effect_queue.py DIR/order58.tsv`, adding `--control` when the switch is off. The log contains field, recorder step, clip, original index, eight observed queue entries and final index. The report lists alternative placements under either setting. Check which clip was read using the drive log, then compare `voices.tsv` checks and key-on commands.

At origin 35000, clip 125 waited in position 1 behind clip 438. After 438 finished, two data reads ran while 125 waited. Clip 338 took the empty position 0 at field 8376. The trial instead put it in position 2 and the next clip in position 3. The read for 125 began at field 8378 instead of 8400. Its delay fell from 48 to 26 ticks, while 338 went from 13 to 37 and 553 from 43 to 44. Total lateness rose from 910 to 917 and the number of late starts stayed at 56. Elapsed refreshes went from 9916 to 9908 and the worst picture gap from 177 to 152, but total time in long gaps rose from 3818 to 3877.

At origin 17100, moving 279 behind 178 cut the latter's delay from 22 to 11 ticks but raised the former's from 6 to 17. Across that fight the sum fell from 789 to 776, with 47 late starts instead of 48. The lowest recorded music lead fell from 11767 to 9198 samples. The longest hold stayed at 124. At origin 8240 none of the 37 insertions needed a different index and the original records matched exactly.

Both changed inputs retained the same missing starts and had no new music underruns. Neither trial can remove the initial wait for the drive. In the 35000 case, the music read began at field 8314 with an empty sampled request queue, and the next field showed clip 438 waiting. The queue change cannot prevent that read. Leave this experiment out of the build.

### Where program saves and game data overlap

Run `python program_overlap.py DIR` on a fixed-pool M16 trace with step.tsv, ranks.bin, branches.tsv, rk.bin and rkpg.bin. The tool uses the data lookup's failed checksum counter and compares the recorded sums in sector order. For a request spanning more than one sector it identifies the particular failing sector. It then finds the last actual write of that cache entry and checks for program saves covering its byte range before the lookup. Program saves are counted only when the requested program reaches the front of the saved-program list. The final program page is clipped to the bytes written. Same-field boundaries are excluded.

These are overlapping writes, not proof that the reported program was the sole writer. A sector can overlap several saves and still contributes just one match. No overlap means the trace did not establish one. Misses where the tag was absent or the page was currently claimed are separate.

| Stage 3 origin | Public checksum failures | With intervening save | Demand-only probe failures | With intervening save |
| --- | ---: | ---: | ---: | ---: |
| 35000 | 27 | 25 | 6 | 6 |
| 8240 | 15 | 10 | 0 | 0 |
| 17100 | 15 | 12 | 5 | 3 |

At 35000 the public trace had eleven successful saves and the probe had one. Group 18 overlapped all six remaining failures in the probe. The change to program placement also changed data-cache behavior, even though it left the data lookup code alone.

### Running the placement rule on the SH-2

Run `python test_demand_slot.py COMPILER_ROOT` with the SH-2 tools. The test executes the wrapper against a stub of the existing picker for 240 group IDs, eight possible cartridge slot returns and a failed search. Use `cache_trial.experiment` with `demand_slot` on a clean M16 link. This trial shares the same 148 bytes of padding as the asynchronous filter below. Use it on its own.

The private test redirects the single synchronous picker pointer at 0x06016ad4. The 60-byte wrapper at 0x06026b84 delegates every group except 14. For 14 it sets up the stock picker's stack, 753 size units and cartridge kind, then resumes at 0x060145d4. A failed search goes through the original low RAM selector. This preserves the original checks on active slots and leaves the asynchronous caller at 0x06016d40 unchanged. The SHA-256 of the assembled text is `5f8984c539118b23b19c04eb56e17fecc3a0c25cbae6f217c96aa61d696b30cb`. Recompute startup checks and verify the data blocks and report regions separately. Disable both emulator interventions.

### Compiled trial results

Reject this version. None of the four Ymir comparisons passed the complete checks. These are diagnostic readings from the public and trial traces with standard cartridge timings. The timing window is updates 5 to 4000 on both sides. A long hold lasts at least 30 refreshes.

| Origin and model | Elapsed refreshes | Refreshes in long holds | Longest hold | Data misses | Checksum failures | Late effects |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 35000 slow | 10615 → 9824 | 4468 → 3870 | 228 → 172 | 220 → 204 | 27 → 6 | 53 → 56 |
| 8240 slow | 8077 → 7633 | 1975 → 1935 | 137 → 137 | 117 → 94 | 15 → 0 | 37 → 38 |
| 17100 slow | 8284 → 7904 | 2311 → 2460 | 133 → 152 | 110 → 108 | 15 → 5 | 48 → 48 |
| 8240 fast | 5743 → 5713 | 0 → 0 | 21 → 21 | 111 → 99 | 13 → 0 | 35 → 33 |

At 35000 the interval from update 2663 to 2674 had one low RAM replacement and one program read, down from 28 replacements and six reads. But the first music start counter advance moved from 706 to 729 refreshes after update 5 (update 431 to 481). Both precede the first group 14 demand at update 517. Total effect lateness rose from 803 to 971 ticks. At 17100 the longest hold grew despite fewer misses. A lower miss count alone cannot qualify this change.

All four pairs agreed on the gameplay columns in `compare.py` through their common updates. All three slow trials differed in initial RAM at offsets 0x23ff through 0x2401. They matched the ordered data requests. The 8240 slow recorder also emitted an extra update 4001 in the same refresh as 4000. It failed the length check. For diagnosis only, run `compare.measure` on the full recording with its actual final index. The fast pair differed in ten initial bytes and had 988 versus 987 data requests. Keep the complete checks in place. Any further placement test needs a control that pays the same instruction cost before the first relevant demand and preserves the public startup and music timing.

## Full program slots

Run `python test_full_slots.py COMPILER_ROOT` with the SH-2 toolchain. This independent experiment checks the assembled `full_slots.s` against all 4096 patterns of vacant slots for four group IDs. The asynchronous selector can only preload into an empty slot in the fixed M16 build. For group 10 the intro code can choose an occupied slot, so the filter always calls the original selector. The normal demand path is unchanged. This assumes no eviction preload, region allocation or other special admission rules.

Use `cache_trial.experiment` with `full_slots` on an unmodified runtime. The 40-byte filter at 0x06026b84 shares space with other experiments. Verify 148 bytes of unused padding there, the twelve 16-bit slot IDs at 0x06019b04 and the sole caller at 0x06016d40 of the pointer at 0x06016e5c to 0x060227b4. Host checks cover return values, delegation and bounds.

The stage 3 experiment rejected 623 requests for group 13 and 43 for group 14 before the measurement window. Repeated attempts to preload a group are not separate disc reads. At controller origins 35000 and 30200, with both the original placement and the group 14 change above, the initial RAM differed by 85 bytes from the corresponding unfiltered control. The fighter hash already differed at step zero. Exclude all four speed comparisons.

## Data reads during music playback

Apply `three_matchups.patch` and then `loop_read.patch` in a disposable copy of the maker tree. Use `git -c core.autocrlf=false apply` with LF inputs. The final block list should have SHA-256 `fdf9cc81f34c16c5081e1b11a943aae8d1cc5d2df7090f8db4150b6205941101`. Rebuild and verify all 1,333 blocks. The second patch changes just one neighbour of sector 1392 from 2685 to 2589. The packed block uses 7,916 bytes. The requested sector, payload contents and music settings stay unchanged.

In a private Ymir slow-drive comparison, keep the same program fallback, standard cartridge timing, stage 3, team order 18/38/36/40, helpers 16/56, controller origin 30200 and 4,000 updates. Check initial RAM, all 4,001 step records, the order of program and data requests, tile placements and sound starts. The timing window starts at update 5. From the combined layout to the single-neighbour change, the load at update 3346 became a hit. Music refill delivery moved from field 12617 to 12603. Recorded underruns fell from one to zero and minimum sample lead went from -3090 to +1006. All previous effect starts survived. Elapsed refreshes fell from 6216 to 6198 and the longest closed hold remained 142.

This result covers one input history. Public M16 already had zero underruns on this route. All three runs still had three missing effect starts. The total time in closed holds of at least 30 refreshes rose from 1400 to 1404 against the combined layout. Other inputs showed worse peak freezes with the combined layout. Test them separately before adopting any change. No Saturn timing or listening result is implied.

A separate experiment replaced the whole row with `1392 2784 741 469 2589 1068 700`. At controller origin 35000 the longest hold dropped from 297 to 246 refreshes against the combined layout, still above the public build's 228. The same fight took 10623 refreshes against 10538 combined and 10615 public. At origin 23000 it took 6791 against 6797 combined and 6877 public. Leave the wider change out.

## Graphics directory cache

`mx_index.h` is a single-reader host experiment. The caller must reset the cache at initialization, on removal, remount and I/O failure. Use a unique nonzero generation for each mounted image or leave reuse disabled. Open the file normally before lookup to preserve audio arbitration. On a miss use the ordinary header read and only remember a complete validated MX79 directory. Preserve all normal seek, entry and payload checks. Discard a failed cache lookup and use the original path.

Compile `test_mx_index.c` with assertions enabled. The default test uses a generated directory. The optional `--header` mode reads exactly one 2048-byte sector from standard input to check an existing M16 directory. Empty entries remain unavailable. The array and generation occupy 212 bytes on the tested 32-bit integer layout. Runtime integration still needs verified storage, media invalidation and paired gameplay measurements.

The M16 directory has 52 entries, including five empty ones. In the four slow-drive runs above, three or four header reads during the fight occupied 32 to 44 refreshes. These are observed read durations. Cache hits could change the ordering and cost of later reads.

## Effect timing

Run `python effect_delays.py BASELINE TRIAL --last 4000` in this directory with the same paired recordings as `compare.py`. Use the full voice recorder including the pointer and resolved address. The comparison requires matching gameplay and clip request order. It pairs repeated clips by occurrence and lists missing or restored starts separately.

For effects that started in both runs, positive deltas mean a longer wait in the trial. Each change splits the difference in the game's delay counter at the first recorded check of the sample address. A zero address means the sample was unavailable at that check. The check and start fields locate overlapping disc work in the trace. Overlap alone cannot prove which operation caused the wait. A key-on event confirms a playback command. Listening still needs a separate check.

## Tile lookup experiment

Run `python tile_index.py CAPTURE --last 4000` from this directory with the original 8,192-head recorder's `step.tsv` and `slots.bin`. Use 3600 for the shorter route. The replay warms both indexes from startup, counts from update 5 up to the last update (capped at 4000), and preserves every recorded upload and replacement.

Halving the index would leave 8 KiB available in high work RAM. Both variants have 3,584 texture slots. `added_find_calls` counts original inline hits displaced from the front of a merged chain. Each such lookup checks the head and starts the search again. Probe totals include recorded inline hits and searches inside the lookup routine, including prefetch. They exclude memo hits and failed caller checks before ordinary searches. Unlink totals count entries inspected during replacement. These counts cannot predict frame times on their own.

`tile_index.trial(sections, symbols)` returns the offset within the original low RAM section and the old and new bytes for the initialization count. Apply only to a separate benchmark copy and recompute startup checks. Keep the unused upper half reserved to isolate lookup cost. Verify 4,096 heads at initialization, compare matched gameplay and sound on both drive models, and check tile placements before considering any reuse of that memory.

## Program and data cache

These SH-2 experiments study the competition between cached program sections and data reads. When a data allocation fails repeatedly, the game can give up a saved program section. If the next move needs it again, another disc read can stall the fight.

* **epoch** restarts the count on the next failed placement after a successful program save or reuse. This affects the allocation failure path throughout a fight.
* **save** clears the failed placement count only when a program save succeeds and four or more failures have already accumulated. It preserves the reuse stamp and leaves ordinary data allocations alone.
* **admit** lets a first read reach the existing program save path during a fight if its destination starts in low RAM, it fits in five 4 KiB pages, the saved program table is empty and a contiguous run is available. It leaves the original slot check, relocation, pinning and repeat-read policy intact. Space for a program copy can still displace cached data.
* **probe** performs the same first-read checks and skips the extra save. Compare the original, **probe** and **admit** separately. Check for timing differences before the first save. Track which later reads replace a saved read, how long the screen holds each picture and whether every requested sound starts.
* **guard** checks the selected program section just before eviction. If the copy is in low RAM and its last use was at most two program lookups ago, it defers eviction for up to eight failed placements in that period of pressure. A change of reuse stamp resets the counter as usual.
* **cost** runs the same address and age checks but always evicts. Compare it with the original first, then compare **guard** with **cost** on the same inputs. Both variants assemble from `turn.s` and differ by one immediate operand.
* **bands** changes where the data cache first looks for space. After the 67 arena pages, it tries the second group of 32 pool pages before the first. This leaves the highest pages available for program copies longer when the pool has spare space. The original checks for ownership, contiguous free space and integrity still apply. Pools with fewer than 64 pages keep their original order.
* **linear** uses the same instructions as **bands** with the original page order. Compare both with the original to separate search overhead from changes in which data survives. Both use the last 20 bytes reserved for the support section.
* **span** changes eviction only after the normal search fails. It temporarily sets bit 15 in eligible unit addresses to hide entries from the page search. Once the destination is known it restores those addresses and discards only entries that overlap the new allocation. It still drops tags that fail the ownership check. A full directory may have already given up a tag before this search.
* **discard** uses the same search and removes every candidate it tried. This controls for the cost of the extra pass. Compare each variant with the original and with each other. Both rely on the single writer and the original address range below 0x8000. Neither adds an allocation or changes the ordinary hit path.
* **tail** stores one 256-byte unit for a raw third sector when the source is the third bounce buffer sector, the sector number matches and all bytes after the 64-byte lookahead are zero. The new 0x8 tag prefix identifies these entries in RAM. Ordinary raw entries use 0xf. On a hit the original code checks ownership and the checksum of the stored unit. The helper copies that unit and clears the remaining 1,792 bytes before serving the caller. Packed blocks and disc reads stay unchanged.
* **scan** performs the same checks as **tail** and always stores full raw sectors. Compare both with the unmodified build to separate the cost of checking the padding from the effect of smaller entries.

Run `python -B tools/bench/m16_cache/test_admit.py COMPILER` with the M16 compiler root. The host test executes both assembled decisions against synthetic directory entries, sizes, destinations and modes. It simulates the page search and slot function and checks their arguments and the return path. Verify actual saved bytes and reuse separately in the recorder.

Run `python -B tools/bench/m16_cache/test_tail.py COMPILER` with the M16 compiler root. The host test executes both assembled helpers on synthetic sectors. It checks all 3,840 keys, damaged padding, all-zero lookahead, full and partial reads and the exact source bounds. Ownership and checksum checks are simulated at the call boundary. Use the instrumented recorder to verify actual delivered bytes.

Run `python -B tools/bench/m16_cache/test_span.py COMPILER` with the M16 compiler root. This executes the assembled search and restoration instructions on synthetic directories, simulates the original ownership and page checks at the call boundaries and compares the result with an independent interval search. It checks the chosen address, every final directory entry and the removal counter. These tests do not measure gameplay.

The same command checks the 1,002 full-directory layouts in the [M16 memory report](../../../docs/notes/mvcsaturn-m16-memory-cache.md). The original insertion path releases one tag before entering either experiment. The test includes that tag in the loss count. With the report's seed, **discard** loses 13 entries at the median and 24 at the 95th percentile. **Span** loses three at both percentiles. Two entries suffice for the payload. The third loss occurs when the directory tag released before the search belongs to a different span. A version that also defers directory replacement would need to test tag exhaustion and failed searches separately.

## Check the source

Run `python -B tools/bench/m16_cache/cache_trial.py PATH_TO_COMPILER` on Windows with the same compiler root as the M16 maker. This assembles and checks all variants in a temporary directory. It requires no game data.

Run `python -B tools/bench/m16_cache/test_bands.py PATH_TO_COMPILER` to exercise the assembled page selection instructions, including branch delay slots. The test checks every cursor position and two end positions for pool sizes 0 through 704. It stops at the unchanged address scaling or failure path. It does not simulate page ownership or measure timing.

For a local benchmark, `cache_trial.experiment(sections, symbols, name, compiler)` takes the original section map and symbol address dictionary from the M16 linker. It returns a separate section map for one experiment. The code checks the original layout, assembled bytes and relevant symbol addresses. The variants are mutually exclusive. The assembler fill between routines has no meaning in the linked program and must never replace existing code.

Compare identical inputs, fighter state and read requests before comparing elapsed refreshes. Check the longest holds, their count, sound starts, late sounds, graphics and the fight report separately. Emulator results do not establish physical Saturn performance.

## Reclaimable preload pages

`preload.c` contains the independent reader experiment. Its directory and packed slices share a 35-page budget. A caller must verify the complete immutable block, serialize lookups with changes of ownership and revoke each page before reusing it. A lost directory invalidates the entire block. A partial answer is scratch data. On failure, discard it and use the ordinary reader. The runtime still needs its own ownership and integrity checks.

Run the host test in a temporary directory using a C compiler. For example, in a Visual Studio developer prompt, run `cl /W4 /WX /O2 PATH_TO_TEST_PRELOAD_C` and then `test_preload.exe`. The test constructs its input in memory. It checks slice bounds, compressed references, multi-sector reads, damaged data and page reuse. It does not require a disc or measure gameplay speed.

## One fallback copy in the unused ends of program slots

This experiment uses the fixed Trial 4 slot layout. The slave runs the ordinary lookup and save first. When a program save runs out of pool space during a fight, `slot_copy.s` can send it to `slot_copy.h`. The helper leaves the destination out, checks each other slot's identity and size, and uses only the space after the resident program's declared requirement. It saves one group. On reuse the helper checks the slot identities again, checks the combined sum of the fragments and calls the existing relocation routine. A failed restore can leave partial bytes in the destination. The ordinary loader must finish a successful read before the group can run.

For a host check, run `cl /W4 /WX /O2 /std:c11 PATH_TO_TEST_SLOT_COPY_C` and `test_slot_copy.exe` from a temporary directory in an **x86** Visual Studio tools prompt. It uses generated bytes and a simulated relocation result. It checks the three fragment boundaries, repeated reads, changed owners, wrong mode, insufficient room, damaged fragments and failed relocation.

The benchmark reuses a local auxiliary link. The header contains the helper source for that link. Include it in the art translation unit after `keep_copy` and `ovl_fix`, retain `shadow` in `.shadow` at 0x0245ddc0, and keep `.shdata` in the auxiliary `.tele`. The helper's external references must still point to the original Trial 4 functions and data. Assemble `slot_copy.s` big endian for SH-2, link its text at 0x0600f150 with entry `save_spare`, and retain the complete text including the alignment gaps.

Pass the original cartridge bytes, assembled text, auxiliary link section map and symbol addresses to `slot_trial.experiment`. This returns a separate cartridge image in memory. It relocates the two slot table references, verifies the helper and inserts only the helper, dispatch and no-room branch. Keep the original runtime and low RAM images. Recompute the maker startup checks and verify the disc layout before testing.

Compare the original against the fallback, then repeat with `lead829.patch` on both sides. Verify the same prefix up to the first failed save, including the loader, effects and fighter state. Check the resident slot identities, saved lengths, combined sum and restored bytes. Count actual `OVL.BIN` transfers in the loader trace. The primary lookup still reports a miss when the fallback supplies the bytes. Check the whole fight, sound timing, artwork and the performance report before drawing conclusions from the shorter interval.

### First read into an empty spare slot

Use the cartridge returned by `slot_trial.experiment` as the `slot_cart` keyword argument to `cache_trial.experiment`. Both variants require the original link sections and that exact cartridge. Keep the fallback-only build as a separate baseline.

* **scanfirst** runs the checks after the loader has verified and relocated the group. It leaves the spare space alone.
* **savefirst** tries the existing slot helper for first encounters in fight mode when the cache is enabled, the destination starts in low RAM, the size is at most 20 KiB and there is no saved group. The helper checks fixed slot addresses and donor space. Only a successful save of the requested group enables the lookup. A later ordinary save that runs out of pool space can replace this copy.

Run `python -B tools/bench/m16_cache/test_admit.py COMPILER` to check both assembled decisions. The synthetic helper returns no saved group, the requested group or a different group. Use `test_slot_copy.c` for the separate storage checks. Compare the two new variants with identical data layouts. Check their startup timing against the fallback-only build, and compare the full request sequence before attributing a change to the save. A later request at a different destination cannot use this copy.

## Single block experiment

Use `python -B tools/bench/m16_cache/clusters.py DIR1 DIR2 DIR3 --minimum 2` to find pairs of packed reads that missed during the same game update in multiple recordings. Supply different input recordings for one matchup. Each directory needs the original M16 recorder's `step.tsv` and `ranks.bin`. Use `--last 4100` if all recordings have that extension.

The search counts an ordered pair at most once per update and one vote per recording. It includes single-sector requests between steps 5 and 4000. The neighbour lists flag sectors that were inserted by a block and then served on a cache hit before another insertion of the same sector. A refresh without a new copy keeps the initial attribution. The results identify candidates and possible displacement costs. They do not predict timing or prove that all sectors fit. Run `python -B tools/bench/m16_cache/test_clusters.py` for synthetic checks.

`cluster.patch` is an independent input to the original M16 maker. It changes the neighbours of sector 147 in the block list. Six different input recordings for one matchup requested 2055 during the same displayed hold as 147. The test groups those sectors with 2629, 2061 and 2632. Removing the previous neighbours can cost hits elsewhere in a fight.

Use `git apply --check tools/bench/m16_cache/cluster.patch` at the repository root to check compatibility. Apply only in a separate test checkout with the original executable and packing process. Compare the complete fight with the original, including later requests for 16, 2062 and 2044.

## Compare two emulator runs

Use `python -B tools/bench/m16_cache/compare.py BASELINE TRIAL` with two unpacked M16 diagnostic directories. Both must come from the same scenario and drive model. This is an offline tool for the instrumented Ymir recorder. The on-disc fight report does not generate these files.

Each directory supplies `step.tsv`, `visible.bin`, `ranks.bin`, `keep.tsv` and `voices.tsv`. The reader expects steps 0 through 4000. For the shorter A recordings use `--last 3600`. For two extended runs use `--last 4100`. Both directories must contain every step through the selected endpoint and no more. The reader verifies all steps and the complete ordered data and program requests, including any extension. A change in pad input, combat columns or fighter hashes stops the comparison.

Elapsed time covers steps 5 to 4000 in refreshes, ending at 3600 for the shorter A recordings. The second time window starts at step 600. The tool counts closed intervals of at least 30 refreshes between changes of the displayed picture. Cache misses and sound events use the first window, excluding its end. Whole-memory hashes can differ even when the fighter hashes match. A successful comparison does not certify identical graphics or audio.

When the sequence of requested clips matches, `lost_starts` and `restored_starts` list the clip number and one-based occurrence of each request that played in just one run. These lists expose a dropped sound even when another start kept the total unchanged. Both are null if request order differs.

Late sounds started more than one tick after their due time. `same_clip_order` compares the order of requests and `same_sound_schedule` includes their original timing. `same_start_order` compares recorded playback starts by clip and occurrence, counting each queued request once even if retried. `different_start_positions` counts mismatched positions in that sequence. It is null if the sets of started requests differ. A delayed clip can shift several positions.

For each cache, `misses_after_request` counts misses on a key requested before, including earlier hits. The subset `misses_after_miss` counts keys that already missed at least once. Both include warm-up in the history. A data key is the exact starting sector, offset and length. A program key is the section number. Overlapping ranges can have different keys. These are cache outcomes, not counts of physical disc commands.

The change counts compare outcomes at the same request index. The first changed hit or miss uses a zero-based index in the full stream. Requests inside only one timing window count as `window_shifts` and do not contribute to hits gained or lost.

Run `python -B tools/bench/m16_cache/test_compare.py` for synthetic regression tests.

## Time spent preparing and displaying pictures

Run `python -B tools/bench/m16_cache/draw_profile.py DIR --last 4100` for a full extended HOT31 Ymir capture. Omit the last option for a recording ending at step 4000. Run `python -B tools/bench/m16_cache/test_draw_profile.py` for synthetic checks.

The profiler uses steps 5 through 4000. It matches handoff, VDP1 start, worker completion and display by serial in `picture.bin`. It skips incomplete jobs and both displays when two arrive in one sample. The durations count elapsed refresh intervals. They can include drive stalls and overlap other jobs. Adding them will double count some intervals.

The recorder uses the trial 4 address map. On each slave instruction callback in the half-open range `[0x06023edc, 0x060260a0)`, subtract the base and increment the counters at offset divided by 256 and offset divided by 2, rounding down. Write `draw31.bin` as little-endian unsigned 32-bit integers in binary mode. Each refresh writes its one-based number followed by all 34 coarse counts, then clears them. Every 128th refresh also writes and clears all 4322 instruction counts. The profiler verifies each refresh against `scope.bin` and reconciles every full batch with its coarse counts. Detailed rankings use only whole batches within the window.

Callbacks measure how often code ran. Instruction counts alone cannot establish CPU time or a physical Saturn speed gain. Compare an instrumented recording against its uninstrumented reference before interpreting differences.

## Can an earlier disc read carry data for the next burst?

Run `python -B tools/bench/m16_cache/lookahead.py DIR1 DIR2 ...` with distinct baseline recordings. Each directory needs `step.tsv` and `ranks.bin`. The tool accepts 3,600, 4,000 and 4,100 updates and stops counting candidates at 4,000 or the earlier endpoint. Use `--last 4000` to enforce a common length.

By default the search looks up to 120 updates ahead from the preceding packed read. It requires at least three first requests that missed and led to packed reads within four updates, in the same order in two recordings. Adjust those thresholds with `--lead`, `--count`, `--width` and `--minimum`. Earlier requests include warm-up, hits and multi-sector reads. An input number in `matches` is the zero-based position of its directory on the command line.

* `exposures` counts **all** recorded reads of the source block, including other matchups and warm-up.
* `always_refreshed` lists neighbours that already had a copy and moved to the front without a write at every exposure. `retain` lists the other neighbours in disc order.
* Removing a refresh can still cause an earlier eviction. Check the maker's encoded size and rounded final allocation, then replay the whole fight on both drive models. The search cannot predict whether the data will survive or whether a saved read will move a delay elsewhere.

Before removing neighbours, run `python -B tools/bench/m16_cache/lookahead.py DIR1 DIR2 --source 870` with the source sector of interest. For each recording in input order, each read of that packed row lists the next request covering each neighbour or the next time a different packed row offers it, whichever comes first. This includes hits, requests spanning sectors and warm-up. A repeat of the same row cannot replenish a removed neighbour. A null result means neither event was recorded. An offer can fail to install or merely refresh the current copy. Test the changed layout in a matched replay.

Run `python -B tools/bench/m16_cache/test_lookahead.py` for the synthetic checks.

For a reproducible experiment, use the original Trial 4 program and change only the line starting with 816 in a test copy of `maker/data/lists/romd_blocks.txt`. Leave every other line and the program map unchanged. Each row below is a separate run. The last column gives the end of the rounded cache copy in bytes from the start of the 8,192-byte block.

| Trial | Sector list in disc order | End |
| --- | --- | ---: |
| Six early sectors | `816 2062 1365 1393 1071 2583 870 2640` | 8,176 |
| Five early sectors | `816 2062 1393 1071 2583 870 2640` | 7,100 |

Check both reads of the block in the B recording. Compare the original, six and five separately through step 4,000. Inspect the first requests after step 620, including those for 1066 and 2119. Skipping a subsequent read can remove the only early copy of another sector. Check sound starts around steps 728 to 756 even if every requested clip played.

### Sharing a read across matchups

`pair870.patch` changes row 247 at relative sector 4828 to `870 16 2119 741 469 1155 2640`. The packed block uses 7,988 bytes and its last rounded copy ends at 8,068 bytes. Run the source audit above on the original recordings for A, B and T. Inspect the first demands for 2119, 741 and 469 before removing any of them. Check later requests for 702 and 2683 even if the audit finds an earlier offer.

Use a separate maker copy. Check the patch with `git apply --check tools/bench/m16_cache/pair870.patch`. Compare the original against the single patch. For a second pair, start both from `lead829.patch` and add `pair870.patch` only to the trial. Verify the same prefix through the read at step 1250 in A. Check for a hit on 1155 at 1261, then check whether skipping its read costs any hits on 16, 400, 564 or 63. In B inspect 2640 on the same update as 870 and 1155 about 35 updates later. Compare the full fight in each pair.

### Repeated bursts

Use `lookahead.py AM AS BM BS TM TS --recurring` with the original diagnostic directories. This mode includes repeat misses, groups targets regardless of request order, and counts each sector once per burst. It excludes the source and its current neighbours. Each voting recording must contain the same group after the same source at least twice. The refresh check still covers every source read in all supplied recordings.

For matchup A, inspect the reads of 829 at steps 626, 1789 and 2650. The same five sectors miss six or seven updates later, in different orders. Four fit alongside 829 and the two neighbours 1177 and 831. Test each row separately against the original using `compare.py BASELINE TRIAL --last 3600`. Check later requests for 1206, 529 and 829 as well as the three bursts.

| Sector left for the later read | Disc order | Packed bytes | Rounded end |
| --- | --- | ---: | ---: |
| 1596 | `829 1177 831 2790 711 2074 2547` | 7428 | 7472 |
| 2074 | `829 1177 831 1596 2790 711 2547` | 7568 | 7612 |

`lead829.patch` selects the first row in a test copy of the Trial 4 maker. From that copy's repository root use `git apply --check tools/bench/m16_cache/lead829.patch` before applying it. The resulting list has SHA-256 `90cb10003d30c3279d391cdbc223e070237296db05a85f73661df187eb200ae4`. Only the 8192-byte block at sector 4716 of ROMD should change. The timing comparison requires identical inputs through the first delivery of that block.

### Comparing packed layouts

Use separate test copies of the maker list. All three comparisons keep the same fallback for failed program saves on both sides. Check each patch with `git apply --check` from the repository root, then apply it in the test copy. Use `git -c core.autocrlf=false apply` to reproduce the LF hashes below. Run the maker's index and decoded data checks. Each layout retains the primary key of every block.

| Patch | Starting list | List SHA-256 after application |
| --- | --- | --- |
| `three_matchups.patch` | Original Trial 4 | `3c11dd870c9e195fa6e4266ab7645b5856e12af46e458b3adea817d6ac4b6ec9` |
| `burst2491.patch` | Trial 4 with `lead829.patch` | `0e40bf27bee063ab87a84ca916cbe01d27133330345998e7818862e92c2612d6` |
| `ahead2491.patch` | Trial 4 with `lead829.patch` | `19d2a8a5bea317f002b2274fe4aab3e584ad20340ce8c0e80e30331630237ca7` |

The first patch combines ten blocks. Compare its observed ROMD reads with each recording's isolated layout. In A check sector 4716. In B check 5616 and 6016. In stage 3 check 3904, 3996, 4064, 5592, 8240, 8252 and 8568. The groups covered separate reads in the retained fights. Other inputs may use more than one group. Replay each full fight before attributing any timing change to the combination.

The last two patches are alternatives for the block at ROMD sector 8180. Use the layout with `lead829.patch` alone as the control. Verify the common prefix through the delivery of 2491. Both versions bring in 2595, 2493 and 2596 during that read. Check the cost of removing 400 and 564 at update 1296. The second alternative also replaces the refresh of 1353 with 1591 and 1590. Check 1353 at 1266 and those two later reads at 1405 and 1406. Check the full run for displaced data, program restores and missing or delayed effects.

## Which packed reads finished during a freeze?

Run `python -B tools/bench/m16_cache/holds.py DIR --last 3600 --limit 10` on an M16 capture containing `step.tsv`, `visible.bin`, `ranks.bin` and `ldchk.tsv`. Use the recorded last update, either 3600, 4000 or 4100. The 4100 run is scored through 4000. The report orders closed gaps between changes in the shown picture counter, starting at update 5. A transfer belongs to a gap if it completed after the earlier presentation and by the later one.

The tag state describes the requested sector at the lookup that led to the packed read.

* `unseen` means the recorded cache never held this tag through the lookup. The recording starts in the fight and cannot rule out earlier use during loading.
* `removed` means the tag was present in an earlier snapshot and has since disappeared. Its old storage may already be occupied.
* `present` means the lookup missed despite the tag. Check ownership and the data checksum.

`repeat` separately tracks earlier requests covering that sector, including multi-sector requests. An earlier preload can leave a tag for a sector that has never been requested. The output excludes raw reads, program loads and audio. A completion during a gap does not measure how many fields a different layout would save.

## Which displaced sectors were requested again?

Run `python -B tools/bench/m16_cache/evictions.py DIR` on a Trial 4 diagnostic directory with `step.tsv`, `ranks.bin`, `rk.bin` and `rkpg.bin`. Supply `--last 3600` for the shorter A recording or `--last 4100` for an extended run. The window starts at step 5 and ends before step 4000 or the earlier final step. Synthetic checks run with `python -B tools/bench/m16_cache/test_evictions.py`.

The audit counts successful writes separately for requested packed sectors, speculative neighbours and raw sectors. The 2 KiB subset includes all eight-unit allocations. The median excludes writes that removed no entries. A removed tag can already have stale data. The counter `owned_checks` counts successful ownership checks in the eviction loop, which does not check for saved program copies or validate the bytes.

The `raw_tails` section tracks raw third sectors written from the bounce buffer. It reports removals at these writes, how often all 160 tags were occupied before a write, and subsequent requests and hits while at least one of those tags was present. `peak_bytes_omitted` counts 1,792 bytes per simultaneously tagged short entry, including survivors from warm-up. It measures the difference in tagged payload size. Fragmentation, stale tags and program ownership can all limit usable space.

* `outside` counts removals outside the final write span. `extra` also allows for one compulsory replacement if the directory was full and no overwritten entry could supply the tag.
* `asked_again` counts displaced outside keys touched before reinsertion. A multi-sector miss counts once in `distinct_later_misses`. Source groups may share a miss.
* `no_recorded_conflict` keeps only single-sector misses with room for one more tag and no intervening recorded sector write over that span. Each possibility is tested independently.
* `clear_samples` also requires a recorded installation and at least one ownership sample between installation and the miss. Any observed program copy, pool owner or arena claim on that space rejects the candidate. `candidates` gives the writer and the later miss in game steps and refreshes.

The observations are intermittent. A surviving candidate still needs byte verification and a matched run to establish whether changing the allocator saves a read or shortens a hold.

### A large eviction with 105 directory slots free

Run `python evictions.py DIR` on the passive stage 0 recording of 18/36/38/2 at origin 39600. The nonfull_outside section selects writes that removed records outside their destination while fewer than 160 directory entries were occupied. The worst example includes the old positions and next requests for those displaced sectors. Positions are half-open spans in units of 256 bytes. Program and owner samples cover the write through the later request. The stricter clear_samples test above also covers the time since installation.

At update 3680, field 16848, a packed write of sector 2046 took units 13305 through 13311. There were only 55 directory entries. The write removed 13, including 12 outside those units. Of these 12, only sector 1387 was requested again before reinsertion or the end of the window. It missed at update 3715, field 17056. Its old span [10407, 10413) was on pool page 650. All 124 intervening ownership samples showed a saved program on that page, even though the ordinary pool owner byte was clear. Retaining the old tag cannot establish a safe hit.

Across this recording, 134 writes with directory space removed 308 entries outside the final spans. These were followed by 59 distinct misses before reinsertion. Of those, 33 passed the single-sector and intervening-write screen, and five passed the available ownership samples. Even those five need byte checks. With the same team and stage on input 3948, the corresponding counts were 80 writes, 114 removals, eight later misses, four without a recorded conflict and one with clear samples.

### When does the full directory test apply?

Check `directory` under `all_writes` and `two_kib` before applying the [memory report](../../../docs/notes/mvcsaturn-m16-memory-cache.md) to a fight. The synthetic test fills all 160 directory slots. In a trace, `peak_before` is the largest occupied count immediately before a successful write. `full_new` counts writes of an absent key with 160 occupied slots.

* `full_no_overlap` means the write used a range with no existing tag over it. One entry had to go to make room in the directory.
* `full_overlap` means the write itself displaced at least one tag. That frees a directory slot. `full_overlap_with_extra` counts writes that also removed a tag outside the range.
* `full_overlap_later_misses` counts distinct later misses involving those outside tags before reinsertion. Other writes or owners can still prevent reuse.

## Two queued sound reads

`sound_pair.c` and `sound_pair.s` test combining adjacent requests on the synchronous Trial 4 sound path. Both requests must already be queued in the same bank. The second clip needs unused space immediately after the first allocation and a free slot. The experiment forbids wrapping, displacing another clip, resuming a partial read or exceeding ten sectors. It rechecks both requests and the match sequence before publishing the second address. A failed seek or short read returns to the ordinary seek. The original reader owns the first completion and both queue entries.

Build `test_sound_pair.c` alone with assertions enabled, for example `cl /O2 /W3 /WX PATH_TO_TEST_SOUND_PAIR_C` in a temporary directory in a Visual Studio developer prompt. Run `test_sound_pair.exe`. The 144 synthetic cases exercise both file orders, cancellation, exact capacity, short reads, primary fallback and publication. This test uses generated bytes.

The assembly adapter requires the exact 24-slot Trial 4 link and synchronous reader. It shares the same high RAM gap as the span and tail experiments. Test each separately. Compile the C file with the original audio flags, `-Os -ffunction-sections`. Resolve the cache, clip table, copy function and statistics symbols from the original link. Link `.entry` first at 0x002ff5b0 followed by the helper text and constants. Link `.start` at 0x06026b84. Verify the pair section is 928 bytes with SHA-256 `3f638d26ffae7f4605bb3aad8ae331471c01c90bd53e8258a83ccfe6b2cd3232` before changing the policy word.

For the private benchmark the loader reads the payload from the final 928 initially zero bytes of `snd_sh`. The installer at audio initialization copies and clears that area before use. The entry at 0x0028eb6c follows the ordinary allocation and file open. The stack words at offsets 12, 16, 20, 24 and 40 must hold request index, disc interface, sample count, file offset and resume count. Recompute and verify all startup checks after preparing each test copy. Compare the five-sector layout above with the adapter disabled, the same adapter with its policy word zero, and policy one. Check the initial fighter state before comparing timings. Verify actual starts as well as sample bytes, especially when the same clip is requested twice.
