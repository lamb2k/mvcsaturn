# M16 test build

**Play a Versus match as usual.** On the rematch screen, hold **Z on player 1** and take a photo. Release Z to vote. Please [send the photo with your report](https://github.com/lamb2k/mvcsaturn/issues/new?template=test-report.yml) and mention your drive, cartridge, teams and what was happening when it slowed down. No separate timer is needed.

The report stays on the console. The next match starts a fresh count. During a fight, you can also hold P1 Z and press Start to see a snapshot. Press Start again to resume. Start alone opens the usual pause menu.

## Reading the report

| Screen | Meaning |
| --- | --- |
| S and HZ | Stage number starting at zero and the display rate |
| FPS and UPS | Average pictures shown and game updates per second, rounded to whole numbers |
| FIELDS and PIC | Display intervals counted and new pictures presented |
| REPEAT | Intervals that kept the last picture, including deliberate holds |
| MAX and HITCH | Longest completed gap between pictures in display intervals and how many gaps lasted at least three |
| DISC | Display intervals counted during waits for program code or data with interrupts off |
| DRAW | Intervals when the picture chip was still drawing |

At 60 Hz, a gap of six intervals lasts about a tenth of a second. DISC and DRAW can overlap and do not explain every repeat. A new picture can also show the same pose. Paused time and the rematch vote are excluded.

## Other changes

The background should follow the camera more closely during team attacks, including at the bath house. The opening ice scene and the transition to the title menu have also changed.

## Known faults

- Fights can still stutter when the game needs to load data. The first big move can be particularly slow.
- The seated bathers can disappear during a team attack. Parts of the large faces can still be missing.
- Watch for missing music and glitches in the opening. Please say when the music stopped or which scene looked wrong.
- The report can be hard to read against bright scenery. Only Versus has the after-match report.
- The stop screen uses shorter numeric details. Please photograph the whole screen if you see it.

## What we checked

We tested in Ymir and on a PC. With the counters on and off, the same 3,001-step fight followed the same gameplay sequence in both drive models. The total time differed by less than 0.4% in either model. We have no physical Saturn results for M16 yet.

## If you have an older disc

Use the [M16 builder](https://github.com/lamb2k/mvcsaturn/releases/tag/m16-test) in a fresh folder with your own files. Keep the finished disc private. Please leave ROMs, keys, BIOS files and disc images out of reports.
