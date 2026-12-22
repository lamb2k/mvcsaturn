#ifndef MVC_HOME_MATCH_H
#define MVC_HOME_MATCH_H
/* HOME-03: offer after a match, and the one shared match reset.
 * The vote part is plain C (host test: oracle is home_reset.c). */
enum { MATCH_NONE, MATCH_REMATCH, MATCH_TEAM, MATCH_STAGE, MATCH_EXIT };
typedef struct {
    unsigned char cursor[2], vote[2], sure[2];   /* row 0..3, MATCH_x, exit confirmed */
    unsigned short prev[2];
} match_votes;
/* Saturn pad word, active high here: A 0400 B 0100 C 0200 Start 0800, up 1000 down 2000 left 4000 right 8000 */
#define MK_A 0x0400u
#define MK_B 0x0100u
#define MK_C 0x0200u
#define MK_S 0x0800u
#define MK_U 0x1000u
#define MK_D 0x2000u
#define MK_L 0x4000u
#define MK_R 0x8000u
unsigned match_poll(match_votes *m, const unsigned short held[2], unsigned players);
#endif
