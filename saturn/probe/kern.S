! Placement kernels (lane probe). Position independent (relative branches, no absolute literals), so the same bytes
! run from high work RAM, low work RAM or the cart. Code kernels are copied by main.c; data kernels run in place.
    .section .kern,"ax"
    .align 4
    .global _kern_tight, _kern_tight_end
! r4 = iterations. Seven instructions, 14 bytes: one cache line, then hits.
_kern_tight:
    mov     #0,r1
    mov     #1,r2
    mov     #0,r3
1:  add     r2,r1
    xor     r1,r2
    add     r1,r3
    add     #3,r2
    dt      r4
    bf      1b
    rts
    mov     r3,r0
_kern_tight_end:
    .align 4
    .global _kern_cold, _kern_cold_end
! Straight line code, 4096 two byte instructions (8 KB, twice the cache): every call refills every line.
_kern_cold:
    .rept 4096
    add     r1,r2
    .endr
    rts
    mov     r2,r0
_kern_cold_end:
    .align 4
    .global _kern_seq
! r4 = table, r5 = words per pass, r6 = passes. One long read per iteration.
_kern_seq:
    mov     #0,r3
2:  mov     r4,r1
    mov     r5,r2
1:  mov.l   @r1+,r0
    add     r0,r3
    dt      r2
    bf      1b
    dt      r6
    bf      2b
    rts
    mov     r3,r0
    .align 4
    .global _kern_line
! r4 = table, r5 = lines per pass, r6 = passes. One long read per 16 byte line.
_kern_line:
    mov     #0,r3
2:  mov     r4,r1
    mov     r5,r2
1:  mov.l   @r1,r0
    add     #16,r1
    add     r0,r3
    dt      r2
    bf      1b
    dt      r6
    bf      2b
    rts
    mov     r3,r0
    .align 4
    .global _pdata
_pdata:
    .incbin "pdata.bin"
    .align 4
    .global _pdata_end
_pdata_end:
