# For testers

The newest test build is **M6** ([what's new and the known faults](M6_NOTES.md)). The disc image is not offered here,
because it contains the whole game. A tool that makes the disc from your own arcade ROM is planned, but does not exist
yet.

## What a test needs

- A Saturn with the 4 MB RAM cartridge, or an emulator that supports it (Ymir is the one we test with)
- On CachyOS or Arch, the scripts in [`linux/`](../linux/README.md) set up Ymir for a disc image you already have

## What to try

1. ARCADE MODE for a few fights. Do the presses register, and does the music keep going?
2. Supers and tags in busy fights. Where does it slow down?
3. PRACTICE MODE: record the dummy, then play it back
4. VERSUS MODE with two players, and a second player joining an arcade game
5. A long session, more than twenty minutes without switching off

M6 has never run on a real Saturn, so every report from one helps, also when everything works.

## What to report

Please look at the [known faults](M6_NOTES.md#known-faults) first, then open a
[test report](https://github.com/lamb2k/mvcsaturn/issues/new?template=test-report.yml). A photo or a short video helps
most. If a dark red page with white text comes up, please photograph the whole page.

Please don't post disc images, ROMs or BIOS files, or links to them.
