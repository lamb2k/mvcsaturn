! mvc_rfx(a, n), short path as a leaf: same tests, same order as mvc_rfx_long (rt.c); ROMPG[p], sat_gt_idx[p], t[g] are loaded once each. No register saved, no stack.
! Up to the line @@B: 76 bytes behind _sat_fatal. After it: 56 of the 60 bytes behind _IOW16.
        .global _mvc_rfx
        .type   _mvc_rfx, @function
_mvc_rfx:
        mov     r4,r0
        shlr8   r0
        shlr2   r0
        mov.w   .Lrfx5,r1
        and     r1,r0           ! 4 * p
        mov.l   .Lrfx1,r1
        mov.l   @(r0,r1),r2     ! ROMPG[p]
        mov.l   .Lrfx2,r1
        add     r2,r1
        mov.w   .Lrfx6,r2
        cmp/hi  r2,r1           ! a piece frame?
        bf      .Lrfx_long
        mov.l   .Lrfx3,r7
        shlr    r0
        mov.w   @(r0,r7),r1     ! sat_gt_idx[p], below 0x8000
        tst     r1,r1
        bt      .Lrfx_long
        shll8   r1
        shlr    r1              ! 128 * ti
        mov     r4,r0
        shlr2   r0
        shlr2   r0
        shlr    r0
        bra     .Lrfx_b
        and     #126,r0         ! 2 * g
.Lrfx_long:   mov.l   .Lrfx4,r0
        jmp     @r0
        nop
        .align 2
.Lrfx1:    .long   _ROMPG
.Lrfx2:   .long   0xfd859000      ! - ROMD_BASE
.Lrfx3:    .long   _sat_gt_idx
.Lrfx4:  .long   _mvc_rfx_long
.Lrfx5:   .word   0x0ffc
.Lrfx6:    .word   0x207f          ! ROMD_N * 4160 - 1
        .size   _mvc_rfx, .-_mvc_rfx
@@B
        .align 2
_pad2__IOW16:
.Lrfx_b:
        mov.l   .Lrfx7,r2
        add     r2,r1
        mov.w   @(r0,r1),r2     ! o = t[g]
        extu.w  r2,r2
        tst     r2,r2
        bt      .Lrfx_long
        mov     r4,r0
        and     #63,r0          ! r
        mov     r0,r3
        add     r5,r3
        mov     #64,r1
        cmp/hi  r1,r3
        bt      .Lrfx_long
        shll8   r2
        shlr2   r2              ! 64 * o
        add     r2,r0
        mov.l   .Lrfx8,r1
        add     r1,r0
        add     #-60,r7         ! &sat_gran[3]; sat_gt_idx lies 72 behind sat_gran (their order in rt.c)
        mov.l   @r7,r1
        add     #1,r1
        rts
        mov.l   r1,@r7
        .align 2
.Lrfx7:   .long   0x027abf80      ! ROMG_BASE - 128
.Lrfx8:    .long   0x027b5fc0      ! ROMG_ARENA - 64
        .space  4
