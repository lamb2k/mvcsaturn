"""romset.py : finds the ROM set in the user's folder, tests every file by checksum and writes one clean copy for the build and for MAME.
Files may lie in zip files or folders named mvscur1, mvscu, mvsc, qsound_hle, qsound (as MAME accepts them) or straight in the folder. A file counts by its content, not by its name."""
import hashlib,zipfile
from pathlib import Path
SUMS=[l.split() for l in (Path(__file__).resolve().parent/'romset.txt').read_text().splitlines() if l and l[0]!='#']      # file, size, sha256
SETS=('mvscur1','mvscu','mvsc','qsound_hle','qsound')
def candidates(R):
    for p in [R/(s+'.zip') for s in SETS]+[q for s in SETS for q in sorted((R/s).glob('*'))]+sorted(R.glob('*')):
        if p.is_file() and p.suffix.lower()=='.zip':
            if p.stem.lower() not in SETS:continue
            try:
                with zipfile.ZipFile(p) as z:
                    for i in z.infolist():
                        if not i.is_dir():yield p.name+'/'+i.filename,i.file_size,(lambda z=z,i=i:z.read(i))
            except (zipfile.BadZipFile,OSError) as e:yield p.name,-1,str(e)
        elif p.is_file():yield p.relative_to(R).as_posix(),p.stat().st_size,p.read_bytes
def find(R,stop):
    if not R.is_dir():stop('There is no folder %s.'%R,'--roms wants the folder that holds mvscur1.zip.')
    size={int(s) for _,s,_ in SUMS};want={h:n for n,_,h in SUMS};got={};wrong={};broken=[];names=set()
    for where,s,read in candidates(R):
        if s==-1:broken.append('%s cannot be opened: %s'%(where,read));continue
        n=where.split('/')[-1].lower();names.add(n)
        if s in size and len(got)<len(want):
            try:b=read()
            except Exception as e:broken.append('%s is damaged: %s'%(where,e));continue
            h=hashlib.sha256(b).hexdigest()
            if h in want:got.setdefault(want[h],b);continue
        if n in {w for w,_,_ in SUMS}:wrong[n]=(where,s)
    miss=[(n,int(s)) for n,s,_ in SUMS if n not in got]
    if not miss:return got
    L=[]
    for n,s in miss:
        w=wrong.get(n);L.append('  %-12s %s'%(n,'missing' if not w else 'wrong size: %d bytes, must be %d (%s)'%(w[1],s,w[0]) if w[1]!=s else 'wrong content (%s)'%w[0]))
    first='The ROM set is not complete.' if got else 'No file of the ROM set was found in %s.'%R
    if got and any(n in wrong for n,_ in miss):first='The ROM set has wrong files.'
    tail=[]
    if any(n.startswith('mvcu.') for n,_ in miss) and any(n.startswith(('mvce.','mvcj.','mvca.','mvch.','mvcb.','mvc.0')) and not n.startswith('mvcu') for n in names):tail.append('The program files mvcu.03 to mvcu.10 decide the version. This may be another version of the game; the tool works only with mvscur1.')
    if any(n=='mvscu.key' for n,_ in miss):tail.append('mvscu.key is the 20 byte key file; MAME wants it too.')
    if any(n=='dl-1425.bin' for n,_ in miss):tail.append('dl-1425.bin belongs to the sound chip; MAME has it in the set qsound_hle.')
    stop(first,*broken,'%d of %d files are right. Not right:'%(len(got),len(SUMS)),*L,*tail)
def write(got,O):
    if (O/'ok').exists():return
    (O/'mvscur1').mkdir(parents=True,exist_ok=True);(O/'qsound_hle').mkdir(exist_ok=True)
    with zipfile.ZipFile(O/'mvscur1.zip','w',zipfile.ZIP_STORED) as z:
        for n,b in sorted(got.items()):
            if n.startswith('mvc'):z.writestr(zipfile.ZipInfo(n),b)
    (O/'mvscur1/mvscu.key').write_bytes(got['mvscu.key']);(O/'qsound_hle/dl-1425.bin').write_bytes(got['dl-1425.bin']);(O/'ok').write_text('ok')
