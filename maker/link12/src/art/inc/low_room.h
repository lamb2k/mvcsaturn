/* low_room.h (speed lane): room for new slave variables in low RAM without moving any address.
   The event log sat_gfx_ev (diagnostic: the first 64 pack and file events after start, read by tools/gfx/live_stills.py and yaba_chain.py only) keeps 32 rows.
   Its other 32 rows, 96 words (384 bytes), are the room. The array keeps its place and its length, so every address in low RAM stays. Zero at start, as all of .lwbss.
   Words: 0 mvc_anim_off, 1 an_key, 2 an_col (SPEED), 3 gr_off, 4 gr_did, 5 stage wait (ART), 6 obj_hw, 7 obj_busy (HOME, OBJ2 in rt.c), 8..15 select music (SPEED, SM_W in sel_mus.h), 16 POSE_T, 17 LONG_T (ART),
   18 KQ, queue of the pause menu (HOME, home_unity.c home_toss.c), 19 face cure (ART, MVC_FACE_LEVEL, slave only, two 16 bit values; reserved, on no disc yet), 40 rest of the reading ahead (ART, a field count, slave only; reserved for en2), 20..39 and 41..95 free. HOME's test pokes use 20..39 while a test runs, on no disc.
   The binding list is lane-home/gate/low_words*.json; HOME enters a word there BEFORE anybody uses it. Take the next word here, nowhere else.
   Not for words that the master and the slave both write: a word is as good as any other .lwbss word, no better. */
#ifndef LOW_ROOM_H
#define LOW_ROOM_H
#define LR_ROWS 32u
#define LR(k) (sat_gfx_ev[LR_ROWS + (k) / 3u][(k) % 3u])
_Static_assert(sizeof sat_gfx_ev == 768u, "the event log is not as low_room.h expects it");
#endif
#ifndef MVC_SMX_N      /* rows of the list of missing scroll cells (a test log) */
#define MVC_SMX_N 256
#endif
#if MVC_COLD_LOW      /* lane speed, own switch, off by default: rarely run code goes from high to low RAM: the title's background, the pause of the credits. Needs a later start of the low data in the link script */
#define LOW_SEC , section(".keep_lw")
#define CRED_SEC section(".keep_lw")
#else
#define LOW_SEC
#define CRED_SEC ROOM_SEC(".muspage")
#endif
