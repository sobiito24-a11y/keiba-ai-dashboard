"""Read-only narrow tabs over the existing dashboard projection.

All values are existing display facts. No prediction, filters, saved data, or
candidate rules are replaced; the original comparison remains the detail view.
"""
import re
from math import fsum, isclose
from .race_explorer_common import plain, value, number_badge
from .prediction_table_ui import number
from .prestart_display import KEY, PLACE_KEY
from .decision_evidence import comparison_warnings, body_range_warning, body_range_departure
from .candidate_profile import day
from .past_clock_evidence import facts as clock
from .running_evidence import _runs, _finish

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
    # Only the new descriptive comment uses this derived full-field rank.
    # Existing ability and its stored rank are never overwritten.
    pure={no:number(r.get('ability')) for no,r in out.items()}
    full_pure=len(view)>=3 and len(view)==len(out) and set(pure)=={str(h['no']) for h in view} and all(
        v is not None and not out[no].get('withdrawn') for no,v in pure.items())
    # AI context only after the same complete-field receipt as the marks.
    # Do not derive rank from the display sort, a partial field, or a subset.
    ai={no:r.get('unified_ai_display_rank') for no,r in out.items()}
    full_ai=(len(view)>=5 and len(view)==len(out) and set(ai)=={str(h['no']) for h in view}
             and all(h.get('dashboard_marks_ready') is True for h in view)
             and len({h.get('mode') for h in view})==1
             and all(not out[no].get('withdrawn') for no in ai)
             and all(type(v) is int for v in ai.values())
             and sorted(ai.values())==list(range(1,len(ai)+1)))
    # Compare the two already available full-field orders, independent of
    # odds, selection, or finishing results. Keep replay distinct from a
    # ranking saved at generation. Never infer a leader from a partial field.
    layer = {str(h['no']): h.get('axis_layer') for h in view}
    layer_kinds = {h.get('axis_kind') for h in view}
    layer_ready = (full_ai and set(layer) == set(out)
                   and len(layer_kinds) == 1 and layer_kinds <= {'new_reference', 'replay'}
                   and all(type(v) is int for v in layer.values())
                   and sorted(layer.values()) == list(range(1, len(layer)+1))
                   and all(h.get('mode') in ('nar', 'jra') for h in view)
                   and not any(h.get('mode') == 'jra' and any(
                       '障' in str((h.get('race_context') or {}).get(k) or '')
                       for k in ('surface', 'race_name', 'race_data', 'distance_label'))
                       for h in view))
    layer_first = next((no for no, rank in layer.items() if rank == 1), None) if layer_ready else None
    layer_kind = next(iter(layer_kinds)) if layer_ready else None
    # The odds shown are an overlay of one observation (saved or live).
    # Never derive a market rank from a partial/cancelled field, a mixture
    # of sources/times, or a tie for the shortest price.
    market={no:number(r.get('odds')) for no,r in out.items()}
    market_context_keys=('odds_source','odds_time','odds_received_at','odds_label')
    market_ready=(full_ai and len(view)>=5
                  and all(v is not None and v>=1 for v in market.values())
                  and all(len({str(r.get(k) or '') for r in out.values()})==1
                          for k in market_context_keys)
                  and sum(v==min(market.values()) for v in market.values())==1)
    # Central aptitude comments use only existing ranks with an adequate
    # comparison set. A lone known value is not evidence of being top-ranked.
    central_field=(len(view)==len(out) and set(out)=={str(h['no']) for h in view}
                   and all(h.get('mode')=='jra' for h in view)
                   and not any(r.get('withdrawn') for r in out.values()))
    fit_values={key:[v for r in out.values() if (v:=number(r.get(key))) is not None]
                for key in ('distance','course')} if central_field else {}
    nar_field=(len(view)==len(out) and set(out)=={str(h['no']) for h in view}
               and all(h.get('mode')=='nar' for h in view)
               and not any(r.get('withdrawn') for r in out.values()))
    nar_values={key:[v for r in out.values() if (v:=number(r.get(key))) is not None]
                for key in ('distance','course','average')} if nar_field else {}
    from .recent_material_display import raw_mean_ranks
    recent_mean_ranks=raw_mean_ranks(view,out)
    for h in view:
        row=out[str(h['no'])]
        no=str(h['no'])
        row['compact_recent_raw_mean_rank']=recent_mean_ranks.get(no)
        if central_field:
            row['compact_summary_aptitude']=[
                (label,int(rank)) for key,label in (('distance','距離'),('course','コース'))
                if len(fit_values[key])>=5 and (v:=number(row.get(key))) is not None
                and (rank:=number(row.get(key+'_rank'))) in (1,2,3)
                and rank==1+sum(x>v for x in fit_values[key])]
        if nar_field:
            # Same full-field ranks as the historical descriptive study.
            # Do not include the grey two-run reference average.
            row['compact_nar_material_ranks']={
                key:1+sum(x>v for x in values)
                for key,values in nar_values.items()
                if len(values)>=5 and (v:=number(row.get(key))) is not None}
        if market_ready and ai[no]==1:
            row['compact_market_reference_rank']=1+sum(v<market[no] for v in market.values())
        else:
            row['compact_market_reference_rank']=None
        row['compact_layer_reference'] = (
            {'first': layer_first, 'rank': layer[no], 'kind': layer_kind}
            if layer_ready and ai[no] == 1 else None
        )
        row['compact_summary_ai_rank']=ai[no] if full_ai else None
        row['compact_summary_pure_rank']=1+sum(v>pure[no] for v in pure.values()) if full_pure else None
        p=number(h.get(KEY)); t=number(h.get(PLACE_KEY))
        row['compact_recent_star_max'] = recent_star_max(h,row)
        row['compact_recent_all_max'] = recent_all_max(h,row)
        row['compact_win'] = p*100 if p is not None and 0<=p<=1 and not row.get('withdrawn') else None
        row['compact_top3'] = t/10 if t is not None and 0<=t<=1000 and not row.get('withdrawn') else None
    if any(r.get('withdrawn') for r in out.values()):
        for row in out.values():
            row['compact_win']=row['compact_top3']=None
    return [*schema, {'key':'compact_recent_star_max','label':'★最高指数（近3走）','type':'number','table_hidden':True},
            {'key':'compact_recent_all_max','label':'近3走全体の最高指数','type':'number','table_hidden':True},
            {'key':'compact_win','label':'推定勝率','type':'number','table_hidden':True},
            {'key':'compact_top3','label':'推定3着内率','type':'number','table_hidden':True}],out

def nar_jockey_reference(h,row,pure_rank):
    """Reference-only change + currently documented course record.

    Not a claim that the previous rider is inferior: a genuine comparison
    is displayed only when the existing audited upgrade is known.
    """
    from .jockey_positive import identity, JOCKEY_POSITIVE_RULES
    if h.get('mode')!='nar' or pure_rank is None or not 1<=pure_rank<=8:
        return None
    p=h.get('explorer_facts') or {}
    j=((h.get('candidate_evidence') or {}).get('audit') or {}).get('jockey') or {}
    now,prev=identity(p.get('current_jockey')),identity(p.get('previous_jockey'))
    if not(now and prev and now!=prev and p.get('jockey_status')=='乗替'
           and j.get('jockey_change_status')=='乗替' and j.get('absolute') is True
           and now==identity(row.get('jockey'))==identity(j.get('current_jockey_name'))
           and prev==identity(row.get('previous_jockey'))==identity(j.get('previous_jockey_name'))
           and row.get('jockey_stat_condition') and row['jockey_stat_condition']==j.get('jockey_stat_condition')):
        return None
    rate=number(row.get('jockey_place_rate'));count=number(row.get('jockey_sample_size'))
    rule=JOCKEY_POSITIVE_RULES['nar']
    if (rate is None or count is None or not count.is_integer()
        or count<rule['min_runs'] or not rule['absolute_place_rate']<=rate<=100
        or rate!=number(j.get('current_jockey_place_rate')) or count!=number(j.get('current_jockey_sample_size'))):
        return None
    return f'乗替 {p["previous_jockey"]} → {p["current_jockey"]} ／ {row["jockey_stat_condition"]}複勝率{rate:g}%（{count:g}走） ／ 純能力{pure_rank:g}位（前騎手比の強化とは別・参考、加点なし）'


def display_marks(view, cells):
    """Read-only marks over the complete, unchanged AI order.

    No current-race odds or outcomes enter the assignment. Missing or
    withdrawn fields cannot produce a confident axis. Outside the top five,
    the existing browser pickup star remains; NAR runners with verified
    repeated late speed and top-five pure ability receive a reference star.
    NAR also retains the independent prior formal group and a verified
    jockey-change reference with top-eight pure ability.
    JRA flat runners may qualify on explicit training A/B or two dated
    top-three finishes, with the same pure-ability boundary.
    """
    empty={}
    if not view or len(view)!=len(cells) or any(r.get('withdrawn') for r in cells.values()):
        return empty
    n=len(cells)
    ranks={no:r.get('unified_ai_display_rank') for no,r in cells.items()}
    if any(type(v) is not int for v in ranks.values()) or sorted(ranks.values())!=list(range(1,n+1)):
        return empty
    order=sorted(ranks,key=ranks.get)
    first=order[0]
    wins={no:number(r.get('compact_win')) for no,r in cells.items()}
    win_ready=(n>=3 and all(v is not None and 0<=v<=100 for v in wins.values())
               and isclose(fsum(wins.values()),100,rel_tol=0,abs_tol=1e-4))
    win_first=win_ready and wins[first]==max(wins.values())
    pure={no:number(r.get('ability')) for no,r in cells.items()}
    pure_present=all(v is not None for v in pure.values())
    pure_top3=pure_present and 1+sum(v>pure[first] for v in pure.values())<=3
    layer={str(h['no']):h.get('axis_layer') for h in view}
    kinds={h.get('axis_kind') for h in view}
    layer_ready=(set(layer)==set(cells) and len(kinds)==1 and kinds<= {'new_reference','replay'}
                 and all(type(v) is int for v in layer.values())
                 and sorted(layer.values())==list(range(1,n+1)))
    layer_top3=layer_ready and layer[first]<=3
    rest_days=number(cells[first].get('rest_days'))
    # Match the existing 180-day long-layoff display category. This caps
    # the confidence mark only; do not promote a runner or change AI order.
    long_layoff=rest_days is not None and rest_days>=180
    qualified=n>=5 and win_first and (pure_top3 or layer_top3) and not long_layoff
    primary=['◎','○','▲','△','△'] if qualified else ['○','▲','△','△','△']
    result={}
    # Mode-specific exploratory display aids, not a new ranking or pickup group.
    # The validated historical count is derived from dated, confirmed runs;
    # missing values and a single observed run cannot qualify.
    nar_field=all(h.get('mode')=='nar' for h in view)
    jra_flat=all(h.get('mode')=='jra' and not any(
        '障' in str((h.get('race_context') or {}).get(key) or '')
        for key in ('surface','race_name','race_data','distance_label')) for h in view)
    horses={str(h['no']):h for h in view}
    # The archived formal set is independent of the current unified AI order.
    # Only a complete five-member group can produce this reference star.
    old_formals={no for no,h in horses.items() if h.get('formal_member') is True
                 and h.get('candidate_group')=='正式Top5'}
    formal_ready=nar_field and len(old_formals)==5 and len(horses)==n
    for i,no in enumerate(order):
        if i>=5:
            late=number(cells[no].get('running_late_count'))
            observed=number(cells[no].get('running_late_n'))
            strong_late=(late is not None and observed is not None
                         and late.is_integer() and observed.is_integer()
                         and 2<=late<=observed<=3)
            pure_rank=1+sum(v>pure[no] for v in pure.values()) if pure_present else None
            if nar_field and pure_rank is not None and pure_rank<=5 and strong_late:
                # A server-assigned star must not be removed by the legacy
                # browser pickup refresh (the third tuple flag stays False).
                result[no]=('☆', f'純能力{pure_rank}位 ／ 末脚 {late:g}/{observed:g}（確認済み上がり3位以内・参考、加点なし）', False)
            elif formal_ready and no in old_formals:
                result[no]=('☆','旧正式Top5に選定 ／ 現行AI上位5頭外（別評価の参考・加点なし）',False)
            elif nar_field and (rider_reason:=nar_jockey_reference(horses[no],cells[no],pure_rank)):
                result[no]=('☆',rider_reason,False)
            elif jra_flat and pure_rank is not None and pure_rank<=5:
                horse=horses.get(no,{})
                # Require an explicit matching grade, not a grade inferred
                # from a stable comment or a numerical training score.
                grade=cells[no].get('training')
                raw_grade=re.match(r'^([ABCD])(?:\s|[|｜]|$)',str(horse.get('training_short') or ''))
                reasons=[]
                if grade in ('A','B') and raw_grade and raw_grade[1]==grade:
                    reasons.append('調教'+grade)
                finishes=[_finish(run.get('finish')) for run in _runs(horse)]
                confirmed=[f for f in finishes if f is not None]
                top3=sum(f<=3 for f in confirmed)
                if top3>=2:
                    reasons.append(f'近3走3着以内 {top3}/{len(confirmed)}走確認')
                if reasons:
                    result[no]=('☆', f'純能力{pure_rank}位 ／ '+ ' ／ '.join(reasons)+'（参考・加点なし）', False)
                else:
                    result[no]=('', '既存の注目馬のみ☆表示', True)
            else:
                result[no]=('', '既存の注目馬のみ☆表示', True)
            continue
        mark=primary[i]
        if i==0 and qualified:
            reasons=['AI1位','推定勝率1位']
            if pure_top3:reasons.append('純能力3位以内')
            if layer_top3:reasons.append('3層AI3位以内')
            reason=' ／ '.join(reasons)
        elif i==0 and long_layoff:
            reason=f'AI1位 ／ 長期休養 {rest_days:g}日（180日以上は最高○）'
        elif i==0:
            reason='AI1位 ／ ◎条件未達または材料未確認'
        else:reason=f'現行AI{i+1}位'
        result[no]=(mark, reason, False)
    return result


def auto_mark_html(no, marks, *, check=False, nar_check=False):
    mark,reason,star=marks.get(str(no), ('','評価未確認',False))
    kind={'◎':'axis','○':'second','▲':'third','△':'partner','☆':'star'}.get(mark,'none')
    original=mark
    if check:
        # Presentation only; preserve all existing qualified candidates,
        # static references, dynamic pickup flags and the full-refresh gate.
        if mark:
            reason=('AI注目馬（順位なし） ／ '+reason if kind=='star' else
                    'AI注目馬（既存AI上位候補・順位なし）')
            if '長期休養' in marks.get(str(no), ('','',False))[1]:
                rest_reason=re.search(r'長期休養 [0-9.]+日',marks[str(no)][1])
                if rest_reason:reason+=' ／ '+rest_reason.group(0)+'（注意）'
            mark,kind='✓','check'
        elif star:
            reason='既存の注目馬のみ✓表示'
    elif nar_check and mark in ('◎','○','▲','△'):
        # NAR only: collapse the formal display symbols without changing the
        # source tuple, the reference-star flags, or the browser pickup glyph.
        reason='AI注目馬（✓に序列なし） ／ 従来の自動印：'+mark+' ／ '+reason
        mark,kind='✓','check'
    return ('<span class="compact-auto-mark mark-'+kind+'" data-auto-mark-no="'+plain(no)+'"'
            +' data-auto-star="'+('true' if star else 'false')+'"'
            +' data-auto-mark-glyph="'+('✓' if check else '☆')+'"'
            +(' data-auto-mark-original="'+plain(original)+'"' if nar_check else '')+' title="'+plain(reason)+'"'
            +' aria-label="'+plain(mark+' '+reason if mark else reason)+'">'+plain(mark or '—')+'</span>')


def mark_guide_html(*, check=False, nar_check=False):
    """Read-only legend for the current automatic display marks."""
    if check:
        return ('<details class="lineup-explanation mark-reading-guide" id="mark-reading-guide">'
                '<summary>注目✓の見方・使い方</summary><div class="mark-guide-content">'
                '<dl class="mark-guide-list"><div class="mark-guide-entry"><dt>'
                '<span class="mark-guide-symbol mark-guide-check">✓</span> AI注目馬</dt>'
                '<dd>従来の自動印（上位評価5頭と既存の参考注目馬）を順位なしの✓に統一。'
                '中央平地は純能力5位以内で明示調教A/Bまたは近3走3着以内2走以上を満たす追加候補も含みます。'
                '自分で付けるチェックとは別です。</dd></div><div class="mark-guide-entry"><dt>— 判断保留・非選定</dt>'
                '<dd>一括更新前や照合不能、取消・除外も含みます。未取得を凡走と扱いません。</dd></div></dl>'
                '<p class="mark-guide-rule">一括更新で確認後に表示。✓に序列や勝利の保証はありません。'
                '純能力、近走、総合評価の根拠を比較してください。180日以上の休養は注意材料。</p>'
                '<p class="mark-guide-caution">推定勝率・3着内率は未校正の参考値（馬別詳細）。'
                '購入指示・的中や利益の保証ではありません。</p></div></details>')
    if nar_check:
        return ('<details class="lineup-explanation mark-reading-guide" id="mark-reading-guide">'
                '<summary>注目✓・☆の見方・使い方</summary><div class="mark-guide-content"><dl class="mark-guide-list">'
                '<div class="mark-guide-entry"><dt><span class="mark-guide-symbol mark-guide-check">✓</span> AI注目馬</dt>'
                '<dd>従来の自動印（◎・○・▲・△、現行AI上位5頭）を同じ✓で表示。'
                '✓に序列はなく、自分で付けるチェックとは別です。元の印は馬別詳細で確認できます。</dd></div>'
                '<div class="mark-guide-entry"><dt><span class="mark-guide-symbol mark-guide-star">☆</span> 参考・再確認</dt>'
                '<dd>現行AI上位5頭外の既存の参考注目馬。地方は純能力5位以内で上がり3位以内2走以上、旧正式Top5、'
                'または純能力8位以内で確認済み乗替・今回騎手の同条件複勝率35%以上（20走以上）も対象（加点なし）。'
                '</dd></div><div class="mark-guide-entry"><dt>— 非選定・未確認</dt>'
                '<dd>一括更新前、照合不能、取消・除外も含みます。未取得を凡走と扱いません。</dd></div></dl>'
                '<p class="mark-guide-rule">内部の印条件（長期休養180日以上では最高○、条件未達時は◎なし）・AI評価順は従来通り。'
                '注目を序列化する場合は、既存のAI評価順で並び替え、総合評価の確認済み材料を比較してください。</p>'
                '<p class="mark-guide-caution">✓・☆は購入指示でも未校正の推定勝率・3着内率の代替でもありません。'
                '的中や利益を保証しません。</p></div></details>')
    items = (
        ('◎', '本命・軸', 'AI1位かつ推定勝率1位、純能力または3層AIが3位以内。', 'axis'),
        ('○', '対抗・軸候補', '有力馬。◎なしの場合はAI1位が○。', 'second'),
        ('▲', '単穴・有力な相手', '上位評価の相手候補。', 'third'),
        ('△', '連下・相手候補', '上位評価の補助候補。', 'partner'),
        ('☆', '注目・再確認', '現行AI上位5頭外の既存注目馬に加え、地方は純能力5位以内で上がり3位以内2走以上、旧正式Top5、または純能力8位以内で確認済み乗替・今回騎手の同条件複勝率35%以上（20走以上）の参考候補。中央平地は純能力5位以内かつ（明示調教A/Bまたは近3走で3着以内を2走以上確認）の馬も対象（参考・加点なし）。', 'star'),
        ('—', '無印・未算出', '根拠がなければ見送り。欠損や取消・除外による未算出も含む。', 'none'),
    )
    return ('<details class="lineup-explanation mark-reading-guide" id="mark-reading-guide">'
            '<summary>印の見方・使い方</summary>'
            '<div class="mark-guide-content"><dl class="mark-guide-list">'
            + ''.join('<div class="mark-guide-entry"><dt><span class="mark-guide-symbol mark-guide-'+kind+'">'
                      + plain(mark) + '</span> ' + plain(label) + '</dt><dd>' + plain(note) + '</dd></div>'
                      for mark, label, note, kind in items)
            + '</dl><p class="mark-guide-rule">長期休養（180日以上）は最高○。条件未達のレースに◎を無理に付けません。'
              '一括更新で照合後に表示します。未取得は未取得のまま、○・▲・△は現行AI上位5頭の表示です。</p>'
              '<p class="mark-guide-rule"><strong>確認の順番：</strong>まず軸を確認し、相手候補の純能力・同条件実績・展開を比較。'
              '印外を高オッズだけで拾わず、根拠がある馬だけ再確認します。</p>'
              '<p class="mark-guide-caution">印は購入指示ではありません。全ての印を買う必要はなく、迷うレースは見送りも選択肢。'
              '推定勝率・3着内率は未校正の参考値で、的中や利益を保証しません。</p>'
              '</div></details>')


def tabs(view, table_only=False, *, streamlined=False):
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

def frame_badge(h,row):
    """Display the actual frame number, not the horse number in a frame colour."""
    from .game_race_ui import FRAME_COLORS
    frame=number(row.get('frame'))
    frame=int(frame) if frame is not None and frame.is_integer() and frame in FRAME_COLORS else None
    bg,ink=FRAME_COLORS.get(frame,('#f1f3f5','#697386'))
    return '<span class="compact-frame" style="--frame-bg:'+plain(bg)+';--frame-ink:'+plain(ink)+'" aria-label="'+plain(str(frame)+'枠' if frame else '枠未取得')+'">'+text(frame)+'</span>'

def _warning_prefix(row,prefix):
    return next((w for w in comparison_warnings(row) if w.startswith(prefix)), '')

def jockey_change_note(h,row):
    # Use the existing horse-bound change audit, not string mismatch alone.
    # A confirmed change without a previous name is explicit; no invented rider.
    from .jockey_positive import identity
    from .running_evidence import _upgrade
    p=h.get('explorer_facts') or {}
    if p.get('jockey_status')!='乗替' or row.get('withdrawn'):
        return ''
    cur,prev=row.get('jockey'),row.get('previous_jockey')
    current=identity(cur)
    if not current or current!=identity(p.get('current_jockey')):
        return ''
    known=prev is not None and str(prev).strip() not in MISSING
    if known and (identity(prev)!=identity(p.get('previous_jockey')) or identity(prev)==current):
        return ''
    label='替 '+str(prev) if known else '替 前走未取得'
    rate=number(row.get('jockey_place_rate'));count=number(row.get('jockey_sample_size'))
    condition=row.get('jockey_stat_condition')
    upgrade=_upgrade(h)
    details=['前走騎手：'+str(prev) if known else '乗替確認・前走騎手未取得']
    rate_label=''
    if condition and rate is not None and 0<=rate<=100 and count is not None and count>=20 and count.is_integer():
        details.append(f'{condition} 今回騎手複勝率{rate:g}%（{count:g}走）')
        rate_label=f'複勝{rate:g}%'
    if upgrade is not None:
        details.append(f'同条件の確認済み騎手複勝率差 +{upgrade:g}pt')
    return ('<small class="compact-sub compact-jockey-change" title="'+plain(' ／ '.join(details))+'"><span class="compact-jockey-from">'+plain(label)+'</span>'
            +(' <span class="compact-jockey-rate">'+plain(rate_label)+'</span>' if rate_label else '')+'</small>')


def jockey_identity(h,row,*,show_change=False):
    weight=number(row.get('weight'));delta=number(row.get('weight_delta'))
    d='—' if delta is None else '±0' if delta==0 else f'{delta:+g}'
    warning=_warning_prefix(row,'斤量前走比')
    return ('<b class="compact-jockey">'+text(row.get('jockey'))+'</b>'
            +'<small class="compact-jockey-weight '+('compact-warning' if warning else 'compact-sub')+
            '"'+(' title="'+plain(warning)+'"' if warning else '')+'>'
            +plain((f'{weight:.1f}' if weight is not None else '—')+' ('+d+')')+'</small>'
            +(jockey_change_note(h,row) if show_change else ''))

def rest_interval(row, *, compact=False):
    rest=text(row.get('rest_label'));days=row.get('rest_days')
    if compact and days is None and rest.startswith(('未取得（','未取得(')):
        return '間隔未取得'
    # Keep the exact day count once; do not duplicate "245日ぶり（245日）".
    if compact and days is not None and rest==text(days)+'日ぶり':
        return rest
    return rest+('（'+text(days)+'日）' if days is not None else '')


def rest_display(row):
    full=rest_interval(row)
    short=rest_interval(row,compact=True)
    warning=_warning_prefix(row,'休み明け')
    title=warning or (str(row.get('rest_label') or '') if short!=full else '')
    return short,warning,title


def basic_condition_note(h,row):
    """Display the existing certified career record, never a recent-only proxy."""
    from .condition_evidence import condition_key
    if (row.get('withdrawn') or not all(condition_key((h.get('explorer_facts') or {}).get('current_condition') or {}))):
        return ''
    scope={'jra':'中央通算','nar':'通算'}.get(h.get('mode'))
    if not scope or row.get('condition_record_scope')!=scope:
        return ''
    match=re.fullmatch(r'(\d+)-(\d+)-(\d+)-(\d+)（'+re.escape(scope)+'）',str(row.get('record_venue_distance') or ''))
    if not match:
        return ''
    counts=tuple(map(int,match.groups()))
    starts=sum(counts);hits=sum(counts[:3])
    label=f'同条件3着内{100*hits/starts:.0f}%（{starts}走）' if starts else '同条件未経験'
    tip=f'{scope}・同会場／同距離／同じ芝ダート、{starts}走中{hits}走が3着以内（発走前確認実績、予測値ではありません）'
    return '<small class="compact-basic-condition" title="'+plain(tip)+'">'+plain(label)+'</small>'


def basic_class_note(h,row):
    """Strict program-tier comparison, not administrative regrading or AI bonus."""
    from .class_index_context import display_current_class, display_past_class, display_relation
    if row.get('withdrawn') or row.get('run_latest_relation') not in ('上位','下位'):
        return ''
    latest=next((r for r in _runs(h) if r['label']=='前走'),None)
    if not latest or _finish(latest.get('finish')) is None:
        return ''
    ctx=h.get('race_context') or {}
    cutoff=day(ctx.get('race_date') or ctx.get('date'))
    past,current=display_past_class(latest),display_current_class(h)
    if not past or not current:
        return ''
    if h.get('mode')=='nar':
        # A group change within the same tier is not a class promotion.
        if (past['kind']!=current['kind'] or past['kind'] not in ('nar_general','age_tier')
                or len(past['classes'])!=1 or len(current['classes'])!=1 or past['classes']==current['classes']):
            return ''
    elif h.get('mode')=='jra':
        if any(x['kind'] not in ('jra_flat','grade') for x in (past,current)):
            return ''
    else:
        return ''
    relation=display_relation(past,current,past_date=day(latest['date']),current_date=cutoff)
    if relation!=row.get('run_latest_relation'):
        return ''
    label,kind=('降級相当','down') if relation=='上位' else ('昇級相当','up')
    tip=f"前走 {past['raw']} → 今回 {current['raw']}。番組上の級比較（正式な昇降級・能力加点ではありません）"
    return '<small class="compact-basic-class class-'+kind+'" title="'+plain(tip)+'">'+label+'</small>'


def identity(h,row,*,basic=False):
    no=plain(h['no'])
    def count(key,nkey):
        a,b=row.get(key),row.get(nkey)
        return f'{a}/{b}' if a is not None and b else '—'
    rest,rest_warning,rest_title=rest_display(row)
    rest_html=('<span class="compact-rest-value'+(' compact-inline-warning' if rest_warning else '')+'"'
               +(' title="'+plain(rest_title)+'"' if rest_title else '')+'>'+rest+'</span>')
    fourth='—' if row.get('corner') is None else text(row['corner'])+'番手'
    # The compact projection keeps each existing warning beside its value.
    # Body-range facts are visible in the basic/body tabs and horse detail.
    warnings=''.join('<small class="compact-warning">'+plain(w)+'</small>' for w in comparison_warnings(row)
                     if w!='調教D' and not w.startswith(('休み明け','斤量前走比','連対時の範囲から')))
    training = ''
    if h.get('mode')=='jra':
        grade=row.get('training')
        grade=grade if grade in ('A','B','C','D') else '—'
        kind='compact-warning' if grade=='D' and not row.get('withdrawn') else 'compact-sub'
        training='<small class="compact-training-grade '+kind+'">調教'+(' '+grade if grade=='—' else grade)+'</small>'
    return ('<div class="compact-identity"><input type="checkbox" data-compact-check="'+no+'" aria-label="自分のチェック '+no+' '+plain(h.get('name'))+'">'
            '<div class="compact-identity-info"><div class="compact-name-row"><button type="button" class="compact-name" data-compact-open="'+no+'" aria-expanded="false">'
            + '<span class="compact-name-text">'+text(h.get('name'))+'</span> <span class="compact-age">'+text(row.get('age'))+'</span></button></div>'
            +('' if basic else '<small class="compact-sub compact-rest">'+rest_html+'<span>想定4角 '+fourth+'</span></small>')
            +sub('末脚 '+count('running_late_count','running_late_n')+'　先行粘り '+count('running_front_count','running_front_n'))+warnings+training
            +(basic_condition_note(h,row)+basic_class_note(h,row) if basic else '')+'</div></div>')

def gauge_color(rank):
    r=number(rank)
    return 'gauge-red' if r is not None and 1<=r<=3 else 'gauge-orange' if r is not None and 3<r<=6 else 'gauge-blue' if r is not None and 6<r<=9 else 'gauge-gray'

def fit_records(h,row):
    """Aligned condition/record rows, retaining the existing evidence labels."""
    from .race_explorer_ui import _lineup_cell,_earlier_condition_html
    from .race_condition_index_display import display_facts
    cur=display_facts(h).get('current_condition') or {}
    venue=cur.get('venue') or '同会場';ground=cur.get('surface') or ''
    distance=str(cur.get('distance') or '').removesuffix('m')
    dist=ground+distance+'m' if distance else '同距離'
    labels=[('record_venue',venue),('record_distance',dist),('record_venue_distance',venue+dist if distance else '同会場同距離')]
    turn=row.get('condition_turn')
    if turn in ('左','右'):labels.append(('record_turn',ground+turn+'回り'))
    return ('<div class="compact-fit-records">'+''.join(
        '<div class="compact-fit-line"><span>'+plain(label)+'</span><b>'+_lineup_cell(h,row,k)+'</b></div>'
        for k,label in labels)+'<div class="compact-fit-note">'+_lineup_cell(h,row,'exact_condition_status')+
        _earlier_condition_html(h)+'</div></div>')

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
    from .running_evidence import _consistent_turn
    turn=current_turn(h);old=_consistent_turn(run.get('past_turn'),run.get('turn'))
    return '☆' if turn and turn==old else ''

def mark_html(h,run):
    mark=condition_mark(h,run)
    return '<span class="compact-condition-star" title="'+('同会場・同距離' if mark=='★' else '同回り・同距離')+'">'+mark+'</span>' if mark else ''

def _recent(h):
    return {r.get('label'):r for r in (h.get('explorer_facts') or {}).get('runs',[]) if isinstance(r,dict)}

_RECENT_SLOTS=(('run_old','3走前'),('run_middle','2走前'),('run_latest','前走'))


def recent_star_record(h,row):
    """Return value, row key and run from one verified same-condition slot."""
    runs={r['label']:r for r in _runs(h)}
    matched=[]
    for key,label in _RECENT_SLOTS:
        r=runs.get(label)
        v=number(row.get(key))
        if r and condition_mark(h,r)=='★' and v is not None:
            matched.append((v,key,r))
    # In a tie show the most recent verified same-index result, not a
    # separately chosen higher-class record.
    return max(matched,key=lambda candidate:(candidate[0],day(candidate[2]['date']))) if matched else None


def recent_star_max(h,row):
    matched=recent_star_record(h,row)
    return matched[0] if matched else None


def recent_all_max(h,row):
    """Display-only maximum of dated, confirmed last-three slots, all conditions."""
    if row.get('withdrawn'):
        return None
    runs={r['label'] for r in _runs(h)}
    values=[number(row.get(key)) for label,key in (('前走','run_latest'),
             ('2走前','run_middle'),('3走前','run_old')) if label in runs]
    return max((v for v in values if v is not None),default=None)


def compact_class_label(label):
    """Shorten only known central class spellings; retain NAR subdivisions."""
    s=str(label or '').strip()
    aliases={'G1':'GⅠ','G2':'GⅡ','G3':'GⅢ','GI':'GⅠ','GII':'GⅡ','GIII':'GⅢ',
             'Jpn1':'JpnⅠ','Jpn2':'JpnⅡ','Jpn3':'JpnⅢ','JpnI':'JpnⅠ',
             'JpnII':'JpnⅡ','JpnIII':'JpnⅢ','1勝クラス':'1勝','2勝クラス':'2勝','3勝クラス':'3勝'}
    return '—' if s.casefold() in MISSING+('nan','none','<na>') else aliases.get(s,s)


def recent_star_with_class(h,row):
    matched=recent_star_record(h,row)
    if not matched or row.get('withdrawn'):
        return n(None)
    v,key,r=matched
    label=compact_class_label(row.get(key+'_class'))
    tip=f"{r['date']} {r.get('venue') or '—'} {r.get('distance') or '—'} / {r.get('label')} / {label}"
    return ('<div class="compact-star-class" title="'+plain(tip)+'"><b>'+plain(f'{v:g}')+'</b>'
            '<span>('+plain(label)+')</span></div>')


def recent_distance_label(run):
    surface={'芝':'芝','ダ':'ダ','ダート':'ダ','障':'障','障害':'障'}.get(run.get('surface'))
    distance=number(str(run.get('distance') or '').removesuffix('m'))
    if distance is not None and distance>0 and distance.is_integer():
        return f'{surface}{int(distance)}' if surface else f'{int(distance)}m'
    return '—'


def reference_two_run_average(h,row):
    """Reference only: missing original mean and exactly two confirmed indices."""
    if row.get('withdrawn') or number(row.get('average')) is not None:
        return None
    runs={r['label']:r for r in _runs(h)}
    # Do not derive a value from a cancellation, unknown finish or invalid
    # date. This is intentionally separate from the stored average/rank.
    values=[v for key,label in _RECENT_SLOTS
            if label in runs and _finish(runs[label].get('finish')) is not None
            if (v:=number(row.get(key))) is not None]
    return fsum(v/2 for v in values) if len(values)==2 else None


def recent_mini_scale(view,cells):
    """Common display scale for verified dated indices in the entire field."""
    vals=[]
    for h in view:
        row=cells.get(str(h['no']),{})
        if row.get('withdrawn'):
            continue
        labels={r['label'] for r in _runs(h)}
        vals.extend(v for k,l in _RECENT_SLOTS if l in labels
                    if (v:=number(row.get(k))) is not None)
    lo,hi=min([0,*vals]),max([0,*vals])
    return (lo,hi) if lo!=hi else (-1,1)


def recent_mini_gauge(index,scale):
    """Tiny zero-based, signed bar; missing is blank rather than zero."""
    if index is None:
        return '<span class="compact-mini-gauge compact-mini-gauge-missing" aria-hidden="true"></span>'
    lo,hi=scale
    unit=max(abs(lo),abs(hi),1)
    lo,hi=lo/unit,hi/unit
    zero=max(0,min(100,100*(-lo)/(hi-lo)))
    point=max(0,min(100,100*(index/unit-lo)/(hi-lo)))
    left=min(zero,point)
    width=abs(point-zero)
    kind='negative' if index<0 else 'positive'
    return ('<span class="compact-mini-gauge" aria-hidden="true" title="全頭の近3走指数・共通尺度／0基準">'
            '<i class="mini-gauge-fill '+kind+'" style="left:'+f'{left:.3f}%'+ ';width:'+f'{width:.3f}%'
            +'"></i><i class="mini-gauge-zero" style="left:'+f'{zero:.3f}%'+'"></i></span>')


def recent_content_html(h, row, key, run, *, detailed=False):
    """Historical 3F, actual corner slots and a source-labelled short comment."""
    from .past_run_content_reference import comment, generated_comment
    from .past_clock_evidence import historical_jra
    if not any(r is run or r == run for r in _runs(h)):
        return ""
    f = row.get(key + "_finish")
    checked = _finish(f) is not None and _finish(f) == _finish(run.get("finish"))
    if not checked or row.get("withdrawn"):
        return ''
    note, source = comment(run,row.get(key + "_note"))
    generated = False
    if not note and h.get("mode") == "nar" and not historical_jra(run) and not run.get("mixed_newspaper_overseas") and not run.get("past_newspaper_comment_conflict"):
        note = generated_comment(run, f, row.get(key + "_margin"))
        generated = bool(note)
        source = "通過順位・着順・着差から自動生成した参考短評"
    c=clock(run)
    late,rank,field=c["past_late3f_seconds"],c["past_late3f_rank"],c["past_late3f_field"]
    late_text="上 "+(f"{late:.1f}" if late is not None else "－")
    color={1:"first",2:"second",3:"third"}.get(rank,"")
    rank_html=('<span class="compact-late-rank compact-late-'+color+'">'+plain(f"{rank}位")+'</span>') if rank is not None else ''
    late_html=('<span class="compact-mini-late" title="'+plain("実測上がり3F（秒）"+(f"・当時の全{field}頭中{rank}位" if rank is not None else "・順位未確認"))+'">'+plain(late_text)+(' '+rank_html if rank_html else '')+'</span>') if not detailed else ''
    first,corner=c["past_initial_position"],c["past_corner4"]
    position = (str(first)+"-"+str(corner)) if first is not None and corner is not None else ''
    # A literal comment describes the source start. Do not infer an outside trip,
    # blockage, or other observation from positions alone.
    note_html=('<span class="compact-past-comment'+(' generated-comment' if generated else '')+'" title="'+plain(source+'：'+note)+'">'+plain(note)+(' <small class="generated-comment-label">（自動短評）</small>' if generated and detailed else '')+'</span>') if note else ''
    from .past_corner_slots import observed as observed_slots
    slots = observed_slots(run)
    if slots is not None:
        position_html = ('<span class="compact-past-corners" title="1角・2角・3角・4角の記録（－は未記録）" aria-label="'+
            plain("1角〜4角 "+"/".join(str(n) if n is not None else "未記録" for n in slots))+'">'+
            "".join('<span class="compact-past-corner'+(' front-corner' if n is not None and n<=3 else '')+
                     '" title="'+str(i+1)+'角">'+plain(n if n is not None else '－')+'</span>' for i,n in enumerate(slots))+
            '</span>')
    else:
        position_html=('<span class="compact-past-position" title="実測序盤-4角（全4角の内訳は未確認）">'+plain(position)+'</span>') if position else ''
    if detailed:
        return '<div class="compact-run-content">'+late_html+position_html+note_html+'</div>'
    return '<small class="compact-run-content">'+late_html+position_html+note_html+'</small>'


def recent_class_font(h, run):
    """Current vs historical class/group color only; not a class signal."""
    from .class_index_context import display_past_class, display_current_class, display_relation, display_parse_class
    cutoff=day((h.get("race_context") or {}).get("race_date") or (h.get("race_context") or {}).get("date"))
    when=day(run.get("date"))
    if not cutoff or not when or when>=cutoff:
        return "unknown","クラス比較不能"
    past,current=display_past_class(run),display_current_class(h)
    # This separate class source is never used by ranking or class signals.
    from .class_font_reference import KEY
    if h.get("class_font_current_conflict"):
        return "unknown","クラス比較不能"
    source=h.get(KEY)
    if source:
        current=display_parse_class(source.get("venue"),source.get("label"))
    if not past or not current or past.get("flags") or current.get("flags"):
        return "unknown","クラス比較不能"
    # B3三/四/五 are the same B3 tier; do not paint group changes as
    # promotion/demotion. Restrict equality to same track and same age scope.
    if (past["kind"]==current["kind"]=="nar_general"
            and past["venue"]==current["venue"] and past["age"]==current["age"]
            and len(past["classes"])==len(current["classes"])==1
            and past["classes"]==current["classes"]):
        if current["venue"]=="笠松":
            # Kasamatsu A/B/C is the broad class, numbers are the
            # program groups: C4 is lower than C1. Never treat missing
            # numbers or an ambiguous range as equality. Branch labels
            # C1-1/C1-2 are the same group level but not ordered.
            from .annual_class_rules import rule_for
            pa,ca=(p["groups"][0][1] if len(p["groups"])==1 else () for p in (past,current))
            if (not rule_for("笠松",when) or not rule_for("笠松",cutoff)
                    or len(pa)!=1 or len(ca)!=1 or pa[0][1] or ca[0][1]):
                relation=None
            elif pa[0][0]!=ca[0][0]:
                relation="上位" if pa[0][0]<ca[0][0] else "下位"
            elif past.get("subdivision")!=current.get("subdivision"):
                relation=None
            else:
                relation="同級"
        else:
            relation="同級"
    else:
        relation=display_relation(past,current,past_date=when,current_date=cutoff)
    return {"上位":("higher","今回より上位クラス"),"同級":("same","今回と同級クラス"),
            "下位":("lower","今回より下位クラス")}.get(relation,("unknown","クラス比較不能"))


def recent_finish_strip(h,row,*,index_scale=None):
    """Display the three dated source slots (oldest -> latest), no guesses."""
    from .mixed_newspaper_display import presentation
    h,row=presentation(h,row)
    runs={r['label']:r for r in _runs(h)}
    current=(h.get('explorer_facts') or {}).get('current_condition') or {}
    target_distance=number(str(current.get('distance') or '').removesuffix('m'))
    from .past_finish_margin import margin_html
    maximum=recent_all_max(h,row)
    if index_scale is None:
        # Standalone card rendering uses its own confirmed values. Production
        # always supplies the common full-field scale via tables().
        index_scale=recent_mini_scale([dict(h,no=h.get('no',1))],{str(h.get('no',1)):row})
    parts=[]
    for key,label in _RECENT_SLOTS:
        r=runs.get(label)
        if r:
            finish=row.get(key+'_finish')
            position=_finish(r.get('finish'))
            # Reject inconsistent projected/source numeric finishes.
            f=position if position is not None and _finish(finish)==position else (
                finish if position is None and finish in ('中止','競走中止','失格','取消','除外','降着') and str(r.get('finish'))==finish else '—')
            cls=compact_class_label(row.get(key+'_class'))
            distance_label=recent_distance_label(r)
            distance=number(str(r.get('distance') or '').removesuffix('m'))
            distance_match=distance_label!='—' and target_distance is not None and target_distance>0 and distance==target_distance
            distance_html=('<small class="compact-sub compact-mini-distance'+(' compact-distance-match' if distance_match else '')+'"'
                           +(' title="今回と同じ距離（会場・芝ダートの一致とは別）"' if distance_match else '')+'>'
                           +plain(distance_label)+'</small>')
            index=number(row.get(key)) if not row.get('withdrawn') else None
            index_html=('<span class="compact-mini-index'+(' compact-mini-index-max' if index is not None and index==maximum else '')+'">'
                        +('<span class="compact-condition-star" title="今回と同会場・同距離・同じ芝ダート">★</span>' if condition_mark(h,r)=='★' else '')
                        +'<b>'+plain(f'{index:g}' if index is not None else '—')+'</b></span>')
            finish_label=f'{f}着' if isinstance(f,int) else f
            margin=(margin_html(row.get(key+'_margin'),finish_label) or '<span class="run-finish-margin" title="着差未取得">(—)</span>') if isinstance(f,int) else ''
            venue_class=(str(r.get('venue') or '—')+' '+cls)
            tier,tier_title=recent_class_font(h,r)
            tip=f"{label} {r.get('date')} {venue_class} {finish_label} {recent_distance_label(r)}"
            # A valid dated slot opens the exact same detail card as the
            # near-three tab, with no new lookup or inferred statistics.
            detail_row=dict(row)
            if f=='—':
                detail_row[key+'_finish']=None
                detail_row[key+'_margin']=None
            title=f"{h.get('name') or '馬'} ／ {label} {r.get('date')} {r.get('venue') or '—'}"
            parts.append('<div class="compact-mini-run"><button type="button" class="compact-mini-trigger"'
                         ' data-compact-past-run="'+plain(key)+'" data-compact-past-title="'+plain(title)+'"'
                         ' aria-haspopup="dialog" aria-label="'+plain(tip+' 詳細を開く')+'" title="'+plain(tip+' 詳細を開く')+'">'
                         +index_html+recent_mini_gauge(index,index_scale)+'<span class="compact-mini-result"><b>'+finish_rank_html(finish_label)+'</b>'+margin+'</span>'
                         +'<small class="compact-sub compact-mini-venue-class class-font-'+tier+'" title="'+plain(tier_title)+'">'+plain(venue_class)+'</small>'+distance_html+recent_content_html(h,detail_row,key,r)+'</button><template class="compact-past-template">'
                         +recent_box(h,detail_row,key,label)+'</template></div>')
        else:
            parts.append('<div class="compact-mini-run" title="'+plain(label+' 未取得')+'"><span class="compact-mini-index"><b>—</b></span>'
                         +recent_mini_gauge(None,index_scale)+'<span class="compact-mini-result"><b>—</b></span>'+sub(None)+'<small class="compact-sub compact-mini-distance">—</small></div>')
    return '<div class="compact-mini-runs">'+'<span class="compact-mini-arrow" aria-hidden="true">→</span>'.join(parts)+'</div>'


def finish_rank_html(value_):
    """Color confirmed first through third only; keep the source label."""
    match=re.fullmatch(r"([123])(?:着)?(?:/\d+頭)?",str(value_ or '').strip())
    if not match:
        return text(value_)
    kind={'1':'first','2':'second','3':'third'}[match[1]]
    return '<span class="compact-finish-rank compact-finish-'+kind+'">'+text(value_)+'</span>'


def recent_box(h,row,key,label):
    from .mixed_newspaper_display import presentation
    h,row=presentation(h,row)
    r=_recent(h).get(label,{})
    if not r or not day(r.get('date')):return n(None)
    observed=clock(r)
    late=observed['past_late3f_seconds'];rank=observed['past_late3f_rank'];field=observed['past_late3f_field']
    # Use exactly the verified, signed margin and class comparison already
    # exposed by the detailed table; do not infer missing results or tiers.
    from .past_finish_margin import margin_html
    finish=row.get(key+'_finish')
    cls=row.get(key+'_class')
    relation=row.get(key+'_relation') if cls else None
    kind={'上位':'higher','同級':'same','下位':'lower'}.get(relation,'unknown')
    comparison=('<span class="compact-class-relation class-relation-'+kind+'" title="今回クラスとの番組上の比較">'+plain(relation)+'</span>') if relation else ''
    finish_line='<small class="compact-sub compact-finish">'+finish_rank_html(finish)+margin_html(row.get(key+'_margin'),finish)+'</small>'
    class_line='<small class="compact-sub compact-class">'+text(cls)+(' '+comparison if comparison else '')+'</small>'
    late_label='上り '+(f'{late:g}' if late is not None else '—')
    late_rank=f' ({rank}/{field})' if rank is not None else ' (順位—)'
    late_color={1:'first',2:'second',3:'third'}.get(rank)
    late_line='<small class="compact-sub">'+plain(late_label)+(
        '<span class="compact-late-rank compact-late-'+late_color+'">'+plain(late_rank)+'</span>' if late_color else plain(late_rank))+'</small>'
    return ('<div class="compact-recent-box">'+n(row.get(key))+mark_html(h,r)
            +finish_line+class_line
            +sub(str(r.get('date',''))[-5:]+' '+str(r.get('venue') or '—'))
            +sub(str(r.get('surface') or '')+str(r.get('distance') or '—')+' '+str(observed['finish_time'] or '—'))
            +late_line
            +recent_content_html(h,row,key,r,detailed=True)+'</div>')

def history(h):
    from .mixed_newspaper_display import presentation
    h,_=presentation(h,{})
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

def body_weight_value(row,key,*,missing='当日未取得'):
    """One read-only color convention for the body tab and basic identity."""
    current=number(row.get(key));delta=number(row.get(key+'_change'))
    if current is None:
        return plain(missing)
    sign=(f'（{delta:+g}）' if delta is not None else
          '（'+str(row[key+'_change_label'])+'）' if row.get(key+'_change_label') else '')
    inside=(not row.get('withdrawn') and body_range_departure(
        row.get(key),row.get(key+'_min'),row.get(key+'_max'),row.get(key+'_paired_count'))==0)
    large=(not row.get('withdrawn') and delta is not None and abs(delta)>=10)
    warning=body_range_warning(row,key)
    actual=('<span class="compact-weight-kg'+(' compact-weight-good' if inside else ' compact-weight-outside compact-inline-warning' if warning else '')+'"'
            +(' title="確認済み連対時範囲内"' if inside else ' title="'+plain(warning)+'"' if warning else '')
            +'>'+plain(f'{current:g}kg')+'</span>')
    return actual+(' <span class="compact-weight-delta'+(' compact-weight-delta-large' if large else '')+'"'
                   +(' title="前走比 ±10kg以上"' if large else '')+'>'+plain(sign)+'</span>' if sign else '')


def basic_weight(row,key):
    rest,warning,title=rest_display(row)
    return ('<div class="compact-basic-weight"><span class="compact-current-weight">'+
            body_weight_value(row,key,missing='—')+'</span><small class="compact-weight-rest '+
            ('compact-warning' if warning else 'compact-sub')+'"'+
            (' title="'+plain(title)+'"' if title else '')+'>'+rest+'</small></div>')

def body_info(row,key,*,table=False):
    current=number(row.get(key));delta=number(row.get(key+'_change'))
    low,high=number(row.get(key+'_min')),number(row.get(key+'_max'))
    rng=f'{low:g}〜{high:g}kg' if low is not None and high is not None else '—'
    count=row.get(key+'_paired_count'); scope=row.get(key+'_paired_scope')
    sign=(f'（{delta:+g}）' if delta is not None else
          '（'+str(row[key+'_change_label'])+'）' if row.get(key+'_change_label') else '')
    warning=body_range_warning(row,key)
    status=row.get('body_range_status')
    if table:
        actual='<b class="compact-number">'+body_weight_value(row,key)+'</b>'
        # The provider's range and the confirmed recent finish count are
        # independent, particularly for NAR where the provider omits the sample count.
        sample=''
        if low is not None and high is not None and low<=high:
            if count==1:sample='（1走・参考）'
            elif count is not None and count>=2:sample=f'（{count}走）'
            elif count is None:sample='（件数不明・参考）' if low==high else '（2走以上）'
        recent_paired=row.get('recent_paired_count'); recent_total=row.get('recent_finish_count')
        recent=(f'{recent_paired}/{recent_total}' if type(recent_paired) is int and type(recent_total) is int
                and 0<=recent_paired<=recent_total<=3 and recent_total>0 else '—')
        concise_status=status if status not in ('連対時範囲内','連対実績1走・参考','連対時の参考値') else None
        return ('<div class="compact-body-info">'+actual+sub('連対時 '+rng+sample)+sub('近3走連対 '+recent)+
                ('<small class="compact-warning">'+plain(warning)+'</small>' if warning else sub(concise_status) if concise_status else '')+'</div>')
    return ('<div class="compact-body-info">'+n(f'{current:g}kg'+sign if current is not None else '当日未取得')
            +sub('連対時 '+rng)+(sub(str(scope or '参考')+('・'+str(count)+'走' if count is not None else '')) if scope or count is not None else '')
            +('<small class="compact-warning">'+plain(warning)+'</small>' if warning else sub(status))
            +'</div>')

def _training(h,row):
    grade = row.get('training')
    label = h.get('training_short') or grade
    grade_html = ('<b class="compact-training-grade compact-warning">'+text(label)+'</b>'
                  if grade=='D' and not row.get('withdrawn') else n(label))
    return grade_html+''.join(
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
    for r in reversed(runs):
        o=clock(r);rank=o['past_late3f_rank'];field=o['past_late3f_field']
        late=text(o['past_late3f_seconds'])+('（'+str(rank)+'/'+str(field)+'）' if rank is not None else '')
        vals=[str(r['date'])[-5:],r.get('venue'),str(r.get('surface') or '')+str(r.get('distance') or ''),
              o['past_going'],r.get('finish'),r.get('time_index'),o['finish_time'],None,
              str(o['past_initial_position'] or '—')+'/'+str(o['past_corner4'] or '—'),r.get('previous_body_weight')]
        rows.append('<tr>'+''.join('<td>'+(late if i==7 else finish_rank_html(x) if i==4 else text(x)+(mark_html(h,r) if i==5 else ''))+'</td>' for i,x in enumerate(vals))+'</tr>')
    return '<div class="compact-history-scroll"><table class="compact-history"><colgroup>'+''.join('<col style="width:'+str(w)+'px">' for w in (56,60,65,44,43,50,64,89,57,74))+'</colgroup><thead><tr>'+''.join('<th>'+x+'</th>' for x in ('日付','場','距離','馬場','着','指数','タイム','上り(順位)','序/4角','体重'))+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'

def display_race_pace(info, saved, sources=()):
    """Use the saved pace projection only, never infer pace from scores/styles."""
    if isinstance(saved,dict):
        pace=str(saved.get('pace_prediction') or '').strip().upper()
        if pace in ('S','M','H'):
            return pace
    keys=('netkeiba_pace','_netkeiba_pace','predicted_pace','pace_prediction','予測ペース','pace','provider_pace_market')
    known={str(source.get(key) or '').strip().upper() for source in [info or {},*sources]
           if isinstance(source,dict) for key in keys}
    known&={'S','M','H'}
    return next(iter(known)) if len(known)==1 else None


def race_banner(view,race_key=''):
    h=view[0] if view else {};ctx=h.get('race_context') or {}
    no=str(ctx.get('race_id') or (race_key if re.fullmatch(r'20\d{10}',str(race_key)) else ''))[-2:]
    race_no=(str(int(no))+'R') if no.isdigit() and int(no)>0 else str(ctx.get('race_number') or '')
    venue=ctx.get('racecourse') or ctx.get('venue');name=ctx.get('race_name')
    race_name=' '.join(str(x) for x in (venue,race_no,name) if x) or '出走馬比較'
    distance=ctx.get('distance_label')
    if not distance:
        raw_distance=str(ctx.get('distance') or '').removesuffix('m')
        distance= str(ctx.get('surface') or '')+raw_distance+'m' if raw_distance.isdigit() else '距離未取得'
    raw=str(ctx.get('race_data') or ctx.get('raw') or '')
    post=None
    for value_ in (ctx.get('post_time'),ctx.get('start_time'),ctx.get('発走時刻')):
        match=re.fullmatch(r'([01]?\d|2[0-3]):([0-5]\d)(?:\s*発走)?',str(value_ or '').strip())
        if match:
            post=f'{int(match[1]):02}:{match[2]}';break
    if not post:
        match=re.search(r'(?<!\d)([01]?\d|2[0-3]):([0-5]\d)\s*発走',raw)
        if match:post=f'{int(match[1]):02}:{match[2]}'
    from .past_clock_evidence import going
    track=going(ctx.get('going')) or going(ctx.get('馬場状態'))
    going_label='馬場状態'
    if not track:
        match=re.search(r'馬場(?:状態)?\s*[:：]?\s*(稍重|不良|良|稍|重|不)(?=\s|/|[）)]|$)',raw)
        if match:track=going(match[1])
    if not track:
        match=re.search(r'予報\s*[:：]?\s*(稍重|不良|良|稍|重|不)(?=\s|/|[）)]|$)',raw)
        if match:track=going(match[1]);going_label='馬場予報'
    pace=h.get('compact_banner_pace') or display_race_pace(ctx,None)
    pace_text={'H':'H（ハイ）','M':'M（ミドル）','S':'S（スロー）'}.get(pace,'未取得')
    def chip(label,val):return '<small><span>'+plain(label)+'</span><b>'+plain(val or '未取得')+'</b></small>'
    return ('<header class="compact-race-banner"><div class="compact-banner-title"><strong>'+plain(race_name)+
            '</strong><span class="compact-banner-distance">'+plain(distance)+'</span></div>'
            '<div class="compact-banner-meta">'+chip('開催日',ctx.get('race_date') or ctx.get('date'))
            +chip('発走',post)+chip(going_label,track)+chip('想定ペース',pace_text)+'</div></header>')


def detail(h,row,legacy='', *, streamlined=False, original_mark=None):
    from .race_explorer_ui import _earlier_condition_html,_lineup_cell
    from .nar_material_display import detail as qualitative_detail
    paired='jra_body_weight' if h.get('mode')=='jra' else 'nar_body_weight'
    previous=('<p class="compact-original-mark" title="'+plain(original_mark[1])+'">従来の自動印：'+plain(original_mark[0])+'（表示のみ✓）</p>'
              if streamlined and h.get('mode')=='nar' and original_mark and original_mark[0] in ('◎','○','▲','△') else '')
    return ('<div class="compact-detail-content"><div class="compact-detail-heading">'+number_badge(h)+'<strong>'+text(h.get('name'))+'</strong> '+text(row.get('age'))+'</div>'
            +'<p class="compact-detail-meta">'+text(row.get('jockey'))+'　斤量 '+text(row.get('weight'))+'kg　'+odds(row)+'</p>'
            +'<p><b>推定勝率 '+(f'{row["compact_win"]:.1f}%' if row.get('compact_win') is not None else '—')+'</b>　推定3着内率 '+(f'{row["compact_top3"]:.1f}%' if row.get('compact_top3') is not None else '—')+'</p>'
            +previous+('<h3>総合評価・確認根拠</h3>'+summary_evaluation_html(h,row)
              +'<p>'+plain(summary_evaluation(h,row)[2])+'</p>'
              +short_comment(h,row)+qualitative_detail(h,row) if streamlined else '')
            +'<h3>基本情報</h3><dl class="compact-dl">'+''.join('<dt>'+plain(k)+'</dt><dd>'+text(v)+'</dd>' for k,v in (
                ('性齢',row.get('age')),('今回クラス',row.get('current_class_label')),('前走',row.get('run_latest_finish')),('間隔',row.get('rest_label')),('斤量',row.get('weight_label')),('騎手変更',row.get('jockey_change')),('純能力',row.get('ability')),('想定4角',row.get('corner')),('脚質',row.get('style'))))+'</dl>'
            +body_info(row,paired)+''.join('<small class="compact-warning">'+plain(x)+'</small>' for x in comparison_warnings(row) if x!=body_range_warning(row,paired) and x!='調教D')
            +('<h3>★同条件最高指数（近3走）</h3>'+recent_star_with_class(h,row) if streamlined else '')
            +'<h3>近走実績（最大5走・取得済み）</h3>'+_history_table(h)+'<h3>条件別実績</h3>'+condition_detail(h,row)+'<div class="compact-condition-note">'+_lineup_cell(h,row,'exact_condition_status')+_earlier_condition_html(h)+'</div>'
            +('<h3>調教・厩舎</h3>'+_training(h,row)+_stable(h)+'<details><summary>保存調教原文</summary>'+text(h.get('training_full'))+'</details>' if h.get('mode')=='jra' else '')
            +'<details><summary>詳細資料・既存研究の根拠</summary><div data-compact-existing-detail>'+legacy+'</div></details></div>')

def compact_prior_class(row):
    """Arrange the existing confirmed prior-class context into aligned rows."""
    raw=row.get('prior_class_context')
    if not raw:
        return sub('未取得')
    parts=[]
    for part in str(raw).split('／'):
        match=re.fullmatch(r'(前走|2走前|3走前)\s+(.+?)\s+([1-9]\d*着(?:/[1-9]\d*頭)?)',part.strip())
        if not match:
            parts.append('<div class="compact-prior-note">'+plain(part)+'</div>')
            continue
        tag,context,finish=match.groups()
        top=finish.split('着',1)[0] in ('1','2','3')
        parts.append('<div class="compact-prior-row"><span>'+plain(tag)+'</span><b>'+plain(context)+
                     '</b><strong class="compact-prior-finish'+(' compact-prior-top' if top else '')+'">'+finish_rank_html(finish)+'</strong></div>')
    return '<div class="compact-prior-classes">'+''.join(parts)+'</div>'


def short_comment_labels(h,row):
    """Two compact, factual positive items. No prediction/score calculation."""
    if row.get('withdrawn'):
        return []
    result=[]
    ctx=h.get('race_context') or {}
    target=day(ctx.get('race_date') or ctx.get('date'))
    # Reuse conflict-checked and date-gated class evidence from the detail table.
    candidates=[]
    for run in row.get('recent_class_results') or ():
        if not isinstance(run,dict):
            continue
        date_=day(run.get('date')); finish=run.get('finish')
        if (target and date_ and date_<target and run.get('class_label')
                and run.get('relation') in ('同級','上位')
                and type(finish) is int and 1<=finish<=3):
            candidates.append((finish,0 if run['relation']=='上位' else 1,-date_.toordinal(),run))
    if candidates:
        r=min(candidates,key=lambda c:c[:3])[3]
        result.append(('class',f"{r['relation']}{r['finish']}着",
                       f"{r['date']} {r.get('venue') or ''} {r['class_label']} {r['finish']}着・今回クラスとの確認済み比較"))
    # The existing verified same-condition label already accounts for
    # conflicting career totals and the same venue/surface/distance.
    if row.get('exact_condition_label')=='同場同距離好走あり':
        note=str(row.get('exact_condition_note') or '')
        finish=re.search(r'同条件([123])着',note)
        totals=re.search(r'3着内([1-9]\d*)/(\d+)回',note)
        msg=('★同条件'+finish[1]+'着' if finish else
             f'★同条件3着以内{100*int(totals[1])/int(totals[2]):.0f}%' if totals and int(totals[1])<=int(totals[2]) else '★同条件好走')
        result.append(('condition',msg,note or '同会場・同距離・同じ芝ダートで確認済みの好走'))
    if len(result)>=2:
        return result[:2]
    # The current matched jockey's existing audit controls the tag; thresholds
    # and eligible sample size are the already-established JRA/NAR rules.
    from .jockey_positive import identity as jockey_identity_key, JOCKEY_POSITIVE_RULES
    from .running_evidence import _upgrade
    def mapping(value):return value if isinstance(value,dict) else {}
    audit=mapping(mapping(mapping(h.get('candidate_evidence')).get('audit')).get('jockey'))
    rule=JOCKEY_POSITIVE_RULES.get(h.get('mode'))
    rate=number(row.get('jockey_place_rate'));sample=number(row.get('jockey_sample_size'))
    jockey=jockey_identity_key(row.get('jockey'))
    if rule and jockey and jockey==jockey_identity_key(audit.get('current_jockey_name')):
        upgrade=_upgrade(h)
        if upgrade is not None:
            result.append(('jockey',f'騎手強化 +{upgrade:g}pt','同条件の確認済み乗替実績（既存判定）'))
        elif (audit.get('absolute') is True and rate is not None and sample is not None
              and sample>=rule['min_runs'] and rule['absolute_place_rate']<=rate<=100):
            result.append(('jockey',f'騎手複勝{rate:g}%',f'既存騎手評価：複勝率{rate:g}%（{sample:g}走）'))
    if len(result)>=2:
        return result[:2]
    # Reuse the existing mode-specific running-strength thresholds and
    # confirmed sample counts. A single unconfirmed run cannot earn a tag.
    from .running_evidence import summarize, strong_running
    running=summarize(h)
    late,n=running['late_count'],running['late_n']
    front,p=running['front3'],running['pos_n']
    if n and strong_running(h.get('mode'),late,0):
        result.append(('running',f'末脚 {late}/{n}',f'確認済み近3走：上がり3位以内{late}/{n}走'))
    elif p and strong_running(h.get('mode'),0,front):
        result.append(('running',f'先行粘り {front}/{p}',f'確認済み近3走：序盤・終盤3番手以内から3着以内{front}/{p}走'))
    return result[:2]


def short_comment(h,row):
    labels=short_comment_labels(h,row)
    if not labels:
        return sub('—')
    return '<div class="compact-short-comments">'+''.join(
        '<span class="compact-comment compact-comment-'+kind+'" title="'+plain(note)+'">'+plain(label.strip())+'</span>'
        for kind,label,note in labels)+'</div>'


def _summary_evaluation_base(h,row):
    """Single factual, reference-only summary, never a form/finish forecast.

    Candidate conditions were retrospectively reviewed on 157 JRA and
    184 NAR complete races. Positive tiers are not calibrated probabilities.
    """
    if row.get('withdrawn'):
        return ('取消・除外','neutral','出走対象外です。')
    runs=_runs(h)
    finishes=[_finish(r.get('finish')) for r in runs]
    known=[f for f in finishes if f is not None]
    top3=sum(f<=3 for f in known)
    rank=number(row.get('compact_summary_pure_rank'))
    mode=h.get('mode')
    pure3=rank is not None and 1<=rank<=3
    pure5=rank is not None and 1<=rank<=5
    rest=number(row.get('rest_days'))
    training=row.get('training')
    raw_grade=re.match(r'^([ABCD])(?:\s|[|｜]|$)',str(h.get('training_short') or ''))
    verified_grade=bool(raw_grade and raw_grade[1]==training)
    if mode=='jra' and verified_grade and training=='D':
        return ('調教評価D','caution','保存新聞の明示調教評価D。')
    if rest is not None and rest>=180:
        return ('長期休養明け','caution',f'確認済みレース間隔 {rest:g}日。')
    if len(known)==3 and top3==0 and sum(f>=10 for f in known)>=2:
        return ('近走ひと息','caution','近3走の着順確認：3着以内なし、10着以下2走以上。')
    if mode=='jra' and any('障' in str((h.get('race_context') or {}).get(k) or '')
                            for k in ('surface','race_name','race_data','distance_label')):
        return ('障害戦','neutral','障害競走は平地の条件別研究から除外しています。')
    if pure3 and top3>=2:
        return ('地力・近走堅実','strong',f'全頭純能力{rank:g}位、近3走3着以内 {top3}/{len(known)}走確認。')
    same=[r for r in runs if condition_mark(h,r)=='★' and (_finish(r.get('finish')) or 999)<=3]
    if mode=='nar' and pure5 and len(same)>=2:
        return ('同条件に実績','normal',f'全頭純能力{rank:g}位、近3走の同場同距離・同芝ダートで3着以内{len(same)}走確認。')
    late=number(row.get('running_late_count'))
    observed=number(row.get('running_late_n'))
    if mode=='nar' and pure5 and late is not None and observed is not None and late.is_integer() and observed.is_integer() and 2<=late<=observed<=3:
        return ('末脚安定','normal',f'全頭純能力{rank:g}位、確認済み上がり3位以内 {late:g}/{observed:g}走。')
    if pure3 and (mode=='nar' or (mode=='jra' and verified_grade and training in ('A','B'))):
        return ('地力上位','normal',f'全頭純能力{rank:g}位。'+(' 保存新聞の明示調教'+training+'。' if mode=='jra' else ''))
    if top3>=2:
        return ('近走堅実','normal',f'近3走3着以内 {top3}/{len(known)}走確認。')
    # A grey evaluation can still carry a verified descriptive detail.
    # These fallbacks never change the evidence category, auto-marks, or score.
    # Prefer an existing audited class/condition fact; otherwise a confirmed
    # previous finish, jockey/running observation, or explicit condition change.
    previous=next((r for r in runs if r.get('label')=='前走'),None)
    factual=short_comment_labels(h,row)
    for kind,label,note in factual:
        if kind=='class':
            return (label.strip(),'neutral',note+'。参考事実のみ。')
        if kind=='condition':
            return ('同条件好走','neutral',note+'。参考事実のみ。')
    if previous:
        last=_finish(previous.get('finish'))
        if last is not None and last<=3:
            return (f'前走{last}着','neutral',f"{previous['date']} {previous.get('venue') or '—'}で{last}着確認。参考事実のみ。")
    for kind,label,note in factual:
        if kind=='jockey':
            return ('騎手強化' if '強化' in label else '騎手実績あり','neutral',note+'。参考事実のみ。')
        if kind=='running':
            return (label.strip(),'neutral',note+'。参考事実のみ。')
    if previous:
        current=(h.get('explorer_facts') or {}).get('current_condition') or {}
        if condition_mark(h,previous)=='★':
            return ('同条件経験','neutral','前走の同場・同距離・同芝ダート出走を確認。好走の保証ではありません。')
        surfaces={'ダ':'ダ','ダート':'ダ','芝':'芝'}
        cur_surface=surfaces.get(current.get('surface'))
        past_surface=surfaces.get(previous.get('surface'))
        distance=number(str(current.get('distance') or '').removesuffix('m'))
        prior_distance=number(str(previous.get('distance') or '').removesuffix('m'))
        if cur_surface and cur_surface==past_surface and distance and prior_distance and distance!=prior_distance:
            return ('距離延長' if distance>prior_distance else '距離短縮','neutral',
                    f'同じ馬場種別で前走{prior_distance:g}m → 今回{distance:g}m。適性の優劣は判定しません。')
    return ('材料不足','neutral','強調条件未達または材料未取得。能力が低いとは限りません。')


def summary_jockey_material(h,row):
    from .jockey_positive import identity
    from .running_evidence import _upgrade
    p=h.get('explorer_facts') or {}
    j=((h.get('candidate_evidence') or {}).get('audit') or {}).get('jockey') or {}
    if row.get('withdrawn') or h.get('mode') not in ('jra','nar'):
        return None
    now,prev=identity(p.get('current_jockey')),identity(p.get('previous_jockey'))
    if not(now and prev and now!=prev and p.get('jockey_status')=='乗替'
           and j.get('jockey_change_status')=='乗替'
           and now==identity(row.get('jockey'))==identity(j.get('current_jockey_name'))
           and prev==identity(row.get('previous_jockey'))==identity(j.get('previous_jockey_name'))
           and row.get('jockey_stat_condition') and row['jockey_stat_condition']==j.get('jockey_stat_condition')):
        return None
    delta=_upgrade(h)
    rate=number(row.get('jockey_place_rate'));count=number(row.get('jockey_sample_size'))
    if rate is None or count is None or not count.is_integer() or count<20 or not 0<=rate<=100:
        return None
    if rate!=number(j.get('current_jockey_place_rate')) or count!=number(j.get('current_jockey_sample_size')):
        return None
    if delta is not None:
        note=f"同条件の複勝率：{p['previous_jockey']} {rate-delta:g}% → {p['current_jockey']} {rate:g}%（両者20走以上、確認済み差 +{delta:g}pt、加点なし）。"
        return (f'騎手強化 +{delta:g}pt',note)
    # Different rider with strong current stats, but no proven improvement.
    from .jockey_positive import JOCKEY_POSITIVE_RULES
    if j.get('absolute') is True and rate>=JOCKEY_POSITIVE_RULES[h['mode']]['absolute_place_rate']:
        return ('乗替・騎手実績',f'{p["previous_jockey"]} → {p["current_jockey"]}、今回騎手の同条件複勝率{rate:g}%（{count:g}走）。前騎手との差は未確認または強化条件未達。')
    return None


def _jra_summary_context(h,row):
    """Central flat racing: describe evidence independently from cautions.

    All conditions are existing read-only facts or the complete-field summary
    projection. A positive label is not a prediction of improvement or fitness.
    """
    known=[f for r in _runs(h) if (f:=_finish(r.get('finish'))) is not None]
    top3=sum(f<=3 for f in known)
    pure=number(row.get('compact_summary_pure_rank'))
    pure3=pure is not None and 1<=pure<=3
    rank=row.get('compact_summary_ai_rank')
    ai5=h.get('dashboard_marks_ready') is True and type(rank) is int and 1<=rank<=5
    raw=re.match(r'^([ABCD])(?:\s|[|｜]|$)',str(h.get('training_short') or ''))
    grade=raw[1] if raw and raw[1]==row.get('training') else None
    rest=number(row.get('rest_days'))
    cautions=[]
    if rest is not None and rest>=180:
        cautions.append(('長期休養明け',f'{rest:g}日ぶり',f'確認済みレース間隔 {rest:g}日。'))
    if grade=='D':
        cautions.append(('調教評価D','調教D','保存新聞の明示調教評価D。'))
    if len(known)==3 and top3==0 and sum(f>=10 for f in known)>=2:
        cautions.append(('近走ひと息','近走ひと息','近3走の着順確認：3着以内なし、10着以下2走以上。'))
    facts=short_comment_labels(h,row)
    cls=next((f for f in facts if f[0]=='class'),None)
    condition=next((f for f in facts if f[0]=='condition'),None)
    aptitude=row.get('compact_summary_aptitude') or []
    fit_reason='・'.join(f'{label}{rank}位' for label,rank in aptitude)
    # Strength requires the previously researched combination; the remaining
    # positives are concrete, non-ranked reference materials.
    if pure3 and top3>=2:
        primary=('地力・近走堅実','strong',f'全頭純能力{pure:g}位、近3走3着以内 {top3}/{len(known)}走確認。')
    elif aptitude:
        primary=('適性上位','normal',f'既存適性指数：{fit_reason}（各項目5頭以上の比較）。')
    elif cls:
        primary=('同級以上好走','normal',cls[2]+'。')
    elif pure3 and grade in ('A','B'):
        primary=('地力・調教評価','normal',f'全頭純能力{pure:g}位、保存新聞の明示調教{grade}。')
    elif top3>=2:
        primary=('近走堅実','normal',f'近3走3着以内 {top3}/{len(known)}走確認。')
    elif condition:
        primary=('同条件好走','normal',condition[2]+'。')
    elif ai5:
        strong=rank<=3 and pure3
        primary=('AI上位・地力' if strong else 'AI上位','strong' if strong else 'normal',
                 f'確認済み現行AI全頭{rank}位。'+(f'全頭純能力{pure:g}位。' if strong else ''))
    elif grade in ('A','B'):
        primary=(f'調教評価{grade}','normal',f'保存新聞の明示調教評価{grade}。')
    elif cautions:
        first,*cautions=cautions
        primary=(first[0],'caution',first[2])
    else:
        return (*_summary_evaluation_base(h,row),None)
    label,kind,reason=primary
    secondary=None
    if cautions:
        secondary=('／'.join(x[1] for x in cautions),'caution',' '.join(x[2] for x in cautions))
        reason+=' '+secondary[2]
    elif kind in ('strong','normal'):
        # One concise factual sublabel where it adds information.
        if cls and label!='同級以上好走':
            secondary=(cls[1],'neutral',cls[2])
        elif condition and label!='同条件好走':
            secondary=('同条件好走','neutral',condition[2])
        elif grade in ('A','B') and '調教' not in label:
            secondary=(f'調教{grade}','neutral',f'保存新聞の明示調教評価{grade}。')
        if secondary:
            reason+=' '+secondary[2]
    return label,kind,reason+' 参考材料であり、調子や着順の予測ではありません。',secondary


def summary_display_context(h,row):
    if (h.get('mode')=='jra' and not row.get('withdrawn')
        and not any('障' in str((h.get('race_context') or {}).get(k) or '')
                    for k in ('surface','race_name','race_data','distance_label'))):
        return _jra_summary_context(h,row)
    # Keep the prior evidence judgement intact. The combined UI can explain
    # why the already-selected model still prefers a horse with poor finishes.
    label,kind,reason=_summary_evaluation_base(h,row)
    secondary=None
    rank=row.get('compact_summary_ai_rank')
    pure=number(row.get('compact_summary_pure_rank'))
    if (h.get('dashboard_marks_ready') is True and type(rank) is int and 1<=rank<=5
        and h.get('mode') in ('nar','jra') and not row.get('withdrawn')
        and not (h.get('mode')=='jra' and any('障' in str((h.get('race_context') or {}).get(k) or '')
                 for k in ('surface','race_name','race_data','distance_label')))
        and (kind=='neutral' or (kind=='caution' and label=='近走ひと息'))):
        # Severe rest/training cautions remain the main down arrow. A recent
        # form caution is still visible, rather than being overwritten.
        secondary=(label,kind,reason)
        strong=rank<=3 and pure is not None and 1<=pure<=3
        label='AI上位・地力' if strong else 'AI上位'
        kind='strong' if strong else 'normal'
        rank_reason=f'確認済み現行AI全頭{rank}位'
        if strong:
            rank_reason+=f'、全頭純能力{pure:g}位'
        reason=rank_reason+'。AI順位は参考評価であり、着順や調子の予測ではありません。 '+secondary[2]
    return label,kind,reason,secondary


def summary_evaluation(h,row):
    label,kind,reason,_=summary_display_context(h,row)
    material=summary_jockey_material(h,row)
    if material:
        reason+=' '+material[1]
    return label,kind,reason


def nar_mark_material(h,row,mark):
    """Factual, mark-specific context from the 3,087-race retrospective.

    No new grade, promotion, probability, or claim of a uniform venue effect.
    Missing data and nonmatching conditions produce no label.
    """
    if (h.get('mode')!='nar' or row.get('withdrawn')
            or h.get('dashboard_marks_ready') is not True
            or type(row.get('compact_summary_ai_rank')) is not int):
        return None
    ranks=row.get('compact_nar_material_ranks') or {}
    distance,course,avg=(ranks.get(k) for k in ('distance','course','average'))
    def top(rank):
        return type(rank) is int and 1<=rank<=3
    fit=top(distance) or top(course)
    runs=_runs(h)
    known=[f for r in runs if (f:=_finish(r.get('finish'))) is not None]
    podium=sum(f<=3 for f in known)
    if mark=='◎' and top(distance) and top(course):
        rate=number(row.get('jockey_place_rate'))
        count=number(row.get('jockey_sample_size'))
        if (rate is not None and 35<=rate<=100 and count is not None
                and count.is_integer() and count>=20 and row.get('jockey_stat_condition')):
            return ('適性＋騎手実績',f'距離{distance}位・コース{course}位、今回騎手の{row["jockey_stat_condition"]}複勝率{rate:g}%（{count:g}走）。会場別の差があり、一律の信頼度上昇ではありません。')
    elif mark=='○':
        same=[r for r in runs if condition_mark(h,r)=='★' and (_finish(r.get('finish')) or 999)<=3]
        if same:
            return ('同条件3着内',f'近3走の同会場・同距離・同芝ダートで3着以内{len(same)}走確認。')
    elif mark=='▲' and fit and podium>=2:
        fit_labels='・'.join(f'{label}{rank}位' for label,rank in [('距離',distance),('コース',course)] if top(rank))
        return ('適性＋近走堅実',f'{fit_labels}、近3走3着以内{podium}/{len(known)}走確認。')
    elif mark=='△':
        label,kind,note,_=summary_display_context(h,row)
        if kind=='strong':
            # The primary label already states the actual evidence. This is
            # an explanatory annotation rather than a second identical grade.
            return ('強い根拠あり',note)
    elif mark=='☆' and top(avg):
        return ('近3走平均上位',f'通常の近3走平均指数{avg}位（5頭以上比較、2走参考平均を除外）。')
    elif mark=='' and podium>=2:
        return ('近3走堅実',f'近3走3着以内{podium}/{len(known)}走確認。無印のままの参考事実です。')
    return None


def _nar_material_html(h,row,marks):
    if marks is None or str(h['no']) not in marks:
        return ''
    mark,_,dynamic=marks[str(h['no'])]
    # A dynamic pickup star is assigned only by the existing browser logic.
    # Pre-render the two descriptive facts; syncLeaders only switches their
    # visibility. No additional candidate classification is introduced.
    variants=[(mark,None)] if not dynamic else [('', 'none'),('☆','star')]
    out=[]
    for glyph,variant in variants:
        material=nar_mark_material(h,row,glyph)
        if material:
            label,note=material
            attrs=(' data-nar-material-no="'+plain(h['no'])+'" data-nar-material-variant="'+variant+'"' if variant else '')
            out.append('<small class="compact-summary-material"'+attrs+(' hidden' if variant=='star' else '')
                       +' title="'+plain(note+' 事後研究による参考材料・印や評価順の変更なし。')+'">'+plain(label)+'</small>')
    return ''.join(out)


def market_summary_material(h,row):
    """Read-only agreement of existing AI1 and the shown market observation.

    Retrospective evidence only; not a score, calibrated probability, forecast,
    or confirmation of a pre-start observation. Existing warnings remain.
    """
    rank=row.get('compact_market_reference_rank')
    if (h.get('dashboard_marks_ready') is not True or row.get('withdrawn')
            or row.get('compact_summary_ai_rank')!=1 or type(rank) is not int
            or rank<1 or h.get('mode') not in ('nar','jra')
            or (h.get('mode')=='jra' and any('障' in str((h.get('race_context') or {}).get(k) or '')
                  for k in ('surface','race_name','race_data','distance_label')))):
        return None
    odds=number(row.get('odds'))
    if odds is None or odds<1:
        return None
    if rank!=1:
        label='AI・人気不一致'
        note=f'現行AI1位、表示単勝オッズ{odds:g}倍（全頭比較で{rank}位）。不一致だけで評価を下げません。'
    else:
        label='AI・人気一致'
        note=f'現行AI1位、全頭の表示単勝オッズで単独最小{odds:g}倍。'
        if h.get('mode')=='nar':
            ranks=row.get('compact_nar_material_ranks') or {}
            top=lambda k:type(ranks.get(k)) is int and 1<=ranks[k]<=3
            fit=[f'{label}{ranks[key]}位' for key,label in [('distance','距離'),('course','コース')] if top(key)]
            if fit and top('average'):
                label='人気一致＋適性平均'
                note+=' '+ '・'.join(fit)+f'、通常近3走平均指数{ranks["average"]}位（各5頭以上、2走参考平均除外）。'
        else:
            pure=number(row.get('compact_summary_pure_rank'))
            known=[f for r in _runs(h) if (f:=_finish(r.get('finish'))) is not None]
            podium=sum(f<=3 for f in known)
            if pure is not None and 1<=pure<=3 and podium>=2:
                label='人気一致＋地力近走'
                note+=f' 純能力{pure:g}位、近3走3着以内{podium}/{len(known)}走確認。'
    observed=str(row.get('odds_time') or '')
    time_unknown=not observed or observed in ('時刻不明','未取得','—','-','不明')
    shown=label+('（時刻不明）' if time_unknown else '（参考）')
    note+=' '+str(row.get('odds_label') or '表示中の単勝オッズ（時刻・発走前確認は保証しません）')+'。'
    if not time_unknown:note+=' 観測表示：'+observed+'。'
    note+=' 過去研究による参考事実のみ。確率・印・順位・矢印の変更なし。'
    return shown,note


def layer_summary_material(h, row):
    """Neutral reference for current AI1 versus an existing 3-layer ranking.

    This records agreement, not evidence of higher win/place probability.
    No mark, arrow, selection, or scoring decision depends on this label.
    """
    ref = row.get('compact_layer_reference')
    if (not isinstance(ref, dict) or h.get('dashboard_marks_ready') is not True
            or row.get('withdrawn') or row.get('compact_summary_ai_rank') != 1
            or h.get('mode') not in ('nar', 'jra')
            or (h.get('mode') == 'jra' and any(
                '障' in str((h.get('race_context') or {}).get(k) or '')
                for k in ('surface', 'race_name', 'race_data', 'distance_label')))):
        return None
    first, rank, kind = ref.get('first'), ref.get('rank'), ref.get('kind')
    if (not isinstance(first, str) or not first.isdigit() or int(first) < 1
            or type(rank) is not int or rank < 1
            or kind not in ('new_reference', 'replay')
            or ((first == str(h['no'])) != (rank == 1))):
        return None
    agreement = rank == 1
    label = '3層AIも1位' if agreement else f'3層AI1位：{first}番'
    # A replay is not a pre-start saved prediction. Keep that qualification
    # visible rather than implying it was independently frozen beforehand.
    suffix = '（再計算）' if kind == 'replay' else ''
    note = (f'現行AI1位は{h["no"]}番。3層AI1位は{first}番（この馬は3層{rank}位）。'
            + (' 3層AIは保存された元データからの再計算です。' if kind=='replay'
               else ' 3層AIは生成時の保存順位です。')
            + ' 一致・不一致は比較の参考のみ。予想精度・複勝率・収益を保証せず、印・順位・矢印は変更しません。')
    return label+suffix, note


def summary_evaluation_html(h,row, *, marks=None):
    label,kind,reason,secondary=summary_display_context(h,row)
    arrow={'strong':'↑','normal':'↗','neutral':'→','caution':'↓'}[kind]
    material=summary_jockey_material(h,row)
    if material:
        reason+=' '+material[1]
    badge=('<small class="compact-summary-jockey" title="'+plain(material[1])+'">'+plain(material[0])+'</small>'
           if material else '')
    context=('<small class="compact-summary-context context-'+secondary[1]+'" title="'+plain(secondary[2])+'">'
             +plain(secondary[0]+(' ↓' if secondary[1]=='caution' else ''))+'</small>' if secondary else '')
    layer=layer_summary_material(h,row)
    layer_html=('<small class="compact-summary-layer" title="'+plain(layer[1])+'">'+plain(layer[0])+'</small>'
                if layer else '')
    market=market_summary_material(h,row)
    market_html=('<small class="compact-summary-market" title="'+plain(market[1])+'">'+plain(market[0])+'</small>'
                 if market else '')
    from .recent_material_display import material as recent_material
    recent=recent_material(h,row)
    if recent:
        reason+=' '+recent[1]
    recent_html=('<small class="compact-summary-recent-material" title="'+plain(recent[1])+'">'+plain(recent[0])+'</small>' if recent else '')
    from .nar_material_display import badge as qualitative_badge
    return ('<div class="compact-game-comment game-'+kind+'" title="'+plain(reason)+'"'
            ' aria-label="'+plain(label+'。'+reason)+'"><span class="compact-game-copy"><b>'+plain(label)+'</b>'+context+badge+_nar_material_html(h,row,marks)+market_html+layer_html+recent_html+qualitative_badge(h,row)+'</span>'
            '<span class="compact-game-arrow" aria-hidden="true">'+arrow+'</span></div>')


def basic_reading_note(jra, *, marked=False):
    """Original Basic guidance, available on demand in the reading guide."""
    if not marked:
        return '近3走の会場・クラス文字色：今回より下位 橙／同級 黒／上位 青／比較不能 灰（笠松は確認済みの組番号を比較、C1-1等の枝番差は比較不能。その他の同じ級の組違いは同級）。指数ゲージ色：項目別順位1〜3位 赤、4〜6位 橙、7〜9位 青、その他 灰。推定勝率・3着内率は現行の未校正参考値。短評は確認済み注目材料（最大2件）で、純能力への加点・順位変更なし。騎手欄の替は前走騎手、複勝は今回騎手の確認済み条件別複勝率。中央の調教はDのみ赤字。休み明けは間隔、斤量増は斤量、連対範囲外は馬体重を赤字表示。'
    return ('指数ゲージ色：1〜3位 赤、4〜6位 橙、7〜9位 青、その他 灰。適性・能力指数は既存の距離・コース・近3走平均（距離／コースの上位3位を表示）。平均の「2走」は確認済み2走の参考平均（灰色・通常平均の順位対象外）。馬名下の同条件3着内率は確認済み通算出走数、昇降級相当は前走との番組上の級比較（組変更のみ・未確認は非表示）。同場同距離指数・純能力は詳細に保持。近3走は左が3走前、右が前走（指数、着順・秒差、会場＋クラス、芝ダート距離）。会場・クラス文字色は今回より下位 橙／同級 黒／上位 青／比較不能 灰（笠松は確認済みの組番号を比較、C1-1等の枝番差は比較不能。その他の同じ級の組違いは同級）。ミニゲージは全頭近3走の共通尺度（0基準、青は正・橙は負）。最高指数は太字、★は今回と同会場・同距離・同じ芝ダート、青緑は距離一致。未取得は—、各走クリックで詳細。地方の中央・海外過去走は保存新聞で照合できた事実のみ補完（指数・上がり・原文が元資料にない場合は未取得）。各走の上は実測上がり3F（秒）、順位は確認済みの場合のみ表示。短評は保存新聞の明示情報を優先。地方の自動短評（各走クリックで出典を表示）は通過順位・着順・秒差に基づく参考表示（映像や公式コメントではありません）。4枠は1〜4角の明示記録、未記録は－。4角全体が不明なら確認済み序盤／4角のみ。総合評価 ↑ 強い根拠・AIと地力上位の一致 ／ ↗ 注目材料・AI上位 ／ → 参考事実・材料不足 ／ ↓ 注意。AI上位でも近走不振は下段に併記。'+('中央平地では好材料と長期休養・調教D等の注意を別段に併記。' if jra else '地方の長期休養は注意優先。印別の補足は確認済み事実（過去3,087Rの事後研究）、会場差あり。印・順位・矢印は変更しません。')+' AI・人気一致は全頭の単勝オッズが揃い単独最小のときだけ、AI1位に表示。地方は適性・通常平均上位、中央は地力・近走堅実も確認時に併記。時刻不明は明示し、印・順位・矢印に影響しません。3層AIとの比較は両方の全頭順位が確認できたAI1位の参考のみ（再計算は明記）。一致・不一致で加点しません。騎手強化は同条件複勝率差15pt以上・両20走以上確認時のみ。調子の変動や着順予測ではありません。根拠・推定勝率・3着内率は馬別詳細（未校正参考値）。騎手欄の替は前走騎手、複勝は今回騎手の確認済み条件別複勝率。中央の調教はDのみ赤字。休み明け・斤量増・連対範囲外の警告は従来通り。'
        +(' 注目✓の意味は「注目✓の見方・使い方」へ。' if jra else ' 地方の✓は従来の◎・○・▲・△の表示統一（序列なし）、☆は参考注目馬。詳細は「注目✓・☆の見方・使い方」へ。'))


def tables(view,cells, table_only=False, *, marks=None):
    from .race_explorer_ui import _lineup_cell, running_style_squares
    from .race_explorer_cards import _condition_review
    jra=bool(view and view[0].get('mode')=='jra'); bodykey='jra_body_weight' if jra else 'nar_body_weight'
    nar_check=bool(view and all(h.get('mode')=='nar' for h in view))
    def metric(r,key):
        v=number(r.get(key))
        if v is None or r.get('withdrawn'):return n(None)
        ready=[number(x.get(key)) for x in cells.values() if not x.get('withdrawn')]
        ready=[x for x in ready if x is not None];low=min([0,*ready]);high=max([0,*ready])
        width=50 if high==low or max(ready)==min(ready) else 100*(v-low)/(high-low)
        rank=r.get(key+'_rank')
        # Recent mean and maximum do not have stored ranks. Rank only their
        # existing, finite, full-field values for display; ties share a rank.
        if key in ('average','maximum','compact_recent_all_max'):
            rank=1+sum(x>v for x in ready)
        color=gauge_color(rank)
        return bar(f'{v:.1f}',width,'ability '+color,'既存指数の同一レース内比較（確率ではありません）')
    def ability(h,r):return metric(r,'ability')
    def indices(h,r):
        return '<div class="compact-index-group">'+''.join('<div class="compact-index-line"><span>'+label+'</span>'+metric(r,k)+'</div>'
                 for k,label in (('distance','距離'),('course','コース'),('star','同場同距離')) )+'</div>'
    def basic_indices(h,r):
        reference=reference_two_run_average(h,r)
        def index_label(k,label):
            rank=number(r.get(k+'_rank'))
            badge=''
            if (k in ('distance','course') and not r.get('withdrawn') and number(r.get(k)) is not None
                    and rank in (1,2,3)):
                badge='<small class="compact-index-rank rank-'+str(int(rank))+'" title="既存の項目別全頭順位">'+str(int(rank))+'位</small>'
            if k=='average' and reference is not None:
                badge='<small class="compact-two-run-tag" title="近3走内の確認済み2走の参考平均・順位対象外">2走</small>'
            return '<span class="compact-index-label">'+label+badge+'</span>'
        def basic_metric(k):
            if k!='average' or reference is None:
                return metric(r,k)
            # Reference uses the existing mean scale, never changes the
            # comparison set/rank. If no normal mean exists, show number only.
            ready=[v for x in cells.values() if not x.get('withdrawn')
                   if (v:=number(x.get('average'))) is not None]
            lo,hi=min([0,*ready]),max([0,*ready])
            if not ready or hi==lo or max(ready)==min(ready):
                return '<b class="compact-number compact-two-run-value" title="参考平均（2走）・順位対象外">'+plain(f'{reference:.1f}')+'</b>'
            unit=max(abs(lo),abs(hi),1)
            width=0 if reference<=lo else 100 if reference>=hi else 100*(reference/unit-lo/unit)/(hi/unit-lo/unit)
            return '<span class="compact-two-run-value">'+bar(f'{reference:.1f}',width,'ability gauge-gray',
                '近3走内の確認済み2走の参考平均（灰色・通常平均の順位／AI評価対象外）')+'</span>'
        return '<div class="compact-index-group compact-basic-indices">'+''.join(
            '<div class="compact-index-line">'+index_label(k,label)+basic_metric(k)+'</div>'
            for k,label in (('distance','距離'),('course','コース'),('average','平均')))+'</div>'
    def prob(r,k):
        v=r.get(k)
        return bar(f'{v:.1f}%' if v is not None else None,v or 0,'win' if k=='compact_win' else 'top3','現行の発走前参考推定・未校正')
    def style_position(h,r):
        fourth='—' if r.get('corner') is None else text(r['corner'])+'番手'
        return running_style_squares(r.get('style'))[1]+'<small class="compact-sub compact-style-position">想定4角 '+fourth+'</small>'
    def probabilities(h,r):
        return '<div class="compact-prob-pair">'+''.join(
            '<div class="compact-prob-row"><span>'+label+'</span>'+prob(r,metric_key)+'</div>'
            for label,metric_key in (('1着','compact_win'),('3着内','compact_top3')))+' </div>'
    def klass(h,r):
        review=_condition_review(r,h.get('explorer_facts') or {},h)
        return n(review.get('current_class') or r.get('current_class_label'))+sub('前走 '+str(review.get('previous_class') or '—'))
    def body(h,r):
        return body_info(r,bodykey,table=True)
    def past_weight(h,r):
        prev=history(h)
        return ''.join(sub((str(x.get('date',''))[-5:]+' '+str(x.get('previous_body_weight') or '—'))) for x in prev[:3]) or n(None)
    def jockey(h,r):
        return n(str(r['jockey_place_rate'])+'%' if r.get('jockey_place_rate') is not None else None)+sub(str(r.get('jockey_sample_size') or '—')+'走')+sub(r.get('jockey_stat_condition'))
    def entry(label,key,fn,width):return (label,key,fn,width)
    groups={
      'basic':[entry('脚質','style',style_position,116),entry('短評',None,short_comment,130),entry('純能力','ability',ability,132),entry('推定確率','compact_win',probabilities,175)],
      'fit':[entry('適性実績（通算）','record_venue_distance',fit_records,205),entry('距離・コース指数','distance',indices,180)],
      'recent':[entry(l,k,lambda h,r,k=k,l=l:recent_box(h,r,k,l),122) for k,l in [('run_old','3走前'),('run_middle','2走前'),('run_latest','前走')]]+[entry('★最高指数','compact_recent_star_max',lambda h,r:n(f"{r['compact_recent_star_max']:g}" if r['compact_recent_star_max'] is not None else None)+('<span class="compact-condition-star">★</span>' if r['compact_recent_star_max'] is not None else ''),94),entry('平均 / 最高','average',lambda h,r:sub('平均')+metric(r,'average')+sub('最高')+metric(r,'maximum')+sub(r.get('current_trend')),132)],
      'class':[entry('今回 / 前走クラス','class_attention',klass,220),entry('過去クラス実績','prior_class_context',lambda h,r:compact_prior_class(r),260)],
      'body':[entry('当日・連対範囲',bodykey,body,240),entry('近3走馬体重','body_range_status',past_weight,180)],
      'jockey':[entry('斤量 / 前走比','weight',lambda h,r:n(r.get('weight_label'))+sub(r.get('weight_delta_label'))+sub('前走 '+str((h.get('explorer_facts') or {}).get('previous_weight') or '—')),138),entry('騎手変更','jockey_change',lambda h,r:n(r.get('jockey_change')),150),entry('騎手複勝率','jockey_place_rate',jockey,142)],
      'flow':[entry('脚質・位置','corner',lambda h,r:n(r.get('style'))+sub('序盤 '+str(r.get('start_rank') or '—')+' → 3角 '+str(h.get('third_rank') or '—')+' → 4角 '+str(r.get('corner') or '—')),230),entry('展開メモ','style',lambda h,r:text(h.get('development')),230)],
      'training':[entry('調教評価','training',_training,130),entry('休養期間','rest_days',lambda h,r:_lineup_cell(h,r,'rest_days'),130),entry('厩舎メモ',None,lambda h,r:_stable(h),255)]}
    if marks is not None:
        index_scale=recent_mini_scale(view,cells)
        groups['basic']=[entry('脚質','style',style_position,116),entry('適性・能力指数','distance',basic_indices,166),
                         entry('近3走 指数／着順・着差',None,lambda h,r:recent_finish_strip(h,r,index_scale=index_scale),280),
                         entry('総合評価',None,lambda h,r:summary_evaluation_html(h,r,marks=marks),158)]
    notes={'recent':'★ 同会場・同距離　☆ 同回り・同距離（同じ芝ダート）。★最高指数は近3走の★のみ（☆は除外）。着差は秒差、クラス比較は今回との番組上の比較。着順と上がり順位の1〜3位は赤・橙・青。平均・最高ゲージは各指数の全頭順位（1〜3位 赤、4〜6位 橙、7〜9位 青、その他 灰）。序盤は最初に記録された通過順位。','fit':'通算実績：1着-2着-3着-着外。未取得と未経験は区別します。指数ゲージの色は各項目の既存順位。','class':'既存のクラス比較・近走の確認実績。','body':'青緑：確認済み連対範囲内。橙：前走比±10kg以上。赤：連対範囲から10kg超の逸脱（1走・件数不明の同一体重・未取得は赤警告なし）。近3走連対は連対数／着順確認数、体重範囲の件数とは別。','flow':'想定隊列、項目別上位3頭（既存集計）。','training':'新聞の明示評価のみ。調教ラップは詳細資料に保持。'}
    parts=['<section id="compact-lineup" aria-label="項目別の全頭比較"><section id="compact-detail" hidden tabindex="-1" aria-label="馬別詳細"><div id="compact-detail-body"></div><nav class="compact-detail-nav"><button id="compact-prev" type="button">‹ 前の馬</button><span id="compact-detail-count"></span><button id="compact-next" type="button">次の馬 ›</button><button id="compact-close" type="button" aria-label="詳細を閉じる">× 閉じる</button></nav></section>']
    for key,label in TABS:
        if key=='matchup' or key=='training' and not jra:continue
        cols=[entry('枠','frame',frame_badge,43),entry('馬番','no',lambda h,r:n(r.get('no')),49),
              entry('馬名','name',lambda h,r,basic=key=='basic':identity(h,r,basic=basic),195)]
        if marks is not None:cols.insert(2,entry('注目' if jra or nar_check else '印',None,lambda h,r:auto_mark_html(h['no'],marks,check=jra,nar_check=nar_check),43))
        if key=='basic':
            cols.append(entry('馬体重',bodykey,lambda h,r:basic_weight(r,bodykey),122))
        cols.extend([entry('騎手','jockey',lambda h,r,basic=key=='basic':jockey_identity(h,r,show_change=basic),112),entry('単複オッズ','odds',lambda h,r:odds(r),100),*groups[key]])
        common_mobile=[32,40,166,104,90,80] if key=='basic' else [32,40,166,90,80]
        if marks is not None:common_mobile.insert(2,35)
        mobile_widths=common_mobile+[max(78,round(c[3]*.91)) for c in cols[len(common_mobile):]]
        if marks is not None and key=='basic':
            # Leave room for signed finish margins and venue/class on narrow screens.
            mobile_widths[-2:]=[246,130]
        note_html=('<p class="compact-swipe-cue" aria-hidden="true">← 横にスワイプ →</p>' if key=='basic' else '<p class="compact-note">'+plain(notes.get(key,''))+'</p>')
        parts.append('<section class="compact-pane" data-compact-pane="compact-'+key+'"'+(' hidden' if key!='basic' else '')+'>'+note_html+'<div class="compact-scroll"><table class="compact-table" style="--compact-width:'+str(sum(c[3] for c in cols))+'px;--compact-mobile-width:'+str(sum(mobile_widths))+'px"><colgroup>'+''.join('<col class="compact-col-'+str(i)+'" style="--col-desktop:'+str(c[3])+'px;--col-mobile:'+str(mobile_widths[i])+'px">' for i,c in enumerate(cols))+'</colgroup><thead><tr>'+''.join('<th>'+('<div class="compact-prob-heading"><button type="button" data-compact-sort="compact_win">1着率</button><button type="button" data-compact-sort="compact_top3">3着内率</button></div>' if key=='basic' and k=='compact_win' else '<button type="button" data-compact-sort="'+plain(k)+'">'+plain(l)+'</button>' if k and k!='body_range_status' else plain(l))+'</th>' for l,k,_,_ in cols)+'</tr></thead><tbody>')
        for h in sorted(view,key=lambda h:int(h['no'])):
            row=cells[str(h['no'])]
            parts.append('<tr data-compact-no="'+plain(h['no'])+'">'+''.join('<td class="compact-cell compact-cell-'+str(i)+(' compact-name-cell' if k=='name' else ' compact-weight-cell' if key=='basic' and k==bodykey else ' compact-mark-cell' if l in ('印','注目') else '')+'">'+fn(h,row)+'</td>' for i,(l,k,fn,_) in enumerate(cols))+'</tr>')
        parts.append('</tbody></table></div></section>')
    parts.append('<dialog id="compact-past-dialog" aria-labelledby="compact-past-heading"><header><h3 id="compact-past-heading">過去走詳細</h3><button type="button" id="compact-past-close" aria-label="閉じる">×</button></header><div id="compact-past-content"></div><p class="compact-past-note">保存・照合済みの過去走データ。未取得は「—」。</p></dialog></section>')
    return ''.join(parts)
