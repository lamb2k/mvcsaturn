/* Result ids. One list read by the C code (enum) and by tools/probe/readres.py (parsed with a regex): keep each line as
   `X(NAME, 0xID, "unit or note")`. Values are 32 bit words stored by probe_rec() in the results block at 0x060F0000. */
#define PROBE_IDS \
 X(ID_MAGIC,        0x0001, "0x4D564350 MVCP when the block is valid") \
 X(ID_BUILD,        0x0002, "build number") \
 X(ID_CLOCK,        0x0003, "Hz assumed for cycles (NTSC 320 wide master clock)") \
 X(ID_FRT_DIV,      0x0004, "FRT divider") \
 X(ID_STAGE,        0x0005, "last finished stage: 1 vdp1, 2 tiles, 3 placement, 9 all done") \
 X(ID_CCR_ON,       0x0006, "CCR value written for cache on") \
 X(ID_DMA_OK,       0x0007, "1 when the SCU DMA into VDP1 VRAM read back exact") \
 X(ID_VBL_PER_S,    0x0008, "vblanks counted in 1 s of FRT time (60 NTSC)") \
 X(ID_VDP1_BASE,    0x1000, "case c at 0x1000 + 16 c: +0 cmds +1 draw us mean +2 max +3 min +4 pictures +5 vblanks +6 fps x100 +7 build cycles per cmd +8 draws seen +9 pixels per frame") \
 X(ID_TILE_BASE,    0x2000, "entry e at 0x2000 + 8 e: +0 cyc/tile src high RAM +1 cart cached +2 cart through +3 compressed bytes +4 check ok +5 decode+copy to VDP1 cyc/tile") \
 X(ID_COPY_BASE,    0x2F00, "copy baselines, see PROBE-1.md") \
 X(ID_PLACE_BASE,   0x3000, "kernel k at 0x3000 + 16 k + 2 r + t: region r (0 high, 1 low, 2 cart), t 1 = cache-through; cycles per op x100") \
 X(ID_MEM_MISC,     0x3F00, "placement extras")
