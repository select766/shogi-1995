"""Independent integer evaluator, validation statistics and guest timing checks."""
from pathlib import Path
import json,sys,subprocess,hashlib
import numpy as np
sys.path.insert(0,'src')
from shogi1995.halfkp_features import material_initial_weights,encode
from shogi1995.sessions import Engine,COMMON
import cshogi
local=Path('.local/width')
output=Path('results/width-20261229')
disk=Path('/media/select766/HDCZ-UT/s7ubuntu/dev/shogi-1995')
tag=sys.argv[1]
model=Path(sys.argv[2])
buf=model.read_bytes()
assert buf[:8] in (b'S95NP03\0',b'S95NN03\0')
pure=buf[:8]==b'S95NP03\0'
n,w,h,stride=map(int,np.frombuffer(buf,'<u4',4,8))
assert (n,stride)==(125388,1548) and 1<=w<=32 and 0<=h<=32
emb=np.frombuffer(buf,'<i2',n*w,24).reshape(n,w)
bias=np.frombuffer(buf,'<i4',w,24+2*n*w)
pos=24+2*n*w+4*w
if h:
    fc=np.frombuffer(buf,'<i2',2*w*h,pos).reshape(h,2*w)
    pos+=4*w*h
    fc_bias=np.frombuffer(buf,'<i4',h,pos)
    pos+=4*h
head=np.frombuffer(buf,'<i2',h or 2*w,pos)
assert len(buf)==pos+2*len(head)+4
offset=int(np.frombuffer(buf,'<i4',1,len(buf)-4)[0])
mat=material_initial_weights()
def evaluate(x):
    material=mat[x].sum(2)
    material=material[:,0]-material[:,1]
    a=(emb[x].sum(2,dtype=np.int32)+bias).clip(0,128)
    a=a.reshape(len(x),-1).astype(np.int64)
    if h:
        a=((a@fc.T+fc_bias+32)//64).clip(0,128)
    raw=a@head+offset
    correction=np.sign(raw)*((abs(raw)+128)//256)
    return material,correction,(correction+(0 if pure else material)).clip(-12000,12000)
val=disk/'training/halfkp-features-v1/validation'
features=np.memmap(val/'features.i4','<i4','r').reshape(-1,2,38)
y=np.fromfile(val/'targets.f4','<f4').astype(float)
m,c,v=[np.concatenate(group) for group in zip(*(evaluate(chunk) for chunk in np.array_split(features,64)))]
r=dict(tag=tag,sha256=hashlib.sha256(buf).hexdigest(),width=w,pure=pure,bytes=len(buf),hidden=h,parameters=n*w+w+(2*w+1)*h+len(head)+1,
       material_net_corr=float(np.corrcoef(m,c)[0,1]),groups={})
for name,mask in [('all',np.ones(len(y),bool)),('equal',m==0),('sacrifice',(m<=-90)&(y>0))]:
    group={'count':int(mask.sum())}
    for key,a in [('material',m),('net',c),('total',v)]:
        a=a[mask].astype(float)
        z=y[mask]
        group[key]=dict(rmse=float(np.sqrt(np.mean((a-z)**2))),std=float(a.std()),corr=float(np.corrcoef(a,z)[0,1]) if a.std() else None,
                        bce=float(np.mean(np.logaddexp(0,a/600)-a/600/(1+np.exp(-z/600)))))
    r['groups'][name]=group
image=(local/(tag+'.ext2')).resolve()
cmd=['./run-shogi-1995.sh','--image',str(image),'--run-dir',str((local/'diag-vm').resolve())]
positions=[json.loads(x) for x in (disk/'evaluation/floodgate-hcpe-1995-v1/quick.jsonl').read_text().splitlines()]
out=output/(tag+'-diag.json')
def save():
    tmp=out.with_suffix('.tmp')
    tmp.write_text(json.dumps(r,indent=2))
    tmp.replace(out)
save()
with Engine(cmd,Path.cwd(),local/(tag+'-diag-logs'),dict(COMMON,EvalFile='/eval/model.bin')) as e:
    for row in positions:
        e.send('position sfen '+row['sfen'])
        e.send('shogi1995eval')
        got=int(e.until('info string shogi1995 eval ',10)[1][-1].split()[-1])
        want=int(evaluate(encode(cshogi.Board(row['sfen']))[None])[2][0])
        assert got==want,(row['id'],got,want)
    r['verified']=len(positions)
    e.send('shogi1995evalstats')
    r['before']=e.until('info string shogi1995 accumulators ',10)[1][-1]
    r['bench']={}
    for mode in ['special','generic','refresh']:
        if mode=='refresh' and w not in (4,8,16,32):continue
        e.send('setoption name EvalRefreshOnly value '+str(mode=='refresh').lower())
        e.send('setoption name EvalGeneric value '+str(mode=='generic').lower())
        bench=[]
        for row in positions[:24]:
            e.reset()
            a=e.search(row['sfen'],2000,4096,True)
            bench.append(a)
        e.send('shogi1995evalstats')
        r['bench'][mode]=dict(rows=bench,cumulative=e.until('info string shogi1995 accumulators ',10)[1][-1])
        save()
    r['complete']=True
    save()
