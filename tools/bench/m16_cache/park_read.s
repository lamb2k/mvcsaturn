! Private Ymir M16 probe. The recorder selects a staged four-sector
! range in CD partition 1 and supplies its offset in r7. r5 = destination.
! These two loader subroutines and the reply area are specific to Trial 4.
! The recorder aborts on any error. Do not install as a production reader.
    .text
    .global entry
entry:
    mov.l r8,@-r15
    mov.l r9,@-r15
    sts.l pr,@-r15
    mov r5,r8
    mov r7,r5
    mov.l command,r9
    mov #65,r0
    shll r0
    mov.l r0,@-r15
    mov #0,r0
    mov.l r0,@-r15
    mov #97,r4
    shll8 r4
    mov #1,r6
    shll8 r6
    jsr @r9
    mov #4,r7
    tst r0,r0
    bf fail
    mov.l flag,r0
    jsr @r0
    mov #2,r4
    tst r0,r0
    bf fail
    mov.l port,r1
    mov #16,r2
    shll8 r2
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
    jsr @r9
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
    mov #16,r2
    shll8 r2
    cmp/eq r0,r2
    bt/s finish
    mov #0,r0
fail:
    mov #-1,r0
finish:
    add #8,r15
    lds.l @r15+,pr
    mov.l @r15+,r9
    mov.l @r15+,r8
    rts
    nop
    .align 2
command:
    .long 0x06005250
flag:
    .long 0x06005188
port:
    .long 0x25890000
reply:
    .long 0x060065c6
