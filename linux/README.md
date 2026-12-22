# Ymir setup for CachyOS / Arch

For a disc image you already have. No game data is included.

1. Put the disc files (`mvc_m3.cue`, its tracks and `SHA256SUMS`) in a folder `game` next to these scripts.
2. Put your own Saturn BIOS in a folder `bios` (US 1.01a is the one the tests used).
3. Run `bash setup.sh`, then `./play.sh` (`-f` for full screen).

`setup.sh` checks the disc files, downloads Ymir 0.4.3 from its GitHub page, verifies the checksum and sets the 4 MB
RAM cartridge. Everything stays in this folder, apart from a menu entry in `~/.local/share/applications`. Tested on
Ubuntu 24.04; not yet on CachyOS itself.
