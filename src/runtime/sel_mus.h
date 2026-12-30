/* sel_mus.h (speed lane, disc g1, off by default: MVC_SEL_MUSIC): the select tune (02) from the title screen and after a continue, out of cartridge pages, as Capcom's MSHvSF does.
   Everything runs on the slave. The code lies in one page of the cartridge that the pool gives up for good (.muspage, 0x02786000, its last word a sum over the rest), the gates before it are resident (.sm_ra, .sm_rb, .sm_rc); the words in low_room.h: 8 to 15, written by the slave alone.
   8 SM_MODE (mode | mode before << 8 | done with this visit << 16 | a first pick was open << 17 + player; also the pool's side), 9 SM_GOT next sector of the tune's file to read, 0 none yet (then no pages either), 10 SM_PEND sectors on their way, 11 SM_ON (0 silent, 1 plays, more: fades, the slot's level),
   12 SM_FADE vblank of the last fade step, 13 SM_POS next sample for the ring, 14 SM_WTOT samples written to the ring, 15 SM_CA ring units heard (as str_ca_units) */
#ifndef SEL_MUS_H
#define SEL_MUS_H
#define SM_W(k) (((u32 *)sat_gfx_ev)[96u + (k)])
#define SM_MODE SM_W(8)
#define SM_GOT SM_W(9)
#define SM_PEND SM_W(10)
#define SM_ON SM_W(11)
#define SM_FADE SM_W(12)
#define SM_POS SM_W(13)
#define SM_WTOT SM_W(14)
#define SM_CA SM_W(15)
#define SM_DONE 0x10000u
#define SM_SEEN 0x20000u      /* << player */
#define SM_OK 0x1000000u      /* the page was found whole when this visit began: only then is it entered; off again when the tune is over */
#define SM_PAGE 0x22786000u   /* past the cache */
#if MVC_ROOM
#define SM_S_a section(".text")
#define SM_S_b section(".sm_rb")
#define SM_S_c section(".sm_rc")
#define SM_RES(part) __attribute__((noinline, SM_S_##part, optimize("Os")))
#else
#define SM_RES(part) __attribute__((noinline, section(".sm_r" #part), optimize("Os")))      /* a, b, c: three small pieces of room */
#endif
#define SM_PAGES 74u      /* 301,044 samples */
#define SM_OWN 0xeeu      /* pool_own */
#define MPAGE __attribute__((noinline, section(".muspage"), optimize("Os")))
#define MPAGE1 __attribute__((section(".muspage"), optimize("Os")))      /* one caller: goes into it */
u32 sel_gate(void);          /* 1: the tune may be read and played */
u32 sel_take(void);          /* the pages: 1 if they are the music's */
u32 sel_page(u32 k);         /* address of page k, past the cache; 0: given away */
#if MVC_PICK_CALL
u32 pk_waits(void);          /* the driver: a pick call's clip is asked for and not in sound RAM */
int pk_go(unsigned flags);   /* the loader: read it now, between two pieces of a file; 0 when the disc may not be taken */
#endif
u32 sel_give(void);          /* pages back, this visit is over; 1 if there were any */
#endif
