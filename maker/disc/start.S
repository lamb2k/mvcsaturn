! start.S : our own start program of the disc, at 0x06002e80. The console runs it after the licence screen; the first file (0.BIN) is loaded already.
! It leaves the picture chips as our loader and game were tested with, then jumps to the loader. Written from the public description of the chips and our own measurements (n13/TESTS.txt, E1); the old start program was not read.
        .text
        .align 2
start:  mov.l   stack,r15
        mov     #0,r0
        mov.l   pic,r1          ! VDP2 memory 0x05e08004-0x05e1dfff (the ROM's own picture and what the power-on left there): zero
        mov.w   npic,r2
1:      mov.l   r0,@-r1
        dt      r2
        bf      1b
        mov.l   col0,r1         ! its colours, 0x05f00020-0x1ff and 0x05f00820-0x9ff
        mov     #120,r2
2:      mov.l   r0,@-r1
        dt      r2
        bf      2b
        mov.l   col1,r1
        mov     #120,r2
3:      mov.l   r0,@-r1
        dt      r2
        bf      3b
        mov.l   list,r1         ! VDP1: whole screen as drawing area, origin top left, end mark
        mov     #24,r2
4:      mov.l   r0,@-r1
        dt      r2
        bf      4b
        mov     #9,r0
        mov.w   r0,@r1
        mov.l   clip,r0
        mov.l   r0,@(20,r1)
        add     #32,r1
        mov     #10,r0
        mov.w   r0,@r1
        add     #32,r1
        mov.w   endm,r0
        mov.w   r0,@r1
        mov.l   ewrr,r1         ! VDP1 clears 320 x 224
        mov.w   ew,r0
        mov.w   r0,@r1
        mov.l   first,r0
        jmp     @r0
        nop
npic:   .word   0x57ff
endm:   .word   0x8000
ew:     .word   0x50df
        .align 2
stack:  .long   0x06001ff0
pic:    .long   0x25e1e000
col0:   .long   0x25f00200
col1:   .long   0x25f00a00
list:   .long   0x25c00060
clip:   .long   0x013f00df
ewrr:   .long   0x25d0000a
first:  .long   0x06004000
