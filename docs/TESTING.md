# For testers

The newest test build is **M9** ([what's new and the known faults](M9_NOTES.md)). The disc image is not offered here,
because it contains the whole game. [The tool in `maker/`](../maker/README.md) makes the disc from your own arcade ROM
set on Windows. For now it makes the build before, **M8** ([its notes](M8_NOTES.md)). It is new, so reports about the
tool itself help too.

## What a test needs

- A Saturn with the 4 MB RAM cartridge, or an emulator that supports it (Ymir is the one we test with)
- On CachyOS or Arch, the scripts in [`linux/`](../linux/README.md) set up Ymir for the disc you made

## What to try

1. ARCADE MODE for a few fights. Do the presses register, and does the music keep going?
2. Supers and tags in busy fights. Where does it slow down?
3. PRACTICE MODE: record the dummy, then play it back
4. VERSUS MODE with two players, and a second player joining an arcade game
5. A long session, more than twenty minutes without switching off

Neither has ever run on a real Saturn, so every report from one helps, also when everything works.

## What to report

Please look at the known faults of [M9](M9_NOTES.md#known-faults) or [M8](M8_NOTES.md#known-faults) first, then open a
[test report](https://github.com/lamb2k/mvcsaturn/issues/new?template=test-report.yml). A photo or a short video helps
most. If a dark red page with white text comes up, please photograph the whole page.

Please don't post disc images, ROMs or BIOS files, or links to them.
