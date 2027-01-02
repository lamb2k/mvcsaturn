! SH-2 rk_place. Cursor counts 67 arena pages then descending pool pages.
! Use the original arena order. In pools with at least 64 pages, exchanging
! the first two 32-page bands is a permutation, including on cursor retries.
! r1 = pool_n, r8 = cursor pointer, r12 = arena base page plus 66.
! Only the initial 24 bytes and final 20 bytes are used from this section.
    .text
    .global entry
entry:
    mov.l @r8,r0
    mov r1,r3
    add #67,r3
    cmp/hi r0,r3
    bf/s full
    mov #66,r3
    cmp/hi r3,r0
    bf/s arena
    mov r12,r4
    bra pool
    mov r1,r4
arena:
    sub r0,r4
scale:
    .org 0x2c
full:
    .org 0x71c
pool:
    add #-67,r0
    mov #64,r3
    cmp/hs r3,r0
    bt/s page
    cmp/hs r3,r4
    bf page
    xor #MASK,r0
page:
    add #-1,r4
    bra scale
    sub r0,r4
