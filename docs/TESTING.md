# For testers

The newest test build is **M14** ([what's new and the known faults](M14_NOTES.md)). The [disc builder](https://github.com/lamb2k/mvcsaturn/releases/tag/m14-test) is one
download and makes the disc from your own arcade ROM set. If you want the files one by one, they are in
[`maker/`](../maker/README.md). The builder is new, so reports about it help too. If you have an older disc,
please [build it again](M14_NOTES.md#if-you-have-an-older-disc) first.

## What a test needs

- A Saturn with the 4 MB RAM cartridge, or an emulator that supports it (Ymir is the one we test with)
- On CachyOS or Arch, the scripts in [`linux/`](../linux/README.md) set up Ymir for the disc you made

## What to try

1. ARCADE MODE for a few fights. Do the presses register, and does the music keep going?
2. Supers and tags in busy fights. Where does it slow down?
3. PRACTICE MODE: record the dummy, then play it back
4. VERSUS MODE with two players, and a second player joining an arcade game
5. A long session, more than twenty minutes without switching off

One tester ran M11 on a Saturn with a Fenrir: it starts and plays, at about half speed, with faults in the intro. The
same tester also tried it on a Saturn with a SAROO. We don't know yet how this version runs there. Every report from a
console helps, also when everything works.

## What to report

Please look at the [known faults](M14_NOTES.md#known-faults) first, then open a
[test report](https://github.com/lamb2k/mvcsaturn/issues/new?template=test-report.yml). A photo or a short video helps
most. If a dark red page with white text comes up, or a grey page with stripes at the start, please photograph it. The
grey page shows two numbers in turn; photograph both.

Please don't post disc images, ROMs or BIOS files, or links to them.
