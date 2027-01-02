! Private diagnostic for Trial 4. r3 = expected 16-bit words, r5 = destination,
! r6 = 2 (effect) or 4 (data) sectors, r7 = offset in CD partition 1.
! Return 4096 bytes for the effect reader or zero for the block reader.
! Only these two calls are valid. The recorder aborts on a transfer error.
    .text
    .global entry
entry:
    mov.l r8,@-r15
    sts.l pr,@-r15
    mov r5,r8
    mov r7,r5
    mov.l r3,@-r15
    mov #65,r0
    shll r0
    mov.l r0,@-r15
    mov #0,r0
    mov.l r0,@-r15
    mov #97,r4
    shll8 r4
    mov r6,r7
    mov #1,r6
    mov.l command,r0
    jsr @r0
    shll8 r6
    tst r0,r0
    bf fail
    mov.l flag,r0
    jsr @r0
    mov #2,r4
    tst r0,r0
    bf fail
    mov.l port,r1
    mov.l @(8,r15),r2
read:
    mov.w @r1,r0
    mov.w r0,@r8
    dt r2
    bf/s read
    add #2,r8
    mov #0,r5
    mov.l r5,@(4,r15)
    mov #6,r4
    shll8 r4
    mov #0,r6
    mov.l command,r0
    jsr @r0
    mov #0,r7
    tst r0,r0
    bf fail
    mov.l flag,r0
    mov #64,r4
    jsr @r0
    shll r4
    tst r0,r0
    bf fail
    mov.l reply,r1
    mov.w @r1+,r0
    tst #255,r0
    bf fail
    mov.w @r1,r0
    mov.l @(8,r15),r2
    cmp/eq r0,r2
    bf fail
    mov #16,r0
    shll8 r0
    sub r2,r0
    bra finish
    shll r0
fail:
    mov #-1,r0
finish:
    add #12,r15
    lds.l @r15+,pr
    rts
    mov.l @r15+,r8
    .align 2
command:
    .long 0x06005250
flag:
    .long 0x06005188
port:
    .long 0x25890000
reply:
    .long 0x060065c6
