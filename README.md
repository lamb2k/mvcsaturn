# MvC Saturn

Marvel vs. Capcom: Clash of Super Heroes, Capcom's 1998 arcade fighter, running natively on the Sega Saturn.

- **State:** M3, the third playable test build (22 December 2026). It has been tested in the Ymir emulator only, not
  on a real Saturn yet.
- **What works:** the whole arcade game with all fighters and helpers, Onslaught, endings and credits, music and
  sound, plus a home menu with Versus, Practice and Options.
- **What you need:** a Saturn with the 4 MB RAM cartridge, or an emulator that supports it.
- **What's rough:** it slows down in busy fights, and some pictures load late. See [the M3 notes](docs/M3_NOTES.md).
- **Coming next (M4):** fewer waits for the disc in fights, and fixes for most of the known picture faults.

| Title menu | Character select |
|---|---|
| ![Title menu](docs/images/title-menu.jpg) | ![Character select](docs/images/character-select.jpg) |
| **Arcade fight** | **Versus** |
| ![Arcade fight](docs/images/fight.jpg) | ![Versus fight](docs/images/versus.jpg) |

*Pictures from M3 in the Ymir emulator.*

## No disc image

This repo holds source, notes and scripts. A disc image is not included, because it contains the game itself. The
sources here don't build on their own yet: parts that come from the game are left out (see below).

## How it works

- **MAME is the reference.** The arcade's behaviour is recorded in MAME and the Saturn version is checked against it.
- **The game logic comes from the arcade.** The 68000 code is translated to C and compiled for the SH-2. It is not an
  emulator running on the Saturn.
- **The hardware side is written for the Saturn.** Sprites go through VDP1, backgrounds through VDP2, sound through
  the SCSP, music plays as CD audio, and the 4 MB cartridge holds graphics and program parts.

The tools and the method are shared in [cps2saturn](https://github.com/lamb2k/cps2saturn). The first game ported this
way is [Alien vs. Predator](https://github.com/lamb2k/avpsaturn).

## What's in here

| Folder | Contents |
|---|---|
| `src/runtime/` | loading, sprites and scroll layers, pads, sound interface |
| `src/home/` | home menu, pause menu, practice, versus rules, options |
| `src/tests/` | tests that run on a PC |
| `linux/` | scripts that set up Ymir on CachyOS or Arch for a disc image you already have |
| `saturn/` | headers, codecs, probes and tests for the Saturn side, from the working tree before M3 |
| `tools/` | capture, conversion, build and test tools that run on a PC |
| `docs/` | notes on the M3 build; `docs/notes/` has the design and measurement notes |

Left out because they are read from the game: the translated program, all pictures and sound, the menu letters
(`menu_font.h`), the move list (`home_moves.inc`), and lists of addresses in the game's program. Some tools and notes refer
to those files, so not everything here runs as it is.

## Legal

A fan preservation project, not affiliated with Capcom, Marvel or Sega. See [NOTICE.md](NOTICE.md).
