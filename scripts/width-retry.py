"""Preserve failed startup logs and run missing development measurements."""
import json,sys,subprocess
from pathlib import Path
out=Path('results/width-20261229')
backup=Path('.local/width/startup-conflicts')
backup.mkdir(exist_ok=True)
for tag in ('m32','p8','m16','p16'):
    p=out/(tag+'.json')
    logs=out/(tag+'.json.logs')
    if p.exists():
        r=json.loads(p.read_text())
        if r['complete']:continue
        if r['details'] or 'another shogi-1995 engine is running' not in (logs/'stderr.log').read_text():
            raise ValueError(tag)
        for item in (p,logs):
            dest=backup/item.name
            if dest.exists():raise FileExistsError(dest)
            item.rename(dest)
    print('start',tag,flush=True)
    subprocess.run([sys.executable,'scripts/width-measure.py',tag],check=True)
