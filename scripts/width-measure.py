"""One isolated 86Box measurement with explicit image and model identity."""
import hashlib,json,subprocess,sys
from pathlib import Path
base=Path('.local/shogihome')
name=sys.argv[1]
image={'micro':base/'tsuyouraou-micro-v1/root.ext2','D42':base/'denryu-halfkp-v1-no-book/root.ext2'}.get(name,Path('.local/width')/(name+'.ext2')).resolve()
binary=subprocess.check_output(['debugfs','-R','cat /shogi',image],stderr=subprocess.DEVNULL)
assert binary.startswith(b'\x7fELF')
dataset=Path('/media/select766/HDCZ-UT/s7ubuntu/dev/shogi-1995/evaluation/floodgate-hcpe-1995-v1/development.jsonl')
options={'FV_SCALE':24} if name=='micro' else {'EvalFile':'/eval/model.bin'}
subprocess.run([sys.executable,'scripts/evaluate-accuracy.py','--no-history','--guest-diagnostics','--search-diagnostics','--dataset',dataset,'--engine-id',name,'--engine-sha256',hashlib.sha256(binary).hexdigest(),'--engine-command',json.dumps(['./run-shogi-1995.sh','--image',str(image),'--run-dir',str((Path('.local/width') / ('vm-'+name)).resolve())]),'--engine-options',json.dumps(options),'--output','results/width-20261229/'+name+'.json',*sys.argv[2:]],check=True)
