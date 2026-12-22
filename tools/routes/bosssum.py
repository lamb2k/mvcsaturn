import re,sys
p,tag=sys.argv[1],sys.argv[2]
hp2=[];hp1=[];frames=[];res=''
body_health=[]
for l in open(p):
    m=re.match(r'(\d+) S .*hp1=([0-9a-f]+) hp2=([0-9a-f]+)',l)
    if m: frames.append(int(m[1]));hp1.append(int(m[2],16));hp2.append(int(m[3],16))
    body=re.search(r' S mode=8 won=7 .* H=[0-9a-f]+/[0-9a-f]+/([0-9a-f]+)/',l)
    if body: body_health.append(int(body[1],16))
    if ' MODE ' in l and '-> 12' in l: res+='->12@'+l.split()[0]
    if ' MODE ' in l and ('-> 2' in l or '-> 3' in l or '-> 5' in l or '-> 6' in l or '-> 7' in l or '-> 9' in l or '-> 1' in l) and '-> 12' not in l and '-> 16' not in l: res+=' '+l.split(' MODE ')[1].strip()
# Report Onslaught's two body bars independently of the transient opponent on point.
forms=1 + int(any(before < 0x70 and after == 0x90 for before,after in zip(body_health,body_health[1:]))) if body_health else 'unknown'
dmg=0
for a,b in zip(hp2,hp2[1:]):
    if b<a: dmg+=a-b
# The eighth clear enters the ending directly. Mode 12 is the regular match result.
win='WIN' if re.search(r'^\d+ MODE 8 -> 28 won=8\b',open(p).read(),re.MULTILINE) else 'loss'
print(f"{tag} frames={frames[-1] if frames else 0} bossdmg={dmg} forms={forms} lasthp2={hp2[-1] if hp2 else -1:x} lasthp1={hp1[-1] if hp1 else -1:x} {res} {win}")
