! Private M16 benchmark. A loader must supply and invalidate whole 8 KiB
! blocks before use. The normal block verifier still runs after the copy.
! r4 = ROMD sector, r5 = bounce buffer, r6 = sector count
    .text
    .global entry, table, copied, fallback
entry:
    mov.l index,r1
    mov.l bank,r2
    mov.w stride,r3
    mov #10,r7
again:
    mov.w @r1+,r0
    cmp/eq r4,r0
    bt found
    dt r7
    bf/s again
    add r3,r2
fallback:
    mov.l read,r0
    jmp @r0
    nop
found:
    mov.w words,r1
    mov r5,r3
copy:
    mov.l @r2+,r0
    mov.l r0,@r3
    dt r1
    bf/s copy
    add #4,r3
copied:
    rts
    mov #0,r0
    .align 2
stride:
    .word 8192
words:
    .word 2048
index:
    .long table+0x20000000
bank:
    .long 0x22734000
read:
    .long 0x0028db08
table:
    .word 4488,7056,7480,4368,8524,6224,5604,5552,4900,6116
