/* Trial 4 SH-2 timing probe. The private adapter reads a header plus
 * two sectors, checks the delivery and redirects the first disc-end
 * return after the stream header has been accepted. No audio is embedded. */
typedef unsigned long u32;
typedef void (*commit_fn)(const void *, u32, u32, u32);
#define AT(type, address) (*(volatile type *)(address))

u32 entry(u32 result)
{
    volatile u32 *counts = (volatile u32 *)0x002ff07c;
    u32 buffer = AT(u32, 0x002ff584);
    if ((buffer & 0x07ffffff) == 0x002ee4f8 &&
        AT(u32, 0x002ff580) >= 6144 &&
        AT(unsigned char, 0x002ff14e) == 1 &&
        AT(unsigned char, 0x002ff140) &&
        AT(u32, 0x002ff134) > 24576 &&
        !AT(u32, 0x002ff128) && !AT(u32, 0x002ff12c)) {
        AT(u32, 0x002ff584) = buffer + 2048;
        ((commit_fn)0x0249aa40)((const void *)0x060267f8, 4096, 2, 24576);
        AT(u32, 0x002ff584) = buffer;
        counts[3] += 2;
        counts[2]++;
    }
    return result;
}
