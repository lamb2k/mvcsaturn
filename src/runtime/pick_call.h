/* pick_call.h (speed lane, MVC_PICK_CALL): the loader's side, at the end of sat_gfx.c; the driver's in sel_mus_snd.h */
#if MVC_PICK_CALL
MPAGE static int pk_pre(void) { return UNCACHED(sat_ovl_req) == 1u && !(UNCACHED(sat_ovl_g) & 0x4000u); }      /* a preload (0x4000): nobody waits for it, the call goes first */
MPAGE int pk_go(unsigned flags)
{
    if (!LDAPI[0] || pk_pre()) return 0;
#ifndef PK_BAD_OPEN      /* failing control: the file stays open */
    disc_suspend();      /* the open file goes on at the sector it had reached, as after a read for the game */
#endif
    MvcAudioDisc k; const u32 *a = (const u32 *)&snd_disc; u32 *b = (u32 *)&k, i = sizeof k / 4u;
    do { *b++ = *a++; __asm__("" : : : "memory"); } while (--i);      /* word by word: as an assignment it calls a library routine the disc does not have */
    k.preempt = pk_pre;
    return mvc_audio_service0(&k, flags | MVC_SVC_DISC | MVC_SVC_IDLE);
}
#endif
