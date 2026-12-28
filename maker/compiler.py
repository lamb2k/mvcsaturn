"""compiler.py : finds the SH-2 compiler that the user fetched from its publisher, tests every file by checksum and copies what the build needs. Nothing is run before the test.
It is GCC 9.3.0 with Binutils 2.34 for Windows, as published in Jo Engine v2025.1 (folder Compiler/WINDOWS). --compiler takes the publisher's zip file or the unpacked folder."""
import hashlib,zipfile
from pathlib import Path
LIST=[l.split() for l in (Path(__file__).resolve().parent/'compiler.txt').read_text().splitlines() if l and l[0]!='#']      # file, size, sha256; texts with plain line ends
URL='https://github.com/johannes-fetz/joengine/archive/refs/tags/v2025.1.zip'
HELP=['Get Jo Engine v2025.1 from its publisher and give the zip file as it is:','  '+URL,'  --compiler FOLDER/joengine-2025.1.zip','Later versions of Jo Engine carry another compiler, which makes another program.']
def clean(n,b):return b.replace(b'\r\n',b'\n') if n.endswith('.h') else b
def find(p,stop):
    p=Path(p)
    if not p.exists():stop('There is no compiler at %s.'%p,*HELP)
    if p.is_file():
        try:z=zipfile.ZipFile(p)
        except zipfile.BadZipFile:stop('%s is not a whole zip file.'%p,*HELP)
        names=z.namelist();i=[n[:-len(LIST[0][0])] for n in names if n.endswith('Compiler/WINDOWS/'+LIST[0][0])];names=set(names)
        root=i[0] if i else '';read=lambda n:z.read(root+n) if root+n in names else None
    else:
        root=next((q for q in(p,p/'WINDOWS',p/'Compiler/WINDOWS',*sorted(p.glob('*/Compiler/WINDOWS'))) if (q/LIST[0][0]).is_file()),p);read=lambda n:(root/n).read_bytes() if (root/n).is_file() else None
    got={};miss=[];other=[]
    for n,s,h in LIST:
        b=read(n)
        if b is None:miss.append(n);continue
        b=clean(n,b)
        if len(b)!=int(s) or hashlib.sha256(b).hexdigest()!=h:other.append(n);continue
        got[n]=b
    if not miss and not other:return got
    few=lambda t,l:['%s (%d): %s%s'%(t,len(l),', '.join(l[:6]),' ...' if len(l)>6 else '')] if l else []
    stop('This is not the compiler that the tool needs.' if got or other else 'No compiler was found in %s.'%p,'%d of %d files are right.'%(len(got),len(LIST)),*few('Missing',miss),*few('Other version or damaged',other),*HELP)
def write(got,O):
    if (O/'ok').exists():return
    for n,b in got.items():(O/n).parent.mkdir(parents=True,exist_ok=True);(O/n).write_bytes(b)
    (O/'ok').write_text('ok')
