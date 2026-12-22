! Entry for the timing probe. IP.BIN loads 0.BIN at 0x06004000 and jumps to its first byte (lane probe, 2026-11-15).
    .section .text.start,"ax"
    .align 2
    .global _start
_start:
    mov.l   sr_init,r0
    ldc     r0,sr               ! interrupts masked, nothing in the probe uses them
    mov.l   sp_init,r15
    mov.l   bss_s,r1
    mov.l   bss_e,r2
    mov     #0,r0
1:  cmp/hs  r2,r1
    bt      2f
    mov.l   r0,@r1
    bra     1b
    add     #4,r1
2:  mov.l   main_a,r0
    jsr     @r0
    nop
3:  bra     3b
    nop
    .align 2
sr_init: .long 0x000000F0
sp_init: .long 0x060FFFF0
bss_s:   .long __bstart
bss_e:   .long __bend
main_a:  .long _probe_main
