#!/usr/bin/env python
"""Make write-tracing copies of the lifted chunks for the host runner: every RAM write in the lifted code calls wt(pc,addr,size,val)
(see host_kernel.c). usage: trace_chunks.py SRC_HOST_DIR DST_DIR   (reads cN/lifted_mem.c, writes DST/cN/lifted_mem.c). ROM-derived output, never in git."""
import pathlib, sys
src, dst = map(pathlib.Path, sys.argv[1:3])
R = [
    ("#define P(a) do{if((a)==irq_pc||p_watch)irq_check(a);}while(0)", "#define P(a) do{curpc_=(a);if(pcl_on)pcl(a);if((a)==irq_pc||p_watch)irq_check(a);}while(0)"),
    ("#define RAMW8(o,v) (RAMB[o]=(v))", "#define RAMW8(o,v) do{u32 _v=(v);wt(0xff0000u+(o),1,_v);RAMB[o]=_v;}while(0)"),
    ("#define RAMW16(o,v) be16w(RAMB+(o),(v))", "#define RAMW16(o,v) do{u32 _v=(v);wt(0xff0000u+(o),2,_v);be16w(RAMB+(o),_v);}while(0)"),
    ("#define RAMW32(o,v) be32w(RAMB+(o),(v))", "#define RAMW32(o,v) do{u32 _v=(v);wt(0xff0000u+(o),4,_v);be32w(RAMB+(o),_v);}while(0)"),
    ("#define WR8(a,v) do{if(ISIO(a))IOW8((u32)(a),(v));else *PB(a)=(v);}while(0)", "#define WR8(a,v) do{u32 _a=(a),_v=(v);if(ISIO(_a))IOW8(_a,_v);else{wt(_a,1,_v);*PB(_a)=_v;}}while(0)"),
    ("#define WR16(a,v) do{if(ISIO(a))IOW16((u32)(a),(v));else be16w(PB(a),(v));}while(0)", "#define WR16(a,v) do{u32 _a=(a),_v=(v);if(ISIO(_a))IOW16(_a,_v);else{wt(_a,2,_v);be16w(PB(_a),_v);}}while(0)"),
    ("#define WR32(a,v) do{if(ISIO(a))IOW32((u32)(a),(v));else be32w(PB(a),(v));}while(0)", "#define WR32(a,v) do{u32 _a=(a),_v=(v);if(ISIO(_a))IOW32(_a,_v);else{wt(_a,4,_v);be32w(PB(_a),_v);}}while(0)"),
]
for d in sorted(src.glob("c*/lifted_mem.c")):
    t = d.read_text()
    for a, b in R:
        assert a in t, (d, a)
        t = t.replace(a, b)
    t = "extern unsigned curpc_;extern void wt(unsigned,int,unsigned);extern int pcl_on;extern void pcl(unsigned);\n" + t
    o = dst / d.parent.name
    o.mkdir(parents=True, exist_ok=True)
    (o / "lifted_mem.c").write_text(t)
print("traced chunks written to", dst)
