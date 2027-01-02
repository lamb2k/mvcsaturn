/* One-shot Ymir test, Trial 4 only. Called in place of the first idle four-sector
 * rd_go in rb_read, with 128 consecutive original data sectors available.
 * The recorder stops the run on any error. No changes to the public disc.
 */
typedef unsigned int u32;
typedef unsigned short u16;
#define BUSY(a) (*(volatile unsigned char *)(a))
#define REPLY ((volatile u16 *)0x060065c6)
#define COUNT 128u
#define SELECT 0x40u
#define ONE 0x100u
#define cmd ((int (*)(u16,u16,u16,u16,u16,u16))0x06005250)
#define beat ((int (*)(void))0x0600521e)
#define fetch ((int (*)(u32,void *,u32,u32))0x06026b84)

static int connect(u16 channel)
{
    return cmd(0x3000,0,channel,0,SELECT,0) ||
           cmd(0x3100,0,0,0,0,0) || REPLY[2] != channel;
}

static int count_is(u16 n)
{
    return !cmd(0x5100,0,ONE,0,0,0) && REPLY[3] == n;
}

static int address_is(u16 index, u32 fad)
{
    return !cmd(0x5400,index,ONE,0,0,0) &&
           (((u32)(REPLY[0] & 255) << 16) | REPLY[1]) == fad;
}

__attribute__((section(".start")))
int entry(u32 sector, void *dest, u32 length)
{
    u32 fad = 46220u + 150u + sector, i, spins;
    int error = 0;
    if (length != 4 || sector < 3840 || sector > 9172u - COUNT ||
        BUSY(0x060065bc) || BUSY(0x0600659a) || BUSY(0x06006584)) return 1;
    if (cmd(0x3100,0,0,0,0,0) || REPLY[2] || !count_is(0)) return 2;
    if (cmd(0x4800,0,0,0,SELECT,0)) return 3;
    if (connect(ONE)) error = 4;
    else if (cmd(0x1080 | (fad >> 16), (u16)fad, 0x80, COUNT, 0, 4)) error = 5;
    else {
        for (i = 0; i < 400; ++i) {
            for (spins = 0; spins < 400000 && !beat(); ++spins) {}
            if (spins == 400000 || cmd(0x5100,0,ONE,0,0,0) || REPLY[3] > COUNT) {
                error = 6;
                break;
            }
            if (REPLY[3] == COUNT) break;
        }
        if (i == 400) error = 7;
        if (error) cmd(0x11ff,0xffff,0,0,0,0);
    }
    if (connect(0)) return 8;
    if (!error && (!address_is(0,fad) || !address_is(COUNT-1,fad+COUNT-1))) error = 9;
    /* Non-destructive read of the last block followed by the requested block.
     * Both go through park_read.s and are compared by the recorder on return. */
    if (!error && (fetch(0,dest,4,COUNT-4) || !count_is(COUNT))) error = 10;
    if (!error && (fetch(0,dest,4,0) || !count_is(COUNT))) error = 11;
    if (cmd(0x4800,0,ONE,0,SELECT,0) || !count_is(0)) return 12;
    return error;
}
