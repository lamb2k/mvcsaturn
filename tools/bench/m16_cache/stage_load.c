/* Private Ymir timing test. Called after closing the character preload.
 * The emulator stops on any failure. The virtual extent is test-only.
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
int entry(void)
{
    u32 fad = 55392u + 150u, i, spins;
    int error = 0;
    if (BUSY(0x060065bc) || BUSY(0x0600659a) || BUSY(0x06006584)) return 1;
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
    if (!error && !count_is(COUNT)) error = 10;
    return error;
}
