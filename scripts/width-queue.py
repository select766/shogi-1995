"""Run a single measurement lane, interleaving training and 86Box jobs."""
import sys,time,json,subprocess,hashlib
from pathlib import Path
from datetime import datetime
local=Path('.local/width')
out=Path('results/width-20261229')
models=Path('/media/select766/HDCZ-UT/s7ubuntu/dev/shogi-1995/models/width-20261229')
tags='p8 m16 p16 m32 p32 m4 m12 m24 m6 m10 m8 p4 p24'.split()
def run(task,*args):
    print(datetime.now(),task,args,flush=True)
    with (local/(str(args[0])+'-'+task+'.log')).open('a') as f:
        return subprocess.call([sys.executable,'-u','scripts/width-'+task+'.py',*args],stdout=f,stderr=subprocess.STDOUT)==0
def complete(tag):
    path=out/(tag+'.json')
    return path.exists() and json.loads(path.read_text()).get('complete')
if sys.argv[1]=='measure':
    for tag in tags:
        path=models/tag
        while not (path/'manifest.json').exists():
            time.sleep(30)
        model=path/'model.bin'
        assert hashlib.sha256(model.read_bytes()).hexdigest()==json.loads((path/'manifest.json').read_text())['sha256']
        if not (local/(tag+'.ext2')).exists() and not run('image',tag,model):continue
        if not (out/(tag+'-diag.json')).exists() and not run('diagnostics',tag,model):
            print('diagnostic failed',tag,flush=True)
        if not (out/(tag+'.json')).exists():run('measure',tag)
else:
    for tag in ['D42','micro']+tags:
        while tag in tags and not (out/(tag+'-diag.json')).exists():time.sleep(30)
        if not (out/(tag+'-opening.json')).exists():run('opening',tag)
