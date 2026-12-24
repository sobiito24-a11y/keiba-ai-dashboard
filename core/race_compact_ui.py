"""Read-only narrow tabs over the existing dashboard projection.

All values are existing display facts. No prediction, filters, saved data, or
candidate rules are replaced; the original comparison remains the detail view.
"""
import re
from .race_explorer_common import plain, value, number_badge
from .prediction_table_ui import number
from .prestart_display import KEY, PLACE_KEY
from .decision_evidence import comparison_warnings, body_range_warning
from .candidate_profile import day
from .past_clock_evidence import facts as clock

TABS = (
    ('basic','基本'), ('fit','適性実績'), ('recent','近3走'), ('class','クラス'),
    ('body','馬体重'), ('jockey','斤量・騎手'), ('matchup','対戦表'), ('flow','展開'),
    ('training','調教'),
)
MISSING = ('', '—','―','未取得','未確認','不明','-', '対象外')

def text(v):
    return '—' if v is None or str(v).strip() in MISSING else value(v, '—')

def sub(v):
    return '<small class="compact-sub">'+text(v)+'</small>'

def n(v):
    return '<b class="compact-number">'+text(v)+'</b>'

def bar(v, width, kind, label):
    if v is None:
        return n(None)
    return ('<div class="compact-gauge" title="'+plain(label)+'"><b>'+plain(v)+'</b>'
            '<span class="compact-track"><i class="'+kind+'" style="width:'+f'{max(0,min(100,width)):.2f}'+'%"></i></span></div>')

def probability_projection(view, schema, cells):
    """New sortable display values only; original prediction fields untouched."""
    out = {no: dict(row) for no,row in cells.items()}
    for h in view:
        row=out[str(h['no'])]
        p=number(h.get(KEY)); t=number(h.get(PLACE_KEY))
        row['compact_win'] = p*100 if p is not None and 0<=p<=1 and not row.get('withdrawn') else None
        row['compact_top3'] = t/10 if t is not None and 0<=t<=1000 and not row.get('withdrawn') else None
    if any(r.get('withdrawn') for r in out.values()):
        for row in out.values():
            row['compact_win']=row['compact_top3']=None
    return [*schema, {'key':'compact_win','label':'推定勝率','type':'number','table_hidden':True},
            {'key':'compact_top3','label':'推定3着内率','type':'number','table_hidden':True}],out

def tabs(view, table_only=False):
    visible=[(k,l) for k,l in TABS if (k!='training' or (view and view[0].get('mode')=='jra'))
             and (not table_only or k!='matchup')]
    return ''.join('<label><input type="radio" name="lineup-view" id="lineup-view-compact-'+k+
                   '" value="compact-'+k+'"'+(' checked' if k=='basic' else '')+'><span>'+l+'</span></label>'
                   for k,l in visible)

def odds(row):
    if row.get('withdrawn'):
        return '<strong>取消・除外</strong>'
    low,high=number(row.get('place_odds')),number(row.get('place_odds_high'))
    def price(x):
        return f'{x:g}' if x is not None and x>0 else '—'
    win=number(row.get('odds'))
    place=price(low)+('〜'+price(high) if low is not None and high is not None and high!=low else '')
    return '<b class="compact-odds-win">単 '+price(win)+('倍' if win is not None and win>0 else '')+'</b>'+sub('複 '+place)

def identity(h,row):
    no=plain(h['no'])
    def count(key,nkey):
        a,b=row.get(key),row.get(nkey)
        return f'{a}/{b}' if a is not None and b else '—'
    weight=number(row.get('weight'));delta=number(row.get('weight_delta'))
    d='—' if delta is None else '±0' if delta==0 else f'{delta:+g}'
    rest=text(row.get('rest_label'));days=row.get('rest_days')
    if days is not None:rest+='（'+text(days)+'日）'
    fourth='—' if row.get('corner') is None else text(row['corner'])+'番手'
    warnings=''.join('<small class="compact-warning">'+plain(w)+'</small>' for w in comparison_warnings(row))
    return ('<div class="compact-identity"><input type="checkbox" data-compact-check="'+no+'" aria-label="自分のチェック '+no+' '+plain(h.get('name'))+'">'+number_badge(h)+
            '<div class="compact-identity-info"><button type="button" class="compact-name" data-compact-open="'+no+'" aria-expanded="false">'
            +text(h.get('name'))+' <span class="compact-age">'+text(row.get('age'))+'</span></button>'
            +sub(str(row.get('jockey') or '—')+'　'+(f'{weight:.1f}' if weight is not None else '—')+' ('+d+')')
            +'<small class="compact-sub compact-rest">'+rest+'　想定4角 '+fourth+'</small>'
            +sub('末脚 '+count('running_late_count','running_late_n')+'　先行粘り '+count('running_front_count','running_front_n'))+warnings+'</div></div>')

def current_turn(h):
    # The saved race_data often explicitly includes the turn immediately
    # following distance. Do not mistake wind direction or "直線" for course turn.
    ctx=h.get('race_context') or {}
    m=re.search(r'(?:芝|ダ(?:ート)?)\s*\d{3,4}m?\s*\(?([左右])',str(ctx.get('race_data') or ''))
    if m:return m[1]
    return ctx.get('direction') if ctx.get('direction') in ('左','右') else None

def condition_mark(h, run):
    cur=(h.get('explorer_facts') or {}).get('current_condition') or {}
    def dist(v):
        return number(str(v or '').removesuffix('m'))
    if not dist(cur.get('distance')) or dist(cur.get('distance'))!=dist(run.get('distance')):
        return ''
    def surface(v):return {'ダート':'ダ','ダ':'ダ','芝':'芝','障':'障'}.get(v)
    if not surface(cur.get('surface')) or surface(cur.get('surface')) != surface(run.get('surface')):return ''
    if cur.get('venue') and cur['venue']==run.get('venue'):return '★'
    turn=current_turn(h);old=run.get('past_turn') or run.get('turn')
    return '☆' if turn and turn==old else ''

def mark_html(h,run):
    mark=condition_mark(h,run)
    return '<span class="compact-condition-star" title="'+('同会場・同距離' if mark=='★' else '同回り・同距離')+'">'+mark+'</span>' if mark else ''

def _recent(h):
    return {r.get('label'):r for r in (h.get('explorer_facts') or {}).get('runs',[]) if isinstance(r,dict)}

def recent_box(h,row,key,label):
    r=_recent(h).get(label,{})
    if not r or not day(r.get('date')):return n(None)
    observed=clock(r)
    late=observed['past_late3f_seconds'];rank=observed['past_late3f_rank'];field=observed['past_late3f_field']
    # A final recorded position is not necessarily an actual fourth corner.
    initial=observed['past_initial_position'];corner=observed['past_corner4']
    cls=row.get(key+'_class')
    return (n(row.get(key))+mark_html(h,r)+sub(r.get('finish'))+sub(str(r.get('date',''))[-5:]+' '+str(r.get('venue') or '—')+' '+str(r.get('surface') or '')+str(r.get('distance') or ''))
            +sub(cls)+sub('上り '+(f'{late:g}' if late is not None else '—')+
                         (f'（{rank}/{field}）' if rank is not None else '（順位—）'))
            +sub('序/4角 '+str(initial if initial is not None else '—')+'/'+str(corner if corner is not None else '—'))
            +(sub(observed['finish_time']) if observed['finish_time'] else ''))

def history(h):
    f=h.get('explorer_facts') or {}; ctx=h.get('race_context') or {}
    target=day(ctx.get('race_date') or ctx.get('date')); runs={}
    for r in list(f.get('saved_class_history') or [])+list(f.get('runs') or []):
        if not isinstance(r,dict):continue
        d=day(r.get('date'))
        if target and d and d<target and re.fullmatch(r'[1-9]\d*(?:着)?',str(r.get('finish') or '')):
            runs.setdefault(d,r)
    out=[]
    for d in sorted(runs,reverse=True)[:5]:
        r=dict(runs[d]); pair=(h.get('display_past_weights') or {}).get(d.isoformat())
        if pair and str(r.get('finish')).removesuffix('着')==str(pair[0]).removesuffix('.0'):
            if pair[1] is not None:r['previous_body_weight']=pair[1]
            if len(pair)>2 and pair[2] and not r.get('past_going'):r['past_going']=pair[2]
        out.append(r)
    return out

def body_info(row,key):
    current=number(row.get(key));delta=number(row.get(key+'_change'))
    low,high=number(row.get(key+'_min')),number(row.get(key+'_max'))
    rng=f'{low:g}〜{high:g}kg' if low is not None and high is not None else '—'
    count=row.get(key+'_paired_count'); scope=row.get(key+'_paired_scope')
    sign=(f'（{delta:+g}）' if delta is not None else
          '（'+str(row[key+'_change_label'])+'）' if row.get(key+'_change_label') else '')
    warning=body_range_warning(row,key)
    status=row.get('body_range_status')
    return ('<div class="compact-body-info">'+n(f'{current:g}kg'+sign if current is not None else '当日未取得')
            +sub('連対時 '+rng)+(sub(str(scope or '参考')+('・'+str(count)+'走' if count is not None else '')) if scope or count is not None else '')
            +('<small class="compact-warning">'+plain(warning)+'</small>' if warning else sub(status))
            +'</div>')

def _training(h,row):
    return n(h.get('training_short') or row.get('training'))+''.join(
        '<small class="compact-warning">'+plain(x)+'</small>' for x in comparison_warnings(row) if x.startswith('調教：'))

def _stable(h):
    facts=h.get('explorer_facts') or {}
    grade=h.get('stable')
    return '<div class="compact-stable"><b>'+text(grade if grade in ('◎','○','△') else None)+'</b> '+text(facts.get('stable_comment_raw') or h.get('comment'))+'</div>'

def condition_detail(h,row):
    labels=(('record_venue','同会場'),('record_distance','同距離'),('record_venue_distance','同場同距離'),('record_turn','同回り'))
    rows=[]
    for key,label in labels:
        raw=row.get(key)
        match=re.search(r'(?<![0-9])([0-9]+)-([0-9]+)-([0-9]+)-([0-9]+)(?![0-9])',str(raw or ''))
        counts=[int(x) for x in match.groups()] if match else None
        rate=(f'{100*sum(counts[:3])/sum(counts):.0f}%' if counts and sum(counts)>0 else '—')
        rows.append('<div class="compact-condition-detail"><span>'+label+'</span><b>'+text(raw)+'</b><small>3着内 '+rate+'</small></div>')
    runs=history(h)
    for ground in ('良','稍重','重','不良'):
        confirmed=[int(str(r['finish']).removesuffix('着')) for r in runs if clock(r)['past_going']==ground]
        if not confirmed:continue
        counts=[confirmed.count(i) for i in (1,2,3)]+[sum(x>3 for x in confirmed)]
        rows.append('<div class="compact-condition-detail"><span>'+ground+'（近走）</span><b>'+'-'.join(map(str,counts))+'</b><small>3着内 '+f'{100*sum(counts[:3])/len(confirmed):.0f}%</small></div>')
    return '<p class="compact-sub">通算取得分／馬場状態は確認済み近走のみ</p>'+''.join(rows)

def _history_table(h):
    runs=history(h)
    if not runs:return '<p class="compact-sub">確認できた過去走はありません。</p>'
    rows=[]
    for r in runs:
        o=clock(r);rank=o['past_late3f_rank'];field=o['past_late3f_field']
        late=text(o['past_late3f_seconds'])+('（'+str(rank)+'/'+str(field)+'）' if rank is not None else '')
        vals=[str(r['date'])[-5:],r.get('venue'),str(r.get('surface') or '')+str(r.get('distance') or ''),
              o['past_going'],r.get('finish'),r.get('time_index'),o['finish_time'],None,
              str(o['past_initial_position'] or '—')+'/'+str(o['past_corner4'] or '—'),r.get('previous_body_weight')]
        rows.append('<tr>'+''.join('<td>'+(late if i==7 else text(x)+(mark_html(h,r) if i==5 else ''))+'</td>' for i,x in enumerate(vals))+'</tr>')
    return '<div class="compact-history-scroll"><table class="compact-history"><thead><tr>'+''.join('<th>'+x+'</th>' for x in ('日付','場','距離','馬場','着','指数','タイム','上り(順位)','序/4角','体重'))+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'

def race_banner(view,race_key=''):
    h=view[0] if view else {};ctx=h.get('race_context') or {}
    no=str(ctx.get('race_id') or (race_key if re.fullmatch(r'20\d{10}',str(race_key)) else ''))[-2:]
    race_no=(str(int(no))+'R') if no.isdigit() and int(no)>0 else ''
    venue=ctx.get('racecourse') or ctx.get('venue');name=ctx.get('race_name')
    race_name=' '.join(str(x) for x in (venue,race_no,name) if x) or '出走馬比較'
    subtitle=ctx.get('distance_label') or ' '.join(str(ctx.get(k) or '') for k in ('surface','distance'))
    return '<header class="compact-race-banner"><strong>'+plain(race_name)+'</strong><small>'+plain(subtitle)+'　'+plain(ctx.get('race_date') or ctx.get('date') or '')+'</small></header>'

def detail(h,row,legacy=''):
    from .race_explorer_ui import _stacked_condition_html,_lineup_cell
    paired='jra_body_weight' if h.get('mode')=='jra' else 'nar_body_weight'
    return ('<div class="compact-detail-content"><div class="compact-detail-heading">'+number_badge(h)+'<strong>'+text(h.get('name'))+'</strong> '+text(row.get('age'))+'</div>'
            +'<p class="compact-detail-meta">'+text(row.get('jockey'))+'　斤量 '+text(row.get('weight'))+'kg　'+odds(row)+'</p>'
            +'<p><b>推定勝率 '+(f'{row["compact_win"]:.1f}%' if row.get('compact_win') is not None else '—')+'</b>　推定3着内率 '+(f'{row["compact_top3"]:.1f}%' if row.get('compact_top3') is not None else '—')+'</p>'
            +'<h3>基本情報</h3><dl class="compact-dl">'+''.join('<dt>'+plain(k)+'</dt><dd>'+text(v)+'</dd>' for k,v in (
                ('性齢',row.get('age')),('今回クラス',row.get('current_class_label')),('前走',row.get('run_latest_finish')),('間隔',row.get('rest_label')),('斤量',row.get('weight_label')),('騎手変更',row.get('jockey_change')),('純能力',row.get('ability')),('想定4角',row.get('corner')),('脚質',row.get('style'))))+'</dl>'
            +body_info(row,paired)+''.join('<small class="compact-warning">'+plain(x)+'</small>' for x in comparison_warnings(row))
            +'<h3>近走実績（最大5走・取得済み）</h3>'+_history_table(h)+'<h3>条件別実績</h3>'+condition_detail(h,row)+_stacked_condition_html(h,row)
            +('<h3>調教・厩舎</h3>'+_training(h,row)+_stable(h)+'<details><summary>保存調教原文</summary>'+text(h.get('training_full'))+'</details>' if h.get('mode')=='jra' else '')
            +'<details><summary>詳細資料・既存研究の根拠</summary><div data-compact-existing-detail>'+legacy+'</div></details></div>')

def tables(view,cells, table_only=False):
    from .race_explorer_ui import _lineup_cell,_stacked_condition_html
    from .race_explorer_cards import _condition_review
    ready=[number(r.get('ability')) for r in cells.values() if not r.get('withdrawn')]
    ready=[v for v in ready if v is not None];low=min([0,*ready]);high=max([0,*ready])
    jra=bool(view and view[0].get('mode')=='jra'); bodykey='jra_body_weight' if jra else 'nar_body_weight'
    def ability(h,r):
        v=number(r.get('ability'))
        if v is None or r.get('withdrawn'):return n(None)
        width=50 if high==low or (ready and max(ready)==min(ready)) else 100*(v-low)/(high-low)
        return bar(f'{v:.1f}',width,'ability','全頭共通尺度・純能力（確率ではありません）')
    def prob(r,k):
        v=r.get(k)
        return bar(f'{v:.1f}%' if v is not None else None,v or 0,'win' if k=='compact_win' else 'top3','現行の発走前参考推定・未校正')
    def klass(h,r):
        review=_condition_review(r,h.get('explorer_facts') or {},h)
        return n(review.get('current_class') or r.get('current_class_label'))+sub('前走 '+str(review.get('previous_class') or '—'))+sub(review.get('class_shift'))+sub('同級確認 '+str(review.get('class_top3',0))+'/'+str(review.get('class_n',0))+'走（近走）')
    def body(h,r):
        return body_info(r,bodykey)
    def past_weight(h,r):
        prev=history(h)
        return ''.join(sub((str(x.get('date',''))[-5:]+' '+str(x.get('previous_body_weight') or '—'))) for x in prev[:3]) or n(None)
    def jockey(h,r):
        return n(str(r['jockey_place_rate'])+'%' if r.get('jockey_place_rate') is not None else None)+sub(str(r.get('jockey_sample_size') or '—')+'走')+sub(r.get('jockey_stat_condition'))
    def entry(label,key,fn,width):return (label,key,fn,width)
    groups={
      'basic':[entry('純能力','ability',ability,18),entry('推定勝率','compact_win',lambda h,r:prob(r,'compact_win'),17),entry('推定3着内率','compact_top3',lambda h,r:prob(r,'compact_top3'),19)],
      'fit':[entry('適性実績（通算）','record_venue_distance',_stacked_condition_html,30),entry('距離 / コース','distance',lambda h,r:n(r.get('distance'))+' / '+n(r.get('course'))+sub('同場同距離 '+str(r.get('star') if r.get('star') is not None else '—')),24)],
      'recent':[entry(l,k,lambda h,r,k=k,l=l:recent_box(h,r,k,l),13) for k,l in [('run_old','3走前'),('run_middle','2走前'),('run_latest','前走')]]+[entry('平均 / 最高','average',lambda h,r:n(r.get('average'))+sub(r.get('maximum'))+sub(r.get('current_trend')),15)],
      'class':[entry('今回 / 前走クラス','class_attention',klass,24),entry('過去クラス実績','prior_class_context',lambda h,r:_lineup_cell(h,r,'prior_class_context'),30)],
      'body':[entry('当日・連対範囲',bodykey,body,29),entry('近3走馬体重','body_range_status',past_weight,25)],
      'jockey':[entry('斤量 / 前走比','weight',lambda h,r:n(r.get('weight_label'))+sub(r.get('weight_delta_label'))+sub('前走 '+str((h.get('explorer_facts') or {}).get('previous_weight') or '—')),20),entry('騎手変更','jockey_change',lambda h,r:n(r.get('jockey_change')),17),entry('騎手複勝率','jockey_place_rate',jockey,17)],
      'flow':[entry('脚質・位置','corner',lambda h,r:n(r.get('style'))+sub('序盤 '+str(r.get('start_rank') or '—')+' → 3角 '+str(h.get('third_rank') or '—')+' → 4角 '+str(r.get('corner') or '—')),23),entry('展開メモ','style',lambda h,r:text(h.get('development')),31)],
      'training':[entry('調教評価','training',_training,17),entry('休養期間','rest_days',lambda h,r:_lineup_cell(h,r,'rest_days'),13),entry('厩舎メモ',None,lambda h,r:_stable(h),24)]}
    notes={'basic':'純能力は同一レース内の比較。推定勝率・3着内率は現行の未校正参考値。','recent':'★ 同会場・同距離　☆ 同回り・同距離（同じ芝ダート）。最高指数は右端。','fit':'通算実績と指数。未取得と未経験は区別します。','class':'既存のクラス比較・近走の確認実績。','body':'確認済み連対範囲から1kg以上外れた場合のみ赤表示。1走・未取得は警告なし。','flow':'想定隊列、項目別上位3頭（既存集計）。','training':'新聞の明示評価のみ。調教ラップは詳細資料に保持。'}
    parts=['<section id="compact-lineup" aria-label="項目別の全頭比較"><section id="compact-detail" hidden tabindex="-1" aria-label="馬別詳細"><div id="compact-detail-body"></div><nav class="compact-detail-nav"><button id="compact-prev" type="button">‹ 前の馬</button><span id="compact-detail-count"></span><button id="compact-next" type="button">次の馬 ›</button><button id="compact-close" type="button" aria-label="詳細を閉じる">× 閉じる</button></nav></section>']
    for key,label in TABS:
        if key=='matchup' or key=='training' and not jra:continue
        cols=[entry('馬名・騎手','no',identity,32),entry('単複オッズ','odds',lambda h,r:odds(r),14),*groups[key]]
        parts.append('<section class="compact-pane" data-compact-pane="compact-'+key+'"'+(' hidden' if key!='basic' else '')+'><p class="compact-note">'+plain(notes.get(key,''))+'</p><div class="compact-scroll"><table class="compact-table"><colgroup>'+''.join('<col style="width:'+str(c[3])+'%">' for c in cols)+'</colgroup><thead><tr>'+''.join('<th>'+('<button type="button" data-compact-sort="'+plain(k)+'">'+plain(l)+' ↕</button>' if k and k!='body_range_status' else plain(l))+'</th>' for l,k,_,_ in cols)+'</tr></thead><tbody>')
        for h in sorted(view,key=lambda h:int(h['no'])):
            row=cells[str(h['no'])]
            parts.append('<tr data-compact-no="'+plain(h['no'])+'">'+''.join('<td class="compact-cell">'+fn(h,row)+'</td>' for _,_,fn,_ in cols)+'</tr>')
        parts.append('</tbody></table></div></section>')
    parts.append('</section>')
    return ''.join(parts)
