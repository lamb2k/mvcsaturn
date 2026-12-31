# Make the M15 disc from your own ROM set

This tool builds the M15 test disc for the Sega Saturn from your own arcade ROM set. It contains no ROM files, pictures,
sound or program code of the game, so you bring those. It does contain lists of numbers and names that describe the
game, for example addresses in its program and how its sounds are played.

**New in M15:** in our models of a console, the same fights take about 6 to 8 percent less time than on M14 with a
SAROO's figures, and 3 to 6 percent less with a slow disc. Practice replays play back what you recorded, and the music
should no longer jump at the start of a tune. More in the [notes on M15](../docs/M15_NOTES.md).

If you have an older disc, please build it again.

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

3. Run the same line without `--check`. It took 42 minutes on our computer, and nobody has to be there.
4. At the end it compares every file with stored checksums. Only use the disc if it says **READY**. The disc is
   `art.cue`, `art.iso` and the `tracks` folder in your `--out` folder; keep them together.

The disc is made for optical drive emulators and Saturn emulators. Burning a CD-R wasn't tried.

If it stops, it says why. Adding `--resume` goes on after a stop. `build.log` in the `--out` folder has the details.

The finished disc contains the game and a piece of Sega's boot ROM. Please don't share it.

## How it differs from our own M15 disc

The game's files and all the music are the same, byte for byte. The loader at the start and the disc's header are
different: they were written for this tool, so that it needs nothing from Sega's libraries.

## If the start takes long, or the screen shows stripes

- **Loading picture:** on a slow drive the start can take up to about a minute. Please wait two minutes before you switch
  off, and tell us if it never ends.
- **The sentence `THE CARTRIDGE TEST READ A WRONG WORD` for 5 seconds, then it goes on:** the loader tests a part of the
  cartridge memory, and a word came back wrong. Please switch off and check that the cartridge sits right.
- **Black and white stripes without a red strip, after about 10 seconds:** the number `2102`. The loader still waits for the drive.
  The loading picture comes back when data arrives. Please tell us if you see this, even if the game starts afterwards.
- **A grey page with a red or purple strip that stays:** the start failed. The 16 black and white stripes in the lower part are a
  number: white means 1, black means 0, and the top stripe is the first digit. If there is a second number, the page
  changes every 4 seconds: red or purple strip for the first number, yellow strip for the second.

Please photograph both numbers and add the photos to your report. You don't have to read them yourself. This is what they
tell us:

| First number | What it means |
|---|---|
| `e001` | The disc couldn't be read at the very start. The second number says why |
| `0403`, `0503`, `0603`, `0103`, `0203` | The same, but later, while one of the game's files was loading |
| `0504` | The small file `EE.BIN` was read wrongly |
| `0407`, `0607`, `0107`, `0207` | One of the four big start files (`RT.BIN`, `OPX.BIN`, `LW.BIN`, `CART.BIN`) isn't in the memory as it should be: it was read wrongly, or the memory gave a wrong value. With `0207` that memory is the cartridge |

| Second number, with `e001` or a number ending in 3 | What it means |
|---|---|
| `fffb` | The drive didn't deliver the data in time, or reported a read error |
| `fffa` | The lid is open, there is no disc, or the drive refused a command |
| `fff9` | The disc drive's controller doesn't answer |
| `fff8` | Data came, but not what belongs on this disc |
| `fff7`, `fff6` | The controller answers in another way than we expected. This is very useful to us |

With a number ending in 7, the second number is a part of the checksum that came out. Please try the start again and tell us
whether it is the same number each time.

After an error, switch the console off and on again. Closing the lid is not enough.

## What was tested

All emulator tests ran in Ymir, on a disc built with this version of the tool.

- One full build on one Windows 11 computer, with the builder as a download and the same programs but older texts: every
  checksum was right. It took 43 minutes and at most 3.4 GB of space.
- We tested the Linux way with Wine 11 on Ubuntu, not on CachyOS itself. It made exactly the same disc and took 48
  minutes.
- One whole arcade game ran on the finished disc without a crash. The loader is the same as on M14, byte for byte. There it
  started with three boot ROMs (1.01a US, 1.01 Japan, 1.00 Japan) and noticed damaged data for the cartridge, a damaged
  `OPX.BIN` and a damaged `EE.BIN`.
- We also tested the loader's reading on a PC against a model of a slow or faulty drive. It never waited forever: a
  single read that failed ended with an error after 57 seconds at most.

One tester ran M11 on a Saturn with a Fenrir: it starts and plays, at about half speed, with faults in the intro. The
same tester also tried it on a Saturn with a SAROO. We don't know yet how this version runs on a real console. Our own
checks were all made in the Ymir emulator or on a PC. With a SAROO, the loader leaves the memory timing of the SAROO
alone. We tested that rule on a PC only.

Not tested: other computers, and other versions of Windows, MAME or Python.

Tell us how it went in a [test report](https://github.com/lamb2k/mvcsaturn/issues/new?template=test-report.yml), please
without ROMs, boot ROMs or disc images. [For testers](../docs/TESTING.md) says what to try.

Licences of the parts by others: [LICENCES.txt](LICENCES.txt).
