! bgdmark.S (lane completion, 2026-12-21): the map mark of the lifter's LIFT_BGDCALL sites as a call, made AFTER the store.
!   void sat_bgd_m1(u32 a)   a store of 1 or 2 bytes at the 68000 address a: marks its 128 byte granule of 0x908000..0x91ffff
!   void sat_bgd_m4(u32 a)   a store of 4 bytes: marks the granule of a and of a + 2
! Same rule and order as the inline BGD_MARK (lift68k.py) and saturn/gfx/sat_bgcells.h: cell (the caller), then the granule byte, then sat_bgd_any.
! Changes r0 to r3, r4 (m4) and T, nothing else: r14 (the lifted code's fixed register), r8 to r13, macl, mach and gbr stay. No state of its own, so an interrupt
! that marks in the middle of a mark (the lifted 68000 handler) changes nothing: every store here writes the constant 1.
    .section .text.bgdmark,"ax"
    .align 2
    .global _sat_bgd_m1
    .global _sat_bgd_m4
_sat_bgd_m4:
    sts.l   pr,@-r15
    bsr     _sat_bgd_m1
    nop
    lds.l   @r15+,pr
    add     #2,r4                ! then the second word, as m1
_sat_bgd_m1:
    mov.l   .Lbase,r1            ! -0x908000 << 8: the shift drops the upper byte of the 68000 address
    mov     r4,r0
    shll8   r0
    add     r1,r0
    mov.l   .Llen,r1             ! 0x18000 << 8
    cmp/hs  r1,r0
    bt      .Lout
    shlr8   r0
    shlr2   r0
    shlr2   r0
    shlr2   r0
    shlr    r0                   ! granule = offset >> 7
    mov.l   .Lbgd,r1
    mov     #1,r2
    mov.b   r2,@(r0,r1)
    mov.l   .Lany,r1
    rts
    mov.l   r2,@r1
.Lout:
    rts
    nop
    .align 2
.Lbase: .long 0x6f800000         ! (0 - 0x908000) << 8, 32 bits
.Llen:  .long 0x01800000
.Lbgd:  .long _sat_bgd
.Lany:  .long _sat_bgd_any
