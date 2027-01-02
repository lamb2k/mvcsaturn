/* Standalone Trial 4 diagnostic for the one checked keep_load call.
 * The caller must verify the packet and code after copying, reserve the tail
 * of slot 0 and revoke this hook before any slot reuse or match change. */
typedef unsigned int U;
typedef unsigned char B;
typedef U (*Call)(U, U, U);
extern int m17_restore(const B *, U, U, B *, U);

#ifdef TRIAL4_PROGRAM
#define KEEP ((Call)0x0600fdbcu)
#define FIX ((Call)0x0601eac4u)
/* The four sectors start at 0x202369e0. Preserve the 780-byte data prefix. */
#define PACKET ((const B *)0x20236cecu)
#define TARGET(a) ((B *)((a) | 0x20000000u))
#else
static Call KEEP, FIX;
static const B *PACKET;
static B *scratch;
#define TARGET(a) scratch
#endif

U m17_program(U group, U dst, U capacity)
{
    U hit = KEEP(group, dst, capacity);
    if (hit || group != 58 || dst != 0x02797000u || capacity != 16384)
        return hit;
    if (!m17_restore(PACKET, 6136, group, TARGET(dst), capacity))
        return 0;
    return FIX(dst, 7552, dst - 0x0022c1e0u);
}
