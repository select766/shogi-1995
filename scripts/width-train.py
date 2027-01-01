"""Train the width sweep from an exact, RAM-packed copy of HalfKP rows."""
import re
import argparse, hashlib, json, os, time, sys
from pathlib import Path
os.environ['CUBLAS_WORKSPACE_CONFIG']=':4096:8'
import numpy as np
import torch
sys.path.insert(0,'src')
from shogi1995.halfkp_features import HAND_FIRST,STRIDE
from shogi1995.halfkp_network import HalfKPNetwork,export

def read(p):
    return json.loads(p.read_text())

def pack(data,n):
    # The other perspective flips square, owner, and hand group.
    inv=np.zeros(STRIDE,dtype=np.int32)
    for a,b,k in zip(*HAND_FIRST,[18,4,4,4,4,2,2]):
        inv[a:a+k]=np.arange(b,b+k)
        inv[b:b+k]=np.arange(a,a+k)
    inv[90:]=np.arange(90,STRIDE).reshape(-1,162)[:,::-1].ravel()
    x=np.memmap(data/'features.i4','<i4','r',shape=(n,2,38))
    compact=np.empty((n,40),dtype=np.int16)
    for i in range(0,n,250000):
        r=x[i:i+250000]
        out=compact[i:i+250000]
        out[:,38:]=r[:,:,0]//STRIDE
        out[:,:38]=r[:,0]%STRIDE
        for j,features in enumerate([out[:,:38],inv[out[:,:38]]]):
            assert np.array_equal(r[:,j],features+out[:,38+j,None].astype(np.int32)*STRIDE)
    return torch.from_numpy(compact),torch.from_numpy(inv).cuda()

def unpack(rows,inv):
    r=rows.cuda().int()
    return torch.stack((r[:,:38],inv[r[:,:38]]),1)+r[:,38:,None]*STRIDE

def train(tag,epochs):
    match=re.fullmatch(r'([mp])([1-9][0-9]*)(?:h([1-9][0-9]*))?',tag)
    if not match:raise ValueError(tag)
    pure=match[1]=='p'
    width=int(match[2])
    hidden=int(match[3] or 0)
    out=root/tag
    out.mkdir(exist_ok=True)
    torch.manual_seed(20261106)
    model=HalfKPNetwork(width,hidden).cuda()
    if pure:model.material_cp.zero_()
    opt=torch.optim.Adam(model.parameters(),lr=.003)
    sched=torch.optim.lr_scheduler.ReduceLROnPlateau(opt,mode='min',factor=.3,patience=2,threshold=1e-5,threshold_mode='abs',min_lr=3e-6)
    lossfn=torch.nn.BCEWithLogitsLoss()
    history=[]
    best=float('inf')
    if (out/'last.pt').exists():
        state=torch.load(out/'last.pt',map_location='cpu',weights_only=False)
        assert state['identity']==identity
        model.load_state_dict(state['model'])
        opt.load_state_dict(state['opt'])
        sched.load_state_dict(state['sched'])
        torch.cuda.set_rng_state(state['rng'])
        history=state['history']
        best=min(row['loss'] for row in history)
    for epoch in range(len(history),epochs):
        start=time.monotonic()
        total=0.
        for number in np.random.default_rng(20261106+epoch).permutation((n+1999999)//2000000):
            i=number*2000000
            x=unpack(rows[i:i+2000000],inv)
            y=targets[i:i+2000000].cuda()
            for idx in torch.randperm(len(x),device='cuda').split(16384):
                loss=lossfn(model(x[idx]),torch.sigmoid(y[idx]/600))
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
                total+=loss.item()*len(idx)
            del x,y
        with torch.no_grad():
            pred=torch.cat([model(batch) for batch in vx.split(16384)])
            val=lossfn(pred,torch.sigmoid(vy/600)).item()
            rmse=(pred*600-vy).square().mean().sqrt().item()
        sched.step(val)
        history.append(dict(epoch=epoch+1,train=total/n,loss=val,rmse=rmse,seconds=time.monotonic()-start,peak_bytes=torch.cuda.max_memory_allocated()))
        print(tag,history[-1],flush=True)
        if val<best:
            best=val
            export(model,out/'temp.bin')
            if pure:
                with (out/'temp.bin').open('r+b') as f:f.write(b'S95NP03\0')
            (out/'temp.bin').replace(out/'model.bin')
        torch.save(dict(identity=identity,model=model.state_dict(),opt=opt.state_dict(),sched=sched.state_dict(),rng=torch.cuda.get_rng_state(),history=history),out/'temp.pt')
        (out/'temp.pt').replace(out/'last.pt')
        (out/'history.json').write_text(json.dumps(history,indent=2))
    report=dict(identity=identity,tag=tag,pure=pure,width=width,hidden=hidden,epochs=epochs,history=history,best=best,sha256=hashlib.sha256((out/'model.bin').read_bytes()).hexdigest())
    (out/'manifest.tmp').write_text(json.dumps(report,indent=2))
    (out/'manifest.tmp').replace(out/'manifest.json')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path)
    p.add_argument('--pilot',action='store_true')
    p.add_argument('--epochs',type=int,default=40)
    p.add_argument('tags',nargs='+')
    args=p.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    torch.cuda.set_per_process_memory_fraction(.42)
    torch.ones(1,device='cuda')
    data=Path('.local/feature-cache/halfkp-128m-v1/train')
    valid=Path('/media/select766/HDCZ-UT/s7ubuntu/dev/shogi-1995/training/halfkp-features-v1/validation')
    root=args.output or Path('.local/width/pilot' if args.pilot else '/media/select766/HDCZ-UT/s7ubuntu/dev/shogi-1995/models/width-20261229')
    root.mkdir(exist_ok=True,parents=True)
    m=read(data/'manifest.json')
    ref=read(Path('manifests/halfkp-features-128m-v1-training.json'))
    if not args.pilot:
        assert m['complete']
        for key in ('features_sha256','targets_sha256','records','validation_manifest_sha256','exclusions_sha256'):
            assert m[key]==ref[key],key
    n=2000000 if args.pilot else m['records']
    assert n<=m['records']
    identity=dict(n=n,seed=20261106,torch=torch.__version__,trainer=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),source=ref['source_qsearch_output_sha256'])
    for f,k in [('features.i4','features_sha256'),('targets.f4','targets_sha256')]:
        assert hashlib.sha256((valid/f).read_bytes()).hexdigest()==read(valid/'manifest.json')[k]
    vx=torch.from_numpy(np.fromfile(valid/'features.i4','<i4').reshape(-1,2,38)).cuda()
    vy=torch.from_numpy(np.fromfile(valid/'targets.f4','<f4')).cuda()
    rows,inv=pack(data,n)
    targets=torch.from_numpy(np.fromfile(data/'targets.f4','<f4',count=n))
    for tag in args.tags:train(tag,args.epochs)
