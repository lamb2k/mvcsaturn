# MvC Saturn

Marvel vs. Capcom: Clash of Super Heroes, Capcom's 1998 arcade fighter, running natively on the Sega Saturn.

![Marvel vs. Capcom, Sega Saturn cover mock-up](docs/images/cover/mvc-saturn-cover.jpg)

*Cover mock-up for this fan project, not an official product. The artwork and logos belong to Capcom, Marvel and Sega.*

**There is no finished release yet.** The game is playable from start to finish in test builds; the newest is M10. You can
[make the M10 disc from your own arcade ROM set](maker/README.md).

![Arcade fight](docs/images/fight.jpg)

[Test videos](https://github.com/lamb2k/mvcsaturn/releases/tag/early-demos-1) | [For testers](docs/TESTING.md) | [Make the disc](maker/README.md) | [Notes on the M10 test build](docs/M10_NOTES.md)

- **What works:** the whole arcade game with all fighters and helpers, Onslaught, endings and credits, music and
  sound. The two biggest known faults: the game stops when Morrigan does one of
  her moves in EASY mode ([details](docs/M10_NOTES.md#known-faults)), and in Onslaught's second form his body is missing.
- **New on the Saturn:** a practice mode with record and replay, a pause menu with move lists, and more
  ([see below](#what-the-arcade-doesnt-have)).
- **How it was tested:** in the Ymir emulator only, including one full game from start to credits. Tests on a real Saturn
  are still to come.
- **What you'll need:** a Saturn with the 4 MB RAM cartridge, or an emulator that supports it.
- **What's rough:** it slows down in busy fights, some pictures load late, and the character select has no music yet.
- **Coming next:** faster fights, music on the character select, and the first tests on a real Saturn. A test build that
  shows its own speed on screen and reports crashes and most freezes is ready for that.
- **Before a release:** tests on a real Saturn. The disc image itself isn't offered here, because it contains the whole
  game; [the tool in `maker/`](maker/README.md) makes it from your own ROM set.

| Title menu | Character select |
|---|---|
| ![Title menu](docs/images/title-menu.jpg) | ![Character select](docs/images/character-select.jpg) |

## What the arcade doesn't have

| Practice mode | Pause menu |
|---|---|
| ![Practice settings over a fight between Ryu and Spider-Man](docs/images/practice.jpg) | ![Pause menu](docs/images/pause-menu.jpg) |

- **Practice mode:** normal or unlimited health and super meter. The dummy stands, crouches, jumps, blocks, or is
  played on the second pad. You can record what it does and play it back once or in a loop.
- **Pause menu:** a move list for each fighter, the controls, restart, and a way back to character select or the main
  menu.
- **Options:** switch the secret characters on without codes, and set the buttons for each pad.
- **After a two-player match:** rematch, change teams, change the stage, or play to a set number of wins.

*Pictures from private test builds in the Ymir emulator.*

Found a problem or have a question? [Open an issue](https://github.com/lamb2k/mvcsaturn/issues).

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

`src/` is the state of the M10 test build. It doesn't build on its own, because the parts that come from the game are left
out. `maker/` holds everything needed to build the M10 disc, except the ROM set, boot ROM, compiler and MAME.

| Folder | Contents |
|---|---|
| `src/runtime/` | loading, sprites and scroll layers, pads, sound driver |
| `src/home/` | home menu, pause menu, practice, versus rules, options |
| `src/tests/` | tests that run on a PC |
| `maker/` | the tool that makes the M10 disc from your own ROM set (Windows) |
| `linux/` | scripts that set up Ymir on CachyOS or Arch for the disc you made |
| `saturn/` | headers, codecs, probes and tests for the Saturn side, from the working tree before M3 |
| `tools/` | capture, conversion, build and test tools that run on a PC |
| `docs/` | notes on the test builds; `docs/notes/` has the design and measurement notes |

Left out because they are read from the game: the translated program, all pictures and sound, the menu letters
(`menu_font.h`) and the move list (`home_moves.inc`). The lists that the disc builder needs are in `maker/`. Some tools and
notes refer to files that are left out, so not everything here runs as it is.
