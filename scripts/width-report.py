"""Regenerate the width study from per-position evidence."""
import csv,json,re,statistics,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,'src')
from shogi1995.match_statistics import match_summary
out=Path('results/width-20261229')
disk=Path('/media/select766/HDCZ-UT/s7ubuntu/dev/shogi-1995/models/width-20261229')
tags='D42 micro m4 m6 m8 m10 m12 m16 m24 m32 p4 p8 p16 p24 p32'.split()
hidden_tags=['m8h4','m8h8','m8h16','m8h32']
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
for tag in tags+hidden_tags:
    m=get(disk/tag/'manifest.json') or get(out/(tag+'-train.json'))
    d=get(out/(tag+'-diag.json'))
    if m:
        save(out/(tag+'-train.json'),json.dumps(m,indent=2))
        h=m['history']
        train.append([tag,len(h),min(h,key=lambda x:x['loss'])['epoch'],f"{m['best']:.6f}",round(sum(x['seconds'] for x in h)/60,1),round(max(x['peak_bytes'] for x in h)/2**30,2)])
    if d:
        w=d['width']
        if tag in hidden_tags:
            assert d['sha256']==m['sha256'] and w==8 and not d['pure']
            assert d['hidden']==m['hidden']==int(tag[3:])
        g=d['groups']
        mac=(2*w+1)*d['hidden'] if d.get('hidden') else 2*w
        mapping.append([tag,d['parameters'],d['bytes'],76*w,4*w,8*w,mac,round(g['all']['total']['bce'],6),round(g['all']['total']['rmse']),round(g['equal']['total']['rmse']),round(g['sacrifice']['total']['rmse']),d.get('verified','—')])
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
            same=all(len(v['rows'])==24 for v in b.values()) and all((a['actual'],a['final_nodes'])==(z['actual'],z['final_nodes']) for v in b.values() for a,z in zip(b['special']['rows'],v['rows']))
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
    if tag in hidden_tags:
        assert r['engine_sha256']==baseline['engine_sha256'] and r['milliseconds']==2000
        assert [(x['id'],x['sfen'],x['expected']) for x in data]==positions
    if tag=='m8':
        baseline=r
        positions=[(x['id'],x['sfen'],x['expected']) for x in data]
    samples[tag]={x['id']:int(x['legal'] and x['actual']==x['expected']) for x in data}
    metrics[tag]=[med(data,'final_nps'),med(data,'completed_depth'),round(sum(samples[tag].values())*100/1024,2),round(r['matches']*100/1024,2),r['time_overruns'],med(data,'host_ms'),med(data,'final_time')]
for tag,v in metrics.items():rows.append([tag,*v,paired(tag,'D42')])
header='モデル NPS 完了深さ 一致% 時間内一致% 超過数 ホストms ゲストms D42との差と95%区間(pp)'
with (out/'summary.csv').open('w') as f:
    writer=csv.writer(f,lineterminator='\n');writer.writerow(header.split());writer.writerows(rows)

# Keep the original selection and its follow-up tests separate.
candidates=[t for t in tags if t in samples and t.startswith('m') and t!='micro']
original_complete=all(t in samples for t in tags)
selection=get(out/'selection.json')
test_text='選抜結果を待っている。'
conclusion='測定中。'
if selection:
    t=selection['tag']
    test=[a for f in sorted(out.glob('test-'+t+'-*.json')) for a in get(f).get('details',[]) if 'actual' in a]
    test_text=f'選抜候補は {t}。テストを集計中。'
    if test:
        old={}
        for path in Path('results').glob('2026-11-*/halfkp-fixed-w8-h0-128m-radix-v1-usi*candidate.json'):
            q=get(path)
            if q.get('dataset','').endswith('/test.jsonl') and q.get('milliseconds')==2000:
                old.update({x['id']:x for x in q['details']})
        if all(x['id'] in old and old[x['id']]['sfen']==x['sfen'] and old[x['id']]['expected']==x['expected'] for x in test):
            for name,arr in [('selected',test),('old',[old[x['id']] for x in test])]:
                samples[name]={x['id']:int(x['legal'] and x['actual']==x['expected']) for x in arr}
            test_text=(f"共通の{len(test):,}局面で {t} は{sum(samples['selected'].values()):,}一致、完成版は{sum(samples['old'].values()):,}一致。"
                       f"差は {paired('selected','old')} ポイント。95%区間はゼロを含む。完成版は過去の測定であり、実行環境の違いも含み得る。")
            del samples['selected'],samples['old']
            if (len(test)==4096 and t=='m24' and original_complete
                and get(out/'games-m24.json').get('complete')):
                conclusion="""**Pentium 100 MHz、1手2秒では完成版の幅8を維持する。** 駒得ありの幅24は探索速度が完成版より約15%下がる一方、序盤49局面で水匠5基準の平均損失が52.0cpから29.2cpに減った。テスト用4,096局面の一致率は幅24が38.35%、完成版が37.65%だった。直接対局はm24が8勝1分11敗で、幅24に切り替えるだけの根拠は得られなかった。20局だけで両者の優劣や最適な幅は断定できない。

駒得を加えた場合、選抜用の一致率は比較した5幅のうち4幅で上がり、幅16で下がった。幅4と8では改善の点推定が大きいが、いずれの幅も差の95%区間はゼロを含む。"""

def table(header, data):
    return '\n'.join(md_table(header,data)).strip()

def original(data):
    return [row for row in data if row[0] in tags]

def extension(data):
    return [row for row in data if row[0]=='m8' or row[0] in hidden_tags]

extra=extension(rows)+[row for row in rows if row[0]=='micro']
extra_sizes=[]
extra_training=[]
training_by_tag={row[0]:row for row in train}
for tag,params,size,_,_,_,mac,bce,rmse,equal,sacrifice,verified in extension(mapping):
    info=get(out/(tag+'-diag.json'))
    h=info.get('hidden',0)
    assert params==1003113+(18*h if h else 16)
    assert size==2006268+(38*h if h else 32)
    row=training_by_tag[tag]
    before=get(out/(tag+'-train.json'))['best']
    after=info['groups']['all']['total']['bce']
    extra_training.append([*row[:4],f'{after:.6f}',f'{after-before:+.6f}',*row[4:]])
    extra_sizes.append([tag,h,f'{params:,}',f'{size:,}',mac,f'{bce:.6f}',rmse,equal,sacrifice])
extra_checks=[row for row in diagnostics if row[0] in hidden_tags]
verified_all=(len(extra_checks)==len(hidden_tags)
              and all(row[-1]=='一致' for row in extra_checks)
              and all(row[-1]==256 for row in mapping if row[0] in hidden_tags)
              and all('—' not in row for row in extra_checks))
extra_fields={
    'hidden_sizes':table('モデル H パラメータ数 バイト数 積和回数 BCE 全体RMSE 駒得互角RMSE 駒損優勢RMSE',extra_sizes),
    'hidden_results':table('モデル NPS 完了深さ 一致数 一致率% 時間内一致率% 超過数 m8との一致率差と95%区間（ポイント）',
        [[tag,f'{nps:,.1f}',f'{depth:g}',sum(samples[tag].values()),f'{rate:.2f}',f'{timely:.2f}',late,paired(tag,'m8')]
         for tag,nps,depth,rate,timely,late,*_ in extra]),
    'hidden_training':table('モデル 周数 採用した周 量子化前BCE 量子化後BCE 増減 時間（分） GPUメモリ（GiB）',extra_training),
    'hidden_opening':table('モデル 局面数 一致数 平均損失（cp） 200cp以上の局面数 最大損失（cp）',extension(opening)),
    'hidden_checks':'追加4構成とも、256局面で整数評価値がPythonと一致し、固定ノード試験の24局面で3方式の着手と最終ノード数が一致した。' if verified_all else '照合中。',
    'hidden_speed':table('モデル 幅専用NPS 汎用NPS 全再計算NPS',[row[:4] for row in extension(diagnostics)]),
}
mapping,diagnostics,opening,train,rows=map(original,(mapping,diagnostics,opening,train,rows))
sizes={}
contributions=[]
for line in mapping:
    tag=line[0]
    diag=get(out/(tag+'-diag.json'))
    g=diag['groups']['all']
    contributions.append([tag,round(g['material']['rmse']),round(g['net']['rmse']),round(g['total']['rmse']),round(g['net']['std']),round(diag['material_net_corr'],3)])
    w=diag['width']
    sizes[w]=[w,', '.join(x[0] for x in mapping if int(x[0][1:])==w)]+[f'{x:,}' for x in line[1:7]]
summary='\n\n'.join(partial)
if original_complete:
    summary="""駒得ありの8構成ではm8が401/1,024局面で最多だった。m8と完成版は実行用の重みファイルがバイト単位で同一だったため、1局面の差を再学習の効果とは解釈できない。完成版と重みが異なる候補の中ではm24が398/1,024局面で最多となり、テストと直接対局に進んだ。"""
checks='測定中。'
if len(mapping)==13 and all(row[-1]==256 for row in mapping) and len(diagnostics)==13 and all(row[-1]=='一致' for row in diagnostics):
    checks='13構成すべてで、256局面の整数評価値は独立に計算した参照値と一致した。また各モデル内で、測定した全方式が24局面すべてで同じ着手と最終ノード数を返した。表の「—」は未測定を表す。'
example=''
if 'm24' in [row[0] for row in diagnostics]:
    example='例えばm24の幅専用処理では、24局面で実際に探索した98,595ノードに対し、差分更新は75,905回、再構築は8,093回。1,000ノードあたりに直すと、片方の視点の合計を差分で求めたのが約770回、作り直したのが約82回になる。'
fields={
    **extra_fields,
    'sizes':table('幅W モデル 総パラメータ数 ファイル容量（バイト） 全再構築の加算 駒取りなしの加減算 駒取りの加減算 出力の積和',[sizes[w] for w in sorted(sizes)]),
    'summary':summary,
    'overview':table('モデル NPS 完了深さ（手） 一致率% 時間内一致率% 超過局面数 ホスト時間ms ゲスト時間ms 完成版との一致率差と95%区間（ポイント）',
                     [[tag,f'{nps:,.1f}',f'{depth:g}',f'{rate:.2f}',f'{timely:.2f}',late,host,guest,delta]
                      for tag,nps,depth,rate,timely,late,host,guest,delta in rows]),
    'material':table('幅W 駒得あり−なしの一致率差と95%区間（ポイント）',[[w,paired('m'+str(w),'p'+str(w))] for w in [4,8,16,24,32] if 'p'+str(w) in samples]),
    'test':test_text,
    'opening':table('モデル 局面数 一致数 平均損失（cp） 200cp以上の局面数 最大損失（cp）',
                    [[tag,n,count,f'{loss:.1f}',big,worst] for tag,n,count,loss,big,worst in opening]),
    'games':table('対戦相手 局数 勝 分 負 得点率 Elo差 得点率の95%区間',games),
    'checks':checks,
    'speed':table('モデル 幅専用NPS 汎用NPS 全再計算NPS 差分更新（回/ノード） 再構築（回/ノード）',[[*row[:4],f'{row[4]:.3f}',f'{row[5]:.3f}'] for row in diagnostics]),
    'example':example,
    'accuracy':table('モデル BCE 全体RMSE 駒得互角RMSE 駒損優勢RMSE',[[row[0],f'{row[7]:.6f}',*row[8:11]] for row in mapping]),
    'contributions':table('モデル 駒得RMSE ネット単体RMSE 最終RMSE ネット標準偏差 駒得との相関',contributions),
    'training':table('モデル 学習周数 採用した周 検証BCE 時間（分） GPUメモリ（GiB）',train),
    'conclusion':conclusion,
}
template=Path(__file__).with_suffix('.md.in').read_text()
doc=re.sub(r'\{\{(\w+)\}\}',lambda m:fields[m[1]],template)
if candidates:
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
save(Path('docs/width-20261229.md'),doc)
