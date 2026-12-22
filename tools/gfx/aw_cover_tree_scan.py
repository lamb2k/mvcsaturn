# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,os,pickle,collections; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np, artwalk as A
rom=A.Rom(__import__('os').environ['AW_PROG'])
nb,sets=A.load_gfx(__import__('os').environ['AW_TILES'],__import__('os').environ['AW_SETS'])
regs={k:tuple(v) for k,v in sets['regions'].items()}
bank=[rom.w(0xe5580+2*i)//2 for i in range(23)]
S=sets['sets']; obs={k[:-4]:set(v) for k,v in S.items() if k.endswith(':obs')}
idxmap={1:'War-Machine',2:'Captain-America',3:'Hulk',4:'Wolverine',5:'Gambit',6:'Venom',7:'Spider-Man',8:'Mega-Man',9:'Ryu',10:'Captain-Commando',11:'Chun-Li',12:'Jin',13:'Zangief',14:'Strider',15:'Morrigan',16:'Mega-Man',18:'Venom',19:'Hulk',20:'War-Machine',21:'Chun-Li',22:'Morrigan'}
tree=collections.defaultdict(set)
for ci,name in idxmap.items():
    r=A.walk_char(rom,ci)
    for fp,fi in r['frames'].items():
        if not fi: continue
        for c,a in fi[1]:
            for x in A.expand(c,a,bank[ci]<<16):
                if x<len(nb) and nb[x]: tree[name].add(x)
scan=pickle.load(open('scan_frames.pkl','rb'))
sc=collections.defaultdict(set)
for a,fi in scan:
    ents=fi[1]
    if not ents: continue
    for name,(lo,hi) in regs.items():
        b=lo>>16
        n=sum(1 for c,at in ents if lo<=((b<<16)|c)<=hi)
        if n>=0.95*len(ents):
            for c,at in ents:
                for x in A.expand(c,at,b<<16):
                    if x<len(nb) and nb[x]: sc[name].add(x)
for name,(lo,hi) in regs.items():
    if name in('pool','rare'): continue
    o=obs[name]; t=tree[name]; s=sc[name]
    reg=sum(1 for x in range(lo,hi+1) if nb[x])
    print('%-17s region %5d obs %5d tree %5d (miss %4d) scan %5d (miss %4d) tree-in-reg %d'%(name,reg,len(o),len(t),len(o-t),len(s),len(o-s),len([x for x in t if lo<=x<=hi])))
pickle.dump((dict(tree),dict(sc)),open('tree_scan_sets.pkl','wb'))
