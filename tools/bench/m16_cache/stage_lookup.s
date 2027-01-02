! Trial 4 diagnostic. r4 is the original ROMD sector, r5 the destination,
! r6 the sector count. rb_read issues exactly four sectors at a time.
! Gate on first music start. Preserve r4-r6 for the ordinary path.
    .text
    .global lookup
lookup:
    mov.l gate,r0
    mov.l @r0,r0
    tst r0,r0
    bt miss
    mova sectors,r0
    mov #32,r7
next:
    mov.w @r0+,r1
    cmp/eq r4,r1
    bt/s hit
    add #-1,r7
    tst r7,r7
    bf next
miss:
    mov.l normal,r0
    jmp @r0
    nop
hit:
    mov.l reader,r0
    jmp @r0
    shll2 r7
    .align 2
gate:
    .long 0x002ff0d0
normal:
    .long 0x0028db08
reader:
    .long 0x06026b84
sectors:
! Search in reverse so the remaining count is the forward slot index.
    .word 8900,8868,8524,8248,8244,8240,8236,8220
    .word 8096,7064,7056,7048,6896,6884,6880,6836
    .word 6116,6068,5604,5552,5424,5420,5416,4900
    .word 4528,4488,4484,4368,4356,4328,4316,3916
