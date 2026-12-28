/* low_room.h (speed lane): room for new slave variables in low RAM without moving any address.
   The event log sat_gfx_ev (diagnostic: the first 64 pack and file events after start, read by tools/gfx/live_stills.py and yaba_chain.py only) keeps 32 rows.
   Its other 32 rows, 96 words (384 bytes), are the room. The array keeps its place and its length, so every address in low RAM stays. Zero at start, as all of .lwbss.
   Words: 0 mvc_anim_off, 1 an_key, 2 an_col (speed), 3 gr_off, 4 gr_did (ART), 5..95 free. Take the next word here, nowhere else.
   Not for words that the master and the slave both write: a word is as good as any other .lwbss word, no better. */
#ifndef LOW_ROOM_H
#define LOW_ROOM_H
#define LR_ROWS 32u
#define LR(k) (sat_gfx_ev[LR_ROWS + (k) / 3u][(k) % 3u])
_Static_assert(sizeof sat_gfx_ev == 768u, "the event log is not as low_room.h expects it");
#endif
