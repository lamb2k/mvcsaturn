/* Exercise the parked report under both the public maker and M17 flags. */
#include <stdint.h>
#include <assert.h>
#include <string.h>

typedef uint32_t u32;
typedef uint16_t u16;
typedef uint8_t u8;
#define METER_HOST
#define FN
#include "../../../maker/link12/src/speed/tele/meter.h"

int main(void)
{
    char rows[6][25];
    Meter m = {0};
    edge(&m, 100, 20, 5, 10, 0xffff);
    pace(&m, 2, 10);
    pace(&m, 1, 11);
    edge(&m, 103, 22, 6, 11, 1);
    report(rows, &m, 60, 3);
#ifdef MVC_M17
    assert(strcmp(rows[0], "M17 S3  60 HZ") == 0);
#else
    assert(strcmp(rows[0], "M16 S3  60 HZ") == 0);
#endif
    assert(strcmp(rows[1], "FPS 20  UPS 40") == 0);
    assert(strcmp(rows[2], "FIELDS 3 PIC 1") == 0);
    assert(strcmp(rows[3], "REPEAT 2 MAX 3") == 0);
    assert(strcmp(rows[4], "DISC 2 DRAW 1") == 0);
    assert(strcmp(rows[5], "HITCH 1  B RESUME") == 0);
    return 0;
}
