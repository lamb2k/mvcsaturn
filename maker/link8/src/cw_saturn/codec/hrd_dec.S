! hrd tile decoder in SH-2 assembly (lane codec, 2026-11-15). Original code. Same format and result as hrd_dec in tilecodec.h (the C is the reference).
! void hrd_dec_asm(const u8 *blob /*r4, 2 byte aligned*/, u8 *dst /*r5, 4 byte aligned, 128 B*/, const u32 *hd /*r6*/)
! Uses r0-r3 and r7 only (caller-saved). r2 = plane A (payload flags), r3 = plane B, bit 31 = next half; shll puts the bit in T.
! Per half: shll r2 / bf/s (no payload) with the B shift in the delay slot, so T holds the B bit on both paths.
	.text
	.align 2
	.global _hrd_dec_asm

.macro HALF base, disp, pbase, pdisp
	shll	r2
	bf/s	1f
	shll	r3
	bt	2f
	mov.w	@r4+,r0
	mov.l	@(r0,r6),r1
	bra	9f
	mov.l	r1,@(\disp,\base)
2:	mov.w	@r4+,r1
	mov.w	@r4+,r0
	shll16	r1
	extu.w	r0,r0
	or	r0,r1
	bra	9f
	mov.l	r1,@(\disp,\base)
1:	bt/s	3f
	mov.l	@(\pdisp,\pbase),r1
	mov	#0,r1
3:	mov.l	r1,@(\disp,\base)
9:
.endm

.macro HALF0 base, disp
	shll	r2
	bf/s	1f
	shll	r3
	bt	2f
	mov.w	@r4+,r0
	mov.l	@(r0,r6),r1
	bra	9f
	mov.l	r1,@(\disp,\base)
2:	mov.w	@r4+,r1
	mov.w	@r4+,r0
	shll16	r1
	extu.w	r0,r0
	or	r0,r1
	bra	9f
	mov.l	r1,@(\disp,\base)
1:	mov	#0,r1
	mov.l	r1,@(\disp,\base)
9:
.endm

_hrd_dec_asm:
	mov.w	@r4+,r2
	mov.w	@r4+,r1
	shll16	r2
	extu.w	r1,r1
	or	r1,r2
	mov.w	@r4+,r3
	mov.w	@r4+,r1
	shll16	r3
	extu.w	r1,r1
	or	r1,r3
	mov	r5,r7
	add	#64,r7
	HALF0	r5,0
	HALF0	r5,4
	HALF	r5,8,r5,0
	HALF	r5,12,r5,4
	HALF	r5,16,r5,8
	HALF	r5,20,r5,12
	HALF	r5,24,r5,16
	HALF	r5,28,r5,20
	HALF	r5,32,r5,24
	HALF	r5,36,r5,28
	HALF	r5,40,r5,32
	HALF	r5,44,r5,36
	HALF	r5,48,r5,40
	HALF	r5,52,r5,44
	HALF	r5,56,r5,48
	HALF	r5,60,r5,52
	HALF	r7,0,r5,56
	HALF	r7,4,r5,60
	HALF	r7,8,r7,0
	HALF	r7,12,r7,4
	HALF	r7,16,r7,8
	HALF	r7,20,r7,12
	HALF	r7,24,r7,16
	HALF	r7,28,r7,20
	HALF	r7,32,r7,24
	HALF	r7,36,r7,28
	HALF	r7,40,r7,32
	HALF	r7,44,r7,36
	HALF	r7,48,r7,40
	HALF	r7,52,r7,44
	HALF	r7,56,r7,48
	HALF	r7,60,r7,52
	rts
	nop
