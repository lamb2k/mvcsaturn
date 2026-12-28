"""guard.py SCRIPT ARGS: run a Python script; every write, delete, move or folder made outside this folder is refused."""
import sys,os
ROOT=os.path.normcase(os.path.realpath(os.path.dirname(os.path.abspath(__file__))))+os.sep
def bad(p):
    if isinstance(p,int) or p is None:return False
    q=os.path.normcase(os.path.realpath(os.path.abspath(os.fsdecode(p))));return not (q+os.sep).startswith(ROOT) and os.path.basename(q)!='nul'
def hook(e,a):
    if e=='open':
        p,m,f=a
        if ((isinstance(m,str) and any(c in m for c in 'wax+')) or (isinstance(f,int) and f&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))) and bad(p):raise PermissionError('GUARD: write outside: %s'%p)
    elif e in('os.remove','os.rmdir','os.mkdir','os.truncate','os.utime','os.chmod','shutil.rmtree') and bad(a[0]):raise PermissionError('GUARD: %s outside: %s'%(e,a[0]))
    elif e in('os.rename','os.link','os.symlink') and (bad(a[0]) or bad(a[1])):raise PermissionError('GUARD: %s outside: %s'%(e,a[:2]))
sys.addaudithook(hook)
if __name__=='__main__':
    import runpy;sys.argv=sys.argv[1:];sys.path[0]=os.path.dirname(os.path.abspath(sys.argv[0]));runpy.run_path(sys.argv[0],run_name='__main__')
