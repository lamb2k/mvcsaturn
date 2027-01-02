! Private, measured Trial 4 reader adapter. Address map supplied by test harness.
    .text
    .global entry
    .global cold
    .global afterread
    .global miss
    .global hit
cold:
    mov.l ccr,r1
    mov #17,r0
    mov.b r0,@r1
    mov.l first,r0
    jmp @r0
    nop
entry:
    mov r4,r0
    and #63,r0
    add r5,r0
    mov #64,r2
    cmp/hi r2,r0
    .ifdef CROSS
    bt splitread
    .else
    bt miss
    .endif
    mov r4,r1
    shlr2 r1
    shlr2 r1
    shlr2 r1
    extu.w r1,r1
    mov r1,r0
    .ifdef WIDE
    and #31,r0
    .else
    and #7,r0
    .endif
    shll2 r0
    mov.l tags,r2
    mov.l @(r0,r2),r3
    add #1,r1
    cmp/eq r1,r3
    bt found
    mov.l r4,@-r15
    mov.l r5,@-r15
    sts.l pr,@-r15
    mov r4,r5
    mov.l mask,r0
    and r0,r5
    mov #64,r6
    mov #0,r7
    mov.l table,r4
    mov.l reader,r1
    jsr @r1
    nop
afterread:
    lds.l @r15+,pr
    mov.l @r15+,r5
    mov.l @r15+,r4
    tst r0,r0
    bt miss
    mov.l lines,r2
    mov.w slotmask,r1
    and r4,r1
    add r1,r2
    mov #16,r3
copy:
    mov.l @r0+,r1
    mov.l r1,@r2
    dt r3
    bf/s copy
    add #4,r2
    mov r4,r1
    shlr2 r1
    shlr2 r1
    shlr2 r1
    extu.w r1,r1
    mov r1,r0
    .ifdef WIDE
    and #31,r0
    .else
    and #7,r0
    .endif
    shll2 r0
    add #1,r1
    mov.l tags,r2
    mov.l r1,@(r0,r2)
found:
    mov.w lowbits,r0
    and r4,r0
    mov.l lines,r1
    add r1,r0
hit:
    rts
    nop
miss:
    mov.l original,r0
    jmp @r0
    nop
    .ifdef CROSS
! The immediate consumer can use the reader's result directly. Never tag
! a partial line or copy beyond the last byte of a direct slot.
    .global aftersplit
splitread:
    mov.l r4,@-r15
    mov.l r5,@-r15
    sts.l pr,@-r15
    mov r5,r6
    mov r4,r5
    mov.l addr_mask,r0
    and r0,r5
    mov #0,r7
    mov.l table,r4
    mov.l reader,r1
    jsr @r1
    nop
aftersplit:
    lds.l @r15+,pr
    mov.l @r15+,r5
    mov.l @r15+,r4
    tst r0,r0
    bt miss
    bra hit
    nop
    .align 2
addr_mask: .long 0x003fffff
    .endif
    .align 2
    .ifdef WIDE
slotmask: .word 1984
lowbits: .word 2047
    .else
slotmask: .word 448
lowbits: .word 511
    .endif
ccr: .long 0xfffffe92
first: .long entry
mask: .long 0x003fffc0
    .ifdef WIDE
    .ifdef SHARED
tags: .long 0x02750700
lines: .long 0x02750800
    .else
tags: .long 0x02751700
lines: .long 0x02751800
    .endif
    .else
tags: .long 0x02751680
lines: .long 0x02751700
    .endif
table: .long 0x0273f010
reader: .long _sparse_read
original: .long 0x0601716c
