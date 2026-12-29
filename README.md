# MvC Saturn

Marvel vs. Capcom: Clash of Super Heroes, Capcom's 1998 arcade fighter, running natively on the Sega Saturn.

![Marvel vs. Capcom, Sega Saturn cover mock-up](docs/images/cover/mvc-saturn-cover.jpg)

*Cover mock-up for this fan project, not an official product. The artwork and logos belong to Capcom, Marvel and Sega.*

[**M11 pre-release and downloads**](https://github.com/lamb2k/mvcsaturn/releases/tag/m11-test)

**M11 is a pre-release test build.** Testing is ongoing in Ymir. Real Saturn performance and compatibility remain unverified.

M11 restores Onslaught’s body in the second phase, fixes two crashes involving Morrigan, and adds music and voice calls to character select. Short button presses register more reliably during brief loading pauses.

## Testing M11

Use a Saturn with a 4 MB RAM cartridge or an emulator with 4 MB expansion RAM enabled. For Fenrir, extract the ZIP into its own folder and open `mvc_m11.cue` with all 67 tracks beside it.

**Builder warning** — The M11 release builder targets an earlier revision. Its first data track starts with SHA-256 `02934d47`. The Fenrir package starts with `8e131ab5`. Please identify which package you used in your report.

## What to expect

The development build completed an arcade run and 93 demos in an hour-long Ymir test. The packaged disc uses a different loader. Its cue and all 67 tracks passed checksum verification. Hardware testing is still pending.

Large attacks can stutter on first use, fights can slow down during loading, and some sprites arrive late. Character-select music ends with the first pick.

[Report a problem](https://github.com/lamb2k/mvcsaturn/issues/new?template=test-report.yml) with your setup, teams, stage and steps to reproduce it. A photo or short clip helps. Please leave game files and BIOS images out of reports.

## Screenshots

*Captured in Ymir across development builds. Individual images may differ from M11.*

![Arcade fight](docs/images/fight.jpg)

| Title menu | Character select |
| --- | --- |
| ![Title menu](docs/images/title-menu.jpg) | ![Character select](docs/images/character-select.jpg) |
| **Practice mode** | **Pause menu** |
| ![Practice settings during a fight](docs/images/practice.jpg) | ![Pause menu during a fight](docs/images/pause-menu.jpg) |

## What the arcade doesn't have

- **Practice mode:** normal or unlimited health and super meter. The dummy stands, crouches, jumps, blocks, or is
  played on the second pad. You can record what it does and play it back once or in a loop.
- **Pause menu:** a move list for each fighter, the controls, restart, and a way back to character select or the main
  menu.
- **Options:** switch the secret characters on without codes, and set the buttons for each pad.
- **After a two-player match:** rematch, change teams, change the stage, or play to a set number of wins.

## About the project

MvC Saturn is a fan preservation project, not affiliated with Capcom, Marvel or Sega. The goal is to keep Marvel vs.
Capcom playable as real software on the Saturn, not as an emulator running on top of it. The game belongs to its
rights holders (see [NOTICE.md](NOTICE.md)), so only build from a ROM set you're entitled to use.

The general tools for porting CPS2 games to the Saturn live in their own repo,
[lamb2k/cps2saturn](https://github.com/lamb2k/cps2saturn). The first game ported this way is
[Alien vs. Predator](https://github.com/lamb2k/avpsaturn).

## How it works

- **MAME is the reference.** We record what the arcade does in MAME and check the Saturn version against it.
- **The game logic comes from the arcade.** The 68000 code is translated to C and compiled for the Saturn's SH-2.
- **The hardware side is written for the Saturn.** Sprites go through VDP1, backgrounds through VDP2, sound through
  the SCSP, music plays as CD audio, and the 4 MB cartridge holds graphics and program parts.

## For developers

The source and builder on `main` predate this M11 candidate. The repository omits game-derived files. See the release page for package differences.

| Folder | Contents |
|---|---|
| `src/runtime/` | loading, sprites and scroll layers, pads, sound driver |
| `src/home/` | home menu, pause menu, practice, versus rules, options |
| `src/tests/` | tests that run on a PC |
| `maker/` | Windows disc builder for the source snapshot |
| `linux/` | scripts that set up Ymir on CachyOS or Arch for the disc you made |
| `saturn/` | headers, codecs, probes and tests for the Saturn side, from the original working tree |
| `tools/` | capture, conversion, build and test tools that run on a PC |
| `docs/` | notes on the test builds; `docs/notes/` has the design and measurement notes |

Left out because they are read from the game: the translated program, all pictures and sound, the menu letters
(`menu_font.h`) and the move list (`home_moves.inc`). The lists that the disc builder needs are in `maker/`. Some tools and
notes refer to files that are left out, so not everything here runs as it is.
