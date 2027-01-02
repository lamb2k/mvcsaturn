! Trial 4, after ovl_done. r0 is the original keep_again result.
! r8 = destination, r9 = group, r10 = length. The caller saved PR.
! Neither ovl_fix nor the decision to run a group in place changes.
    .text
    .global entry
entry:
    tst r0,r0
    bf ordinary
    mov.l mode,r1
    mov.b @r1,r0
    cmp/eq #8,r0
    bf leave
    mov.l lower,r1
    cmp/hs r1,r8
    bf leave
    mov.l upper,r1
    cmp/hs r1,r8
    bt leave
    mov.w limit,r1
    cmp/hi r1,r10
    bt leave
    mov.l table,r1
    mov #32,r2
scan:
    mov.w @r1,r0
    tst r0,r0
    bf leave
    dt r2
    bf/s scan
    add #20,r1
! keep_run checks pool ownership, contiguity and saved entries.
    mov.w round,r4
    add r10,r4
    shlr8 r4
    shlr2 r4
    mov.l room,r1
    jsr @r1
    shlr2 r4
    cmp/pz r0
    bf leave
    mov #ENABLE,r0
    tst r0,r0
    bt leave
ordinary:
    mov.l slot,r1
    jsr @r1
    mov r8,r4
    mov.l resume,r1
    jmp @r1
    nop
leave:
    mov.l done,r1
    jmp @r1
    nop
    .balign 4
limit: .word 20480
round: .word 4095
lower: .long 0x00200000
upper: .long 0x00300000
mode: .long 0x260c3285
table: .long 0x002d4d98
room: .long 0x0600f434
slot: .long 0x0028c2ac
resume: .long 0x0028e578
done: .long 0x0028e5ce
