/* Trial 4 SH-2 benchmark only. Link .pad_entry at 0x202384cc for
 * the copied packet or 0x202387d8 for the direct read. The harness verifies the
 * copy, ownership, music gate and exact 1024-byte load width. */
#include "retain_copy.c"

typedef void (*output_fn)(volatile u8 *, const u8 *, unsigned);

__attribute__((section(".pad_entry")))
int serve(unsigned normal, unsigned half, unsigned dst)
{
    u8 *tmp = (u8 *)0x202389e0;
#ifdef PAD_DIRECT
    const u8 *packet = (const u8 *)0x20236cec;
#else
    const u8 *packet = (const u8 *)0x202369e0;
#endif
    if (normal) return 1;
    if (!entry(packet, 6892, half, tmp)) return 0;
    ((output_fn)0x06010b14)((volatile u8 *)(dst | 0x20000000u), tmp, 1024);
    return 1;
}
