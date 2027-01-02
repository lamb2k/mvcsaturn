/* Private Trial 4 stage-3 preload for 18/36/38/2 with assists 16/56.
   The stage reader checks all seven sectors before calling this routine. */
#define OPENING_ABI_ONLY
#include "opening_read.c"

#ifdef TRIAL4_OPENING
#define SAMPLES ((const B *)0x227f4400)
#endif

int stage_effects(void)
{
    U i, base;
    volatile Entry *e = ENTRIES;
    CLOSE_STAGE();
    base = BASE;
    if (SEQ != 3 || LOCAL_SEQ != 3 || base != 208384 || CAP != 217600 ||
        (NEXT | PARTIAL | PENDING | LOAD_OPEN | ADDRESS[422] | ADDRESS[611])) return 0;
    for (i = 0; i < 24; ++i) if (e[i].size) return 0;
#ifdef STAGE_PIN_623
    if (ADDRESS[623]) return 0;
#endif

    COPY(base, SAMPLES, 4988);
    COPY(base + 4988, SAMPLES + 4988, 5363);
#ifdef STAGE_PIN_623
    COPY(423888, SAMPLES + 10352, 2095);
#endif
    if (SEQ != 3 || LOCAL_SEQ != 3 || BASE != base || CAP != 217600 ||
        (NEXT | PARTIAL | PENDING | LOAD_OPEN | ADDRESS[422] | ADDRESS[611])) return 0;

#ifdef STAGE_PIN_623
    if (ADDRESS[623]) return 0;
    /* Keep the last 2096 bytes outside the ring until the next match plan. */
    CAP = 215504;
    ADDRESS[623] = 423888;
#endif
    e[0].clip = 422; e[0].addr = base; e[0].size = 4988;
    e[1].clip = 611; e[1].addr = base + 4988; e[1].size = 5364;
    NEXT = 10352;
    ADDRESS[422] = base;
    ADDRESS[611] = base + 4988;
    return 1;
}
