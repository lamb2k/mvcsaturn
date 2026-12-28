"""letters.py OUT [ROW1 ROW2] : menu_font.h: the letters '*' to ':', '<', '>', 'A' to 'Z' from the sprite tiles 0x16800+ASCII (upper left 8x8 of each 16x16 tile), colours from two rows of the program (0x1c78c2 entries 1-8, 0x1c78e2 entries 2-8). HOST, private."""
import sys,struct,os,numpy as np
from pathlib import Path
T=np.load(os.environ['ART_TILES'],mmap_mode='r');P=Path(os.environ['PROG']).read_bytes()
def make(a=0x1c78c2,b=0x1c78e2,base=0x16800):
    C=[*range(42,59),60,62,*range(65,91)];o='/* from the game: object tiles 0x16800 + ASCII and the colour rows 0x1c78c2 and 0x1c78e2. Private. */\n#define GLYPHS 45u      /* * to :, <, >, A to Z */\n#define GLYPH(c) ((c) > 64u ? (c) - 46u : (c) > 58u ? 17u + ((c) > 60u) : (c) - 42u)\nstatic const u32 menu_glyph[GLYPHS][8]={\n'
    for c in C:t=bytes(T[base+c]);o+='{'+','.join('0x'+t[8*y:8*y+4].hex() for y in range(8))+'},\n'
    k=struct.unpack_from('>8H',P,a+2)+struct.unpack_from('>7H',P,b+4);f=lambda v,s:((v>>s)&15)*17>>3
    return o+'};\nstatic const u16 menu_colour[15]={'+','.join('0x%04x'%(0x8000|f(v,0)<<10|f(v,4)<<5|f(v,8)) for v in k)+'};\n'
if __name__=='__main__':open(sys.argv[1],'w',newline='\r\n').write(make(*[int(x,16) for x in sys.argv[2:]]))
