"""Secondary comparison against historical D42 on the same test IDs."""
from pathlib import Path
import json,subprocess,sys,hashlib
tag=sys.argv[1]
base=Path('.local/width')
image=(base/(tag+'.ext2')).resolve()
out=Path('results/width-20261229')
dataset=Path('/media/select766/HDCZ-UT/s7ubuntu/dev/shogi-1995/evaluation/floodgate-hcpe-1995-v1/test.jsonl')
for offset in range(0,4096,512):
    subprocess.run([sys.executable,'scripts/evaluate-accuracy.py','--no-history','--guest-diagnostics','--search-diagnostics','--dataset',dataset,'--engine-id',tag,'--engine-sha256',hashlib.sha256((base/'shogi').read_bytes()).hexdigest(),'--engine-command',json.dumps(['./run-shogi-1995.sh','--image',str(image),'--run-dir',str((base/'test-vm').resolve())]),'--engine-options',json.dumps({'EvalFile':'/eval/model.bin'}),'--output',out/f'test-{tag}-{offset}.json','--offset',str(offset),'--limit','512'],check=True)
