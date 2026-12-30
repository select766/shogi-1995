"""Assemble isolated benchmark image and verify exact guest files."""
import sys, subprocess, hashlib,json
from pathlib import Path
tag=sys.argv[1]
base=Path('.local/width')
model=Path(sys.argv[2])
image=base/(tag+'.ext2')
if image.exists():raise FileExistsError(image)
subprocess.run(['cp','--sparse=always','.local/shogihome/denryu-halfkp-v1-no-book/root.ext2',image],check=True)
sha={}
for path,guest in [(base/'shogi','/shogi'),(model,'/eval/model.bin')]:
    for command in ['rm '+guest,f'write {path} {guest}']:
        subprocess.run(['debugfs','-w','-R',command,image],check=True)
    data=subprocess.check_output(['debugfs','-R','cat '+guest,image])
    assert data==path.read_bytes()
    sha[guest]=hashlib.sha256(data).hexdigest()
print(json.dumps(sha))
