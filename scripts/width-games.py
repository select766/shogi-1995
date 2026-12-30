"""Paired guest games with the same two-second request as the move test."""
from pathlib import Path
import sys,json
from contextlib import ExitStack
sys.path.insert(0,'src')
from shogi1995.sessions import Engine,COMMON
from shogi1995.match_rules import Referee
from shogi1995.match_statistics import match_summary
local=Path('.local/width')
profiles=Path('.local/shogihome')
data=Path('/media/select766/HDCZ-UT/s7ubuntu/dev/shogi-1995/evaluation/floodgate-hcpe-1995-v1/match.jsonl')
tag=sys.argv[1]
out=Path('results/width-20261229')/('games-'+tag+'.json')
report=json.loads(out.read_text()) if out.exists() else dict(baseline='D42',candidate=tag,games=[],complete=False)
with ExitStack() as stack:
    engines=[]
    for i,name in enumerate(['D42',tag]):
        image={'D42':profiles/'denryu-halfkp-v1-no-book/root.ext2','micro':profiles/'tsuyouraou-micro-v1/root.ext2'}.get(name,local/(name+'.ext2'))
        cmd=['./run-shogi-1995.sh','--image',str(image.resolve()),'--run-dir',str((local/('game'+str(i))).resolve())]
        opts={'FV_SCALE':24} if name=='micro' else {'EvalFile':'/eval/model.bin'}
        engines.append(stack.enter_context(Engine(cmd,Path.cwd(),local/(tag+'-games-'+str(i)),{**COMMON,**opts})))
    for index in range(len(report['games']),int(sys.argv[2])*2):
        row=json.loads(data.read_text().splitlines()[index//2])
        ref=Referee(row['sfen'],initial_ms=10000000,max_plies=320)
        game=dict(game=index+1,opening_id=row['id'],start_sfen=row['sfen'],candidate_color=index%2,moves=[])
        for e in engines:e.reset()
        result=ref.terminal()
        while result is None:
            side=ref.board.turn
            a=engines[int(side==index%2)].search_position(ref.position_command(),'go btime 0 wtime 0 byoyomi 2000',15,True)
            game['moves'].append(dict(side=side,**a))
            result=ref.accept(a['actual'],a['host_ms'])
        game['outcome']=result
        game['candidate_result']='draw' if result['winner'] is None else 'win' if result['winner']==index%2 else 'loss'
        report['games'].append(game)
        report['complete']=index+1==int(sys.argv[2])*2
        report['score']=match_summary(report['games'],rating_enabled=False)
        tmp=out.with_suffix('.tmp')
        tmp.write_text(json.dumps(report,indent=2))
        tmp.replace(out)
        for i,e in enumerate(engines):
            status=game['candidate_result']
            e.send('gameover '+(status if i else {'win':'lose','loss':'win','draw':'draw'}[status]).replace('loss','lose'))
        print(index+1,game['candidate_result'],flush=True)
