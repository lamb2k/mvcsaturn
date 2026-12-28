# Make the M10 disc from your own ROM set

This tool builds the M10 test disc for the Sega Saturn from your own arcade ROM set. It contains no ROM files, pictures,
sound or program code of the game, so you bring those. It does contain lists of numbers and names that describe the
game, for example addresses in its program and how its sounds are played.

## What you need

| | |
|---|---|
| Computer | Windows, with 3 GB of free space |
| ROM set | `mvscur1` (USA 971222) with its key `mvscu.key`, and `dl-1425.bin` for the sound chip. Zip files or folders |
| Saturn boot ROM | 512 KB, Japanese, American or European. The console wants two pieces of it on every disc |
| MAME | version 0.289 exactly. It plays the music while the tool records it |
| Compiler | [Jo Engine v2025.1](https://github.com/johannes-fetz/joengine/archive/refs/tags/v2025.1.zip), the zip file as it is |
| Python | 3.12, with `python -m pip install numpy==2.5.3 capstone==5.0.7` |

Only use a ROM set and a boot ROM you're entitled to use. Please don't ask for them here.

## How to run it

1. On the main page of this repository, choose Code, then Download ZIP, and unpack it. The folder names must have no
   spaces or accents, because the compiler can't handle them.
2. Open a command prompt in the `maker` folder and test your files first. This writes nothing:

   ```
   python make_disc.py --check --roms C:\roms --bios C:\bios\saturn.bin --compiler C:\files\joengine-2025.1.zip --mame C:\mame\mame.exe --out C:\mvcdisc
   ```

3. Run the same line without `--check`. It took about 35 minutes on our computer, and nobody has to be there.
4. At the end it compares every file with stored checksums. Only use the disc if it says **READY**. The disc is
   `art.cue`, `art.iso` and the `tracks` folder in your `--out` folder; keep them together.

The disc is made for optical drive emulators and Saturn emulators. Burning a CD-R wasn't tried.

If it stops, it says why. Adding `--resume` goes on after a stop. `build.log` in the `--out` folder has the details.

The finished disc contains the game and a piece of Sega's boot ROM. Please don't share it.

## How it differs from our own M10 disc

The game's files and all the music are the same, byte for byte. The loader at the start and the disc's header are
different: they were written for this tool, so that it needs nothing from Sega's libraries.

## If the screen shows stripes

At the start, the loader tests a part of the cartridge memory. If a word comes back wrong, it shows coloured bands and
black and white stripes for 4 seconds, then goes on. If the screen turns red and stays, the start failed. New in M10:
this also happens when the small file `EE.BIN` was read wrongly. Please photograph both and add the photo to your report.

## What was tested

- One full build on one Windows 11 computer: all 224 checksums were right.
- In the Ymir emulator, the built disc started with three boot ROMs and reached the end of a fight in three cold starts.
- The long tests in the [notes on M10](../docs/M10_NOTES.md) ran on our own M10 disc, with the other loader. We didn't
  repeat them on a disc from this tool.
- The CD music wasn't listened to again on this disc. Its files are the same as in M9, where we checked six of the 66
  tracks. In Ymir, the first 2 seconds of track 2 were missing.
- **Never on a real Saturn.** Whether the disc starts there is open. With a SAROO cartridge, the loader leaves the
  cartridge's own memory timing alone. We tested that rule on a PC only, not with a SAROO.
- Not tested: other computers, and other versions of Windows, MAME or Python.

Tell us how it went in a [test report](https://github.com/lamb2k/mvcsaturn/issues/new?template=test-report.yml), please
without ROMs, boot ROMs or disc images. [For testers](../docs/TESTING.md) says what to try.

Licences of the parts by others: [LICENCES.txt](LICENCES.txt).
