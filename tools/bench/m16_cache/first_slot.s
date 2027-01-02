! Trial 4 with slot_copy.s installed. The caller already saved PR.
! First encounters can use an empty spare copy. Repeat reads keep the
! original slot decision and normal store, including the no-room path.
    .text
    .global entry
entry:
    tst r0,r0
    bf ordinary
    mov.w limit,r1
    cmp/hi r1,r10
    bt leave
    mov.l lower,r1
    cmp/hs r1,r8
    bf leave
    mov.l upper,r1
    cmp/hs r1,r8
    bt leave
    mov.l mode,r1
    mov.b @r1,r0
    cmp/eq #8,r0
    bf leave
    mov.l enabled,r1
    mov.l @r1,r0
    tst r0,r0
    bt leave
    mov.l saved,r1
    mov.l @r1,r0
    tst r0,r0
    bf leave
    mov #ENABLE,r0
    tst r0,r0
    bt leave
    mov r9,r4
    mov r8,r5
    mov r10,r6
    mov.l helper,r1
    jsr @r1
    mov #1,r7
    mov.l saved,r1
    mov.l @r1,r0
    add #-1,r0
    cmp/eq r9,r0
    bf leave
    mov.l lookup,r1
    mov.l active,r0
    mov.l r0,@r1
leave:
    mov.l done,r1
    jmp @r1
    nop
ordinary:
    mov.l slot,r1
    jsr @r1
    mov r8,r4
    mov.l resume,r1
    jmp @r1
    nop
limit: .word 20480
    .balign 4
lower: .long 0x00200000
upper: .long 0x00300000
mode: .long 0x260c3285
enabled: .long 0x0028e664
saved: .long 0x002d4d78
helper: .long 0x0245ddc0
lookup: .long 0x0028e60c
active: .long 0x0600f16c
done: .long 0x0028e5ce
slot: .long 0x0028c2ac
resume: .long 0x0028e578
