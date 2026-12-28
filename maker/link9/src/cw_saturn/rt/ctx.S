! Task switch, vblank entry, slave entry, exception stubs. Adapted from AvP saturn/rt/ctx.s (owner's own code, lamb2k/avpsaturn).
! Lifted registers live in the global Cpu struct addressed through r14 (-ffixed-r14), so a task switch swaps only the C stack.
    .text
    .align 2
    .global _sat_start
_sat_start:
    mov.l   .Lboot_sp,r15
    mov.l   .Lcpu,r14
    mov.l   .Lmain,r0
    jsr     @r0
    nop
1:  bra     1b
    nop

! Slave SH-2 starts here (BIOS reads 0x06000250). Own stack; interrupts stay masked.
    .global _sat_slave_entry
_sat_slave_entry:
    mov     #-16,r0
    extu.b  r0,r0
    ldc     r0,sr
    mov.l   .Lslave_sp,r15
    mov.l   .Lcpu,r14
    mov.l   .Lslave,r0
    jmp     @r0
    nop

    .global _sat_switch
! void sat_switch(u32 *save_sp, u32 load_sp): callee-saved r8-r13 and pr; r14 is constant
_sat_switch:
    sts.l   pr,@-r15
    mov.l   r13,@-r15
    mov.l   r12,@-r15
    mov.l   r11,@-r15
    mov.l   r10,@-r15
    mov.l   r9,@-r15
    mov.l   r8,@-r15
    mov.l   r15,@r4
    mov     r5,r15
    mov.l   @r15+,r8
    mov.l   @r15+,r9
    mov.l   @r15+,r10
    mov.l   @r15+,r11
    mov.l   @r15+,r12
#ifdef SAT_PACE
    add     #4,r15              ! r13 is the pacing clock (-ffixed-r13), one for the whole game: not switched with the task
#else
    mov.l   @r15+,r13
#endif
    lds.l   @r15+,pr
    rts
    nop

! SCU vblank-in vector. r14 is reloaded (system code may hold it), the body runs on its own stack.
    .global _sat_vblank_entry
_sat_vblank_entry:
    mov.l   r14,@-r15
    mov.l   r0,@-r15
    mov.l   r1,@-r15
    mov.l   r2,@-r15
    mov.l   r3,@-r15
    mov.l   r4,@-r15
    mov.l   r5,@-r15
    mov.l   r6,@-r15
    mov.l   r7,@-r15
    mov.l   r8,@-r15
    sts.l   mach,@-r15
    sts.l   macl,@-r15
    sts.l   pr,@-r15
    mov     r15,r8
    mov.l   .Lirq_sp,r15
    mov.l   .Lcpu,r14
    mov.l   .Lvblank,r0
    mov     r8,r4               /* the saved registers: sat_vblank(sp) finds the interrupted pc at sp[13] and the SR at sp[14] (13 pushed words, then the exception frame: PC at the lower address, SR above it, the order rte pops them) */
    jsr     @r0
    nop
    mov     r8,r15
    lds.l   @r15+,pr
    lds.l   @r15+,macl
    lds.l   @r15+,mach
    mov.l   @r15+,r8
    mov.l   @r15+,r7
    mov.l   @r15+,r6
    mov.l   @r15+,r5
    mov.l   @r15+,r4
    mov.l   @r15+,r3
    mov.l   @r15+,r2
    mov.l   @r15+,r1
    mov.l   @r15+,r0
    mov.l   @r15+,r14
    rte
    nop

! SCU timer 0 vector (the arcade's level 4 raster interrupt, handler 0x564). Same frame as the vblank entry, but the first thing it does is mask every interrupt (sr = 0xf0):
! a vblank (SCU level 15) must not nest into this body, which runs on the same irq stack; it stays pending and is taken after the rte, as the 68000's level 2 waits for level 4.
    .global _sat_raster_entry
_sat_raster_entry:
    mov.l   r0,@-r15
    mov     #-16,r0
    extu.b  r0,r0
    ldc     r0,sr
    mov.l   r14,@-r15
    mov.l   r1,@-r15
    mov.l   r2,@-r15
    mov.l   r3,@-r15
    mov.l   r4,@-r15
    mov.l   r5,@-r15
    mov.l   r6,@-r15
    mov.l   r7,@-r15
    mov.l   r8,@-r15
    sts.l   mach,@-r15
    sts.l   macl,@-r15
    sts.l   pr,@-r15
    mov     r15,r8
    mov.l   .Lirq_sp,r15
    mov.l   .Lcpu,r14
    mov.l   .Lraster,r0
    jsr     @r0
    nop
    mov     r8,r15
    lds.l   @r15+,pr
    lds.l   @r15+,macl
    lds.l   @r15+,mach
    mov.l   @r15+,r8
    mov.l   @r15+,r7
    mov.l   @r15+,r6
    mov.l   @r15+,r5
    mov.l   @r15+,r4
    mov.l   @r15+,r3
    mov.l   @r15+,r2
    mov.l   @r15+,r1
    mov.l   @r15+,r14
    mov.l   @r15+,r0
    rte
    nop

#ifdef SAT_PALTRAP
! Palette mark traps (lane palfit, docs/notes/lanes/85-palfit.md). The lifter's small mark form is `trapa #32` (a store of 1 or 2 bytes at the address in r0), `trapa #33` (a long store at r0), `trapa #34` (a run of r1 bytes at r0): 2 bytes
! of code a site against about 11 for the call. The compiler sees an asm that clobbers nothing but memory, so the stub keeps every register it may rely on (r0 to r7 and pr here: the C marks use no others) and calls the same C function as
! the call form (rt.c sat_pald_m1, sat_pald_m4, sat_pald_markn), so the two forms mark alike. Vectors 32 to 34 are trap vectors of the SH-2 vector table (rt.c irq_on). The PC relative loads are not in a delay slot.
    .global _sat_ptrap_m1
    .global _sat_ptrap_m4
    .global _sat_ptrap_mn
    .global _sat_ptrap_none
_sat_ptrap_m1:
    mov.l   r2,@-r15
    mov.l   .Lpm1,r2
    bra     .Lptrap
    nop
_sat_ptrap_m4:
    mov.l   r2,@-r15
    mov.l   .Lpm4,r2
    bra     .Lptrap
    nop
_sat_ptrap_mn:
    mov.l   r2,@-r15
    mov.l   .Lpmn,r2
.Lptrap:
    mov.l   r0,@-r15
    mov.l   r1,@-r15
    mov.l   r3,@-r15
    mov.l   r4,@-r15
    mov.l   r5,@-r15
    mov.l   r6,@-r15
    mov.l   r7,@-r15
    sts.l   pr,@-r15
    mov     r0,r4
    jsr     @r2
    mov     r1,r5
    lds.l   @r15+,pr
    mov.l   @r15+,r7
    mov.l   @r15+,r6
    mov.l   @r15+,r5
    mov.l   @r15+,r4
    mov.l   @r15+,r3
    mov.l   @r15+,r1
    mov.l   @r15+,r0
    mov.l   @r15+,r2
    rte
    nop
_sat_ptrap_none:                 ! negative control (-DPAL_NEG_TRAP): the small form marks nothing
    rte
    nop
    .align 2
.Lpm1:     .long _sat_pald_m1
.Lpm4:     .long _sat_pald_m4
.Lpmn:     .long _sat_pald_markn
#endif

! CPU exceptions: record the stacked PC, then stop. Vector number comes from which stub ran.
    .global _sat_exc_illegal
    .global _sat_exc_slot
    .global _sat_exc_addr
_sat_exc_illegal:
    bra     .Lexc
    mov     #4,r4
_sat_exc_slot:
    bra     .Lexc
    mov     #6,r4
_sat_exc_addr:
    mov     #9,r4
.Lexc:
    mov.l   @r15,r5
    sts     pr,r6
    mov.l   .Lcpu,r14
    mov.l   .Lexcc,r0
    jmp     @r0
    nop
    .align 2
.Lslave_sp: .long _sat_slave_stack+1024
.Lslave:   .long _sat_slave_main
.Lexcc:    .long _sat_exception
.Lboot_sp: .long _sat_boot_stack+8192
.Lirq_sp:  .long _sat_irq_stack+8192
.Lcpu:     .long _sat_cpu
.Lmain:    .long _sat_main
.Lvblank:  .long _sat_vblank
.Lraster:  .long _sat_raster
