! SPDX-License-Identifier: MIT
! mvt6_v2.S (lane vlc2, 2026-11-18, docs/notes/RUNTIME.md section 62): the MVT6 tile decoder, bit stream part, on the SH2ZAM vlc-2 decode step, in SH-2 assembly. Original code except STEP, which is the instruction sequence of
! sh2z_vlc2_decode (third_party/SH2ZAM saturn/include/sh2zam/vlc2_experimental.h, tag vlc-2, MIT, SH2ZAM Contributors) with the registers fixed by hand (the C compiler can not keep the reader and the caller's pointers in registers at once).
! The same decoder in C on the library step is rows_v2 in mvt6.c (-DMVT6_VLC2 without -DMVT6_V2ASM); both read table layout 1 (tools/gfx/mvt6_vlc2.py).
! void mvt6_rows_v2(Mvt6 *m /*r4*/, const u8 *sp /*r5, the first stream byte: any address*/, u8 *dst /*r6, 4 byte aligned, 128 B*/)
! Preserves r8 to r13 (r14 is -ffixed in the console build and is never touched here). Uses r0 to r7 and the stack. MACH, MACL, T are clobbered (the step).
!
! Registers: r0 scratch, r1 bits (vlc-2 reader), r2 symbol, r3 table, r4 cnt (vlc-2 reader), r5 pointer to the half above (zero16 in the frame for the first row), r6 f (step scratch), r7 rows left, r8 stream pointer (reader p),
! r9 pointer to the half being written, r10 sh2z_vlc2_consts (reader k), r11 map + 256 (signed 16 bit distances to the pair blocks), r12 left nibble, r13 class table + 128 (signed byte index, value 16 * class - 128, so class | nibble indexes the map).
! Frame (r15+): 0 row table of the context, 4 m, 8 dictionary, 12 -, 16 rowt, 20 dictt, 24..39 zero16.
	.text
	.align 2
	.global _mvt6_rows_v2

.set O_ROWT, 0
.set O_DICTT, 4
.set O_PAIRT, 8
.set O_ACL, 12
.set O_MAP, 16
.set O_DICT, 24
.set FRAME, 40

! MVT6_LOW (speed lane, 30 December 2026, off by default, only with MVT6_PAIR): the tables before the pair blocks may stand in low RAM (sat_gfx.c tab_low_take); r7 = the middle of the map in the FILE (Mvt6.pairt), the end of the tile
! is at 12 in the frame instead of a row count in r7
! MVT6_PAIR (speed lane, 30 December 2026, off by default): table layout 2 (params byte 3 = 2): the first level is 2^w words flag << 8 | symbol, a second level entry the word 4 * len << 8 | symbol: one read a symbol instead of two
! that lie 2^w bytes apart. No flag is above 124, so the word is positive. Offsets and sizes as in layout 1. The section keeps its size (8 bytes of filler at the end)
! one symbol with table r3, window w (the vlc-2 step: 12 instructions on the fast path, slow paths behind the branch): r1 bits, r4 cnt, r8 p, r10 consts; result r2 (zero extended); r0, r6 scratch
.macro STEP w
	mov	r1,r0
	and	#((1 << \w) - 1),r0
#ifdef MVT6_PAIR
	add	r0,r0
	mov.w	@(r0,r3),r0
	mov	r0,r2
	shlr8	r0
#else
	mov.b	@(r0,r3),r2
	or	#(1 << \w),r0
	mov.b	@(r0,r3),r0
#endif
1:
	mov.l	@(r0,r10),r6
	dmulu.l	r6,r1
	sts	mach,r1
	subv	r0,r4
	bf/s	3f
	extu.b	r2,r2
	tst	#64,r0
	bf	2f
	extu.b	r4,r0
	mov.l	@(r0,r10),r6
	mov.w	@r8+,r0
	swap.b	r0,r0
	mulu.w	r6,r0
	add	#64,r4
	sts	macl,r0
	bra	3f
	or	r0,r1
2:
	sts	macl,r1
	add	r0,r4
	add	#64,r0
	mov.l	@(r0,r10),r6
	mov.l	@(4 * \w,r10),r0
	dmulu.l	r0,r1
	mov	r2,r0
	shll2	r0
	sts	mach,r2
	and	r6,r2
	add	r2,r0
	add	r2,r0
#ifdef MVT6_PAIR
	mov.w	@(r0,r3),r0
	mov	r0,r2
	bra	1b
	shlr8	r0
#else
	mov.b	@(r0,r3),r2
	add	#1,r0
	bra	1b
	mov.b	@(r0,r3),r0
#endif
3:
.endm

! one pair symbol (byte, two pixels) of a raw half row, j = 0 to 3. In: r12 = the left nibble, r5 = the half above. Out: stored at @(j,r9), r12 = its low nibble
.macro PAIR j
	mov.b	@(\j,r5),r0
	mov.b	@(r0,r13),r0
	or	r12,r0
	shll	r0
	mov.w	@(r0,r11),r3
#ifdef MVT6_LOW
	add	r7,r3		! the map may be a copy in low RAM: its distances count from the map in the file
#else
	add	r11,r3
#endif
	STEP	6
	mov	r2,r0
	mov.b	r0,@(\j,r9)
	and	#15,r0
	mov	r0,r12
.endm

_mvt6_rows_v2:
	mov.l	r8,@-r15
	mov.l	r9,@-r15
	mov.l	r10,@-r15
	mov.l	r11,@-r15
	mov.l	r12,@-r15
	mov.l	r13,@-r15
	sts.l	pr,@-r15
	add	#-FRAME,r15
	mov.l	r4,@(4,r15)
	mov.l	@(O_DICT,r4),r0
	mov.l	r0,@(8,r15)
	mov.l	@(O_ROWT,r4),r0
	mov.l	r0,@(0,r15)
	mov.l	r0,@(16,r15)
	mov.l	@(O_DICTT,r4),r0
	mov.l	r0,@(20,r15)
	mov	#0,r0
	mov.l	r0,@(24,r15)
	mov.l	r0,@(28,r15)
	mov.l	r0,@(32,r15)
	mov.l	r0,@(36,r15)
	mov.l	@(O_MAP,r4),r11
	mov.l	@(O_ACL,r4),r13
#ifdef MVT6_LOW
	mov.l	@(O_PAIRT,r4),r7
	mov	r6,r0
	add	#64,r0
	add	#64,r0
	mov.l	r0,@(12,r15)	! end of the tile
#endif
	mov.l	.LK,r10
	mov	r6,r9
	mov	r5,r8
	! sh2z_vlc2_begin: two bytes (even start) or three (odd start)
	mov	r8,r0
	tst	#1,r0
	bf	odd
	mov.w	@r8+,r0
	swap.b	r0,r0
	extu.w	r0,r1
	mov.l	.LC16,r4
	bra	begun
	nop
odd:
	mov.b	@r8+,r1
	extu.b	r1,r1
	mov.b	@r8+,r0
	extu.b	r0,r0
	shll8	r0
	or	r0,r1
	mov.b	@r8+,r0
	extu.b	r0,r0
	shll16	r0
	or	r0,r1
	mov.l	.LC24,r4
begun:
#ifndef MVT6_LOW
	mov	#16,r7
#endif
	mov	r15,r5
	add	#24,r5
rowloop:
	! row symbol: context = previous row symbol (table in @(0,r15)), window 5, no second level; S = 4 * (right class * 4 + left class)
	mov.l	@(0,r15),r3
	STEP	5
	mov	r2,r0
	shll2	r0
	shll2	r0
	mov.l	@(16,r15),r6
	add	r6,r0
	mov.l	r0,@(0,r15)
	mov.l	.LJT,r3
	mov	r2,r0
	mov.l	@(r0,r3),r3
	jmp	@r3
	nop

	.align 2
.LK:	.long	_sh2z_vlc2_consts
.LC16:	.long	0x80000000
.LC24:	.long	0x80000020
.LJT:	.long	JT

! half actions: the handlers below are made of these. r9 = half to write, r5 = half above. Each advances r5 and r9 by 4.
.macro HZ
	mov	#0,r0
	mov.l	r0,@r9
	add	#4,r9
	add	#4,r5
.endm
.macro HS
	mov.l	@r5,r0
	mov.l	r0,@r9
	add	#4,r9
	add	#4,r5
.endm
.macro HD
	bsr	DICTH
#ifdef MVT6_PAIR
	add	#4,r5		! DICTH does not use r5
#else
	nop
	add	#4,r5
#endif
.endm
.macro HR0
	bsr	RAWHALF0
	nop
	add	#4,r5
.endm
.macro HR1
	bsr	RAWHALF1
	nop
	add	#4,r5
.endm
.macro HANDLER n, a, b
H\n:
	\a
#ifdef MVT6_LOW
	\b\()E			! the right half: r5 is set anew at the end of the row, nothing to add
#else
	\b
#endif
	bra	rowtail
	nop
.endm
#ifdef MVT6_LOW
.macro HZE
	mov	#0,r0
	mov.l	r0,@r9
	add	#4,r9
.endm
.macro HSE
	mov.l	@r5,r0
	mov.l	r0,@r9
	add	#4,r9
.endm
.macro HDE
	bsr	DICTH
	nop
.endm
.macro HR1E
	bsr	RAWHALF1
	nop
.endm
#endif

rowtail:
#ifdef MVT6_LOW
	mov.l	@(12,r15),r0
	cmp/eq	r0,r9
#else
	dt	r7
#endif
	bt	done
	mov	r9,r5
	bra	rowloop
	add	#-8,r5

done:
	add	#FRAME,r15
	lds.l	@r15+,pr
	mov.l	@r15+,r13
	mov.l	@r15+,r12
	mov.l	@r15+,r11
	mov.l	@r15+,r10
	mov.l	@r15+,r9
	rts
	mov.l	@r15+,r8

! the 16 handlers, index n = right class * 4 + left class (the row symbol is 4 * n): left action n & 3, right action n >> 2; 0 zero, 1 same as above, 2 dictionary, 3 raw
	HANDLER 0, HZ, HZ
	HANDLER 1, HS, HZ
	HANDLER 2, HD, HZ
	HANDLER 3, HR0, HZ
	HANDLER 4, HZ, HS
	HANDLER 5, HS, HS
	HANDLER 6, HD, HS
	HANDLER 7, HR0, HS
	HANDLER 8, HZ, HD
	HANDLER 9, HS, HD
	HANDLER 10, HD, HD
	HANDLER 11, HR0, HD
	HANDLER 12, HZ, HR1
	HANDLER 13, HS, HR1
	HANDLER 14, HD, HR1
	HANDLER 15, HR0, HR1

	.align 2
JT:	.long H0,H1,H2,H3,H4,H5,H6,H7,H8,H9,H10,H11,H12,H13,H14,H15

! raw half row, left half (the nibble to the left is 0) and right half (the low nibble of the last byte of the half to the left)
RAWHALF1:
	mov	r9,r0
	add	#-1,r0
	mov.b	@r0,r0
	bra	RAWBODY
	and	#15,r0
RAWHALF0:
	mov	#0,r0
RAWBODY:
	mov	r0,r12
	PAIR	0
	PAIR	1
	PAIR	2
	PAIR	3
	rts
	add	#4,r9

! dictionary hit: r9 = half to write; one symbol of the dictionary table (window 6), writes the u32 at r9, r9 += 4
DICTH:
	mov.l	@(20,r15),r3
	STEP	6
	mov.l	@(8,r15),r3
	mov	r2,r0
	shll2	r0
	mov.l	@(r0,r3),r2
	mov.l	r2,@r9
	rts
	add	#4,r9
#ifdef MVT6_PAIR
	.space	PADN
#endif
