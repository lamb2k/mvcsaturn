# artwalk lane script (2026-11-16). Run with the evidence folder as the working directory; inputs by env AW_PROG, AW_TILES, AW_SETS (see docs/notes/ARTWALK.md section 10). Derived game data stays outside git.
import sys,pickle,json,collections,math; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np, artwalk as A
nb,sets=A.load_gfx(__import__('os').environ['AW_TILES'],__import__('os').environ['AW_SETS'])
regs={k:tuple(v) for k,v in sets['regions'].items() if k not in('pool','rare')}
S=sets['sets']; obs={k[:-4]:set(v) for k,v in S.items() if k.endswith(':obs')}
tree,sc=pickle.load(open('tree_scan_sets.pkl','rb'))
bl=pickle.load(open('hrd_blob_sizes.pkl','rb'))
CHCO={'Chun-Li':(396,224),'Ryu':(408,256),'Zangief':(720,552),'Morrigan':(448,312),'Captain-Commando':(516,400),'Mega-Man':(364,284),'Strider':(700,488),'Spider-Man':(684,364),'Jin':(456,352),'Captain-America':(832,440),'Venom':(908,700),'Hulk':(608,336),'Gambit':(808,556),'War-Machine':(796,516),'Wolverine':(404,264)}
def kb(name,tset,lo,hi):
    b=bl[name]; pages=0; cur=0
    for c in sorted(tset):
        n=b[c]
        if cur+n>4096: pages+=1; cur=0
        cur+=n+(n&1)
    if cur: pages+=1
    head=math.ceil((64+16384+4*(hi-lo+1))/4096)
    return (head+pages)*4, head*4, pages*4
rows=[]
for name,(lo,hi) in regs.items():
    reg=set(x for x in range(lo,hi+1) if nb[x])
    st=((tree[name]|sc[name])&reg)
    o=obs[name]
    # tiles inside region seen only by static tree vs scan
    ko=kb(name,o,lo,hi); ks=kb(name,st,lo,hi); kc=kb(name,reg,lo,hi)
    rows.append(dict(name=name,region=len(reg),static=len(st),obs=len(o),miss=len(o-st),tree=len(tree[name]&reg),scan=len(sc[name]&reg),
        kb_static=ks[0],kb_obs=ko[0],kb_ch=kc[0],doc_ch=CHCO[name][0],doc_co=CHCO[name][1],head=ks[1]))
    print('%-17s reg %5d static %5d (%5.1f%%) obs %5d miss %3d | KB static %4d  CO(mine) %4d CO(doc) %4d  CH(mine) %4d CH(doc) %4d'%(name,len(reg),len(st),100*len(st)/len(reg),len(o),len(o-st),ks[0],ko[0],CHCO[name][1],kc[0],CHCO[name][0]))
json.dump(rows,open('t1.json','w'),indent=1)
print('totals static KB',sum(r['kb_static'] for r in rows),'CH doc',sum(r['doc_ch'] for r in rows),'CO doc',sum(r['doc_co'] for r in rows))
