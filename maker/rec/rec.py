"""rec.py OUT : the 47 tunes, recorded by the tester's own MAME from the tester's own ROM set. Needs MAME_EXE and CPS2SAT_ROMPATH. The game's main processor is held, the sound processor is asked for tune N (tools/audio/inject.lua).
Fixed: MAME 0.289; eight tunes a run in number order, 200 s each; then 0b, 12, 20 (200 s), 1d (420 s) and 23 (300 s) alone. Length and loop of each tune: tunes.txt. Byte equal to our recordings of 15 Nov 2026."""
import sys,os,json,time,shutil,hashlib
from pathlib import Path
sys.dont_write_bytecode=True;TA=str(Path(__file__).resolve().parent.parent/'tools/audio');sys.path.insert(0,TA);import render_music as R
T={int(l.split()[0],16):l.split()[1:] for l in (Path(__file__).resolve().parent/'tunes.txt').read_text().splitlines() if l[0]!='#'}
def cut(x,i):        # from the first audible sample, as long as the list says; a loop's end is blended into its start as render_music.py does
    import numpy as np
    k=int(np.nonzero(np.abs(x.astype(np.int32)).max(axis=1)>8)[0][0]);n=int(T[i][0]);y=x[k:k+n];assert len(y)==n,('recording too short',hex(i),len(y),n)
    return R.crossfade_wrap(y,int(T[i][1])) if T[i][1]!='-' else y
def info(i):
    if T[i][1]=='-':return dict(id=i,found=False)
    a,p=int(T[i][1]),int(T[i][2]);return dict(id=i,found=True,loop_start=a,period=p,loop_start_s=round(a/44100,3))
def main(out):
    out=Path(out).resolve();w=out/'w';out.mkdir(parents=True);t0=time.time();ids=list(range(1,0x30))      # the place in a run changes a recording slightly, so the grouping is part of the recipe
    J=[(ids[i:i+8],200.) for i in range(0,len(ids),8)]+[([i],200.) for i in(0x0b,0x12,0x20)]+[([0x1d],420.),([0x23],300.)]      # these five again, alone: that is how ours were made
    for n,(ch,slot) in enumerate(J):
        t=time.time();d=w/('r%d'%n);wav,times=R.run_mame(str(d),ch,slot,os.environ['MAME_EXE'],os.environ['CPS2SAT_ROMPATH'],TA.replace('\\','/')+'/inject.lua');a=R.load(wav)
        for i in ch:R.save_wav(str(out/('m%02x.wav'%i)),cut(a[int(times[i]*44100):int((times[i]+slot-3.5)*44100)],i))
        del a;shutil.rmtree(d);print('run',n,[hex(i) for i in ch],'%.0f s'%(time.time()-t),flush=True)
    json.dump({'%02x'%i:info(i) for i in T},open(out/'music.json','w'),indent=1,sort_keys=True);print('all tunes %.0f s'%(time.time()-t0))
if __name__=='__main__':main(sys.argv[1])
