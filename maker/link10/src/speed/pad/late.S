! IN3: the late INTBACK in asm (speed lane). Behaviour as IN2's C (pad_in2.c, PAD_LATE); uses r0 to r5 only.
	.pushsection .text
	.align 2
	.global _sat_pad_pl_vbl
_sat_pad_pl_vbl:		! vblank, SMPC idle, no reset: one issued late in flight -> pl_fly 0; else INTBACK, pl_fly 2
	mov.l	Lfly,r1
	mov.b	@r1,r0
	cmp/eq	#1,r0
	bf.s	Lsf
	mov	#2,r4
	mov	#0,r0
	rts
	mov.b	r0,@r1
	.global _sat_pad_pl_arm
_sat_pad_pl_arm:		! each vblank: install the vector and level; a field of 40000 to 65000 FRC counts arms compare A at 3/4 of it, else the interrupt is off
	mov.w	Lfe10,r1
	mov.b	@(2,r1),r0
	extu.b	r0,r2
	mov.b	@(3,r1),r0
	shll8	r2
	extu.b	r0,r0
	or	r0,r2		! r2 now
	mov.l	Lfrc,r3
	mov.w	@r3,r0
	mov.w	r2,@r3
	mov	r2,r3
	sub	r0,r3
	extu.w	r3,r3		! r3 d
	mov.l	Lvec,r4
	mova	_sat_pad_late_isr,r0
	mov.l	r0,@r4
	add	#80,r1		! fe60 IPRA
	mov	#110,r0
	mov.b	r0,@(7,r1)	! fe67 VCRD
	mov.b	@r1,r0
	and	#-16,r0
	or	#13,r0
	mov.b	r0,@r1
	add	#-80,r1
	mov.l	Lm40k,r4
	add	r3,r4
	mov.w	L25k,r5
	cmp/hi	r5,r4
	bt.s	Loff
	mov	#1,r0
	add	r3,r2
	shlr2	r3
	sub	r3,r2		! now + d - d/4
	mov.b	@(7,r1),r0
	and	#-17,r0
	mov.b	r0,@(7,r1)	! TOCR: OCRA
	mov	r2,r0
	shlr8	r0
	mov.b	r0,@(4,r1)
	mov	r2,r0
	mov.b	r0,@(5,r1)
	mov.b	@(1,r1),r0
	and	#-9,r0
	mov.b	r0,@(1,r1)
	mov	#9,r0
Loff:	rts
	mov.b	r0,@r1		! TIER
	.align 2
	.global _sat_pad_late_isr
_sat_pad_late_isr:		! FRT compare A (vector 0x6e, level 13): INTBACK unless one issued late is in flight or the SMPC is busy, pl_fly 1
	mov.l	r0,@-r15
	mov.l	r1,@-r15
	mov.l	r4,@-r15
	sts.l	pr,@-r15
	mov.w	Lfe10,r1
	mov.b	@(1,r1),r0
	and	#-9,r0
	mov.b	r0,@(1,r1)
	bsr	Lchk
	mov	#1,r4
	lds.l	@r15+,pr
	mov.l	@r15+,r4
	mov.l	@r15+,r1
	mov.l	@r15+,r0
	rte
	nop
Lchk:
	mov.l	Lfly,r1
	mov.b	@r1,r0
	cmp/eq	#1,r0
	bt	L9
Lsf:
	mov.l	Lsr,r1
	mov.b	@(2,r1),r0
	tst	#1,r0
	bf	L9
	add	#-96,r1
	mov	#0,r0
	mov.b	r0,@r1
	mov	#10,r0
	mov.b	r0,@(2,r1)
	mov	#-16,r0
	mov.b	r0,@(4,r1)
	mov	#1,r0
	add	#98,r1
	mov.b	r0,@r1
	mov	#16,r0
	add	#-68,r1
	mov.b	r0,@r1
	mov.l	Lfly,r1
	mov.b	r4,@r1
L9:	rts
	nop
Lfe10:	.word	0xfe10
L25k:	.word	25000
	.align 2
Lfly:	.long	_sat_pad_pl_fly
Lsr:	.long	0x20100061
Lfrc:	.long	_sat_pad_pl_frc
Lvec:	.long	0x060001b8
Lm40k:	.long	-40000
	.popsection
