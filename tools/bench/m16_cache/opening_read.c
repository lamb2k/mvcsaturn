/* Private Trial 4 stage-3 measurement. Enter only at the verified final
   gran_poll close for roster 18/36/38/40 and the standard sound plan. */
typedef unsigned int U;
typedef unsigned short H;
typedef unsigned char B;
typedef struct { H clip; U addr, size; } Entry;

#ifdef TRIAL4_OPENING
#define CLOSE_STAGE ((void (*)(void))0x0601f080)
#define OPEN ((int (*)(const char *))0x0601f138)
#define SEEK ((int (*)(int))0x0601e40c)
#define READ ((int (*)(B *, int))0x0601e400)
#define CLOSE ((void (*)(void))0x0601e418)
#define COPY ((void (*)(U, const B *, U))0x024991a0)
#define WORD(a) (*(volatile U *)(a))
#define BASE WORD(0x02497d54)
#define CAP WORD(0x02497d50)
#define NEXT WORD(0x002ff2a0)
#define PARTIAL WORD(0x002ff148)
#define ENTRIES ((volatile Entry *)0x002ff170)
#define ADDRESS ((volatile U *)0x22497d98)
#define BUFFER (*(B *volatile *)0x002ff584)
#define SPACE WORD(0x002ff580)
#define SEQ WORD(0x22497d58)
#define LOCAL_SEQ WORD(0x002ff29c)
#define PENDING (*(volatile B *)0x260ea8dc)
#define LOAD_OPEN (*(volatile B *)0x002ff2a8)
#endif

#ifndef OPENING_ABI_ONLY
int opening_read(void)
{
    U i, a;
    int bytes = -1;
    B *buf;
    volatile Entry *e = ENTRIES;
    CLOSE_STAGE();
    a = BASE;
    buf = BUFFER;
#ifdef OPENING_EXTENDED
    if (SEQ != 3 || LOCAL_SEQ != 3 || a != 207872 || CAP != 218112 ||
        (NEXT | PARTIAL | PENDING | LOAD_OPEN) || !buf || SPACE < 14336 ||
        (ADDRESS[481] | ADDRESS[422] | ADDRESS[611])) return 0;
#else
    if (SEQ != 3 || LOCAL_SEQ != 3 || a != 207872 || CAP != 218112 ||
        NEXT || PARTIAL || PENDING || LOAD_OPEN || !buf || SPACE < 10240 ||
        ADDRESS[481] || ADDRESS[422]) return 0;
#endif
    for (i = 0; i < 24; ++i) if (e[i].size) return 0;
    if (OPEN("SND06.BIN") < 0) return 0;
    if (SEEK(2) >= 0) bytes = READ(buf, 5);
#ifdef OPENING_EXTENDED
    if (bytes != 10240 || SEQ != 3) { CLOSE(); return 0; }
#else
    CLOSE();
    if (bytes != 10240 || SEQ != 3) return 0;
#endif
    /* The first sample has an odd byte count. Let scsp_copy zero-pad it. */
    COPY(a, buf + 814, 4315);
    COPY(a + 4316, buf + 5130, 4988);
#ifdef OPENING_EXTENDED
    /* Continue at sector 7. The same buffer can now hold sectors 7..13.
       Publish nothing until the second read and copy have also succeeded. */
    bytes = READ(buf, 7);
    CLOSE();
    if (bytes != 14336 || SEQ != 3) return 0;
    COPY(a + 9304, buf + 8258, 5363);
#endif
    e[0].clip = 481; e[0].addr = a; e[0].size = 4316;
    e[1].clip = 422; e[1].addr = a + 4316; e[1].size = 4988;
#ifdef OPENING_EXTENDED
    e[2].clip = 611; e[2].addr = a + 9304; e[2].size = 5364;
    NEXT = 14668;
    ADDRESS[611] = a + 9304;
#else
    NEXT = 9304;
#endif
    ADDRESS[481] = a;
    ADDRESS[422] = a + 4316;
    return 1;
}
#endif
