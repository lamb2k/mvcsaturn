/* Private Trial 4 benchmark. The harness presents three adjacent, repacked
 * ranges only during this call and verifies the complete transfer in SCSP.
 * Use the opening_read.c ABI. Enter with the original cold match gates and
 * a stopped empty ring. Never reuse these fixed addresses on another plan. */
#define OPENING_ABI_ONLY
#include "opening_read.c"
#undef OPENING_ABI_ONLY

int match_opening(void)
{
    volatile Entry *e = ENTRIES;
    U i, a, pin;
    B *buf;
    CLOSE_STAGE();
    a = BASE;
    buf = BUFFER;
    if (SEQ != 3 || LOCAL_SEQ != 3 || a != 207872 || CAP != 218112 ||
        (NEXT | PARTIAL | PENDING | LOAD_OPEN) || !buf || SPACE < 16384 ||
        (ADDRESS[481] | ADDRESS[422] | ADDRESS[611] |
         ADDRESS[301] | ADDRESS[329] | ADDRESS[623])) return 0;
    for (i = 0; i < 24; ++i) if (e[i].size) return 0;
    pin = a + 216016;
    if (OPEN("SND06.BIN") < 0) return 0;
    if (SEEK(2) < 0 || READ(buf, 8) != 16384 || SEQ != 3) goto fail;
    COPY(a, buf, 14668);
    if (READ(buf, 7) != 14336 || SEQ != 3) goto fail;
    COPY(a + 14668, buf, 11552);
    COPY(pin, buf + 11552, 2096);
    if (READ(buf, 7) != 14336 || SEQ != 3) goto fail;
    CLOSE();
    COPY(a + 26220, buf, 13494);
    if (SEQ != 3 || LOCAL_SEQ != 3) return 0;
    /* Pin the short sample above the reduced ring until match_plan resets
     * all addresses and capacity. Keep the full guard below BASE. */
    CAP = 216016;
    e[0].clip = 481; e[0].addr = a; e[0].size = 4316;
    e[1].clip = 422; e[1].addr = a + 4316; e[1].size = 4988;
    e[2].clip = 611; e[2].addr = a + 9304; e[2].size = 5364;
    e[3].clip = 301; e[3].addr = a + 14668; e[3].size = 11552;
    e[4].clip = 329; e[4].addr = a + 26220; e[4].size = 13494;
    NEXT = 39714;
    for (i = 0; i < 5; ++i) ADDRESS[e[i].clip] = e[i].addr;
    ADDRESS[623] = pin;
    return 1;
fail:
    CLOSE();
    return 0;
}
