#!/usr/bin/env python
"""Semantics audit, step 3: lift every generated case with the real lifter (tools/code/lift68k.py, LIFT_AUDIT=1), compile with host gcc,
run all cases and compare registers, CCR (X N Z V C) and the memory buffer with MAME's 68000 (ref.bin from ref.lua).
usage: build_audit.py AUDIT_DIR [--break NAME]     env: MVC_CODE_OUT, MVC_DUMPS
--break NAME applies a deliberate defect to the generator text before lifting (negative control): the suite must then FAIL.
Output: AUDIT_DIR/report.txt (per-form results). Exit 1 on any mismatch outside the allowlist, so a broken generator fails the gate."""
import json
import os
import pathlib
import re
import struct
import subprocess
import sys

os.environ.setdefault("LIFT_AUDIT", "1")
os.environ["LIFT_AUDIT"] = "1"
HERE = pathlib.Path(__file__).resolve().parent
CODE = HERE.parents[1] / "code"
A = pathlib.Path(sys.argv[1])
BREAK = sys.argv[sys.argv.index("--break") + 1] if "--break" in sys.argv else ""
REC, OUTREC = 112, 96

sys.argv = [sys.argv[0], "x", "mem"]
import importlib.util
spec = importlib.util.spec_from_file_location("lift68k", CODE / "lift68k.py")
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)

# deliberate defects for the negative control: (generator-side text replaced in emitted C)
BREAKS = {
    "neg_carry": ("fc=s!=0;fx=fc;", "fc=0;fx=0;"),                   # NEG forgets the carry
    "asl_overflow": ("fv=0;for(k=1;", "fv=1;for(k=1;"),              # ASL overflow wrong
    "sub_borrow": ("fc=o<s;", "fc=o<=s;"),                           # SUB/CMP borrow off by one
    "ext_flags": ("(s32)(s16)", "(s32)(s8)"),                        # EXT.L / sign extension through a byte
}

def wsl(p):
    p = pathlib.Path(p).resolve().as_posix()
    return "/mnt/" + p[0].lower() + p[2:]


cases = json.load(open(A / "cases.json"))
n = len(cases)
cb = (A / "cases.bin").read_bytes()
cfgmod = L.cfg
cfgmod.OP = bytearray(cfgmod.OP)
BASE, STRIDE = 0x200000, 12
text = []
for k in range(n):
    o = k * REC
    ilen = cb[o]
    code = cb[o + 1:o + 1 + ilen] + b"\x4e\x75"
    a = BASE + k * STRIDE
    cfgmod.OP[a:a + len(code)] = code
    p = a
    while p < a + len(code):
        sz = cfgmod.insn(p).size
        L.SEEN[p] = sz
        p += sz
    L.FUNCS.add(a)
ccret = {BASE + k * STRIDE for k in range(n)}
L._targets.clear()
body = []
calls = set()
for k in range(n):
    a = BASE + k * STRIDE
    fn, code = L.lift(a, ccret, "mem")
    t = L.render(fn, code, "mem")
    t = t.replace(f"void f_{a:x}(void)", f"void case_{k}(void)")
    calls |= set(re.findall(r"\bf_([0-9a-f]+)\(\)", t))
    body.append(t)
src = "".join(body)
if BREAK:
    old, new = BREAKS[BREAK]
    assert old in src, "break target not present"
    src = src.replace(old, new)
decl = "".join(f"void f_{c}(void){{}}\n" for c in sorted(calls) if int(c, 16) not in L.FUNCS)
ext = '''
#define IOR8(a) 0
#define IOR16(a) 0
#define IOR32(a) 0
#define IOW8(a,v)
#define IOW16(a,v)
#define IOW32(a,v)
'''
driver = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
Cpu cpu; Cpu *R=&cpu; u8 *PAGE[256]; u8 RAMB[0x10000]; u8 ROMB[16]; u8 *OPB=ROMB; u8 IOPG[256];
u32 IOR8(u32 a){return 0;} u32 IOR16(u32 a){return 0;} u32 IOR32(u32 a){return 0;} void IOW8(u32 a,u32 v){} void IOW16(u32 a,u32 v){} void IOW32(u32 a,u32 v){}
void f_dispatch(u32 a){} void f_badjump(u32 a){printf("badjump\n");exit(3);} void f_sysreg(void){} void f_unhandled(u32 a){printf("UNHANDLED %x\n",a);} void f_setsr(u32 v){}
#include "ARITH"
typedef void (*CF)(void);
extern void case_0(void);
#include "TABLE"
static u32 be32(const u8*p){return (u32)p[0]<<24|p[1]<<16|p[2]<<8|p[3];}
int main(int argc,char**argv){
    FILE*f=fopen(argv[1],"rb"),*g=fopen(argv[2],"rb"); long n=atol(argv[3]); long bad=0,k; u8 rec[112],ref[96];
    FILE*rep=fopen(argv[4],"w");
    int i; for(i=0;i<256;i++) PAGE[i]=RAMB; PAGE[0xff]=RAMB;
    for(k=0;k<n;k++){
        if(fread(rec,1,112,f)!=112||fread(ref,1,96,g)!=96) break;
        int slot=k%250; u8*b=RAMB+0x8000+slot*32; memset(RAMB,0,0x10000);
        memcpy(b,rec+74,32);
        u32 in[15]; for(i=0;i<15;i++) in[i]=be32(rec+14+4*i);
        for(i=0;i<8;i++) cpu.d[i]=in[i]; for(i=0;i<7;i++) cpu.a[i]=in[8+i]; cpu.a[7]=0xff00f0;
        u32 ccr=(rec[12]<<8|rec[13])&0x1f; cpu.ccc=ccr&1; cpu.ccv=(ccr>>1)&1; cpu.ccz=(ccr>>2)&1; cpu.ccn=(ccr>>3)&1; cpu.ccx=(ccr>>4)&1;
        TAB[k]();
        u32 out[15]; for(i=0;i<8;i++) out[i]=cpu.d[i]; for(i=0;i<7;i++) out[8+i]=cpu.a[i];
        u32 oc=(cpu.ccc?1:0)|(cpu.ccv?2:0)|(cpu.ccz?4:0)|(cpu.ccn?8:0)|(cpu.ccx?16:0);
        u32 rc=(ref[0]<<8|ref[1])&0x1f; u32 rr[15]; for(i=0;i<15;i++) rr[i]=be32(ref+2+4*i);
        int mism=0; char what[128]; what[0]=0;
        for(i=0;i<15;i++) if(out[i]!=rr[i]){ mism|=1; sprintf(what+strlen(what),"%c%d ",i<8?'d':'a',i<8?i:i-8); }
        if(oc!=rc){ mism|=2; sprintf(what+strlen(what),"ccr(%x/%x) ",oc,rc); }
        if(memcmp(b,ref+62,32)){ mism|=4; strcat(what,"mem "); }
        if(mism){ bad++; fprintf(rep,"%ld %s\n",k,what); }
    }
    fprintf(rep,"TOTAL %ld cases, %ld mismatches\n",n,bad); fclose(rep); printf("%ld cases, %ld mismatches\n",n,bad); return bad?1:0;
}
'''
tab = "static CF TAB[]={" + ",".join(f"case_{k}" for k in range(n)) + "};\n"
tab = "".join(f"extern void case_{k}(void);\n" for k in range(n)) + tab
(A / "table.inc").write_text(tab)
suffix = ("_" + BREAK) if BREAK else ""
(A / f"audit{suffix}.c").write_text(L.HEADER.replace("extern u8 IOPG[256];extern u32 IOR8(u32),IOR16(u32),IOR32(u32);extern void IOW8(u32,u32),IOW16(u32,u32),IOW32(u32,u32);", "extern u8 IOPG[256];") + decl + src +
                                    driver.replace("ARITH", wsl(HERE.parent / "arith.inc")).replace("TABLE", wsl(A / "table.inc")))


exe = f"audit{suffix}"
cmd = f"cd '{wsl(A)}' && gcc -w -O0 -fno-strict-aliasing -DHOST -o {exe} {exe}.c 2>&1 | head -20"
r = subprocess.run(["wsl.exe", "-d", "Ubuntu-24.04", "-e", "bash", "-c", cmd], capture_output=True, text=True)
if r.stdout.strip():
    print(r.stdout)
cmd = f"cd '{wsl(A)}' && ./{exe} cases.bin ref.bin {n} report{suffix}.txt"
r = subprocess.run(["wsl.exe", "-d", "Ubuntu-24.04", "-e", "bash", "-c", cmd], capture_output=True, text=True)
print(r.stdout.strip(), r.stderr.strip()[:300])
sys.exit(r.returncode)
