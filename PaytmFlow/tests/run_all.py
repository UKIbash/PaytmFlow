"""Run suites in separate processes so database and model state cannot leak between tests."""
import subprocess
import sys
from pathlib import Path
from time import perf_counter

if __name__=='__main__':
    folder=Path(__file__).resolve().parent
    files=[folder/'check.py',*sorted(folder.glob('test_*.py'))]
    started=perf_counter()
    for p in files:
        print('Running',p.name,flush=True)
        subprocess.run([sys.executable,str(p)],cwd=folder.parent,check=True)
    print('All',len(files),'suites passed in',round(perf_counter()-started,2),'seconds.')
