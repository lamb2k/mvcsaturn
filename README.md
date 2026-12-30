# MvC Saturn

Marvel vs. Capcom: Clash of Super Heroes, Capcom's 1998 arcade fighter, running natively on the Sega Saturn.

**Powered by [SH2ZAM!](https://github.com/lamb2k/SH2ZAM)** · Our open-source toolkit for the Sega Saturn’s SH-2 processors.

![Marvel vs. Capcom, Sega Saturn cover mock-up](docs/images/cover/mvc-saturn-cover.jpg)

*Cover mock-up for this fan project, not an official product. The artwork and logos belong to Capcom, Marvel and Sega.*

**[Download the M13 test build](https://github.com/lamb2k/mvcsaturn/releases/tag/m13-test)** · [Report a bug](https://github.com/lamb2k/mvcsaturn/issues/new?template=test-report.yml)

- **New in M13.** The fire scene in the opening is drawn whole when the disc is slow. The character select usually appears in one go. The start is shorter when the disc is slow. A fault that could damage short pieces of the music is gone. When the disc is slow, the fight comes sooner after the helpers are chosen.
- **Since M11.** Onslaught’s full body appears in the second half of the fight. Two moves involving Morrigan no longer freeze the game. Character select has music again, and the announcer calls out your picks.
- **What works.** Play through Arcade Mode to the credits, take on a friend in Versus or record an opponent in Practice. Pause during a fight to check either character’s moves.
- **What you need.** A Saturn with a Fenrir and a 4 MB RAM cartridge, a Saturn with a SAROO, or a Saturn emulator with 4 MB expansion RAM enabled.
- **What’s rough.** Fights still slow down while the game loads graphics. The first team hyper can stutter, and some sprites turn up late.
- **Coming next.** Smoother fights and more tests on real Saturns. One tester ran M11 on a Saturn with a Fenrir: it starts and plays, at about half speed, with faults in the intro. The same tester also tried it on a Saturn with a SAROO. We don't know yet how this version runs on a real console. Our own checks were all made in the Ymir emulator or on a PC.

| Ryu and Morrigan | Zangief’s throw |
|---|---|
| ![Ryu and Morrigan in the M11 demo](docs/images/m11/ryu.png) | ![Zangief lands a throw in the M11 demo](docs/images/m11/zangief.png) |

*M11 arcade demos running in Ymir.*

## Saturn extras

| Title menu | Character select |
| --- | --- |
| ![Title menu](docs/images/title-menu.jpg) | ![Character select](docs/images/character-select.jpg) |
| **Practice mode** | **Pause menu** |
| ![Practice settings during a fight](docs/images/practice.jpg) | ![Pause menu during a fight](docs/images/pause-menu.jpg) |

*Menu and practice screenshots from earlier Ymir builds.*

- **Practice mode:** normal or unlimited health and super meter. The dummy stands, crouches, jumps, blocks, or is
  played on the second pad. You can record what it does and play it back once or in a loop.
- **Pause menu:** a move list for each fighter, the controls, restart, and a way back to character select or the main
  menu.
- **Options:** switch the secret characters on without codes, and set the buttons for each pad.
- **After a two-player match:** rematch, change teams, change the stage, or play to a set number of wins.

Found a bug? [Open an issue](https://github.com/lamb2k/mvcsaturn/issues/new?template=test-report.yml) with your setup, both teams, the stage and what happened. A photo of any error screen helps.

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

The source and disc builder here are the state of the M13 test disc. See the [release notes](https://github.com/lamb2k/mvcsaturn/releases/tag/m13-test) for what is new.

| Folder | Contents |
|---|---|
| `src/runtime/` | loading, sprites and scroll layers, pads, sound driver |
| `src/home/` | home menu, pause menu, practice, versus rules, options |
| `src/tests/` | tests that run on a PC |
| `maker/` | Windows disc builder for the M13 test disc |
| `linux/` | scripts that set up Ymir on CachyOS or Arch for the disc you made |
| `saturn/` | headers, codecs, probes and tests for the Saturn side, from the original working tree |
| `tools/` | capture, conversion, build and test tools that run on a PC |
| `docs/` | notes on the test builds; `docs/notes/` has the design and measurement notes |

Left out because they are read from the game: the translated program, all pictures and sound, the menu letters
(`menu_font.h`) and the move list (`home_moves.inc`). The lists that the disc builder needs are in `maker/`. Some tools and
notes refer to files that are left out, so not everything here runs as it is.
