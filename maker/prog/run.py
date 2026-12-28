"""run.py OUT [LISTDIR]: whole translation in OUT from ./dumps and frozen lists: code map, splits and flags, overlay groups, resident chunks. Nothing comes from the pinned set."""
import sys,os,subprocess,json,time,shutil
from pathlib import Path
P=Path(__file__).resolve().parent;sys.path.insert(0,str(P));import guard
OUT=P/sys.argv[1];IN=P/(sys.argv[2] if len(sys.argv)>2 else 'in');T=P/'src/tools';OUT.mkdir();TMP=OUT/'tmp';TMP.mkdir();code=OUT/'code';code.mkdir();W=OUT/'work';W.mkdir()
JO=os.environ['MK_COMPILER']
env={k:v for k,v in os.environ.items() if not k.startswith(('LIFT_','MVC_','SAT_','CFG_','ROM'))}
env.update(TEMP=str(TMP),TMP=str(TMP),TMPDIR=str(TMP),PYTHONDONTWRITEBYTECODE='1',PROG_GUARD=str(P/'guard.py'),MVC_CODE_OUT=str(code),MVC_DUMPS=str(P/'dumps'),SH2_TOOLS=JO)
def go(n,cmd,e):
    t=time.time();r=subprocess.run([sys.executable,'-B',str(P/'guard.py')]+[str(c) for c in cmd],env=e,capture_output=True,text=True);(OUT/(n+'.log')).write_text(r.stdout+'\n'+r.stderr)
    print(n,'exit',r.returncode,'%.0f s'%(time.time()-t),r.stdout.strip()[-300:].replace('\n',' | '),r.stderr.strip()[-600:],flush=True)
    if r.returncode:raise SystemExit(1)
shutil.copyfile(IN/'dynroots.txt',code/'dynroots.txt')
go('map',[T/'code/cfg68k.py','build'],dict(env,CFG_MODE='dyn'))
e=dict(env,MVC_THUNK4='1',LIFT_BGD=str(IN/'bgsites.txt'),SAT_BGDIRTY='1',SAT_PALDIRTY='1',LIFT_PAL=str(IN/'palsites_all.txt'),LIFT_PALCALL='1',SAT_PALTRAP='1',LIFT_PALSPAN='1',LIFT_PALHOT=str(IN/'palsites_hot.txt'),ROMDEMAND='1',MVC_RFP_EXT='1',LIFT_ROMCOLD=str(IN/'romcold.txt'),LIFT_ROMSITES=str(IN/'romsites.txt'),LIFT_FAST='a6,a7',LIFT_CCMASK='1',PATH=JO+'/bin;'+JO+'/sh-elf/bin;'+env['PATH'])
go('split',[T/'code/lift68k.py','splitmap'],dict(e,LIFT_NATIVE='1',LIFT_RET='1',LIFT_CFG='dyn'))
sys.path.insert(0,str(T/'build'));import lift_tables
res,spec,sizes=lift_tables.place_splits(W,str(IN/'res_p1.txt'),str(IN/'spec_p1.json'),str(IN/'sizeU.json'))
(W/'ovl_list_spec.txt').write_text(' '.join(sorted({x for g in json.load(open(spec))['groups'] for x in g['funcs']})))
go('groups',[T/'build/ovl.py','prep','--list',W/'ovl_list_spec.txt','--out',code/'ovl','--opt=-Os','--gmax=12288','--islands','--spec',spec,'--sizes',sizes,'--max-obj=56000','--win-kb=16','--opx','--opx-pad','128','--opx-census',str(IN/'opx.op')+','+str(IN/'opx_holes.op')],e)
go('resident',[T/'build/lift_sh2.py','--opt=-Os','--chunk=25','--islands','--define=-DROMFINE','--define=-DROMDEMAND','--define=-DMVC_RFP_EXT','--list',res,'--order',IN/'order_p1.txt','--groups',code/'ovl/groups.json'],e)
print('done')
