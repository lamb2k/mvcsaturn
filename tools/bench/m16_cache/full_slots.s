! Private M16 experiment. Replace only the asynchronous picker pointer
! at 06016e5c in the fixed 12-slot build. Keep real loads on the normal path.
! The caller holds the critical section and has already drained pending reads.
! The special intro admission for group 10 must still see the chosen slot.
    .text
    .global entry
entry:
    mov r4,r0
    cmp/eq #10,r0
    bt original
    mov.l slots,r1
    mov #12,r2
again:
    mov.w @r1+,r0
    cmp/eq #-1,r0
    bt original
    dt r2
    bf again
    mov #-1,r0
    rts
    extu.b r0,r0
original:
    mov.l picker,r0
    jmp @r0
    nop
    .align 2
slots:
    .long 0x06019b04
picker:
    .long 0x060227b4
