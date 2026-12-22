#!/usr/bin/env python3
"""lane romclass (98): unit check of the cold ROM aware reads mvc_rdc8/16/32 of saturn/rt/rt.c against the RDF rule of the lifter header (tools/code/lift68k.py).
usage: test_rdc.py [--mutate]
Extracts the block between `/* RDC begin */` and `/* RDC end */` of rt.c, compiles it with a host C compiler in WSL (wsl gcc) beside the RDF macros copied from the lifter header (Saturn form: ISROM, mvc_ld32, RD8/16/32 through
a page table), and compares every helper with its macro for ROM addresses (also with a garbage upper address byte), RAM addresses, and long reads at 2 mod 4 and at odd ROM addresses. --mutate flips the ROM test in
mvc_rdc16: the check must then fail (the negative control). Exit 0 = all equal (or, with --mutate, a difference was found)."""
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
rt = (REPO / "saturn/rt/rt.c").read_text()
blk = rt.split("/* RDC begin */")[1].split("/* RDC end */")[0]
if "--mutate" in sys.argv:
    blk = blk.replace("mvc_rdc16(u32 a) { return (a & 0x00c00000u) == 0u", "mvc_rdc16(u32 a) { return (a & 0x00c00000u) != 0u")
src = r"""
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;
#define RDC_COLD
static u8 *PAGE[256]; static u8 *ROMPG[1024];
static u8 ROMIMG[0x400000 + 64], RAMIMG[0x10000 + 64], ZEROP[0x10000 + 64];
static u8 *mvc_rfp(u32 a, u32 n) { (void)n; return ROMPG[(a >> 12) & 0x3ffu] + (a & 0xfffu); }
""" + blk + r"""
/* the reference: the RDF rule of the lifter header (lift68k.py, Saturn form), RD through the page table */
#define PA(t,a) ((t*)(PAGE[((a)>>16)&0xff]+((a)&0xffff)))
static inline u32 MVC_RD32(const volatile void *p){ return ((u32)*(const volatile unsigned short*)p<<16)|*(const volatile unsigned short*)((const volatile char*)p+2); }
#define RD8(a) (*PA(volatile u8,(u32)(a)))
#define RD16(a) (*PA(volatile u16,(u32)(a)))
#define RD32(a) MVC_RD32(PA(volatile u8,(u32)(a)))
#define ISROM(a) ((((u32)(a))&0x00c00000u)==0u)
#define RFPN(a,n) mvc_rfp((u32)(a),(n))
static inline u32 mvc_ld32(const u8 *p){ if(!((uintptr_t)p&3u)) return *(const volatile u32*)p; if(!((uintptr_t)p&1u)) return ((u32)*(const volatile u16*)p<<16)|*(const volatile u16*)(p+2); return ((u32)p[0]<<24)|((u32)p[1]<<16)|((u32)p[2]<<8)|p[3]; }
#define RDF8(a) (ISROM(a)?*(volatile u8*)RFPN(a,1):RD8(a))
#define RDF16(a) (ISROM(a)?*(volatile u16*)RFPN(a,2):RD16(a))
#define RDF32(a) (ISROM(a)?mvc_ld32(RFPN(a,4)):RD32(a))
int main(void)
{
    unsigned s = 12345; long bad = 0, n = 0;
    for (u32 i = 0; i < sizeof ROMIMG; i++) ROMIMG[i] = (u8)(i * 2654435761u >> 13);
    for (u32 i = 0; i < sizeof RAMIMG; i++) RAMIMG[i] = (u8)(i * 40503u >> 5);
    for (int i = 0; i < 256; i++) PAGE[i] = ZEROP;
    PAGE[0xff] = RAMIMG;
    for (int i = 0; i < 1024; i++) ROMPG[i] = ROMIMG + i * 0x1000;
    for (long k = 0; k < 400000; k++) {
        s = s * 1103515245u + 12345u;
        u32 r = s >> 4, a, up = (k & 1) ? 0xff000000u : 0u;
        int kind = (int)(k % 4);
        if (kind == 0) a = (r % 0x3ffffc);                     /* ROM, any alignment */
        else if (kind == 1) a = 0xff0000u + (r % 0xfffc);      /* RAM, any alignment */
        else if (kind == 2) a = (r % 0x3ffffc) & ~1u;          /* ROM, even */
        else a = (0xff0000u + (r % 0xfffc)) & ~1u;             /* RAM, even */
        a |= up & ((kind & 1) ? 0 : 0xff000000u);              /* a garbage upper byte on ROM addresses */
        u32 ra = a & 0xffffffu;
        if (mvc_rdc8(a) != RDF8(a)) { if (bad++ < 5) printf("8 differs at %x\n", a); }
        n++;
        if (!(a & 1)) {
            if (mvc_rdc16(a) != RDF16(a)) { if (bad++ < 5) printf("16 differs at %x\n", a); }
            if (mvc_rdc32(a) != RDF32(a)) { if (bad++ < 5) printf("32 differs at %x\n", a); }
            n += 2;
        }
        if ((ra < 0x3ffff0u) && (a & 1) && mvc_rdc32(a) != RDF32(a)) { if (bad++ < 5) printf("32 odd differs at %x\n", a); }
    }
    printf("%ld checks, %ld differ\n", n, bad);
    return bad != 0;
}
"""
w = pathlib.Path(sys.argv[0]).resolve().parent
tmp = pathlib.Path(__import__("tempfile").mkdtemp(prefix="rdc_", dir=str(REPO / "tools/code")))
try:
    (tmp / "t.c").write_text(src)
    wl = "/mnt/" + tmp.drive[0].lower() + tmp.as_posix()[2:]
    r = subprocess.run(["wsl.exe", "-e", "bash", "-c", f"cd '{wl}' && gcc -w -O1 -o t t.c && ./t"], capture_output=True, text=True)
    print(r.stdout.strip(), r.stderr.strip()[:300])
    ok = r.returncode == 0
    if "--mutate" in sys.argv:
        print("negative control:", "difference found (as it must)" if r.returncode == 1 else "NO DIFFERENCE: the check cannot fail")
        sys.exit(0 if r.returncode == 1 else 1)
    sys.exit(0 if ok else 1)
finally:
    for f in tmp.glob("*"):
        f.unlink()
    tmp.rmdir()
