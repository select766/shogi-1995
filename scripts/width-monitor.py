"""Keep local measurements and report running through the study deadline."""
import hashlib,json,sys,subprocess,time,os
from datetime import datetime
from pathlib import Path
local=Path('.local/width')
out=Path('results/width-20261229')
train=Path('.local/feature-cache/halfkp-128m-v1/train')
models=Path('/media/select766/HDCZ-UT/s7ubuntu/dev/shogi-1995/models/width-20261229')
def read(p):
    try:return json.loads(p.read_text())
    except (FileNotFoundError,json.JSONDecodeError):return {}
def stale(p):
    return not p.exists() or time.time()-p.stat().st_mtime>360
def launch(log,*cmd):
    print(datetime.now(),cmd,flush=True)
    with (local/(log+'.log')).open('a') as f:
        return subprocess.Popen([sys.executable,'-u',*cmd],stdout=f,stderr=subprocess.STDOUT)
def running(script):
    for item in Path('/proc').glob('[0-9]*/cmdline'):
        try:
            if script.encode() in item.read_bytes().split(b'\0'):return True
        except OSError:pass
    return False
def recover():
    # Preserve any interrupted local encoding. Use external storage for the second copy.
    m=train/'manifest.json'
    alternate=models/'feature-recovery'
    if not read(m).get('complete') and stale(m) and not running('scripts/encode-halfkp-parallel.py'):
        if not alternate.exists():
            args=read(Path('manifests/halfkp-128m-after-width16-plan-v1.json'))['steps'][-2]['argv'][1:]
            args[args.index('--output')+1]=str(alternate)
            launch('recovery',*args)
        elif read(alternate/'manifest.json').get('complete'):
            if train.exists():train.rename(local/'interrupted-encoding')
            train.symlink_to(alternate,target_is_directory=True)
    for tag in ('micro','D42'):
        path=out/(tag+'.json')
        if read(path).get('complete'):continue
        if running('scripts/width-measure.py') or (path.exists() and not stale(path)):break
        if (local/(tag+'-retry.log')).exists():continue
        for entry in (path,Path(str(path)+'.logs')):
            if entry.exists():entry.rename(local/('interrupted-'+entry.name))
        launch(tag+'-retry','scripts/width-measure.py',tag)
        break
def tick():
    recover()
    subprocess.run([sys.executable,'scripts/width-report.py'],check=True)
    tags='m4 m6 m8 m10 m12 m16 m24 m32 p4 p8 p16 p24 p32'.split()
    ready={}
    for t in tags:
        a=read(out/(t+'.json'))
        if a.get('complete') and len(a['details'])==1024:
            ready[t]=sum(x['actual']==x['expected'] and x['legal'] for x in a['details'])
    choice=out/'selection.json'
    if (len(ready)==len(tags) or (datetime.now()>=datetime(2026,12,30,2) and ready)) and not choice.exists():
        baseline=hashlib.sha256(Path('.local/shogihome/denryu-halfkp-v1-no-book/root/eval/model.bin').read_bytes()).hexdigest()
        identical=[t for t in ready if read(models/t/'manifest.json')['sha256']==baseline]
        different=[t for t in ready if t not in identical]
        if not different:return
        best=max(different,key=ready.get)
        choice.write_text(json.dumps(dict(tag=best,legal_matches=ready,identical_to_D42=identical),indent=2))
        launch('selected-games','scripts/width-games.py',best,'10')
        launch('selected-test','scripts/width-test.py',best)
while datetime.now()<datetime(2026,12,30,6,55):
    try:tick()
    except Exception:
        import traceback
        traceback.print_exc()
    time.sleep(120)
subprocess.run([sys.executable,'scripts/width-report.py'],check=True)
