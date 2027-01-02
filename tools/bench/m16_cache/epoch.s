! Restart the failed-placement counter on a keep hit OR a successful keep store.
! 0603e312..0603e32d in the failed rk_place / battle only path.
    .text
    .global entry
    nop
entry:
    mov.l .Lrk,r11
    mov.l .Lkeep,r3
    mov.l @(16,r11),r6
    mov.l @r3,r8
    mov.l @(4,r3),r2
    add r2,r8
    add #1,r6
    mov r6,r2
    shlr16 r2
    extu.w r8,r8
    cmp/eq r8,r2
    bf/s .Lsave
    shll16 r8
    mov r6,r8
.Lsame:
    .set .Lsave,entry+0x4c
    .set .Lrk,entry+0x6e
    .set .Lkeep,entry+0x72
