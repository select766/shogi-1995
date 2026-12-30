"""Regenerate the width study from per-position evidence."""
import csv,json,re,statistics,sys
from datetime import datetime
from pathlib import Path
import numpy as np
sys.path.insert(0,'src')
from shogi1995.match_statistics import match_summary
out=Path('results/width-20261229')
disk=Path('/media/select766/HDCZ-UT/s7ubuntu/dev/shogi-1995/models/width-20261229')
tags='D42 micro m4 m6 m8 m10 m12 m16 m24 m32 p4 p8 p16 p24 p32'.split()
def get(p):
    try:return json.loads(p.read_text())
    except (FileNotFoundError,json.JSONDecodeError):return {}
def md_table(header,rows):
    return ['','| '+' | '.join(header.split())+' |','|'+'---|'*len(header.split())]+['| '+' | '.join(map(str,row))+' |' for row in rows]+['']
def paired(a,b):
    if not (a in samples and b in samples):return '—'
    assert samples[a].keys()==samples[b].keys()
    diff=np.array([samples[a][i]-samples[b][i] for i in samples[a]])
    freq=np.bincount(diff+1,minlength=3)/len(diff)
    sim=np.random.default_rng(20261229).multinomial(len(diff),freq,20000)
    lo,hi=np.percentile(100*(sim[:,2]-sim[:,0])/len(diff),[2.5,97.5])
    return f'{100*diff.mean():+.2f} [{lo:+.2f}, {hi:+.2f}]'
def med(rows,key):
    return round(statistics.median(x[key] for x in rows),1)
def save(p,s):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(s)
    tmp.replace(p)
rows=[]
samples={}
metrics={}
diagnostics=[]
mapping=[]
opening=[]
train=[]
games=[]
partial=[]
for tag in tags:
    m=get(disk/tag/'manifest.json')
    d=get(out/(tag+'-diag.json'))
    if m:
        save(out/(tag+'-train.json'),json.dumps(m,indent=2))
        h=m['history']
        train.append([tag,len(h),min(h,key=lambda x:x['loss'])['epoch'],f"{m['best']:.6f}",round(sum(x['seconds'] for x in h)/60,1),round(max(x['peak_bytes'] for x in h)/2**30,2)])
    if d:
        w=d['width']
        g=d['groups']
        mapping.append([tag,d['parameters'],d['bytes'],76*w,4*w,8*w,2*w,round(g['all']['total']['bce'],6),round(g['all']['total']['rmse']),round(g['equal']['total']['rmse']),round(g['sacrifice']['total']['rmse']),d.get('verified','—')])
        b=d.get('bench',{})
        if 'special' in b:
            def speed(k):
                if k not in b:return '—'
                return med(b[k]['rows'],'final_nps')
            c=b['special']['cumulative']
            inc,refresh=map(int,re.search(r'incremental=(\d+) refresh=(\d+)',c).groups())
            prev=re.search(r'incremental=(\d+) refresh=(\d+)',d.get('before',''))
            if prev:
                inc-=int(prev[1])
                refresh-=int(prev[2])
            ns=sum(x['final_nodes'] for x in b['special']['rows'])
            same=all((a['actual'],a['final_nodes'])==(z['actual'],z['final_nodes']) for v in b.values() for a,z in zip(b['special']['rows'],v['rows']))
            diagnostics.append([tag,speed('special'),speed('generic'),speed('refresh'),round(inc/ns,3),round(refresh/ns,3),'一致' if same else '要確認'])
    o=get(out/(tag+'-opening.json'))
    if o:
        opening.append([tag,len(o),sum(x['reference']==x['actual'] for x in o),round(statistics.mean(x['loss'] for x in o),1),sum(x['loss']>=200 for x in o),max(x['loss'] for x in o)])
    a=get(out/('games-'+tag+'.json'))
    if a:
        s=match_summary(a['games'],rating_enabled=a['complete'])
        games.append([tag,s['games'],s['wins'],s['draws'],s['losses'],f"{100*s['score_rate']:.1f}%",round(s['elo_difference_estimate']) if s['elo_difference_estimate']!=None else s['elo_difference_boundary'] or '—',(f"{s['score_rate_95']['lower']:.1%}〜{s['score_rate_95']['upper']:.1%}" if s['score_rate_95'] else '—')])
    r=get(out/(tag+'.json'))
    if not r:continue
    data=[x for x in r['details'] if 'final_nps' in x]
    if not r.get('complete') or len(data)!=1024:
        if data:partial.append(f"{tag} は {len(data)}/1,024 局面、暫定中央値 {med(data,'final_nps')} NPS")
        continue
    samples[tag]={x['id']:int(x['legal'] and x['actual']==x['expected']) for x in data}
    metrics[tag]=[med(data,'final_nps'),med(data,'completed_depth'),round(sum(samples[tag].values())*100/1024,2),round(r['matches']*100/1024,2),r['time_overruns'],med(data,'host_ms'),med(data,'final_time')]
for tag,v in metrics.items():rows.append([tag,*v,paired(tag,'D42')])
title='モデル別の測定結果'
doc=['# Pentium 100 MHzでのHalfKPの幅と駒得評価', '',datetime.now().strftime('%Y-%m-%d %H:%M JST 更新'),'', '## '+title]
candidates=[t for t in samples if t.startswith('m') and t!='micro']
if candidates:
    best=max(candidates,key=lambda t:sum(samples[t].values()))
    doc+=['',f'測定済みの駒得あり再学習版{len(candidates)}種類では、時間超過を区別せず合法手の一致数を数えると幅{best[1:]}が最高で、{sum(samples[best].values())}/1,024局面。完成版との差は {paired(best,"D42")} ポイント。幅の選択と比較に同じ開発集合を使うため探索的な順位であり、僅差ではピークを特定できない。']
doc+=['',*partial,'','D42は電竜戦向け完成版、microはつようら王11micro。mは固定駒得あり、pは駒得なしで学習したモデル。数字は片側の幅。m8の重みはD42とSHA-256が一致し、両者の得点差は学習による改善を示さない。試作版は集計から除外した。']
header='モデル NPS 完了深さ 一致% 時間内一致% 超過数 ホストms ゲストms D42との差と95%区間(pp)'
doc+=md_table(header,rows)
with (out/'summary.csv').open('w') as f:
    writer=csv.writer(f,lineterminator='\n');writer.writerow(header.split());writer.writerows(rows)
doc+=['86Box、RAM 32 MiB、1スレッド、Hash 2 MiB、定跡なし、秒読み2秒。Floodgate HCPE developmentの共通1,024局面。NPSは最終ノード数とゲスト時間から計算し、速度・深さ・時間は中央値。時間内一致はホストで2,200 ms超を不一致にする。VM負荷とエンジンの停止遅延の両方が影響する。差は合法手一致を局面単位で対応付けた20,000回のbootstrap。多重比較補正なし。','','## 駒得を加算する効果']
doc+=md_table('幅 駒得あり−なしの一致率差(pp)と95%区間',[[w,paired('m'+str(w),'p'+str(w))] for w in [4,8,16,24,32] if 'p'+str(w) in samples])
if mapping:
    contributions=[]
    for line in mapping:
        diag=get(out/(line[0]+'-diag.json'))
        g=diag['groups']['all']
        contributions.append([line[0],round(g['material']['rmse']),round(g['net']['rmse']),round(g['total']['rmse']),round(g['net']['std']),round(diag['material_net_corr'],3)])
    doc+=['','mのネット出力は補正値、pのネット出力は評価値全体。補正値単体の誤差は駒得なしで学習した結果と区別する。']
    doc+=md_table('モデル 駒得RMSE ネット単体RMSE 最終RMSE ネット標準偏差 駒得との相関',contributions)
doc+=['## 評価精度と計算量','', 'HalfKPの入力次元は125,388。両視点で38個ずつ有効な特徴を加算し、0〜128にクリップして出力する。パラメータは共有埋め込みとバイアスを含み、固定駒得とpaddingを除外。更新量は両視点で直前から更新できる非玉移動での理論加減算数。全加算はバイアスからの再構築。MACは出力の論理積和数。']
doc+=md_table('モデル パラメータ bytes 全加算 移動 捕獲 MAC BCE RMSE 駒得互角RMSE 駒損優勢RMSE 照合数',mapping)
doc+=['量子化後の評価値を使用。駒損優勢は手番側が歩1枚以上の駒損で教師値が正の局面。RMSEは歩90の内部単位。BCEは600で割った教師と予測のシグモイド間の交差エントロピー。','','## 固定ノードでの速度比較','', 'quick先頭24局面、各4,096ノード指定。幅専用、汎用、全再計算の順で測定した。更新と再構築は視点ごとのカウンタの増分をノード数で割った値。比較欄は着手と最終ノード数。']
doc+=md_table('モデル 専用NPS 汎用NPS 全再計算NPS 更新/ノード 再構築/ノード 比較',diagnostics)
doc+=['## 序盤の診断','','初期局面と6戦型各8局面。水匠5の25万ノード探索で選んだ手と異なる場合、着手後の再探索との評価差を0以上に丸めた。近接局面を含み、200cp以上の損失は精査候補。']
doc+=md_table('モデル 局面数 一致数 平均損失cp 200cp以上 最大損失cp',opening)
doc+=['## 完成版との直接対局','','対戦相手側から見た成績。match局面を先後交換し、両者に2秒を指定。応答遅延による時間切れ裁定は行わず320手で引き分け。Elo換算はこの条件での参考値。区間は開始局面ペア単位の得点率に対するHoeffding境界。']
doc+=md_table('相手 局数 勝 分 負 得点率 Elo差 得点率95%区間',games)
selection=get(out/'selection.json')
if selection:
    t=selection['tag']
    test=[a for f in sorted(out.glob('test-'+t+'-*.json')) for a in get(f).get('details',[]) if 'actual' in a]
    doc+=['','## 追加検証','',f'完成版と同一重みの幅8を除き、共通開発集合の合法手一致数で {t} を選抜。過去に完成版を検証したtestを再利用した。']
    if test:
        old={}
        for path in Path('results').glob('2026-11-*/halfkp-fixed-w8-h0-128m-radix-v1-usi*candidate.json'):
            q=get(path)
            if q.get('dataset','').endswith('/test.jsonl') and q.get('milliseconds')==2000:
                old.update({x['id']:x for x in q['details']})
        if all(x['id'] in old and old[x['id']]['sfen']==x['sfen'] and old[x['id']]['expected']==x['expected'] for x in test):
            for name,arr in [('selected',test),('old',[old[x['id']] for x in test])]:
                samples[name]={x['id']:int(x['legal'] and x['actual']==x['expected']) for x in arr}
            doc+=['',f"共通{len(test)}局面で {t} は{sum(samples['selected'].values())}一致、過去のD42は{sum(samples['old'].values())}一致。差は {paired('selected','old')} ポイント。同時測定ではないため環境差を含む。"]
            if (len(samples['selected'])==4096 and t=='m24' and len(samples)==17
                and get(out/'games-m24.json').get('complete')):
                doc[3:3]=['','## 結論','','**Pentium 100 MHz、1手2秒では完成版の幅8を維持する。** 幅24は探索速度が約15%下がる一方、序盤49局面で水匠5基準の平均損失が52.0cpから29.2cpに減った。追加4,096局面では幅24が38.35%、完成版が37.65%で、差の95%区間はゼロを含む。直接対局も完成版から見て11勝8敗1分で、幅24に切り替えるだけの根拠は得られなかった。20局だけで両者の優劣や最適な幅は断定できない。','','駒得を加えた場合、開発集合の一致率は比較した5幅のうち4幅で上がり、幅16で下がった。幅4と8では改善の点推定が大きいが、いずれの幅も差の95%区間はゼロを含む。','']
            del samples['selected'],samples['old']
doc+=['## 学習条件','','[学習データの記録](../manifests/halfkp-features-128m-v1-training.json)に基づき、たぬきHalfKPで静止探索した1億2,800万件から検証重複43,832件、評価重複1,430件を除いた127,954,738件を使用。検証204,662件。Adam、初期学習率0.003、バッチ16,384、seed 20261106、40 epoch中の最小検証BCEを選択。学習時間はepochの合計、メモリは同一プロセスの累積最大。']
doc+=md_table('モデル epoch 採用epoch 検証BCE 分 GPU_GiB',train)
doc+=['[結果と局面明細](../results/width-20261229/) · [集計CSV](../results/width-20261229/summary.csv)']
if candidates:
    doc+=['','## 幅と速度・精度の関係','','青が駒得あり、橙が駒得なし。横軸は片側の幅。','','![幅と速度・精度](../results/width-20261229/curves.svg)']
    svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 335" font-family="sans-serif" font-size="13"><rect width="860" height="335" fill="white"/>']
    for i,title in enumerate(['NPS','Move accuracy (%)']):
        x0=60+425*i
        svg.append(f'<text x="{x0}" y="25">{title}</text>')
        cols=[]
        for prefix,col in [('m','#0369a1'),('p','#ca5500')]:
            points=[(int(t[1:]),metrics[t][2*i]) for t in samples if t[0]==prefix and t[1:].isdigit()]
            cols.append((col,sorted(points)))
        vals=[v for _,ps in cols for _,v in ps]
        lo,hi=min(vals),max(vals)
        margin=max((hi-lo)/10,1)
        lo-=margin
        hi+=margin
        for j in range(6):
            y=285-j*46
            svg.append(f'<path d="M{x0} {y}h345" stroke="#d8dee7"/><text x="{x0-5}" y="{y+4}" text-anchor="end">{lo+(hi-lo)*j/5:.1f}</text>')
        for w in (4,8,12,16,24,32):
            svg.append(f'<text x="{x0+12*(w-4)}" y="310" text-anchor="middle">{w}</text>')
        for col,ps in cols:
            xy=[(x0+12*(w-4),285-230*(v-lo)/(hi-lo)) for w,v in ps]
            if not xy:continue
            points=' '.join(f'{x},{y}' for x,y in xy)
            svg.append(f'<polyline points="{points}" fill="none" stroke="{col}" stroke-width="2"/>')
            for x,y in xy:svg.append(f'<circle cx="{x}" cy="{y}" r="4" fill="{col}"/>')
    save(out/'curves.svg',''.join(svg)+'</svg>')
save(Path('docs/width-20261229.md'),'\n'.join(doc)+'\n')
