"""make_disc.py : builds the Marvel vs. Capcom disc for the Sega Saturn from your own ROM set, with your own MAME.

  python make_disc.py --roms FOLDER --bios FILE --compiler ZIP --mame MAME.EXE --out NEWFOLDER [--check] [--resume] [--music FOLDER --ui FOLDER]

--roms    folder with the ROM set mvscur1 (USA 971222), its key file mvscu.key and dl-1425.bin (sound chip). Zip files or folders, as MAME uses them.
--bios    the boot ROM of a Saturn, 512 KB (or a folder with one). Two pieces of the disc's start are read from it, because the console wants them unchanged.
--compiler  Jo Engine v2025.1 as a zip file or folder, from https://github.com/johannes-fetz/joengine ; only its SH-2 compiler (GCC 9.3.0) is used.
--mame    MAME 0.289. It records the music; no window opens.
--out     a folder that does not exist yet, on a disk with 3 GB free. The disc is art.cue, art.iso and tracks/ in it.
--check   only test the ROM set, the programs and the disk space, then stop.
--resume  go on in the same folder after a stop.
--music, --ui   recordings that this tool made before, instead of recording again.
Needs Python 3.12 with numpy and capstone. Nothing is written outside --out."""
import sys,os,shutil,subprocess,time,json,struct,argparse,platform
from pathlib import Path
sys.dont_write_bytecode=True
HOME=Path(__file__).resolve().parent;sys.path[:0]=[str(HOME),str(HOME/'disc')]
def stop(*l):raise SystemExit('\n'.join(['','STOP. '+l[0],*l[1:]]))
ap=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
for a in('--roms','--bios','--compiler','--mame','--out'):ap.add_argument(a,required=True)
for a in('--music','--ui'):ap.add_argument(a)
for a in('--check','--resume'):ap.add_argument(a,action='store_true')
ap.add_argument('--compare',help=argparse.SUPPRESS);ap.add_argument('--checks',help=argparse.SUPPRESS)      # for the makers: a finished disc, a folder with files to compare with
A=ap.parse_args();N=Path(A.out).resolve();MAME=Path(A.mame).resolve();T0=time.time()

# ---------------------------------------------------------------- tests before anything is written
if sys.version_info[:2]!=(3,12):print('Note: this was only tried with Python 3.12; this is',platform.python_version())
try:
    import numpy as np,capstone
except ImportError as e:stop('Python cannot find %s.'%e.name,'Install it with:  python -m pip install numpy==2.5.3 capstone==5.0.7')
if os.name!='nt':stop('This tool needs Windows: the compiler is a Windows program.')
import romset,ip,compiler
ROM=romset.find(Path(A.roms),stop);HEAD=ip.make(ip.find(A.bios,stop));GNU=compiler.find(A.compiler,stop)
if not MAME.is_file():stop('There is no MAME at %s.'%MAME,'Give the whole path of the program, for example  --mame C:/MAME/mame.exe')
if not(A.music and A.ui):
    v=subprocess.run([str(MAME),'-version'],capture_output=True,text=True,cwd=str(MAME.parent)).stdout.strip()
    if not v.startswith('0.289'):stop('This MAME is version "%s"; the tool needs 0.289.'%(v or 'unknown'),'Another version can play the music with other timing, and the lengths and loop points would not fit.')
p=N
while not p.exists():p=p.parent
if shutil.disk_usage(p).free<3e9 and not A.resume:stop('There are only %.1f GB free where --out is; the tool needs 3 GB.'%(shutil.disk_usage(p).free/1e9))
if any(ord(c)>126 or c in ' "\'' for c in str(N)+str(HOME)):stop('The compiler cannot work in folders with spaces or accents in their names.','This folder: %s'%HOME,'--out: %s'%N)
if N.exists() and not A.resume and not A.check:stop('%s is there already.'%N,'Give a new folder, or add --resume to go on with it.')
print('ROM set, boot ROM, compiler, MAME, Python and disk space are right.',flush=True)
if A.check:raise SystemExit(0)

# ---------------------------------------------------------------- set up
N.mkdir(exist_ok=A.resume);LOG=open(N/'build.log','a' if A.resume else 'w',encoding='utf-8');DONE=(N/'done.txt').read_text().splitlines() if (N/'done.txt').exists() else []
J=N/'compiler';compiler.write(GNU,J);(N/'tmp').mkdir(exist_ok=True)
KEEP=('SYSTEMROOT','APPDATA','USERPROFILE','WINDIR','COMSPEC','PATHEXT','NUMBER_OF_PROCESSORS','MK_TEST','MK_SITE','PYTHONPATH','SUNPRO_DEPENDENCIES')      # nothing else of the computer's settings gets in
W=Path(os.environ['SYSTEMROOT']);ENV={k:v for k,v in os.environ.items() if k.upper() in KEEP}
ENV.update(PATH=';'.join(map(str,(J/'bin',J/'sh-elf/bin',W/'System32',W))),PYTHONDONTWRITEBYTECODE='1',TEMP=str(N/'tmp'),TMP=str(N/'tmp'),MK_COMPILER=J.as_posix(),MK_TOOLS=(HOME/'tools').as_posix(),CODEC_WORK=str(N/'tmp'))
if A.checks:ENV['MK_CHECKS']=str(Path(A.checks).resolve())
def say(*a):print(*a,flush=True);print(*a,file=LOG,flush=True)
def step(name,script,*a,cwd=None,live=False,**e):
    if name in DONE:return say('kept: '+name)
    t=time.time();q=dict(ENV,**{k:str(v) for k,v in e.items()})
    if 'PYTHONPATH' in e and 'PYTHONPATH' in ENV:q['PYTHONPATH']+=';'+ENV['PYTHONPATH']
    c=[sys.executable,'-B',str(script),*map(str,a)]
    if live:      # the step's count (lines that begin with two spaces) is shown while it works
        p=subprocess.Popen(c,cwd=str(cwd or N),env=q,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);O=[]
        for z in p.stdout:
            O.append(z);z.startswith('  ') and print(z.rstrip(),flush=True)
        r=subprocess.CompletedProcess(c,p.wait(),''.join(O),'')
    else:r=subprocess.run(c,cwd=str(cwd or N),env=q,capture_output=True,text=True)
    LOG.write('==== %s\n%s\n%s\n'%(name,r.stdout,r.stderr));LOG.flush();say('%-28s %5.0f s'%(name,time.time()-t))
    if r.returncode:stop('The step "%s" failed. The whole text is in %s.'%(name,N/'build.log'),(r.stderr or r.stdout)[-1200:])
    with open(N/'done.txt','a') as f:f.write(name+'\n')
romset.write(ROM,N/'roms');ZIP=N/'roms/mvscur1.zip';KEY=N/'roms/mvscur1/mvscu.key'
for d in('prog','data','link12','art','snd','text'):
    if not(N/d).exists():shutil.copytree(HOME/d,N/d)
for n in('isofile.py','opxgate.py','table_ends.txt'):shutil.copyfile(HOME/n,N/n)
F=N/'files';F.mkdir(exist_ok=True)

# ---------------------------------------------------------------- the steps
step('program from ROM and key',HOME/'dumps.py',ZIP,KEY,N/'prog/dumps')
if A.music and A.ui:MUSIC,UI=Path(A.music).resolve(),Path(A.ui).resolve()
else:
    MUSIC,UI=N/'music',N/'ui'
    for d,s in((MUSIC,'record the music'),(UI,'record five menu sounds')):
        if s not in DONE and d.exists():shutil.rmtree(d)
    e=dict(MAME_EXE=MAME,CPS2SAT_ROMPATH=N/'roms');say('MAME plays the music now, about ten minutes')
    step('record the music',HOME/'rec/rec.py',MUSIC,**e);step('record five menu sounds',HOME/'rec/ui.py',UI,**e)
if 'pictures and samples' not in DONE:
    t=time.time();import zipfile;z=zipfile.ZipFile(ZIP);sw=lambda n:np.frombuffer(z.read(n),'<u2').byteswap().tobytes();(N/'qsound.bin').write_bytes(sw('mvc.11m')+sw('mvc.12m'))
    def un(a):
        n=len(a)
        if n<=2:return a
        q=n//4;a=np.concatenate([un(a[:n//2]),un(a[n//2:])]);return np.concatenate([a[:q],a[2*q:3*q],a[q:2*q],a[3*q:]])
    o=[]
    for bank in((13,15,17,19),(14,16,18,20)):w=np.stack([np.frombuffer(z.read('mvc.%dm'%k),'<u2') for k in bank],1).reshape(-1).view('<u8');o+=[un(w[i:i+0x40000]) for i in range(0,len(w),0x40000)]
    g=np.concatenate(o).view('u1');g.tofile(N/'gfx.bin');TL=np.empty((262144,128),np.uint8)
    for a in range(0,262144,16384):
        p=np.unpackbits(g[a*128:(a+16384)*128].reshape(-1,4),axis=1).reshape(-1,4,8);p=((p[:,0]|p[:,1]<<1|p[:,2]<<2|p[:,3]<<3)+1&15).reshape(16384,-1);TL[a:a+16384]=p[:,0::2]<<4|p[:,1::2]
    np.save(N/'tiles.npy',TL);del TL,g,o;say('%-28s %5.0f s'%('pictures and samples',time.time()-t));open(N/'done.txt','a').write('pictures and samples\n')
prog=N/'prog';step('translate, compile',prog/'run.py','r1',cwd=prog);step('later program changes',prog/'stage2.py','r1',cwd=prog)
H=N/'link12/src/home';D=prog/'dumps';step('menu letters',N/'text/letters.py',H/'menu_font.h',ART_TILES=N/'tiles.npy',PROG=D/'prog.bin')
mv=N/'text/moves';e=dict(CFG=prog/'r1/code/cfg_dyn.json',PROG=D/'prog.bin',MVC_DUMPS=D,MVC_CODE_OUT=mv,PYTHONPATH=mv);step('listing for the move list',mv/'listing.py',mv/'all.dis',cwd=mv,**e);step('move list',mv/'mkdata.py',H/'home_moves.inc',cwd=mv,**e)
step('ROM pieces',N/'data/data11.py',N/'d')
if 'blocks of game data' not in DONE:say('The game data is packed for the disc now, about four minutes:')
step('blocks of game data',N/'data/romd_blk.py',N/'d/ROMD.BIN',N/'data/lists/romd_blocks.txt',N/'link12/src/art/inc/rb_list.h',live=True);step('link',N/'link12/link_m12.py',N/'l',MK_ROMZIP=ZIP);step('parts of the endings',N/'data/blk.py',N/'l/OVL.BIN',N/'d/ROMD.BIN',N/'data/lists/blk_layout.txt',N/'l/BLK.BIN')
step('sprites',N/'art/art_mx.py',N/'a',ART_TILES=N/'tiles.npy');step('small sprite boxes',N/'art/art_box.py','make',N/'a',ART_TILES=N/'tiles.npy');step('stages, screens',N/'art/art_scr.py','make',N/'a',STG_GFX=N/'gfx.bin',STG_WORK=N/'tmp')
step('sounds',N/'snd/snd_mk.py','make',N/'s',SND_ROM=N/'qsound.bin',SND_UI=UI)
step('streamed music',HOME/'tools/audio/music_stream.py','--music',MUSIC,'--out',N/'m','--ids','0b,0c,0d,0e,0f,10,11,12,13,14,15,16,17,18,19,1a,1b,1c,1d,1e,1f,20,21,22,23,24,25,26,28,2a,2c,2d,2e')
step('streamed music, player select',HOME/'tools/audio/music_stream.py','--music',MUSIC,'--out',N/'m2','--rate','11025','--ids','02')
step('CD tracks',HOME/'tools/audio/musictracks.py',MUSIC,MUSIC/'music.json',N/'tracks');step('settings',N/'text/ee.py',F/'EE.BIN',N/'l/EEROW.BIN',D/'prog.bin')
bd=N/'boot';bd.mkdir(exist_ok=True);CW=N/'link12/src/cw_saturn'
import cart_parts;(bd/'cart_parts.h').write_text(cart_parts.header((N/'l/CART.BIN').read_bytes())[0],newline='\n')      # which parts of CART.BIN the loader reads and which it writes itself; stops if the list does not give back the file
LD=HOME/'loader';GCC=[J/'bin/sh-elf-gcc.exe','-m2','-mb','-w','-fno-builtin','-ffreestanding','-iquote',LD,'-iquote',CW,'-iquote',N/'l/gen','-DSAT_LW_BASE=0x259000u','-DSAT_LD_NW','-DSAT_BOOT_LABEL','-DMVC_READ_AHEAD=8','-DMVC_AHEAD_NO_PARTS=1','-DMVC_CART_PARTS=1','-DCDL_DIR_AHEAD=1','-iquote',bd]
for c in(GCC+['-O2','-c',LD/'boot.c','-o','boot.o'],GCC+['-Os','-c',LD/'cdl.c','-o','cdl_s.o'],
  [J/'bin/sh-elf-gcc.exe','-m2','-mb','-nostartfiles','-nostdlib','-T',LD/'own.ld','boot.o','cdl_s.o','-lgcc','-o','own.elf','-Wl,-e,_main'],
  [J/'sh-elf/bin/objcopy.exe','-O','binary','-j','.text','own.elf',F/'0.BIN']):
    r=subprocess.run([str(x) for x in c],cwd=bd,env=ENV,capture_output=True,text=True)
    if r.returncode:stop('The loader could not be made.',r.stderr[-1500:])
for d in('l','d','a','s','m','m2'):
    for p in (N/d).glob('*.BIN'):shutil.copyfile(p,F/p.name)
for n in('ABS.TXT','BIB.TXT','CPY.TXT'):(F/n).write_bytes(b'MVC SATURN PLATFORM BUILD (PRIVATE, CONTAINS GAME DATA)\r\n')
step('table check',N/'opxgate.py',prog/'r1/final',D/'ops.bin',F,'--elf',N/'l/m6.elf','--room',180704)      # every table entry that the program can read is whole; finds its own control each time
import iso
want={l.split()[0] for l in (HOME/'disc/layout.txt').read_text().splitlines()[2:]};files={p.name:p.read_bytes() for p in F.iterdir() if p.name in want}
if set(files)!=want:stop('These files of the disc were not made: '+', '.join(sorted(want-set(files))))
# sums that the disc carries: first the program parts in OVL.BIN, then the four start files in EE.BIN. Nothing may change a file after this
import ovl_sums,boot_sums,isofile
files['OVL.BIN']=ovl_sums.put(files['OVL.BIN']);files['EE.BIN']=boot_sums.seal(files['EE.BIN'],[files[n] for n in boot_sums.NAMES])
I=iso.make(files,HOME/'disc/layout.txt',HEAD,N/'art.iso');q=['FILE "art.iso" BINARY','  TRACK 01 MODE1/2048','    INDEX 01 00:00:00','    POSTGAP 00:02:00']      # gaps as in our own package: after the data and before the first sound track only
for i in range(2,68):q+=['FILE "tracks/t%02d.raw" BINARY'%i,'  TRACK %02d AUDIO'%i]+['    PREGAP 00:02:00']*(i==2)+['    INDEX 01 00:00:00']
w=boot_sums.wrong(isofile.files(N/'art.iso'))      # both read back from the finished image
if w or ovl_sums.check(N/'art.iso'):stop('The sums on the disc do not fit its files. '+', '.join(w),'Please keep %s.'%(N/'build.log'))
import laycheck;w=laycheck.check(laycheck.files(N/'art.iso'))[2]      # the sprite decoder and every sprite set must have the same table layout
if w:stop('The pictures of the fighters do not fit the program: '+'; '.join(w[:3]),'Please keep %s.'%(N/'build.log'))
(N/'art.cue').write_text('\n'.join(q)+'\n')
# ---------------------------------------------------------------- is it the disc we know?
import hashlib
bad=[];sums=[l.split() for l in (HOME/'disc/sums.txt').read_text().splitlines() if l[0]!='#'];h=lambda b:hashlib.sha256(b).hexdigest()
for n,s in sums:
    b=files[n] if n in files else (N/n).read_bytes() if (N/n).exists() else b''
    if h(b)!=s:bad.append(n)
say('%d of %d files and tracks have the expected checksums, %.0f minutes in all'%(len(sums)-len(bad),len(sums),(time.time()-T0)/60))
if A.compare:
    import isofile
    R=isofile.files(A.compare);say('compared with a finished disc: files',len(R),'different',[n for n in R if files.get(n)!=R[n]],'image equal',Path(A.compare).read_bytes()==I)
if bad:stop('The disc was made, but it is not the one we know. Different: '+', '.join(bad[:12])+(' and %d more'%(len(bad)-12) if len(bad)>12 else ''),'Do not trust it. Please keep %s.'%(N/'build.log'))
say('READY: %s'%(N/'art.cue'))
