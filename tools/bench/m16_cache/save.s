! SH-2 cache experiment. On successful program store alone, cancel an already pending
! eviction (four or more unsuccessful placements). Retain the reuse stamp.
    .text
    .global deferred
deferred:
    mov.l pressure,r2
    mov #4,r3
    mov.w @r2,r0
    extu.w r0,r0
    cmp/hs r3,r0
    bf/s restore
    mov #0,r0
    mov.w r0,@r2
restore:
    bra continuation
    mov.w @(2,r13),r0
    .align 2
pressure:
    .long 0x002d4d46
    .org 0x50e
    .global redirect
redirect:
    bra deferred
    mov.l @(4,r9),r1
continuation:
