! M16 trial 4. Only enter after rk_room has failed.
! .text begins at 0x06010a00. Keep the delay slot identical on success.
! A tag is eight bytes. No valid 256-byte unit index has bit 15 set.
! The single writer can hide candidates from rk_in until a span is known.
    .text
    .global entry
entry:
    mov r0,r12
probe:
    mov.w @r13,r1
    tst r1,r1
    bt next
    mov.w @(2,r13),r0
    mov.l mine,r1
    jsr @r1
    extu.w r0,r4
    tst r0,r0
    bf hide
    mov.w r0,@r13
next:
    cmp/eq r10,r13
    bt exhausted
    bra probe
    add #-8,r13
exhausted:
    bra finish
    mov r12,r0
hide:
    mov.w @(2,r13),r0
    mov #-16,r4
    and r0,r4
    mov #-128,r1
    shll8 r1
    xor r1,r0
    mov.w r0,@(2,r13)
    mov.l check,r1
    nop
    .org 0x34
invoke:
    jsr @r1
    mov r8,r5
finish:
    mov.l target,r1
    jmp @r1
    mov r0,r12
    .org 0xb0
mine: .long 0x0601067c
    .org 0xcc
target: .long decide
    .org 0xd8
check: .long 0x060107a0

    .section .trial,"ax"
    .global decide
decide:
    mov.l miss,r1
    cmp/eq r1,r12
    bf commit
    cmp/eq r10,r13
    bt commit
    mov.l retry,r1
    jmp @r1
    add #-8,r13
commit:
    mov r12,r6
    add r8,r6
    mov.l limit,r7
    mov.l @(24,r7),r5
    mov #0,r4
    mov.w bit,r3
restore:
    mov.w @(2,r13),r0
    cmp/pz r0
    bt advance
    xor r3,r0
    mov.w r0,@(2,r13)
    mov r0,r2
    mov.w @r13,r0
    shlr8 r0
    shlr2 r0
    shlr2 r0
    and #7,r0
    add r2,r0
    cmp/hs r12,r0
    bf left
    cmp/hs r6,r2
    bt left
remove:
    mov.w r4,@r13
    add #1,r5
    bra advance
    nop
left:
    .if KEEP
    bra advance
    .else
    bra remove
    .endif
    nop
advance:
    add #8,r13
    cmp/eq r7,r13
    bf restore
    mov.l resume,r1
    jmp @r1
    mov.l r5,@(24,r7)
    .balign 4
miss: .long 0x0000ffff
limit: .long 0x002d4d34
retry: .long probe
resume: .long 0x06010a3e
bit: .word 0x8000
