"""Early shogi positions with known histories and independent Suisho5 scoring."""
from pathlib import Path
import json,sys,re
import cshogi
sys.path.insert(0,'src')
from shogi1995.sessions import Engine,COMMON
lines={
 '相掛かり':'2g2f 8c8d 2f2e 8d8e 6i7h 4a3b 3i3h 7a7b 9g9f 9c9d 2e2d 2c2d 2h2d',
 '角換わり':'7g7f 8c8d 2g2f 3c3d 2f2e 8d8e 8h7g 4a3b 6i7h 2b7g+ 8i7g 3a2b 3i3h',
 '矢倉':'7g7f 8c8d 7i6h 3c3d 6g6f 7a6b 5g5f 5c5d 3i4h 3a4b 4i5h 4a3b 6i7h',
 '四間飛車':'7g7f 8c8d 6g6f 8d8e 8h7g 3c3d 2h6h 7a6b 5i4h 5a4b 4h3h 4b3b 3h2h',
 '中飛車':'5g5f 8c8d 2h5h 8d8e 7g7f 3c3d 8h7g 7a6b 5f5e 5a4b 5i4h 4b3b 4h3h',
 '対抗形':'2g2f 3c3d 7g7f 4c4d 2f2e 2b3c 3i4h 8b4b 5i6h 5a6b 6h7h 6b7b 5g5f'}
positions={cshogi.STARTING_SFEN:'平手'}
for label,line in lines.items():
    b=cshogi.Board()
    for i,m in enumerate(line.split(),1):
        assert b.is_legal(b.move_from_usi(m)),(label,m)
        b.push_usi(m)
        if i>=6:positions[b.sfen()]=label
if len(sys.argv)==1:
    print(len(positions))
    sys.exit()
tag=sys.argv[1]
local=Path('.local/width')
profiles=Path('.local/shogihome')
image={'D42':profiles/'denryu-halfkp-v1-no-book/root.ext2','micro':profiles/'tsuyouraou-micro-v1/root.ext2'}.get(tag,local/(tag+'.ext2'))
cmd=['./run-shogi-1995.sh','--image',str(image.resolve()),'--run-dir',str((local/'opening-vm').resolve())]
opts={'FV_SCALE':24} if tag=='micro' else {'EvalFile':'/eval/model.bin'}
out=Path('results/width-20261229')/(tag+'-opening.json')
teacher=Path('.local/suisho5-analysis').resolve()
def score(sfen):
    ref.reset()
    ref.send('position sfen '+sfen)
    ref.send('go nodes 250000')
    _,trace=ref.until('bestmove ',15)
    for info in reversed(trace):
        hit=re.search(r'score (cp|mate) (-?\d+)',info)
        if hit:
            cp=int(hit[2])
            return trace[-1].split()[1],cp if hit[1]=='cp' else (30000 if cp>0 else -30000)
    raise RuntimeError(trace)
with Engine(cmd,Path.cwd(),local/(tag+'-early'),{**COMMON,**opts}) as guest, Engine([str(teacher/'engine')],Path.cwd(),local/(tag+'-ref'),{'EvalDir':str(teacher/'official'),'FV_SCALE':24,'Threads':1,'USI_Hash':128,'USI_OwnBook':False}) as ref:
    rows=[]
    for sfen,label in positions.items():
        guest.reset()
        a=guest.search(sfen,2000,None,True)
        best,cp=score(sfen)
        board=cshogi.Board(sfen)
        board.push_usi(a['actual'])
        after=cp if a['actual']==best else -score(board.sfen())[1]
        rows.append(dict(sfen=sfen,opening=label,reference=best,cp=cp,after=after,loss=max(0,cp-after),**a))
        out.write_text(json.dumps(rows,ensure_ascii=False,indent=2))
