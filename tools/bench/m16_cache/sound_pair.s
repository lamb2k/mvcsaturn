! Private bench only. Check entry word and exact 928-byte payload before use.
! Entry after normal cache allocation and file open, k and offset remain on original stack.
    .section .entry,"ax"
    .align 2
    .global entry
entry:
    mov.l func,r1
    mov r15,r7
    mov.l @(16,r15),r4
    mov r8,r5
    jsr @r1
    mov r10,r6
    tst r0,r0
    bt alone
    mov.l finish,r1
    jmp @r1
    mov r0,r9
alone:
    mov.l @(24,r15),r7
    mov.l @(16,r15),r1
    shlr8 r7
    mov.l @(40,r15),r4
    shlr r7
    mov.l @(8,r1),r0
    mov.l single,r1
    jmp @r1
    shlr2 r7
    .align 2
func: .long _together
finish: .long 0x28ebb0
single: .long 0x28eb78
    .global _policy
_policy: .long 1
    .section .start,"ax"
    .align 2
    .global install
install:
    mov.l source,r1
    mov.l @r1,r0
    mov.l head,r2
    cmp/eq r2,r0
    bf installed
    mov.l target,r2
    mov.w total,r3
    mov #0,r7
copyloop:
    mov.l @r1,r0
    mov.l r0,@r2
    mov.l r7,@r1
    add #4,r1
    dt r3
    bf/s copyloop
    add #4,r2
installed:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l cont,r0
    jmp @r0
    mov.w limit,r1
    .align 2
total: .word 232
limit: .word 0x4fff
source: .long 0x22498bb0
target: .long 0x202ff5b0
cont: .long 0x060a608c
head: .long 0xd10967f3
