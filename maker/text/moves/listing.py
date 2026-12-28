"""listing.py OUT : disassembly of the addresses in the code map (env CFG, MVC_DUMPS). For the tester's own use while building; never leaves the computer."""
import os,json,sys
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'prog/src/tools/code'));sys.dont_write_bytecode=True;import cfg68k as c
d=json.load(open(os.environ['CFG']));S=sorted(int(k,16) for k in d['seen']);F=set(d['funcs'])
with open(sys.argv[1],'w') as f:
    for a in S:
        i=c.insn(a)
        if i:f.write(('\n' if a in F else '')+f"{a:6x} {i.mnemonic} {i.op_str}\n")
print(len(S),'addresses')
