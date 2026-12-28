# Ymir setup for CachyOS / Arch

For the disc you made with [the tool in `maker/`](../maker/README.md). No game data is included.

1. Make a folder `game` next to these scripts and copy `art.cue`, `art.iso` and the `tracks` folder into it. The tool that
   makes them needs Windows, so copy them over from there.
2. Put your own Saturn BIOS in a folder `bios` (US 1.01a is the one the tests used).
3. Run `bash setup.sh`, then `./play.sh` (`-f` for full screen).

`setup.sh` checks the disc files, downloads Ymir 0.4.3 from its GitHub page, verifies the checksum and sets the 4 MB
RAM cartridge. Everything stays in this folder, apart from a menu entry in `~/.local/share/applications`. Tested on
Ubuntu 24.04; not yet on CachyOS itself.
