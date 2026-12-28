"""ui.py OUT : the five menu sounds from the user's own MAME. ui_keys.txt: button presses to reach a fight; ui_list.txt: the sounds asked for. Needs MAME_EXE and CPS2SAT_ROMPATH."""
import os,sys,subprocess
from pathlib import Path
H=Path(__file__).resolve().parent;d=Path(sys.argv[1]).resolve();d.mkdir(parents=True)
for n in('nv','cfg','snap'):(d/n).mkdir()
P=lambda p:p.as_posix();E=dict(os.environ,SW_ROOT=P(d),SW_SEQ=P(H/'ui_keys.txt'),SW_PARK='3075',SW_LIST=P(H/'ui_list.txt'),SW_CAP='900')
with open(d/'mame.log','w') as f:r=subprocess.run([os.environ['MAME_EXE'],'mvscur1','-rompath',os.environ['CPS2SAT_ROMPATH'],'-video','none','-sound','none','-wavwrite',P(d/'ref.wav'),'-samplerate','44100','-nothrottle','-skip_gameinfo','-autoboot_delay','0','-nvram_directory',P(d/'nv'),'-cfg_directory',P(d/'cfg'),'-snapshot_directory',P(d/'snap'),'-autoboot_script',P(H/'ui_sweep.lua'),'-seconds_to_run','600'],env=E,cwd=d,stdout=f,stderr=f)
if r.returncode or not (d/'sw.txt').exists():raise SystemExit('MAME stopped: '+(d/'mame.log').read_text()[-800:])
