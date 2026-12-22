"""Print disassembly from an address: dis.py ADDR [COUNT]. Uses the opcode view."""
import importlib.util, pathlib, sys
spec = importlib.util.spec_from_file_location("cfg", pathlib.Path(__file__).parent / "cfg68k.py")
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
a = int(sys.argv[1], 16)
for _ in range(int(sys.argv[2]) if len(sys.argv) > 2 else 40):
    i = c.insn(a)
    if i is None:
        print(hex(a), "??"); break
    print(f"{a:6x} {i.mnemonic} {i.op_str}"); a += i.size
