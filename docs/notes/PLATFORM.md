# Platform lane: the Saturn runtime for the lifted game

Lane `platform`, branch `lane/platform-20261115`, 2026-11-15. Tiers: EMULATOR = our Yabasanshiro copy (SDL/MCP build, `VideoCore=1`, 4 MB DRAM cart, HLE BIOS, no sound);
HOST = x86 run of the lifted code against the MAME golden; MAME = the arcade. Nothing here ran on a console. Disc, ELF, lifted C, stills and dumps stay outside git
(`<work>`).

## What exists

| Piece | Where | State |
| --- | --- | --- |
| Loader (`0.BIN`): boot display, 352 clock change, 4 MB cart bring-up, GFS loads | `saturn/rt/boot.c`, `boot.ld` | from AvP's loader (owner's code), cut to MvC. Boots in Yaba (EMULATOR). |
| Runtime: memory map, I/O, native task kernel, vblank handler, pad, slave start | `saturn/rt/rt.c`, `ctx.S`, `pad.c` | runs the lifted game (EMULATOR) |
| Object list to VDP1, VDP2 text readout | `saturn/gfx/sat_gfx.c`, `readout.c` | objects drawn as flat polygons; **no tiles, no scroll layers** |
| Lift and compile for the SH-2 | `tools/build/lift_sh2.py` | uses `tools/code/lift68k.py` unchanged; adds a text patch for 32 bit accesses |
| Build script (ELF, ISO, cue, gates) | `tools/build/build.py` | one command |
| Own Yaba run harness | `tools/build/yaba_run.py` | own copy `<work>\yaba`, own ini beside the exe, MCP port 9761 |

## How the game runs on the SH-2

- **Registers** are the global `Cpu` struct addressed through r14 (`-ffixed-r14`), the lifter's `mem` mode with `LIFT_NATIVE=1 LIFT_RET=1` (the host runner's flags).
- **Memory.** Work RAM (64 KB), the two 8 KB object banks, an I/O image (0x800000..0x8043ff), QSound RAM (8 KB), graphics RAM (192 KB) are plain arrays in high RAM behind
  the lifted code's 64 KB page map. Literal I/O addresses go through `IOR*`/`IOW*`; the same memory answers computed addresses. The program ROM data view is the whole cart
  (`CART.BIN`, 4 MB at 0x02400000).
- **Opcode view.** The lifted code reads jump tables through the decrypted opcode view (`OP8/16/32`). Those bytes (about 110 KB, merged ranges from `cfg_dyn.json` plus 512 bytes
  at every access site) ship as `OPX.BIN` in low RAM and are found by binary search. The data view of the code region is the plain data the game reads by address; the two views
  must not be mixed (a first build used the opcode view for both and failed the game's settings header check at 0xc8).
- **32 bit accesses.** A 68000 long needs 2 byte alignment, an SH-2 long needs 4. `lift_sh2.py` rewrites the lifter's direct `u32` macros to two 16 bit accesses (constant
  aligned offsets stay direct). This is a text patch of the generated C, not an edit of the lifter.
- **Kernel.** The board's scheduler and traps 0..7 and 12 are native (`rt.c`, derived from `tools/host/host_kernel.c`); task switch is `sat_switch` (AvP's). The 68000 interrupt mask
  is the real SH-2 SR mask. The level 2 handler (0x54a) runs from the SCU vblank-in interrupt on its own stack, with the `Cpu` struct saved around it. The host runner's IRQ
  placement points (`K()`) are not needed: they only place the golden's IRQs.
- **Hardware stand-ins.** QSound: the Z80 reset handshake only (`0x619ffb` write 0, answer 0x77 at `0x619fff`); the audio lane replaces it. EEPROM: a 93C46 model on the CPS2 port
  (DI bit 12, CLK 13, CS 14, DO bit 0 of IN2), sequential read, starts zeroed (what MAME's golden read at power-up; the game writes its defaults), not saved yet.
- **Pad.** SMPC INTBACK as in AvP, one per vblank. X Y Z = punches, A B C = kicks, Start = 1P start, L = coin 1.
- **Graphics.** At the game's object bank switch (the handler writes 0x8040e0) the finished bank is copied to a snapshot and the slave is woken (`0x21000000`) if it finished the last one.
  The slave decodes the list (geometry from `kit/tools/cps2_objects.py`, ASSUMED for MvC) and writes a VDP1 polygon list into the list not on show, then re-points the head. VDP1
  runs in 1 cycle mode (erase and draw at each frame change), VDP2 sprite type 0 with RGB allowed. Colour: the object's palette bank from CPS palette RAM at the CPS-A palette base,
  or a hash colour when that reads black. This is a placeholder for tiles.

## Which functions are in the image

The whole lifted program is 3.5 MB of SH-2 code and does not fit beside the 4 MB ROM image. The image holds the functions the game really ran: the host runner was rebuilt with a
per-instruction coverage mark (`<work>\cov`, a copy of `host_kernel.c` with `irq_check` marking addresses; 7,288 of 7,288 IRQs identical to MAME, HOST), giving 1,457
functions, plus 25 found by a discovery build of the Saturn runtime (`--soft-miss`: a missing function is recorded and skipped, the list is read over MCP). MAME's own execution
tap (`tools/code/exec.lua`) missed instructions (6e8 after 6e4 in a function that ran 2,288 times), so it is not usable for this. The 1,482 functions are 0.9 MB of code (`-O2`),
placed in high RAM up to 400 KB and the rest in low RAM. **This is a plain placement, not the AvP hot-code plan.**

Missing functions stop the run with a fatal screen (code `E1` for a called address, `E2` for a computed jump) in the default build.

## Results (EMULATOR, Yaba)

- Boots to the runtime, the game's reset code runs, the QSound handshake and the EEPROM check pass, tasks run, the vblank handler runs (vblank and game frame counters advance together).
- The attract screens run from frame 0 on. The default build stopped at game frame about 1,484 with `E3` (a computed jump with an out of range index at 0x4b5e in the layer description
  parser). Cause not found: either a path the golden never took (different state from the coin-less attract) or a data read that differs. The discovery build, which skips misses,
  ran 7,000+ frames with the same list before the first miss.
- Objects: 16 to 88 tiles per frame in the first attract screens, drawn as bars; the slave finishes every picture (`gfx_done` follows `gfx_handed`).
- Stills: `<work>\h45.png` (Saturn, game frame about 1,017) beside MAME's `census\stills\snap\f_01000.png` (FBI screen). They do not match yet: the MAME picture is scroll
  layers and the seal; the Saturn picture only has boxes for objects. No claim of fidelity.

## Gates on the image

- `kit/tools/vdp2_cycle_check.py` with `tools/build/vdp2_spec.json` and the build's own cycle words: PASS.
- `kit/tools/align_gate.py` through `tools/build/align_run.py` (reviewed list `tools/build/align_sites.txt`): 0 hits. The generated lifted code is not scanned; its 32 bit accesses are patched.
- Boot data addresses (`tools/build/check_boot_data.py`, AvP's, with `fixlib.py` for the SGL libraries): ok.
- Not run: `loader_replay.py` (no round files), the strict emulator copy, the latch model (no display register writes mid frame yet).

## Not done (resume list)

1. **Tiles and scroll layers.** Nothing from the gfx ROM is on the disc. Needs the codec/stages lanes: hrd tiles in the cart, scroll 1/2/3 to VDP2 from graphics RAM, palettes to CRAM. The cart is
   full with the 4 MB ROM image; the plan is a page-compacted ROM image (a 4 KB page table in place of the 64 KB one, ROM pages chosen by a data-read census, noting the start-up
   checksum touches every 4 KB) and then the art.
2. **The 0x4b5e jump** and then more of the attract loop; function coverage needs a free-running host harness (no golden inputs) to list every function for attract without iterating on Yaba.
3. Check the object geometry (x/y bias, view window) against MAME stills once tiles exist.
4. Hot code placement (AvP's `place_fn`), timing lines on the readout (`SAT_READOUT`, build.py `--readout`, today shows vblank count, game frame and object count; off by default, the fatal screen is always on), EEPROM save, QSound.
5. Title by pad: the pad path is in (SMPC, coin on L, start on Start) but was not exercised: the run stops before the title in the default build, and no pad bot was run (the MCP has `pad_set`).
