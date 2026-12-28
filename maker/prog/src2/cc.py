import os,subprocess,sys
from pathlib import Path
J=Path(os.environ['MK_COMPILER']);ENV=dict(os.environ,PATH=f"{J/'bin'};{J/'sh-elf/bin'};"+os.environ['PATH'])
B={'gcc':J/'bin/sh-elf-gcc.exe','objdump':J/'sh-elf/bin/objdump.exe','objcopy':J/'bin/sh-elf-objcopy.exe','nm':J/'sh-elf/bin/nm.exe'}
def run(t,*a,cwd=None):
    r=subprocess.run([str(B[t]),*map(str,a)],env=ENV,capture_output=True,text=True,cwd=cwd)
    if r.returncode:raise SystemExit(t+': '+r.stderr[:800])
    return r.stdout
if __name__=='__main__':print(run(*sys.argv[1:]))
