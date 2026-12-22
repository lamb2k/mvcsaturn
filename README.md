# MvC Saturn

Marvel vs. Capcom: Clash of Super Heroes, Capcom's 1998 arcade fighter, running natively on the Sega Saturn.

**There is no public release yet.** The game is playable in private test builds. This page shows where it stands.

![Arcade fight](docs/images/fight.jpg)

[Notes on the M3 test build](docs/M3_NOTES.md)

- **What works:** the whole arcade game with all fighters and helpers, Onslaught, endings and credits, music and
  sound, plus a home menu with Versus, Practice and Options.
- **How it was tested:** in the Ymir emulator only. Tests on a real Saturn are still to come.
- **What you'll need when it's ready:** a Saturn with the 4 MB RAM cartridge, or an emulator that supports it.
- **What's rough:** it slows down in busy fights, and some pictures load late.
- **Coming next:** test build M4, with fewer waits for the disc in fights and fixes for most of the known picture
  faults.
- **Before a release:** tests on a real Saturn, and a way to make the disc from your own arcade ROM. The disc image
  itself isn't offered here, because it contains the whole game.

| Title menu | Character select | Versus |
|---|---|---|
| ![Title menu](docs/images/title-menu.jpg) | ![Character select](docs/images/character-select.jpg) | ![Versus fight](docs/images/versus.jpg) |

*Pictures from test build M3 in the Ymir emulator.*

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

The sources here don't build on their own yet, because the parts that come from the game are left out.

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
