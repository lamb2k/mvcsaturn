! Victim selected after a failed data allocation. Entry from rk_room at 0603e344.
! r1=rk_place, r2=Keep, r3=0, r5=RK_BAD, r6=reuse stamp, r8=incremented counter.
! r9=placement cursor, r11=rk_ctr. PR returns to 0603e34a, original PR on stack.
    .text
    .global entry
entry:
    mov.l @(4,r2),r0
    shlr16 r0
    shlr8 r0
    tst r0,r0
    bf drop
    mov.l clock,r0
    mov.l @r0,r7
    mov.w @(18,r2),r0
    sub r0,r7
    extu.w r7,r7
    mov #2,r0
    cmp/hi r0,r7
    bt drop
    mov #ENABLE,r0
    tst r0,r0
    bt drop
    exts.w r8,r0
    cmp/pz r0
    bt start
    extu.w r8,r0
    mov.w last,r7
    extu.w r7,r7
    cmp/hs r7,r0
    bt drop
    bra defer
    nop
start:
    shll16 r6
    mov.w mark,r0
    extu.w r0,r0
    mov r6,r8
    or r0,r8
defer:
    mov.l out,r0
    jmp @r0
    nop
drop:
    mov.w r3,@r2
    rts
    mov r9,r5
    .align 2
mark: .word 0x8000
last: .word 0x8008
clock: .long 0x002d5034
out: .long 0x0603e35e
