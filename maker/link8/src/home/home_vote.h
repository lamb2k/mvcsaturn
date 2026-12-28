/* Included by home_match.c and by the host test. */
#include "home_match.h"
static void vote_one(match_votes *m, unsigned p, unsigned held)
{
    const unsigned edge = held & ~(unsigned)m->prev[p];
    unsigned row = m->cursor[p];
    m->prev[p] = (unsigned short)held;
    if (edge & MK_B) m->vote[p] = MATCH_NONE;        /* B before A on one sample */
    else if (!m->vote[p]) {
        const unsigned move = edge & (MK_U | MK_D);
        if (edge & MK_A) m->vote[p] = (unsigned char)(row + 1u);
        else if (move == MK_U) row--;
        else if (move == MK_D) row++;
        m->cursor[p] = row & 3u;
    } else if (m->vote[p] == MATCH_EXIT && (edge & MK_A)) m->sure[p] = 1;
}
/* players: the mask of the humans of this match. Rules: confirmed exit, pending
 * exit holds, change team, change stage, rematch only by all. */
unsigned match_poll(match_votes *m, const unsigned short held[2], unsigned players)
{
    unsigned p, seen = 0, all = 1;
    for (p = 0; p < 2u; p++) if (players >> p & 1u) {
        vote_one(m, p, held[p]);
        seen |= 1u << m->vote[p];
        if (m->vote[p] != MATCH_REMATCH) all = 0;
    }
    if (m->sure[0] | m->sure[1]) return MATCH_EXIT;
    if (seen & 1u << MATCH_EXIT) return MATCH_NONE;
    if (seen & 1u << MATCH_TEAM) return MATCH_TEAM;
    if (seen & 1u << MATCH_STAGE) return MATCH_STAGE;
    return all ? MATCH_REMATCH : MATCH_NONE;
}
