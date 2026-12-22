# ARTTIER: what art must be resident, and what could be loaded at known moments

Lane `arttier`, 2026-11-16, branch `lane/arttier-20261116`. Analysis only: no Saturn runtime code, `saturn/rt`, `saturn/gfx`, `tools/build/build.py` or the lifter changed.
Tier labels: HOST (static, from the program ROM and graphics region), MEASURED (MAME 0.289, set `mvscur1`, pad input, headless), MODELLED (arithmetic), ASSUMED (a stated guess), INFERRED.
No console run, no Yaba run. Evidence (logs, pickles, CH files) is in the lane work folder `arttier`, outside git. The owner rule holds: the full arcade game is kept, nothing here cuts a move.

## 1. Verdict

1. **Almost nothing is both big and loadable late.** Every button triggered animation (normals, specials, hypers, taunt, partner call) writes the animation cursor 2 frames after the last button and draws within 3 to 23 frames (MEASURED, 8 fighters). A disc seek is 9 to 24 frames. So no move art can be streamed from the disc on the command. Only art that is used by one time-gated group and by nothing else can leave the resident set.
2. **That art is small.** Tiles used only while a hyper runs (proved, MEASURED over 8 fighters): 0 to 47 KB a fighter; intro only art 0 to 29 KB; win only art 1 to 22 KB (HOST). Worst match: 261 KB of 3,320 KB (7.9 percent). Typical match: 79 KB of 2,240 KB (3.5 percent). Hyper art is mostly the fighter's own poses and specials: of Venom's 153 KB of hyper category tiles only 4 KB are in no other category.
3. **Streaming does not pay for its own window.** Net saving of intro, win and hyper groups with a window: worst match 33 to 47 pages of 1,366 to 1,380; typical match about 0 (window 8 to 24 pages). The CD streaming model (section 5) shows the loads can be on time, but the gain is too small to matter.
4. **Deflate on top of hrd is the bigger lever and still not enough.** Page wise deflate (4 KB pages, level 9) of the hrd data of all 15 CH files is 0.804 (6,575 of 8,180 KB, HOST), 0.776 with 16 KB chunks, 0.761 whole. For the worst match that is 163 pages of the fighter art. Decode cost per 4 KB page, MODELLED 30,000 SH-2 cycles flat (6.3 percent of a 60 Hz frame); the worst measured frame needs 8 page inflates with a 16 page RAM cache (0.5 of a frame on the slave, section 6).
5. **The worst match does not fit.** Baseline 1,366 to 1,380 pages of 1,024. With streaming and page deflate 1,183 pages. The 10 percent spare target is 922 pages (0.9 x 1,024). **Exact shortfall after both levers: 261 pages (1.04 MB).** The typical match: 1,081 to 1,108 baseline, 977 to 993 after both, shortfall 55 to 71 pages (0.2 to 0.3 MB). Section 8 lists what is left.
6. **A correctness finding for the CH files.** Jin's and Captain Commando's hyper art lies outside the 15 observed region boundaries that `char_sets.py` uses: 1,590 Jin tiles at codes 226,960 to 243,698 (mostly 239,666 to 243,698; 82 KB hrd, drawn only in hyper windows) and 870 Captain Commando tiles at 216,792 and 230,282 to 231,260 (42 KB). `CH12.BIN` and `CH10.BIN` do not hold them, so those hypers would draw with missing parts. They fit the streamed hyper group well (add 124 KB to the typical match if resident, 31 pages).

## 2. Labelled routes (goal 1)

How: `tools/gfx/at_run.sh` builds a 2P versus match (P1 picks the team under test, P2 joins and idles) with `tools/routes/run_bot.sh` (pad only, cut at the first fight frame), then `at_plan.py` writes the lab part of the route and `at_tap.lua` replays it and logs. Routes: `tools/gfx/at_routes/<team>_<run>.route` (frame, 25 bit pad word; same format as `routes/*.route`), `.labels` (frame, label window) and `.pokes` (frame, poke). `<team>_menu.route` is the menu part. Teams: `VenomCapAm` (cells 3,1;3,0), `GamWM` (4,0;4,1), `JinHulk` (2,2;3,2), `CCSpid` (1,1;2,1). Runs: `hunt` (186 attempts: every motion x button pair, ground and air, for each fighter on point), `final` (clean labelled route: intro, taunt, every found hyper, three partner calls, tag, second fighter the same, tag back; 4,400 frames), `ko` and `ko_t` (win by KO with the first or second pick on point), `timeover`.

**DIAGNOSTIC pokes** (memory writes, listed in `.pokes`, never choose an animation): meter level 5 and bar 0x8f before a hyper, health full, timer 99, both on-point structs back to x 0x100 / 0x200, y 0x1d8 before every attempt (keeps P1 facing right), P2 health 1 for the KO run, timer 4 for the time over run. A hyper needs the meter, so these routes replay only through `at_tap.lua` (which applies `.pokes`); `aw_cattap.lua` alone would not give the hypers. Pad inputs are real port fields.

Method for hypers: the team meter level byte (+0x274) drops when a hyper runs (IDENTITY.md). An attempt is a hyper when the level drops within 270 frames of the last button. The entered (category, animation) comes from the list cursor (struct +0x60, +0x61, halved). Specials, normals and partner calls come from the same log.

### Animation categories (category = byte +0x60 / 2, MEASURED unless marked)
| Cat | Meaning | Evidence |
| --- | --- | --- |
| 0 | stand, walk (0.2 forward, 0.3 back), idle variants (0.13 to 0.21 on the idle opponent) | L, R presses |
| 1, 3 | jump (1.0), crouch (3.0) and stand up (3.2) | U, D presses |
| 8, 9 | stand punches, stand kicks (anim = strength) | LP, MP, HP, LK, HK |
| 10, 11 | crouch punches, crouch kicks | D + button |
| 12, 13 | jump punches, jump kicks | air attempts |
| 14, 17, 18 | hit reactions of the struck fighter, 17 knockdown, 18 get up | opponent |
| 19 | intro (the game's own name table says APPEAR) | first frame of every fight, +4 frames |
| 20 | win (WIN) | after the last KO and after time over |
| 21 | misc: taunt (Start button, anim 2 or 4/5), the incoming fighter of a tag (anims 0, 1, 3) | final run |
| 22 | specials | motions with one button, no meter drop |
| 23 | **hypers** (HYPER 00 to 0F in the name table; 11 to 47 animation slots) | meter drop, 8 of 8 fighters |
| 24 | effects (EFFECT 00 to 15: projectile and beam objects). INFERRED from the name table order and the size of the exclusive tile set; the objects are not in the four fighter structs so the cursor does not show them | |
| 25 | tag out (the fighter that leaves) | tag input |
The game's own motion name table is at 0xe00c0 (320 names of 20 characters, 'STAND FOOTWORK' to 'ENDING 00'); it is a list of what the engine knows, not a per category index, so the mapping above is by measurement.
Commands found (facing right; hyper = meter level -1), `PP12` is LP+MP, `KK45` LK+MK:
| Fighter | Hyper command | First animation | Animation sequence, frames after the last button |
| --- | --- | --- | --- |
| Venom | QCF + PP12 | 23.0 | 0@2 1@92 2@99 3@216 |
| Venom | QCF + KK45 | 23.6 | 6@2 7@153 |
| Captain America | QCF + PP12 | 23.2 | 2@2 3@61 4@80 5@127 6@239 |
| Captain America | HCFx2 + KK56 | 23.12 | 12@2 9@57 10@127 11@139 |
| Captain America | DP + PP12 | 23.13 | 13@2 0@50 1@172 |
| Gambit | QCF + PP12 | 23.0 | 0@2 1@128 |
| Gambit | QCB + KK45 | 23.6 | 6@2 7@34 |
| Gambit | QCF + KK45 | 23.15 | 15@2 14@36 |
| War Machine | QCF + PP12 | 23.0 | 0@2 1@31 2@197 |
| War Machine | QCF + KK45 | 23.3 | 3@2 4@166 |
| Jin | QCB + PP12 | 23.0 | 0@2 21@73 22@91 25@217 29@223 |
| Jin | QCF + PP12 | 23.8 | 8@2 9@58 |
| Jin | QCF + KK45 | 23.11 | 11@2 12@64 30@155 |
| Hulk | QCB + PP12 | 23.0 | 0@2 1@89 4@166 5@205 |
| Hulk | QCF + PP12, QCF + KK45 | 23.10, 23.14 | 10@2, 14@2 |
| Captain Commando | QCF + PP12 | 23.0 | 0@2 |
| Captain Commando | QCF + KK45 | 23.24 | 24@2 26@59 27@63 25@217 |
| Spider-Man | QCF + PP12 (ground, air) | 23.0, 23.1 | 0@2 8@32 17@75 5@92 ..., 1@2 8@33 ... |
| Spider-Man | QCF + KK45, QCB + PP12 | 23.29, 23.32 | 29@2 31@152, 32@2 35@95 36@160 37@209 |
The count is a lower bound for the commands the search list contains (19 motions x 4 button pairs on the ground, 5 x 2 in the air). The meter byte shows a hyper, but a Variable Combination or Variable Counter was not separated.

**Partner calls:** the fighter on point plays nothing and the waiting fighter's struct plays an attack from +2 frames: Down + MK (partner anim 11.1 then 3.2), Up + MK (9.1), LP+MP+LK (8.1). So the partner call is the partner's own normal art (resident anyway). **Tag:** hold HP + HK 8 frames; the leaving fighter plays 25.0 from +2; the incoming one first changes animation at +9 (13.4) or +15 (21.0) and is back in idle at +70 to +92. **Taunt:** Start button, cursor +2, a taunt tile first drawn +5 to +23. **Time over:** timer byte 0 to the first win animation 224 frames (4 teams, MEASURED). **Win by KO:** last KO (health sample 0) to the first cat 20 write 147 to 197 frames; mode 12 follows the pose by 217 frames.
Special partners (the roulette fighters, 20 of them, 63 KB average from ARTWALK): their call input was **not found** (open item 1).
1P run to the credits: not made. `full1p_boss` (127,000 frames) never beats the boss (ROUTES.md); no short route exists. The ending art stays unmeasured; the name table has 'ENDING 00' x6 and categories above 25 hold 0 to 37 KB exclusive per fighter (Mega Man 36.6 KB in category 26, HOST).

## 3. KB per category (HOST, hrd blob bytes with the region dictionary, tree frames only)
Total / exclusive (tiles no other category of the fighter has). `percat.csv` has all categories for all 15 fighters.
| Fighter | Tree KB | 19 intro | 20 win | 21 misc | 22 special | 23 hyper | 24 effect | 25 tag out |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Venom | 774 | 40 / 29 | 27 / 13 | 29 / 8 | 199 / 33 | 153 / 4 | 89 / 52 | 26 / 1 |
| Captain America | 688 | 40 / 4 | 47 / 22 | 26 / 2 | 123 / 74 | 58 / 0 | 107 / 82 | 27 / 7 |
| Gambit | 696 | 31 / 0 | 32 / 11 | 21 / 0 | 162 / 98 | 93 / 37 | 53 / 52 | 36 / 0 |
| War Machine | 713 | 20 / 6 | 37 / 5 | 40 / 22 | 51 / 30 | 22 / 10 | 142 / 121 | 38 / 3 |
| Jin | 397 | 23 / 2 | 41 / 14 | 27 / 15 | 14 / 1 | 47 / 0 | 6 / 1 | 32 / 7 |
| Captain Commando | 417 | 14 / 8 | 27 / 2 | 27 / 12 | 50 / 12 | 60 / 22 | 0 / 0 | 37 / 0 |
| Hulk | 482 | 27 / 2 | 40 / 7 | 51 / 8 | 53 / 0 | 85 / 10 | 0 / 0 | 45 / 0 |
| Spider-Man | 531 | 36 / 10 | 32 / 3 | 7 / 2 | 106 / 31 | 109 / 9 | 71 / 71 | 36 / 0 |
Reading: the totals look large (hyper 22 to 153 KB) but nearly all of it is shared with specials and normals (body parts, weapons). Only category 24 (effect objects) is mostly exclusive (52 to 121 KB for 5 fighters), and projectile effects are drawn by specials too (measured below), so they are not hyper only.

**Hit effects versus hyper effects** (MEASURED, object RAM tile first draws with the palette: effect palettes 1, 2, 4, 5, tiles outside the 15 regions, over all runs): tiles drawn in hyper windows 2,962 (148 KB hrd); of them drawn only in hyper windows 2,461 (124 KB); drawn in other windows (specials, partner calls, taunt, tag, hits the specials caused) 1,710 (84 KB); in both 501. Caveats: normal-move hit sparks were not exercised on purpose, so "hyper only" is an upper bound; 2,460 of the 2,461 are Jin's and Captain Commando's outside-region art (finding 6), not shared effects, so the shared effect tiles that only a hyper draws are about none; the pool 'fight effects' group needs no split. The existing ARTWALK pool group 'fight effects' (897 tiles, 11.6 pages) stays one resident group.
Region tiles that only hyper windows draw, not in any other category's static set and not drawn in any other tested window ("proved hyper only", KB hrd): Venom 34.1, Captain America 46.8, Gambit 46.6, War Machine 43.3, Hulk 10.3, Jin 0.0, Captain Commando 14.7, Spider-Man 7.4. "Unproved" (static hyper and effect only, no run drew them in a hyper window): 3 to 42 KB, kept resident.

## 4. Lead time (goal 2, MEASURED frames; predictor to first draw)
| Group | Predictor | Lead to the first frame that draws new tiles |
| --- | --- | --- |
| Normal, special, partner call | last button | cursor +2, first draw +2 to +5. No lead. |
| Hyper, first animation | last button (the command is recognised) | +2. The first animation of most hypers uses tiles shared with specials. |
| Hyper, hyper-only tiles | last button | first drawn at +3 to +5 (Gambit, War Machine, Hulk, Captain Commando), +52 (Captain America), +70 (Venom), +94 (Spider-Man); half of the group by +30 to +90 frames. Later animations enter at +31 to +217 (table in section 2). |
| Hyper, earlier signals | start of the motion | the motion starts 9 to 30 frames before the last button for a QCF or DP, 90 for a double charge (QCFx2 shows 16 frames, HCFx2 28, charge x2 91). A first QCF is also a fireball, so the group would load for every QCF while the meter has a level: ASSUMED acceptable. |
| Hyper, meter | meter level 2 or more, fighter on point | unbounded (the meter fills over many seconds). At a tag the incoming fighter is back in idle 70 to 92 frames after the input. |
| Taunt | Start button | cursor +2, first taunt-only tile drawn +5 to +23 (Venom +23, Captain Commando +5). Not predictable. |
| Tag in | tag input | incoming fighter shows +9 to +15, idle at +70 to +92 |
| Intro (cat 19) | the fight is known from the stage card | first cat 19 cursor write +4 frames after mode 8, first drawn +8 to +137. The last menu press was 1,300 to 2,330 frames before the fight (22 to 39 s). |
| Win (cat 20), KO | last opponent KO | 147 to 197 frames |
| Win, time over | timer 0 | 224 frames |

## 5. CD streaming model (goal 3, MODELLED)
Assumptions (not console numbers): 2x drive 300 KB/s = 5 KB a 60 Hz frame, seek 150 ms (9 frames) or 400 ms (24 frames), loads in order of need starting at the predictor. The Saturn CD block buffer is ASSUMED to hold about 200 sectors (400 KB) and to be read out by SCU DMA at about 2 MB/s (33 KB a frame); a group parked in it needs no seek. The cart is the 4 MB RAM cart (writable). Inputs: the measured cumulative KB needed by frame for each fighter's proved hyper group.
| Case | Result for the 8 fighters' hyper groups (34 to 0 KB) |
| --- | --- |
| Cold load at the last button, seek 150 ms | late by 5 to 8 frames (Gambit, War Machine, Hulk, Captain Commando: the group's first tiles are drawn at +3 to +5), on time for Venom, Captain America, Spider-Man |
| Cold load, seek 400 ms | late by 20 to 27 frames for those four; on time for the other three |
| Load starts at the start of the motion (30 frames lead) | on time in every case |
| Load starts at the tag input (70 frames lead) or at meter level 2 | on time |
| Parked in the CD block buffer, pulled by DMA | on time |
What a viewer sees if a load is late: the pieces of the hyper frames that come from the late group (beam, weapon or prop tiles) are missing; the body, shadow and HUD are resident and still draw. Late by 5 to 27 frames is 0.1 to 0.45 s of an incomplete frame at the start of a super freeze. The intro group (1.5 to 29 KB, needed at fight start) and the win group (1 to 22 KB, 147 to 224 frames of lead) load inside any lead, even cold with a 400 ms seek (a 22 KB group is 4.4 frames of transfer).
Cart window needed: per side the largest group one fighter needs at a time. Worst match 46.8 + 46.6 = 93.4 KB (25 pages with sector rounding); typical 10.3 + 14.7 or 81.7 (Jin, with the missing art) about 25 to 92 KB (8 to 24 pages). The window is refilled at every tag and when the meter changes level.

## 6. Deflate on hrd (goal 4, HOST ratio, MODELLED cost)
Ratio = deflated bytes / hrd data page bytes (head pages, dictionary and index, stay raw). `tools/gfx/at_deflate.py` over the 15 `CH*.BIN` of `char_sets.py`:
| Unit | Ratio | All 15 CH data (KB) |
| --- | --- | --- |
| 4 KB pages, independent | 0.804 | 8,180 to 6,575 |
| 16 KB chunks (the disc pack chunk) | 0.776 | 6,347 |
| whole data run | 0.761 | 6,228 |
Per character 4 KB ratio: 0.771 (Mega Man) to 0.820 (Wolverine). hrd output is already entropy coded, so deflate finds only repeated half row pairs and padding.
Decode cost: the lane gfx 3 flat Yaba model gave 0.917 FRT ticks per output byte, 7.3 SH-2 cycles a byte (EMULATOR, FRT at CPU/8), so 30,000 cycles for a 4 KB page, 6.3 percent of a 477,000 cycle 60 Hz frame; allow 2x for cache and low RAM stalls (the budget says 56 clocks a low RAM line fill): 60,000 cycles, 12.6 percent. A miss on a deflated page needs the whole page inflated into a RAM page cache (`at_page.py`, MODELLED over the MEASURED frame pointer stream of 7,307 fighter art miss events, 3,072 tile LRU cache, fighter tiles only so a lower bound):
| RAM page cache | inflates a miss event, mean / p99 / max | of a frame at 30,000 cycles a page: mean / p99 / max |
| --- | --- | --- |
| none | 2.5 / 7 / 10 | 0.16 / 0.44 / 0.63 |
| 16 pages (64 KB RAM) | 1.2 / 5 / 8 | 0.07 / 0.31 / 0.50 |
| 64 pages (256 KB RAM) | 0.8 / 4 / 8 | 0.05 / 0.25 / 0.50 |
Tile misses: mean 33, p99 104, max 143 a miss event (ARTWALK's 334 worst frame also counts effects and HUD). On the slave with the hrd decode (22 percent of a frame worst, TILE-CODEC) the inflate adds 7 to 50 percent of a frame at the worst event: it fits the slave but not the master. RAM room: high RAM 0.4 MB spare (CONSERVATIVE-BUDGET), so a 16 to 64 page cache costs 64 to 256 KB of it, about half the room (and the hrd tables take 84 KB).
Per page deflate also needs the pages repacked at their deflated size (2 byte length each; counted in the table: 6,575 KB includes it, `p4pk`).

## 7. Tiers and sums (goal 4, MODELLED over HOST sizes)
Resident = every tile some animation of the fighter can draw, except the proved time-gated groups. Streamed groups: hyper only region tiles (needs the hyper window), intro only tiles (loaded at the stage card, leave after the intro), win only tiles (loaded when the last KO is near or at time over), no taunt, tag, partner or special art (lead 2 frames). Per character, the resident and streamed KB (hrd; ARTWALK static KB):
| Fighter | Static KB | Streamed: hyper | intro | win | Resident KB |
| --- | --- | --- | --- | --- | --- |
| Venom | 896 | 34.1 | 29.3 | 12.8 | 819.8 |
| Captain America | 820 | 46.8 | 4.1 | 21.6 | 747.5 |
| Gambit | 808 | 46.6 | 0.2 | 10.7 | 750.5 |
| War Machine | 796 | 43.3 | 6.5 | 5.3 | 740.9 |
| Jin | 452 | 0.0 | 1.5 | 13.6 | 436.9 |
| Captain Commando | 512 | 14.7 | 7.9 | 1.5 | 487.9 |
| Hulk | 600 | 10.3 | 2.0 | 7.0 | 580.7 |
| Spider-Man | 676 | 7.4 | 10.1 | 3.0 | 655.5 |
Match sums in 4 KB cart pages. Partners 31, fight common art 121, ROM data 270 to 284 (worst) or 255 to 282 (typical), code 114 (ARTWALK 8, RUNTIME 27); pages are not rounded per file; head pages (dictionary stays in RAM, index about 2 percent) are not added in any column.
| | Worst match | Typical match |
| --- | --- | --- |
| Fighter art, static | 830 | 560 |
| Baseline total | 1,366 to 1,380 | 1,081 to 1,108 (1,112 to 1,139 with Jin and Captain Commando's outside art) |
| Streamed groups, gross | 261 KB (65 pages) | 79 KB (20 pages), plus 124 KB outside art |
| Window (two sides) | 25 pages | 8 pages (24 with the outside art) |
| Tiers only | 1,333 | 1,083 (1,100 with the outside art streamed) |
| Deflate (4 KB pages) only | 1,210 | 985 |
| Tiers and deflate | **1,183** | **977 to 993** |
| 10 percent spare target (922 pages) | **short by 261** | short by 55 to 71 |
Deflate is applied to the fighter art only (measured ratio 0.804). Partners and common art are left raw (no ratio measured; the same ratio would give another 30 pages, ASSUMED).

## 8. Recommendation (goal 5)
- **Do:** (1) fix the CH file coverage for Jin and Captain Commando hyper art (finding 6), whichever tier is chosen; (2) page wise deflate of the resident hrd art, about -160 pages worst, -110 typical, with a 16 page inflate cache on the slave; (3) the intro and win groups, which have 150 to 2,300 frames of lead and cost no window: 90 KB worst match (23 pages) at the price of a loader hook per fight; (4) keep everything else resident.
- **Hyper streaming is optional:** 171 KB worst (43 pages gross) for a 25 page window, so about 18 pages net, with a load policy (meter level 2, motion start, tag) that must be tuned. Not worth building before the larger gaps are closed.
- **It does not fit.** The worst match after all of this is 1,183 pages (4.6 MB for the art, data and code together) against 922 (the 10 percent spare target), a shortfall of **261 pages (1.04 MB)**; without any spare it is short by 159 pages (0.64 MB). The typical match is short by 55 to 71 pages.
- **Room outside the cart (numbers quoted from the notes, MODELLED):** VDP1 VRAM 512 KB holds the 384 KB tile cache and lists, about 0.45 MB, small room (CONSERVATIVE-BUDGET); low RAM 0 to 0.5 MB free depending on the overlay config (RUNTIME 27 and 30: the cold code takes 285 KB at best, up to 1 MB); high RAM about 0.4 MB. If the demand loaded overlays (RUNTIME 30, config B) free 0.5 MB of low RAM for art, that closes about 125 of the 261 pages; the remaining 136 pages (0.54 MB) need a lever outside this lane's scope (for example the 192 resident common pages: 63 are title, select, VS and continue art that a fight does not use, ARTWALK 7, which would be staged out at fight start; that alone is 63 pages and is the next largest item).
- **Not a lever:** dropping unused art (ARTWALK: 95 to 100 percent of each region is reached), demand loading a move from disc (lead 2 frames), CO files (observed subset, unsafe).

## 9. Proved against inferred
PROVED (MEASURED or HOST): every hyper listed in section 2 drops the meter level and enters category 23 at +2 frames (8 fighters, final routes reproduce them); the lead numbers in section 4; the per category KB (HOST); the deflate ratios (real CH files); the intro and win group timing; time over to win 224 frames.
INFERRED: category 24 is the effect objects; the hyper only effect tiles beyond region tiles are an upper bound (normals' sparks not exercised); the other 7 fighters are not measured (the numbers are for the 8 named); CD parameters (seek, rate, CD block buffer size and DMA speed) and every cycle figure are MODELLED or ASSUMED.
OPEN: (1) special partner call input and the per partner art (the 31 pages stay an average); (2) hit effects from normals, to split hit and hyper effects fully; (3) the ending art and credits route; (4) Variable Combination and Variable Counter hypers; (5) the 7 unmeasured fighters; (6) any console timing of the CD loads and inflate.

## 10. Tools (all `tools/gfx`, new files)
| Tool | Does |
| --- | --- |
| `at_run.sh` | one lab run: menu route (bot, 2P, P2 idle), plan, MAME replay with `at_tap.lua` |
| `at_plan.py` | route, label and poke files: hunt, final, ko, timeover |
| `at_tap.lua` | replays a route, applies pokes, logs animation state (S), cursor writes (C), health and meter (H), mode (G), first draw per tile and label (O) |
| `at_an.py`, `at_hyper.py`, `at_hyper_lib.py` | per attempt categories; hyper detection by meter drop |
| `at_cats.py`, `at_percat.py` | HOST category and animation tile sets, `percat.csv` |
| `at_groups.py`, `at_lead.py` | proved hyper only tiles, first draw curve, effect tiles |
| `at_events.py` | intro, taunt, tag, win, time over timing |
| `at_deflate.py`, `at_page.py` | deflate ratios, page cache model |
| `at_model.py`, `at_tiers.py` | CD model, page sums |
Order: `at_run.sh` for each team and mode, `at_hyper.py`, `at_cats.py`, `at_percat.py`, `at_groups.py`, `at_events.py`, `char_sets.py` then `at_deflate.py`, `at_page.py`, `at_model.py`, `at_tiers.py`. Env: `AW_PROG`, `AW_TILES`, `AW_SETS`, `AT_HOST`, `CODEC_WORK`, `MAME_EXE`, `CPS2SAT_ROMPATH`. Result files committed in `tools/gfx/at_routes`: `groups.json`, `tiers.json`, `model_cd.json`, `events.json`, `page.json`, `deflate.json`, `percat.csv`.
