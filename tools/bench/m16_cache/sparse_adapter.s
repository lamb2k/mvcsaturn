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
    mov.l r4,@-r15
    mov.l r5,@-r15
    sts.l pr,@-r15
    mov r5,r6
    mov r4,r5
    mov.l mask,r0
    and r0,r5
    mov.l irq,r7
    mov.l @r7,r7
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
hit:
    rts
    nop
miss:
    mov.l original,r0
    jmp @r0
    nop
    .align 2
ccr: .long 0xfffffe92
first: .long entry
mask: .long 0x003fffff
irq: .long 0x060e03f4
table: .long 0x0273f010
reader: .long _sparse_read
original: .long 0x0601716c
