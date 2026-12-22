# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,pickle,collections; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np, artwalk as A
nb,sets=A.load_gfx(__import__('os').environ['AW_TILES'],__import__('os').environ['AW_SETS'])
regs={k:tuple(v) for k,v in sets['regions'].items() if k not in('pool','rare')}
region_idx={'War-Machine':[1,20],'Captain-America':[2],'Hulk':[3,19],'Wolverine':[4],'Gambit':[5],'Venom':[6,18],'Spider-Man':[7],'Mega-Man':[8,16],'Ryu':[9],'Captain-Commando':[10],'Chun-Li':[11,21],'Jin':[12],'Zangief':[13],'Strider':[14],'Morrigan':[15,22]}
scan=pickle.load(open('scan_frames.pkl','rb'))
own,kind=pickle.load(open('own_struct2.pkl','rb'))
own3=own.copy(); kind3=kind.copy()
n=0; fr_by_region=collections.Counter()
extra_tiles=collections.defaultdict(set)
for a,fi in scan:
    ents=fi[1]
    if not ents: continue
    for name,(lo,hi) in regs.items():
        b=lo>>16
        k=sum(1 for c,at in ents if lo<=((b<<16)|c)<=hi)
        if k>=0.95*len(ents):
            bits=np.uint32(0)
            for ci in region_idx[name]: bits|=np.uint32(1<<ci)
            for j,(l,h) in enumerate(fi[2]):
                own3[l:h]|=bits; kind3[l:h]=np.where(kind3[l:h]==0,7,kind3[l:h])
            n+=1; fr_by_region[name]+=1
            break
print('scan frames attributed to a region',n)
pickle.dump((own3,kind3),open('own_struct3.pkl','wb'))
