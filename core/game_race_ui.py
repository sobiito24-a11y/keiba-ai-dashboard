"""Read-only game-style presentation. No selection, scoring or persistence."""
from html import escape
from pathlib import Path
import json
import re

from .prediction_table_ui import horse_key, text, pick, number, fmt, sex_age_text, load_weight_text, jockey_text, jockey_place_text
from .supplementary_assessment import annotate, KEY, rest_text, training
from .position_signals import corner4_rank
from .material_display import material_cells
from .game_ui_information import changes

ASSETS = Path(__file__).with_name('game_ui_assets')
FRAME_COLORS = {1: ('#f7f8fc', '#101522'), 2: ('#171a22', '#ffffff'),
                3: ('#db394f', '#ffffff'), 4: ('#2868d9', '#ffffff'),
                5: ('#f4d348', '#171a22'), 6: ('#20834e', '#ffffff'),
                7: ('#b95100', '#ffffff'), 8: ('#f295be', '#171a22')}
MARK_CLASSES = {'◎': 'honmei', '○': 'taiko', '▲': 'tanana', '✔': 'target',
                '✓': 'check', '△': 'osae', '☆': 'star'}


def _frame_facts(row):
    """Distinguish missing entry metadata from conflicting or invalid metadata."""
    values, invalid = set(), False
    for key in ('枠', '枠番', 'frame_number', 'frame_no', 'waku'):
        raw = row.get(key)
        if not text(raw) or text(raw) in ('—', '―', '－', '-', '未取得', '不明', '<NA>'):
            continue
        candidate = number(raw)
        if candidate is None or not candidate.is_integer() or not 1 <= candidate <= 8:
            invalid = True
        else:
            values.add(int(candidate))
    conflict = invalid or len(values) > 1
    return (next(iter(values)) if len(values) == 1 and not conflict else None), conflict


def frame_number(row):
    """Use explicit current-entry fields only; conflicts stay uncoloured."""
    return _frame_facts(row)[0]


def index_display(cell):
    # Consume the existing full-field index/rank cell; never re-rank here.
    match = re.fullmatch(r'\s*(-?\d+(?:\.\d+)?)\s*/\s*(\d+)位\s*', text(cell))
    if not match or int(match[2]) < 1:
        return dict(value=None, rank=None, badge='未取得')
    rank = int(match[2])
    return dict(value=float(match[1]), rank=rank,
                badge='◎' if rank == 1 else '○' if rank <= 3 else '△' if rank <= 5 else '—')


def build_view(rows, records, source_rows=(), mode='jra', race_info=None, materials=None, frames=None):
    """A whitelisted projection of the existing UI records, in their exact order."""
    sources = {horse_key(h): h for h in source_rows}
    by = {horse_key(h): h for h in annotate(rows, source_rows, mode, race_info)}
    from .prediction_table_ui import display_index_rows
    indices = {horse_key(h):h for h in display_index_rows(rows, source_rows, race_info, mode)}
    out = []
    evidence_sources = {}
    for rec in records:
        no, _, name = rec['馬番 / 馬名'].partition(' ')
        row = dict(sources.get(no, {})); row.update({k:v for k,v in by.get(no, {}).items() if text(v)})
        evidence_sources[no] = row
        a = row.get(KEY) or {}
        idx=indices.get(no,{})
        source=sources.get(no,row)
        saved_frame, saved_conflict = _frame_facts(sources.get(no, {}))
        current_frame, current_conflict = _frame_facts(row)
        frame_conflict = saved_conflict or current_conflict or (
            saved_frame is not None and current_frame is not None and saved_frame != current_frame)
        frame = None if frame_conflict else saved_frame or current_frame
        if frame is None and not frame_conflict and frames and no in frames:
            from .game_ui_frames import normalize_name
            item = frames[no]
            if normalize_name(item['name']) == normalize_name(name): frame = item['frame']
        odds = next((v for k in ('actual_odds', '単勝オッズ', 'オッズ', '単勝', 'odds', 'win_odds', 'market_odds')
                     if (v := number(text(row.get(k)).removesuffix('倍'))) is not None and v > 0), None)
        # Source-faithful netkeiba start ordering. Display only; never enters scoring.
        raw_start = number(row.get('netkeiba_start_rank'))
        saved_start_rank = (int(raw_start) if raw_start is not None and
                            raw_start >= 1 and float(raw_start).is_integer() else None)
        # Explicit position forecast from the frozen netkeiba newspaper HTML.
        # Preserve it independently of both start and fourth-corner ranks.
        # Invalid/missing positions are not fabricated; the formation board
        # may choose its clearly-labelled interpolation fallback.
        raw_third = number(row.get('netkeiba_corner3_rank'))
        saved_third_rank = (int(raw_third) if raw_third is not None and
                            raw_third >= 1 and float(raw_third).is_integer() else None)
        # The saved netkeiba newspaper includes the diagram's ORIGINAL
        # top/left positions, not only the derived 1..N rank. Preserve
        # these source strings for display only; scoring never reads them.
        saved_geometry = {
            "start": row.get("_estimated_position_start"),
            "third": row.get("_estimated_position_corner3"),
            "fourth": row.get("_estimated_position_corner4"),
        }
        cells = material_cells(row, mode, (materials or {}).get(no))
        caution = rec.get('今回注意', cells['今回注意'])
        mark = text(rec.get('最終印')) or '—'
        rank_label = 'JRA順位' if mode == 'jra' else 'NAR最終順位'
        score_label = 'JRAスコア' if mode == 'jra' else 'NAR最終スコア'
        out.append(dict(no=no, name=name, mode=mode, frame=frame, mark=mark,
                        score_label=score_label, score=rec.get(score_label, '—'), rank=rec.get(rank_label, '—'),
                        ability=rec.get('純能力', '—'), ability_rank=rec.get('純能力順位', '—'),
                        current_evaluation_rank=pick(source,'current_evaluation_rank','今回評価順位','今回評価'),
                        odds=f'{odds:.1f}' if odds is not None and odds > 0 else '—',
                        formal_member=(row.get('pure_ability_top5_group') is True) if mode=='nar' else (number(rec.get('JRA順位')) is not None and 1<=number(rec.get('JRA順位'))<=5),
                        star=dict(value=idx.get('star_index_value'),rank=idx.get('star_index_rank')),
                        away=dict(value=idx.get('away_same_distance_index_value'),rank=idx.get('away_same_distance_index_rank')),
                        average=dict(value=number(pick(source,'平均指数','近3走平均','3走平均','recent3_avg','recent3_mean')),rank=None),
                        maximum=number(pick(source,'最高指数','max_index','最高タイム指数')),
                        distance=index_display(rec.get('距離')), course=index_display(rec.get('コース')),
                        corner=corner4_rank(row), start_rank=saved_start_rank,
                        third_rank=saved_third_rank,
                        saved_position_geometry=saved_geometry,
                        style=rec.get('脚質', '—'), development=a.get('development') or '—',
                        training=training(row) if mode == 'jra' else '', rest=rest_text(row),
                        rest_days=(a.get('rest_days') if mode == 'jra' else None),
                        stable=(a.get('stable') or {}).get('grade') or '—',
                        comment=text(pick(row, 'stable_comment_market', '厩舎コメント', '新聞コメント', 'stable_comment')) if mode == 'jra' else '',
                        overview=text(rec.get('コメント') or pick(row, '表示コメント', 'display_comment', '一言コメント')),
                        plus=rec.get('今回プラス', cells['今回プラス']), caution=caution,
                        stars={k: rec.get(k, '—') for k in ('★', '☆')},
                        age=sex_age_text(row), weight=load_weight_text(row), jockey=jockey_text(row),
                        jockey_stats=jockey_place_text(row),
                        **changes(row),
                        member=row.get('pure_ability_top5_group') if mode == 'nar' else None,
                        reference=a.get('reference_reason') if a.get('reference') else '',
                        check_reason=a.get('check_reason', ''), past=''))
    values=[h['average']['value'] for h in out if h['average']['value'] is not None]
    from .game_ui_candidate_evidence import evidence
    for h in out:
        v=h['average']['value']
        h['average']['rank']=1+sum(x>v for x in values) if v is not None else None
        for field in ('plus','caution','overview','comment','reference','check_reason'):
            h[field] = without_market(h.get(field,''))
        h['candidate_evidence'] = evidence(h, evidence_sources[h['no']], race_info)
        source=evidence_sources[h['no']]
        h['research_inputs']={'jockey_n':number(source.get('_jockey_course_starts')), 'jockey_rate':number(source.get('_jockey_course_place_rate'))}
    from .candidate_profile import enrich
    enrich(out,evidence_sources,race_info or {})
    from .evidence_identity import material_items, text as evidence_text
    for h in out:
        h['material_items'] = material_items([h['plus'], h['caution']])
        h['plus'] = evidence_text([h['plus']])
        h['caution'] = evidence_text([h['caution']])
        for key in ('plus','minus','neutral'):
            h['candidate_evidence'][key] = [x['text'] for x in material_items(h['candidate_evidence'][key])]
    mixed=any(re.fullmatch(r'[牡牝セセン]+[4-9]\d*',h['age']) for h in out)
    for h in out:
        src=evidence_sources[h['no']]
        h['age3_mixed']=mixed and bool(re.fullmatch(r'[牡牝セ]3',h['age']))
        h['mark_reasons']=src.get('_display_jra_mark_reasons',[])
        h['candidate_group']='正式Top5' if h['formal_member'] else '参考注意馬' if h.get('additional_reference') else '追加候補' if h['mark'] not in ('','—','-') else '無印'
        h['internal_score']=number(pick(src,'_display_jra_top5_score','jra_top5_score')) if mode=='jra' else number(src.get('nar_top5_order_score'))
        h['candidate_formal_score']=h['internal_score']
        h['reference_selection']=dict(source=src.get('nar_check_source'),pure_rank=src.get('nar_check_pure_rank'),
                                      corner4_rank=src.get('nar_check_corner4_rank'),jockey_place_rate=src.get('nar_check_jockey_place_rate'))
        if mode=='nar':
            from .nar_display_score import project
            from .nar_reference_score import reference
            h['reference_score']=reference(src,list(evidence_sources.values()))
            h['internal_score']=h['reference_score']['value']
            h['display_scale']=project(h['internal_score'],src.get('nar_top5_order_version'),src.get('nar_top5_order_status'),h['formal_member'])
            h['_decision_score']=h['score'];h['_decision_rank']=h['rank'] if h['formal_member'] else '—'
            h['score_label']='NAR評価スコア' if h['display_scale']['value'] is not None else 'NAR内部スコア'
            h['score']=format(h['display_scale']['value'],'.2f') if h['display_scale']['value'] is not None else str(h['internal_score']) if h['internal_score'] is not None else '—'
            if h['reference_score']['kind']=='reference':h['score_label']+='（参考）'
        h['sort_values']=dict(no=number(h['no']),frame=h['frame'],score=h['internal_score'],ability=number(h['ability_rank']),distance=h['distance']['value'],course=h['course']['value'],mark=mark_sort_value(h))
    from .jra_focus import annotate as focus_annotate
    from .final_candidate_metrics import project as candidate_metrics
    from .race_explorer_facts import project as explorer_facts
    for h in out:
        h['final_metrics']=candidate_metrics(h,evidence_sources[h['no']])
        h['explorer_facts']=explorer_facts(h,sources.get(h['no'],{}),race_info or {})
        # Display-only source material. Neither short training text nor past
        # weight strings feed the evaluation or the existing evidence rules.
        raw_source=sources.get(h['no'],{})
        if mode == 'jra':
            full=text(pick(raw_source,'training_market','調教評価','追切評価'))
            short=text(pick(raw_source,'調教評価','追切評価')) or full
            h['training_short']=re.split(r'[｜|]',short,1)[0].strip()
            h['training_full']=full
        from .candidate_profile import day
        from .past_clock_evidence import going
        raw_runs=raw_source.get('_past_runs')
        date_weight={}
        if isinstance(raw_runs,(list,tuple)):
            for raw_run in raw_runs:
                if not isinstance(raw_run,dict):continue
                d=day(raw_run.get('race_date')); b=text(raw_run.get('previous_body_weight'))
                if d:
                    weight=b if re.fullmatch(r'\d{3}(?:kg)?(?:\([+−±-]?\d{1,2}\))?',b) else None
                    date_weight.setdefault(d.isoformat(),[]).append((str(raw_run.get('position')),weight,going(raw_run.get('going'))))
        h['display_past_weights']={d: vals[0] for d,vals in date_weight.items() if len(vals)==1}

        h['race_context']=dict(race_info or {})
        if mode == 'nar' and h['explorer_facts'].get('rest_days') is None:
            from .axis_panel import confirmed_jra_gap
            proof = confirmed_jra_gap(sources.get(h['no'], {}), h['race_context'])
            if proof:
                h['axis_jra_gap'] = proof
    # Research-grade only: computed on the transient display projection.
    # No formal score, Top5, marks, saved predictions or betting decisions change.
    from .research_sabcd import assign_to_view
    from .research_sabcd_weight_class import assign_to_view as assign_shadow_grade
    from .research_formal_sabcd_fusion import assign_to_view as assign_fusion
    from .unified_sabcd import assign_to_view as assign_unified_grade
    from .research_positioning import assign_to_view as assign_research_position
    final_view=focus_annotate(assign_research_position(
        assign_unified_grade(assign_fusion(assign_shadow_grade(assign_to_view(out))))))
    from .jra_rank_second_look import annotate as jra_second_look
    if mode == 'nar':
        from .nar_race_day_check import annotate as annotate_nar_day
        final_view = annotate_nar_day(final_view, race_info)
    from .race_condition_index_display import restore_display_indices
    return restore_display_indices(jra_second_look(final_view))


def mark_html(mark):
    kind = MARK_CLASSES.get(mark.replace('\ufe0e', '').replace('\ufe0f', ''), 'none')
    return f'<span class="mark {kind}" aria-label="最終印 {escape(mark)}">{escape(mark)}</span>'


def candidate_badge(h):
    label=h.get('focus_label')
    if not label: return mark_html(h['mark'])
    green=h['mark'].replace('\ufe0e','').replace('\ufe0f','')=='✓'
    return '<span class="focus-badge '+('focus' if label=='注目' else 'green-reference' if green else 'reference')+'" title="'+escape(h.get('focus_reason',''))+'">'+label+(' ✓' if green else '')+'</span>'


def frame_html(n):
    if n not in FRAME_COLORS:
        return '<span class="frame missing" title="枠番未取得">—</span>'
    bg, fg = FRAME_COLORS[n]
    return f'<span class="frame" style="background:{bg};color:{fg}" title="{n}枠">{n}</span>'


def index_html(item):
    if item['value'] is None: return '<span class="muted">未取得</span>'
    return (f'<span class="index-value"><span class="index-symbol" title="指数の全頭内順位バッジ（適性の確実性ではありません）">{item["badge"]}</span>'
            f'<b>{fmt(item["value"])}</b><small>{item["rank"]}位</small></span>')


def training_html(value):
    return f'<span class="training grade-{escape(value)}">{escape(value) or "—"}</span>'


def evidence_html(value, positive):
    if value in ('', '—', '未計算', None): return '<span class="muted">—</span>'
    label = '今回プラス' if positive else '今回注意'
    return f'<span class="signal {"positive" if positive else "caution"}" title="{escape(value)}" aria-label="{label}あり。馬名を選択して詳細を確認">{"○" if positive else "△"}</span>'


def short_materials(value):
    if value in ('', '—', '未計算', None): return ''
    # Presentation snippets only; the full evaluated reasons stay in details.
    return ''.join('<li>'+escape(reason if len(reason) <= 44 else reason[:43]+'…')+'</li>'
                   for reason in value.split(' / '))


def odds_html(h, compact=False):
    win = escape(h.get('odds', '—'))
    pop = h.get('popularity')
    label = escape(h.get('odds_label', 'オッズ未取込'))
    return '<span class="race-price" title="'+label+'"><span>単勝 '+win+('倍' if number(h.get('odds')) is not None else '')+'</span><span>'+escape(str(pop)+'人気' if pop is not None else '人気 —')+'</span></span>'

def odds_status(view):
    count=sum(number(h.get('odds')) is not None and number(h.get('odds'))>=1 for h in view)
    place_count=sum(bool(re.fullmatch(r'\d+(?:\.\d+)?(?:〜\d+(?:\.\d+)?)?', str(h.get('place_odds') or ''))) for h in view)
    times={h.get('odds_time','時刻不明') for h in view}
    time=next(iter(times)) if len(times)==1 else '複数の取得時刻'
    saved = bool(view) and all(h.get("odds_source") in ("saved_prediction", "saved_prediction_horses") for h in view)
    prefix = "予想時点の保存オッズ（現在値ではありません）｜" if saved else ""
    return ('<p class="odds-status">'+prefix+'単勝 '+str(count)+'/'+str(len(view))
            +'頭 · 複勝 '+str(place_count)+'/'+str(len(view))
            +'頭取得 · '+escape(time)+'（掲載値・確定配当ではありません）</p>')


def card_html(h):
    e = escape
    designation = ''
    if h['mode'] == 'nar':
        designation = '正式Top5候補' if h['member'] is True else '追加✓・正式Top5圏外' if h['mark'] == '✓' else '正式Top5圏外' if h['member'] is False else '正式候補情報 未取得'
    stats = [(h['score_label'], h['score']+' / '+h['rank']+'位' if h['rank'] != '—' else h['score']+' / —'),
             ('純能力', h['ability']+' / '+h['ability_rank']+'位' if h['ability_rank'] != '—' else h['ability']+' / —')]
    blocks = ''.join(f'<div class="stat"><span>{e(k)}</span><strong>{e(v)}</strong></div>' for k,v in stats)
    blocks += ''.join(f'<div class="stat index-stat"><span>{label}</span>{index_html(h[key])}</div>' for key,label in [('distance','距離指数'),('course','コース指数')])
    blocks += '<div class="stat"><span>保存平均指数</span><strong>'+e(str((h.get('average') or {}).get('value') if (h.get('average') or {}).get('value') is not None else '未取得'))+'</strong></div><div class="stat"><span>保存最高指数</span><strong>'+e(str(h.get('maximum') if h.get('maximum') is not None else '未取得'))+'</strong></div>'
    blocks=re.sub(r'<div class="stat([^"]*)">(.*?)</div>',lambda m:'<div class="stat'+m[1]+(' missing-stat' if '未取得' in m[2] or re.search(r'<strong>—(?: / —)?</strong>',m[2]) else '')+'">'+m[2]+'</div>',blocks,flags=re.S)
    missing_stats=re.findall(r'<div class="stat[^"]*missing-stat[^"]*">.*?</div>',blocks,flags=re.S)
    blocks=re.sub(r'<div class="stat[^"]*missing-stat[^"]*">.*?</div>','',blocks,flags=re.S)
    missing_html='<details class="missing-indices"><summary>未取得の指数（'+str(len(missing_stats))+'項目）</summary>'+''.join(missing_stats)+'</details>' if missing_stats else ''
    tags = [('脚質', style_label(h['style'])), ('4角想定', str(h['corner'])+'番手' if h['corner'] is not None else '—')]
    if h['mode'] == 'jra': tags += [('展開有利',h['development']),('調教',h['training'] or '—'),('厩舎評価',h['stable'])]
    if h['rest']: tags.append(('休養',h['rest']))
    if h.get('focus_label'): designation += ' / '+h['focus_label']+'：'+h['focus_reason']
    raw = f'<article class="horse-detail" data-card="{e(h["no"])}"><div class="card-heading">{frame_html(h["frame"])}<div><span class="eyebrow">{e(designation)}</span><h3>{candidate_badge(h)} {e(h["no"])} <span>{name_html(h)}</span></h3></div></div>'
    raw += '<p class="candidate-category">'+e(h.get('candidate_group',''))+' '+e(' / '.join(r for r in h.get('mark_reasons',[]) if not r.startswith('斤量')))+'</p>'
    if h.get('model_b'):
        raw += '<p>研究B寄与：'+e(' / '.join(k+': '+format(v,'.3f') for k,v in h['model_b']['contributions'].items()))+'</p><p>現行A：'+e(str(h['model_a']))+'</p>'
    if h.get('reference_score'):
        raw += '<p class="help">'+e(h['reference_score']['reason'])+'</p>'
    if h.get('display_scale'):
        ds=h['display_scale'];raw += '<p class="help">'+e(ds['method'])+' 表示は小数2桁、並び替えは丸め前の内部値。</p><details><summary>内部スコア・取得状態</summary><p>'+e(str(ds['raw']))+' / '+e({'available':'計算済み','missing':'スコア未取得','not_calculated':'計算対象外','error':'データ取得・解析エラー'}[ds['status']])+'</p></details>'
    raw += f'<div class="identity">{e(h["age"])} <span>{e(h["weight"])}</span> <span>{e(h["jockey"])}</span></div><div class="stats">{blocks}</div>'+missing_html
    from .candidate_profile import profile_html
    raw += '<section class="odds-detail">'+odds_html(h)+'<p>複勝 '+e(h.get('place_odds','—'))+'</p><small>提供元更新：'+e(h.get('odds_time','時刻不明'))+' / 取込：'+e(h.get('odds_received_at','時刻不明'))+' / 出典：'+e(h.get('odds_source','未取込'))+'</small></section>'
    raw += profile_html(h)
    raw += '<div class="facts">'+''.join(f'<span><small>{e(k)}</small> {training_html(v) if k=="調教" else e(v)}</span>' for k,v in tags)+'</div>'
    raw += '<div class="stars">'+metric_html(h.get('star',{}),'★')+metric_html(h.get('away',{}),'☆')+'</div>'
    raw += '<div class="materials">'
    for key,label in [('plus','今回プラス'),('caution','今回注意')]:
        reasons = short_materials(h[key])
        if reasons: raw += f'<section class="{key}"><h4>{label}</h4><ul>{reasons}</ul></section>'
    raw += '</div>'
    if h.get('candidate_evidence'):
        ev=h['candidate_evidence']
        from .evidence_identity import material_items
        visible_keys={i['key'] for i in material_items([h['plus'],h['caution']])}
        raw += '<details><summary>最終印候補の好走根拠・不安材料</summary>'
        for key,label in [('plus','＋好走根拠'),('minus','−不安材料'),('neutral','中立の参考情報')]:
            remaining=[i['text'] for i in material_items(ev[key]) if i['key'] not in visible_keys]
            raw += '<p><b>'+label+'</b>：'+e(' / '.join(remaining) or '上記材料を参照')+'</p>'
        raw += '<details><summary>根拠の元数値・情報源</summary><div class="past">'+e(json.dumps(ev['audit'],ensure_ascii=False,indent=2))+'</div></details></details>'
    if h['mode'] == 'jra': raw += '<details><summary>厩舎コメント原文</summary><p>'+e(h['comment'] or '未取得')+'</p></details>'
    raw += '<details><summary>材料の全文・騎手実績・過去走</summary><p>騎手の過去実績：'+e(h['jockey_stats'])+'</p>'
    for key,label in [('reference','研究用参考注目'),('check_reason','追加✓の対象確認')]:
        if h[key] and h[key] != '—': raw += f'<p><b>{label}</b>：{e(h[key])}</p>'
    raw += '</details></article>'
    return raw


def corner4_shadow_html(view, race_key=''):
    from .jra_shadow_panel import html
    return html(view, race_key)


def _legacy_document(view, race_key='', paper_decision=None, portable=None):
    from .final_candidate_selection import formal_score
    css = (ASSETS/'race.css').read_text(encoding='utf-8')
    script = (ASSETS/'race.js').read_text(encoding='utf-8')
    mode = view[0]['mode'] if view else 'jra'
    cols = ['枠','馬番・馬名','単勝・人気','複勝','最終印','JRAスコア' if mode=='jra' else 'NAR評価スコア','純能力','4角想定']
    if mode == 'jra': cols += ['展開有利','調教']
    cols += ['休養','距離','コース','★','☆','今回プラス','今回注意']
    rows = []
    for i,h in enumerate(view):
        score_kind='参考スコア · ' if h.get('reference_score',{}).get('kind')=='reference' else ''
        cells = [frame_html(h['frame']), f'<button class="horse-select" data-select="{escape(h["no"])}" aria-pressed="false"><b>{escape(h["no"])}</b><span>{name_html(h)}</span></button>', odds_html(h,True), escape(h.get('place_odds', '—')), candidate_badge(h),
                 f'<span class="score">{escape(h["score"])}</span><small>{score_kind}{escape(h["rank"])}位</small>' if h['rank']!='—' else f'<span class="score">{escape(h["score"])}</span><small>{score_kind}順位 —</small>',
                 f'<b>{escape(h["ability"])}</b><small>{escape(h["ability_rank"])}位</small>' if h['ability_rank']!='—' else escape(h['ability']),
                 str(h['corner'])+'番手' if h['corner'] is not None else '—']
        if mode == 'jra': cells += [escape(h['development']), training_html(h['training'])]
        cells += [escape(h['rest']) or '—', index_html(h['distance']), index_html(h['course']), metric_html(h['star'],'★'), metric_html(h['away'],'☆'), evidence_html(h['plus'],True), evidence_html(h['caution'],False)]
        rows.append(f'<tr data-row="{escape(h["no"])}" data-horse="{escape(h["no"])}">'+''.join(f'<td>{c}</td>' for c in cells)+'</tr>')
    data = json.dumps(dict(active_model=view[0].get('active_model','A') if view else 'A',horses=[dict(no=h['no'],rank=number(h['rank']),sort={**h.get('sort_values',{}),'final_score':formal_score(h)}) for h in view],tabs=comparison_data(view,mode,race_key,portable),cards=[card_html(h) for h in view], names=[h['no']+' '+h['name'] for h in view], race_key=race_key),ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    return ('<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            +'<style>'+css+'</style><body><main>'+odds_status(view)+conclusion_html(view)+comparison_html(view,mode)+'<details class="advanced-research"><summary>詳細設定・旧研究機能</summary>'+nar_watch_html(view,portable)+paper_html(view,race_key,paper_decision)+'</details>'+'<div class="section-heading"><div><span class="eyebrow">RACE LINEUP</span><h2>全頭予想一覧</h2></div><span class="count">'+str(len(view))+'頭</span></div>'
            +'<p class="help">行をタップすると直下に詳細を表示します。未取得値は並び替え時も最後に表示します。</p>'
            +sort_controls(mode)+'<div class="table-scroll" tabindex="0" aria-label="全頭予想一覧・横スクロール"><table><thead><tr>'+''.join('<th scope="col">'+escape(c)+'</th>' for c in cols)+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'
            +'<p class="legend">距離・コースの記号は指数順位：◎1位 · ○2〜3位 · △4〜5位 · —6位以下。枠番未取得は無色。</p>'
            +'<section id="selected-section" hidden><div class="section-heading"><div><span class="eyebrow">HORSE PROFILE</span><h2>馬別サマリーカード</h2></div></div><p id="selection-status" class="sr-only" aria-live="polite"></p><div id="selected-card"></div></section>'
            +'<noscript>馬別カードを表示するにはJavaScriptを有効にしてください。</noscript></main><script type="application/json" id="race-data">'+data+'</script><script>'+script+'</script></body></html>')


def document(view, race_key='', paper_decision=None, portable=None, postrace=None, practice=None, *, compact=False, external_banner=False):
    # B remains available only through the explicit research route. Ordinary
    # predictions reach this function with their unchanged A projection.
    from .unified_ai_score import active
    if not active(view) and view and view[0].get('active_model')=='B':
        return _legacy_document(view,race_key,paper_decision,portable)
    from .race_explorer_ui import document as comparison_document
    return comparison_document(view,race_key,paper_decision,portable,postrace=postrace,practice=practice,compact=compact,external_banner=external_banner)


def theme_css():
    return '<style>'+(ASSETS/'app.css').read_text(encoding='utf-8')+'</style>'


def race_header(result, view=None):
    info = result.race_info or {}
    name = text(result.race_name or pick(info,'race_name','レース名')) or 'レース情報'
    values = [('区分',result.race_mode.upper()),('開催日',pick(info,'race_date','date','開催日')),
              ('競馬場',pick(info,'racecourse','venue','競馬場')),('R',pick(info,'race_number','R','レース番号')),
              ('発走',pick(info,'post_time','start_time','発走時刻')),('距離',pick(info,'distance_label','distance','距離')),
              ('コース',pick(info,'surface','芝ダート')),('馬場',pick(info,'going','馬場状態')),
              ('ペース',pick(info,'netkeiba_pace','pace_prediction','predicted_pace'))]
    # Extract only explicit strings already present in the saved race header.
    if not values[4][1]:
        match=re.search(r'(\d{1,2}:\d{2})\s*発走',text(pick(info,'race_data','raw')))
        if match: values[4]=('発走',match[1])
    if not values[3][1]:
        from .newspaper_v2_inputs import race_id
        rid=race_id(result)
        if re.fullmatch(r'\d{12}',rid):values[3]=('R',str(int(rid[-2:])))
    if not values[-1][1]:
        rows=result.overall_table.to_dict('records') if result.overall_table is not None else []
        p={text(pick(h,'netkeiba_pace','_netkeiba_pace','provider_pace_market')) for h in rows}
        p.discard('')
        if len(p)==1 and next(iter(p)) in ('H','M','S'):values[-1]=('ペース',next(iter(p)))
    if view:
        from .class_index_context import display_current_class
        labels={p["raw"] if p else None for h in view for p in (display_current_class(h),)}
        label=next(iter(labels)) if len(labels)==1 else None
        values.append(("今回クラス",label or "未確認"))
    return '<section class="game-race-header"><span class="game-eyebrow">KEIBA AI / RACE BRIEFING</span><h2>'+escape(name)+'</h2>' + '<div class="game-race-meta">'+''.join('<span><small>'+escape(k)+'</small> '+escape(text(v) or '—')+'</span>' for k,v in values)+'</div></section>'


def ai_evaluation_ranks(scores):
    """Display-only order of valid, active scores; numeric horse number breaks ties."""
    from math import isfinite
    ranked = [(no, value) for no, value in scores.items()
              if str(no).isdecimal() and int(no) > 0
              and type(value) in (int, float) and isfinite(value) and 0 <= value <= 100]
    ranked.sort(key=lambda item: (-item[1], int(item[0])))
    return {no: rank for rank, (no, _) in enumerate(ranked, 1)}


def ai_evaluation_label(rank, withdrawn=False):
    if withdrawn:
        return "取消・除外"
    return f"AI {rank}番手" if type(rank) is int and rank > 0 else "AI 未算出"


def recovery_rows(view):
    """Native fallback: same stored grades and verified career values, all horses."""
    from .race_explorer_columns import records
    from .race_explorer_ui import horse_number_order, earlier_condition_rows
    from .running_evidence import summarize, display_counts
    cells=records(view,career=True)
    rows=[]
    from .unified_ai_score import active
    score_mode=active(view)
    for h in sorted(view,key=lambda h: horse_number_order(cells[str(h["no"])])):
        row=cells[str(h["no"])]
        def show(key):
            v=row.get(key)
            return "未取得" if v is None or v=="" else str(v)
        def recent_clock(key):
            from .past_clock_evidence import late_label
            r={k:row.get(key+"_"+k) for k in ("finish_time","past_late3f_seconds","past_late3f_rank","past_late3f_field")}
            return " / ".join(v for v in (r["finish_time"],late_label(r)) if v) or "未取得"
        late, front = display_counts(summarize(h))
        body_key = "jra_body_weight" if h.get("mode") == "jra" else "nar_body_weight"
        rows.append({"馬番":h["no"],"馬名":h["name"],"状態":"取消・除外" if row.get("withdrawn") else "",
                     "馬体重":show(body_key),"連対時馬体重":show("body_range_status"),"末脚":late,"先行粘り":front,
                     "3走前タイム・上がり":recent_clock("run_old"),"2走前タイム・上がり":recent_clock("run_middle"),"前走タイム・上がり":recent_clock("run_latest"),
                     "純能力":show("ability"),"条件適性・確認事項":show("condition_attention")+" / "+show("condition_attention_note"),"同会場":show("record_venue"),
                     "同距離":show("record_distance"),"同場同距離":show("record_venue_distance"),
                     "前走着順":show("run_latest_finish"),"前走クラス":show("run_latest_class"),
                     "4・5走前の同条件好走":" / ".join(f"{d.month}/{d.day} {klass} {finish}" for d,finish,klass in earlier_condition_rows(h)) or "—"})
    if not score_mode and view and all("unified_mark_display" in h for h in view):
        marks = {str(h["no"]): h["unified_mark_display"] for h in view}
        rows = [{"印": marks[str(row["馬番"])].get("mark") or ("未算出" if marks[str(row["馬番"])].get("status") != "ready" else ""), **row} for row in rows]
    return rows


def emergency_recovery_rows(view):
    """Last-resort table: no imports from optional explorer/model modules."""
    # The emergency path deliberately does not import optional model modules.
    if view and all("unified_ai_score_display" in h for h in view):
        rows=[]
        for h in view:
            no=str(h.get("no") or "")
            withdrawn = h.get("odds")=="取消・除外" or h.get("withdrawn") is True
            rows.append((int(no) if no.isdecimal() else 999, withdrawn,
                         {"馬番":no,"馬名":str(h.get("name") or "未取得"),
                          "純能力":str(h.get("ability") or "未取得"),
                          "騎手":str(h.get("jockey") or "未取得"),"単勝":str(h.get("odds") or "未取得")}))
        return [dict(row, 状態="取消・除外") if withdrawn else row
                for _, withdrawn, row in sorted(rows,key=lambda x:x[0])]
    result = []
    order = {"◎": 1, "○": 2, "▲": 3, "△": 4, "☆": 5}
    for h in view:
        p = h.get("unified_mark_display")
        p = p if isinstance(p, dict) else {}
        mark = p.get("mark") if p.get("status") == "ready" else ""
        if not isinstance(mark, str) or mark not in order:
            mark = ""
        no = str(h.get("no") or "")
        withdrawn = h.get("odds") == "取消・除外" or h.get("withdrawn") is True
        if withdrawn:
            mark = ""
        result.append((int(no) if no.isdecimal() else 999,
                       {"印": mark if p.get("status") == "ready" else "未算出",
                        "馬番": no, "馬名": str(h.get("name") or "未取得"),
                        "純能力": str(h.get("ability") or "未取得"),
                        "騎手": str(h.get("jockey") or "未取得"),
                        "単勝": str(h.get("odds") or "未取得")}))
    return [r[1] for r in sorted(result, key=lambda r: r[0])]


def safe_recovery_rows(view):
    try:
        rows = recovery_rows(view)
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Detailed recovery failed; showing minimal lineup")
        rows = emergency_recovery_rows(view)
    if any("dashboard_marks_ready" in h for h in view):
        # The emergency list cannot reproduce the full compact mark projection.
        # Never leak the old archived marks while the compact marks are pending.
        for row in rows:
            row.pop("印", None)
    return rows


def lineup_mount(session, race_key, refresh=False):
    """Remount once per deliberate refresh, not on component acknowledgement reruns."""
    from .race_explorer_ui import COMPARISON_UI_RELEASE
    key="lineup_mount_v57_"+race_key
    generation=session.get(key,0)
    if refresh:
        generation+=1
    session[key]=generation
    return f"game_lineup_v57_{COMPARISON_UI_RELEASE}_{race_key}_{generation}"


def lineup_acknowledged(value, token):
    return isinstance(value,dict) and value.get("ready")==token


def cached_lineup_document(session, view, race_key, paper_decision, portable, postrace, practice, *, refresh=False, external_banner=False):
    """Reuse identical display HTML in this session, never share user data."""
    import hashlib
    import pickle
    from .race_explorer_ui import COMPARISON_UI_RELEASE
    try:
        signature = hashlib.sha256(pickle.dumps(
            (COMPARISON_UI_RELEASE, race_key, view, paper_decision, portable, postrace, practice, external_banner), protocol=4)).hexdigest()
    except Exception:
        signature = None
    cache = session.get("_compact_lineup_document_195") or {}
    if not refresh and signature and cache.get("signature") == signature:
        return cache["html"]
    try:
        html = document(view, race_key, paper_decision, portable,
                        postrace=postrace, practice=practice, compact=True, external_banner=external_banner)
    except Exception:
        if not view or view[0].get("active_model") == "B":
            raise
        import logging
        logging.getLogger(__name__).exception("Retrying normal lineup without secondary panels")
        from .race_explorer_ui import document as comparison_document
        # Never cache the reduced document. Retry all panels on the next render.
        return comparison_document(view, race_key, compact=True, table_only=True, external_banner=external_banner)
    if signature:
        session["_compact_lineup_document_195"] = {"signature":signature,"html":html}
    return html


def render_component(view, race_key, paper_decision=None, postrace=None, *, refresh=False, practice=None, external_banner=False):
    # Declare from an importable module: Streamlit's __main__ can be transient.
    import streamlit.components.v1 as components
    import streamlit as st
    # Native recovery is outside the custom iframe and survives its failure.
    archive_signature=st.session_state.get("dashboard_loaded_signature","")
    signature_key="lineup_archive_signature_"+race_key
    archive_changed=st.session_state.get(signature_key)!=archive_signature
    st.session_state[signature_key]=archive_signature
    from contextlib import nullcontext
    main_area=st.container() if external_banner else nullcontext()
    redraw=st.button("馬一覧を再表示（通信・再取得なし）", key="lineup_redraw_"+race_key, use_container_width=True)
    token=lineup_mount(st.session_state,race_key,refresh or archive_changed or redraw)
    recovery=st.checkbox("馬一覧が表示されない場合：簡易一覧", key="lineup_recovery_"+race_key)
    with main_area:
        if recovery:
            if external_banner and view:
                st.caption(view[0].get("dashboard_marks_note") or "印判定前。一括更新で照合してください。")
            try:
                from .lineup_mark_display import lineup_mark_status
                from .race_explorer_columns import records
                if not external_banner and lineup_mark_status(view, records(view, career=True)) == "no_axis":
                    st.info("◎ 本命不在 — 軸信頼性の条件未達")
            except Exception:
                pass
            st.dataframe(safe_recovery_rows(view), hide_index=True, use_container_width=True)
            return None
        component = components.declare_component("game_race_lineup", path=str(ASSETS))
        portable=None
        # Legacy research upload is available only through the explicit B route.
        if view and "unified_ai_score_display" not in view[0] and view[0].get("active_model") == "B":
            try:
                from .research_portable import upload
                portable=upload(race_key)
            except Exception:
                st.caption("研究JSONの復旧欄を利用できません。")
        try:
            shown = component(html=cached_lineup_document(st.session_state, view, race_key, paper_decision, portable, postrace, practice, refresh=refresh or archive_changed or redraw, external_banner=external_banner),
                              mount_token=token, key=token, default=None)
            # No extra click is required even if the custom iframe never starts.
            if not lineup_acknowledged(shown,token):
                st.caption("通常一覧の表示確認前のため、簡易一覧を自動表示しています。")
                st.dataframe(safe_recovery_rows(view), hide_index=True, use_container_width=True)
        except Exception as exc:
            import logging
            logging.getLogger(__name__).exception("Lineup rendering failed")
            st.warning("通常の一覧を描画できませんでした。簡易一覧を表示します。")
            st.caption("表示診断 " + type(exc).__name__ + " ／ 馬一覧を再表示で再試行できます。")
            st.dataframe(safe_recovery_rows(view), hide_index=True, use_container_width=True)
            return None

        return shown


def metric_html(item,label):
    if item.get('value') is None:return '<span class="muted">—</span>'
    rank=str(item['rank'])+'位' if item.get('rank') is not None else '—'
    return '<span class="metric-inline">'+escape(label)+' <b>'+escape(fmt(item['value']))+'</b> / '+rank+'</span>'


def comparison_data(view,mode,race_key="",portable=None):
    from .game_ui_comparison import comparisons
    groups=comparisons(view,mode)
    for group in groups:
        html=[]
        if group.get('kind')=='research':
            try:
                from .new_ai_research_ui import panel
                group['html']=panel(view,race_key,portable)
            except Exception:
                group['html']='<p>研究表示を利用できません。研究DBの状態を確認してください。正式予想は正常に表示しています。</p>'
            continue
        if group.get('kind')=='candidates':
            group['html']=candidate_html(view,group)
            continue
        if group.get('kind')=='information':
            group['html']=information_html(view,group)
            continue
        for c in group['cards']:
            h=view[c['index']]
            html.append('<button class="top-horse" data-top-select="'+str(c['index'])+'">'+
                        '<span class="top-identity">'+frame_html(h['frame'])+'<b>'+escape(h['no'])+'</b></span>'+
                        '<span class="top-name">'+name_html(h)+'</span>'+
                        '<span class="top-value">'+escape(c['value'])+'</span><span class="top-rank">'+escape(c['rank'])+'</span></button>')
        group['html']=''.join(html) or '<p class="no-data">該当データなし</p>'
    return groups


def comparison_html(view,mode):
    from .game_ui_comparison import TABS
    buttons=''.join('<button role="tab" aria-selected="'+('true' if k=='ability' else 'false')+'" data-tab="'+k+'">'+escape(label)+'</button>' for k,label in TABS)
    return '<section class="metric-comparison"><div class="metric-tabs" role="tablist" aria-label="比較指標">'+buttons+'</div><div id="metric-count"></div><div id="top-horses" class="top-horses" role="tabpanel" tabindex="0" aria-label="選択指標の比較・横縦スクロール"></div><p id="metric-note"></p></section>'


def information_html(view, group):
    from .game_ui_information import reasons
    if not group['rows']:return '<p class="no-data">該当馬なし</p>'
    headers=['枠','馬番・馬名']+(['今回＋','今回−'] if group['key']=='materials' else ['斤量増減','騎手'])
    html=[]
    for i in group['rows']:
        h=view[i]
        cells=[frame_html(h['frame']),'<button class="horse-select" data-top-select="'+str(i)+'"><b>'+escape(h['no'])+'</b><span>'+name_html(h)+'</span></button>']
        if group['key']=='materials':
            for k,c in [('plus','positive'),('caution','caution')]:
                value=' / '.join(reasons(h.get(k)))
                cells.append('<span class="info-reason '+c+'" title="'+escape(value)+'">'+escape(value or '—')+'</span>')
        else:
            delta=h.get('weight_delta')
            value='—' if delta is None else '±0kg' if delta==0 else f'{delta:+.1f}kg'
            color='positive' if delta is not None and delta<0 else 'caution' if delta is not None and delta>0 else 'muted'
            cells.extend(['<span class="'+color+'">'+escape(value)+'</span>',escape(h.get('jockey_change_text','—'))])
        html.append('<tr>'+''.join('<td>'+c+'</td>' for c in cells)+'</tr>')
    return '<table class="information-table"><thead><tr>'+''.join('<th>'+escape(h)+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join(html)+'</tbody></table>'


def candidate_summary_html(h):
    from .candidate_summary import summary
    return odds_html(h,True)+''.join('<small>'+escape(v)+'</small>' for v in summary(h))


def candidate_html(view, group):
    from .final_candidate_ui import render
    return render(view,group.get('label',''))


def conclusion_html(view):
    from .final_candidate_selection import select_indices
    count=len(select_indices(view))
    model='研究B' if view and view[0].get('active_model')=='B' else '現行A'
    return '<section class="conclusion"><div class="final-heading"><h2>最終候補</h2><span>'+model+' · '+str(count)+'頭</span></div><p class="help">候補の指数と状態を比較して、購入する馬と買い目を選べます。</p></section>'


def paper_html(view,race_key,paper_decision=None):
    from .paper_betting import build,html
    return html(paper_decision or build(decision_view(view),view[0]['mode'] if view else 'jra',dict(race_id=race_key)))


def nar_watch_html(view,portable=None):
    try:
        from .nar_research_watch import html
        return html(view,portable)
    except Exception:
        return '<p>NAR研究注目馬：データを確認できません。</p>'


def style_label(value):
    return {'逃':'逃げ','先':'先行','差':'差し','追':'追込','逃げ':'逃げ','先行':'先行','差し':'差し','追込':'追込','自在':'自在'}.get(value,'不明')


def without_market(value):
    return ' / '.join(part for part in str(value or '').split(' / ') if not any(word in part for word in ('市場','人気','オッズ','期待値','反映勝率')))


def mark_sort_value(h):
    from .game_ui_candidate_evidence import MARK_ORDER, normalized_mark
    group={'正式Top5':0,'追加候補':1,'参考注意馬':2,'無印':3}.get(h.get('candidate_group'),3)
    return group*10+MARK_ORDER.get(normalized_mark(h.get('mark')),7)


def name_html(h):
    age=escape(h.get('age','—').replace('セン','セ'))
    badge='<small class="age-three">3歳</small>' if h.get('age3_mixed') else ''
    return escape(h['name'])+' <small class="sex-age">'+age+'</small>'+badge


def sort_controls(mode):
    score='JRAスコア' if mode=='jra' else 'NAR評価スコア'
    options=[('score',score),('no','馬番'),('frame','枠番'),('ability','純能力順位'),('distance','距離指数'),('course','コース指数'),('mark','最終印・区分'),('odds','単勝オッズ'),('popularity','人気順位')]
    return '<div class="lineup-sort"><label>全頭一覧の並び順 <select id="lineup-sort">'+''.join('<option value="'+k+'">'+v+'</option>' for k,v in options)+'</select></label><label>方向 <select id="lineup-direction"><option value="desc">降順</option><option value="asc">昇順</option></select></label></div>'


def decision_view(view):
    """Preserve pre-existing buying inputs while expanding analysis display only."""
    return [dict(h,rank=h.get('_decision_rank',h['rank']),score=h.get('_decision_score',h['score'])) for h in view]
