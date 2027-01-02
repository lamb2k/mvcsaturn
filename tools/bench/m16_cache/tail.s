! Raw sector cache experiment. Enter with rk_put arguments and rk_store's PR.
! Only the third bounce sector of a three-sector piece can use this format.
    .text
    .global entry
entry:
    mov.l third,r1
    cmp/eq r1,r5
    bf normal
    ! 0xf000 is divisible by three. Test the low half of tag * inverse(3).
    mov.w inverse,r2
    mulu.w r4,r2
    mov.w limit,r3
    sts macl,r2
    extu.w r2,r2
    cmp/hi r3,r2
    bt normal
    mov r5,r2
    add #64,r2
    mov.w padding,r3
check:
    mov.l @r2+,r0
    tst r0,r0
    bf normal
    dt r3
    bf check
    mov.l mask,r1
    and r1,r4
normal:
    mov.l put,r1
    jmp @r1
    nop
inverse: .word 0xaaab
limit:   .word 0x5555
padding: .word 496
    .balign 4
third: .long 0x202ef4f8
mask:  .long 0xffff - KEEP * 0x7000
put:   .long 0x0601091c

! Raw branch of rk_whole. r1 is the source and r3 points to rom_tl.
    .org 0x48
    .global expand
expand:
    mov r4,r0
    shlr8 r0
    and #0xf0,r0
    tst #0x70,r0
    bt/s copy
    mov #64,r2
    mov.w full,r2
copy:
    dt r2
    mov.l @r1+,r7
    mov.l r7,@r3
    bf/s copy
    add #4,r3
    tst #0x70,r0
    bf done
    mov.w rest,r2
    mov #0,r7
clear:
    dt r2
    mov.l r7,@r3
    bf/s clear
    add #4,r3
done:
    rts
    nop
full: .word 512
rest: .word 448
