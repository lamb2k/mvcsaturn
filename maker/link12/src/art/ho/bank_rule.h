/* Whole object lists, display side (lane art, PROPOSAL for rt.c, off unless MVC_OBJ_HOLD). The game's list builder (0x24748) sets the byte 0xfff60e when it starts and turns the word 0xfff63e when it ends.
   The vblank handler clears the byte even in the middle of a build, so the game can then start a second build over a finished list that no vblank has taken. The next vblank takes a bank that is half second list, half first list.
   Here the runtime keeps the write bank where it is in that one case and turns its own map (inv): the second build ends in one bank, the picture keeps the last whole list. No game word is written and no build is skipped.
   busy: the byte read BEFORE the handler. v: the word the handler writes to 0x8040e0. fight: mode 8 (elsewhere the clear routine 0x11f6 turns the word twice).
   Returns the bank (0, 1) the game writes next; *show is the bank to draw. */
typedef struct { unsigned char inv, last, mid, seen; } ObjHold;
static unsigned obj_hold(ObjHold *w, unsigned v, unsigned busy, unsigned fight, unsigned *show)
{
    unsigned same; v &= 1u; same = w->seen && v == w->last;
    if (!fight) w->mid = 0;
    else if (w->mid && busy && !same) w->inv ^= 1u;                        /* a second build runs over the finished list: stay (mid stays 1, this handler clears the byte again) */
    else if (busy ? (same && !w->mid) : (same && w->mid)) w->mid = 1;      /* first vblank inside a build, or another one inside the same build */
    else w->mid = 0;
    w->last = (unsigned char)v; w->seen = 1; v ^= w->inv; *show = v ^ 1u; return v;
}
