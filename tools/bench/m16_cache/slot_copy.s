! Trial-4 fixed profile. Normal load and store keep all addresses.
! The only new edge is the no-room exit in keep_store, after ctr[4]++.
! This is linked into the unused end of .tele. The slave owns lookup
! state. The indirect lookup's aligned .lw data word starts at keep_load.
! No instruction or jump table is rewritten at runtime.
    .text
    .balign 4
    .global save_spare
save_spare:
    mov r11,r5
    mov r10,r6
    mov.l helper,r0
    jsr @r0
    mov #1,r7
    mov.l idptr,r0
    mov.l @r0,r1
    tst r1,r1
    bt finish
    mov.l slot,r1
    mova active_lookup,r0
    mov.l r0,@r1
finish:
    bra store_return
    nop

    .global active_lookup
active_lookup:
    mov.l idptr,r0
    mov.l @r0,r1
    mov.l mode,r0
    mov.b @r0,r0
    cmp/eq #8,r0
    bf reset
    add #-1,r1
    cmp/eq r4,r1
    bf ordinary
    sts.l pr,@-r15
    mov.l r4,@-r15
    mov.l r5,@-r15
    mov.l original,r0
    jsr @r0
    mov.l r6,@-r15
    mov.l @r15+,r6
    mov.l @r15+,r5
    mov.l @r15+,r4
    lds.l @r15+,pr
    tst r0,r0
    bf done
    mov.l helper,r0
    jmp @r0
    mov #0,r7
done:
    rts
    nop
reset:
    mov.l original,r1
    mov.l slot,r0
    mov.l r1,@r0
ordinary:
    mov.l original,r0
    jmp @r0
    nop
    .balign 4
idptr: .long 0x002d4d78
slot: .long 0x0028e60c
mode: .long 0x260c3285
helper: .long 0x0245ddc0
original: .long 0x0600fdbc
    .global cold_end
cold_end:
    .org 0x526
store_exit:
    bra save_spare
    mov r9,r4
    .org 0x590
store_return:
