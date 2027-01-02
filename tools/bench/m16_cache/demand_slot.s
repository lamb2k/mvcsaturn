! M16 synchronous selector, called only from mvc_ovl_call.
! An unavailable cartridge slot falls back to the original low RAM search.
    .text
    .global entry
entry:
    mov r4,r0
    cmp/eq #14,r0
    bf stock
    sts.l pr,@-r15
    ! Match ovl_pick1 through its kind load. Remaining instructions include
    ! the active-call guards, recency rules and the matching five restores.
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov #-1,r7
    mov.w units,r5
    mov.l resume,r3
    jsr @r3
    mov #1,r6
    lds.l @r15+,pr
    mov #12,r1
    cmp/hs r1,r0
    bt/s stock
    mov #14,r4
    rts
    nop
stock:
    mov.l picker,r0
    jmp @r0
    nop
    .align 2
resume:
    .long 0x060145d4
picker:
    .long 0x060227b4
units:
    .word 753
    .align 2
