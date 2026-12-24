"""Read-only course research and evidence for the live comparison UI.

Historical comparison through 2026-12-10, 4 methods, same race set.
Never changes the forecast, saved grades, marks, or manual selection.
"""
from collections.abc import Mapping
from datetime import date
from html import escape
import re
import unicodedata

from .course_research_data import COURSES
from .course_basic_reference import reference_scores

METHODS = ('純能力', '4角想定', '独立AI馬券内参考値', '基本複合（研究）')
SORT_KEYS = ('ability', 'corner', 'evidence_ai_points', 'evidence_base_mix')

CUTOFF = date(2026, 12, 10)

def mapping(v):
    return v if isinstance(v, Mapping) else {}

def norm(v):
    return unicodedata.normalize('NFKC', str(v or '')).strip()

def day(v):
    try:
        return date.fromisoformat(norm(v).replace('/', '-')[:10])
    except ValueError:
        return None

def condition(v):
    v = mapping(v)
    venue = norm(v.get('venue') or v.get('racecourse') or v.get('競馬場')).removesuffix('競馬場')
    surface = {'芝':'芝', 'ダ':'ダ', 'ダート':'ダ'}.get(norm(v.get('surface') or v.get('芝ダート')))
    raw = norm(v.get('distance') or v.get('距離'))
    m = re.fullmatch(r'([1-9][0-9]{2,3})(?:\.0)?\s*m?', raw)
    return (venue, surface, int(m[1])) if venue and surface and m else None

def current_condition(horse):
    return condition(mapping(horse.get('explorer_facts')).get('current_condition')) or condition(horse.get('race_context'))

def course_record(horse):
    key = current_condition(horse)
    return COURSES.get((horse.get('mode'), *key)) if key else None

def best_course(horse):
    data = course_record(horse)
    if not data or not data[1]:
        return None
    total, n, *hits = data
    winner = max(range(len(hits)), key=hits.__getitem__)
    return dict(method=METHODS[winner], sort_key=SORT_KEYS[winner], hits=hits[winner],
                races=n, total=total, rate=100*hits[winner]/n, provisional=n<30)

def jra_sort_reference(view, cells=None):
    """Choose one *display sort*, not a horse, from the existing common sample."""
    if not view or view[0].get('mode') != 'jra':
        return None
    h = view[0]
    key = current_condition(h)
    local = course_record(h)
    if local and local[1] >= 30:
        n, hits = local[1], local[2:]
        scope = '同コース'
    else:
        surface = key[1] if key else None
        source = [row for (mode, _, s, _), row in COURSES.items()
                  if mode == 'jra' and row[1] and s == surface]
        scope = '中央芝' if surface == '芝' else '中央ダート'
        if sum(row[1] for row in source) < 30:
            source = [row for (mode, _, _, _), row in COURSES.items()
                      if mode == 'jra' and row[1]]
            scope = '中央全体'
        n = sum(row[1] for row in source)
        hits = tuple(sum(row[i] for row in source) for i in range(2, 6))
    if n < 30:
        return None
    # A historical rate is meaningful only as a comparison of the same
    # four methods on the same races. Never substitute a different metric.
    ordered = sorted(range(4), key=lambda i: (-hits[i], i))
    available = set(range(4))
    if cells is not None:
        from .course_basic_reference import number
        active = [cells.get(str(x['no']), {}) for x in view
                  if not cells.get(str(x['no']), {}).get('withdrawn')]
        available = {i for i, name in enumerate(SORT_KEYS)
                     if len(active) >= 4 and all(number(r.get(name)) is not None
                         and (name != 'corner' or number(r.get(name)) > 0)
                         for r in active)}
    winner = next((i for i in ordered if i in available), None)
    if winner is None:
        return None
    return dict(method=METHODS[winner], sort_key=SORT_KEYS[winner],
                direction='昇順' if winner == 1 else '降順',
                scope=scope, hits=hits[winner], races=n, rate=100*hits[winner]/n,
                fallback=winner != ordered[0])


def jra_sort_html(view, cells, prefix, note):
    ref = jra_sort_reference(view, cells)
    h = view[0]
    record = course_record(h)
    local = (f'同コース：結果照合 {record[0]}R・共通比較 {record[1]}R。'
             if record else '同コース：研究データなし。')
    if ref is None:
        return (prefix + '<p><b>並び順の目安：判定保留</b></p>'
                + '<p class="help">' + local
                + '比較可能な評価値が全頭分揃っていません。' + note + '</p></section>')
    missing = '最高成績の方式が未取得のため、利用可能な次点を表示。' if ref['fallback'] else ''
    model = ('基本複合の的中率は過去の時系列検証値（現行固定再学習値そのものの実績ではありません）。'
             if ref['sort_key'] == 'evidence_base_mix' else
             '独立AIは未校正の参考値。' if ref['sort_key'] == 'evidence_ai_points' else '')
    return (prefix + '<p style="margin:6px 0"><b>最初に見る並び順：'
            + escape(ref['method']) + '（' + ref['direction'] + '）</b></p>'
            + '<p style="margin:4px 0">' + ref['scope'] + 'の比較実績　'
            + f'<strong>{ref["rate"]:.1f}%</strong> <small>（{ref["hits"]}/{ref["races"]}R）</small></p>'
            + '<p class="help">' + local
            + ('30R未満のため同コースではなく集計の暫定目安。' if ref['scope'] != '同コース' else '')
            + missing + '過去の3頭ワイドBOX的中率・4方式共通比較（2026/12/10まで）。'
            + model + note + '並び順・方向は上記を手動選択。評価点・選択馬は変更しません。'
            + '</p></section>')


def course_html(view, cells=None):
    if not view:
        return ''
    h = view[0]
    key = current_condition(h)
    label = ' '.join(map(str, key))+'m' if key else 'コース未確認'
    from .lineup_mark_display import lineup_mark_status
    status = lineup_mark_status(view, cells)
    if status is not None:
        # Old course statistics used a different objective (three-horse hit
        # rate), excluded unified marks and cannot recommend a competing sort.
        return ('<section class="overview-accordion" id="course-research-best" style="padding:12px;margin:8px 0">'
                '<strong>統一予想｜'+escape(label)+'</strong>'
                '<p class="help">予想印順を基本とします。旧コース別ソート比較は統一印との共通条件で未検証のため、推奨並び順には使用しません。個別指標は参考比較用です。</p></section>')
    best = best_course(h)
    ctx = mapping(h.get('race_context'))
    target = day(ctx.get('race_date') or ctx.get('date') or ctx.get('開催日'))
    prefix = '<section class="overview-accordion" id="course-research-best" style="padding:12px;margin:8px 0"><strong>コース研究｜'+escape(label)+'</strong>'
    if h.get('mode') == 'jra':
        note = '開催後の研究情報（当時の発走前情報ではありません）。' if not target or target <= CUTOFF else ''
        return jra_sort_html(view, cells, prefix, note)
    if best is None:
        record = course_record(h)
        detail = f'結果照合 {record[0]}R・共通比較 0R。' if record else '該当コースの研究データなし。'
        return prefix+'<p class="help">未検証：'+detail+'評価方式は固定しません。</p></section>'
    note = '開催後の研究情報（当時の発走前情報ではありません）。' if not target or target <= CUTOFF else ''
    sample = '参考値・比較30R未満。' if best['provisional'] else ''
    model_note = ('基本複合は同じ7材料を使用した12/10までの固定再学習参考値。'
                  '過去開催・入力不足では未取得。過去の学習値と同一ではありません。'
                  if best['sort_key'] == 'evidence_base_mix' else
                  '独立AI馬券内参考値は未校正。' if best['sort_key']=='evidence_ai_points' else '')
    return (prefix+'<p style="margin:6px 0"><b>'+escape(best['method'])+'</b>　'
            +f'<strong>{best["rate"]:.1f}%</strong> <small>（{best["hits"]}/{best["races"]}R）</small></p>'
            +'<p class="help">'+sample+'過去の3頭ワイドBOX的中率・4方式比較の最高観測値。2026/12/10までの研究。'
            +'同率は単純な方式優先。回収率・今後の精度を保証しません。'+note+model_note
            +'配点・並び順・選択馬は変更しません。</p></section>')

def integer(v):
    m = re.fullmatch(r'([1-9]\d*)(?:\.0|着)?', norm(v))
    return int(m[1]) if m else None

def seconds(v):
    m = re.fullmatch(r'(\d{1,2}):([0-5]\d\.\d{1,2})', norm(v))
    if not m:
        return None
    s = int(m[1])*60+float(m[2])
    return s if 30 <= s <= 420 else None

def observed_runs(horse):
    ctx = mapping(horse.get('race_context'))
    cutoff = day(ctx.get('race_date') or ctx.get('date') or ctx.get('開催日'))
    if not cutoff:
        return []
    runs = mapping(horse.get('explorer_facts')).get('runs') or ()
    seen = set()
    selected = []
    for run in runs:
        if not isinstance(run, Mapping):
            continue
        d = day(run.get('date'))
        if not d or d >= cutoff or not integer(run.get('finish')):
            continue
        if d in seen:
            return []
        seen.add(d)
        selected.append((d, run))
    return [run for _,run in sorted(selected,key=lambda x:x[0],reverse=True)[:3]]

def evidence(horse, row):
    current = current_condition(horse)
    clocks, ranks = [], []
    for run in observed_runs(horse):
        rank = integer(run.get('past_late3f_rank'))
        field = integer(run.get('past_late3f_field'))
        try:
            late = float(run.get('past_late3f_seconds'))
        except (ValueError, TypeError):
            late = None
        heads = integer(run.get('past_head_count'))
        t = seconds(run.get('finish_time'))
        if rank and field and 1 < field <= 40 and rank <= field and (heads is None or heads == field) and late is not None and 20 <= late <= 70 and (t is None or late < t):
            ranks.append(rank)
        if current and condition(run) == current and norm(run.get('past_going')) == '良' and t is not None:
            clocks.append(t)
    cls = row.get('condition_attention')
    if not cls:
        # Only compare explicitly parsed classes; do not guess inter-track tiers.
        from .class_index_context import parse_class, compare_admin, past_class_index_rows
        ctx = mapping(horse.get('race_context'))
        if current:
            title = parse_class(current[0], ctx.get('race_name') or ctx.get('レース名'))
            # Explicit age-limited title takes precedence over an inferred legacy class.
            now = (title if horse.get('mode') == 'nar' and title and title['kind'] == 'age_limited'
                   else next((x for k in ('raw_class_text','race_data2','race_name','レース名')
                              if (x:=parse_class(current[0], ctx.get(k)))), None))
            good = {norm(run.get('label')): integer(run.get('finish')) for run in observed_runs(horse)}
            if now:
                labels = []
                for past in past_class_index_rows(horse):
                    finish = good.get(norm(past.get('label')))
                    if not finish or finish > 3:
                        continue
                    relation = compare_admin(past.get('class_context'),now)
                    if relation:
                        labels.append(relation+' '+str(finish)+'着')
                cls = '／'.join(dict.fromkeys(labels)) or None
    ai = row.get('independent_ai_sabcd_score')
    return dict(evidence_ai_points=(ai*100 if type(ai) in (float,int) and 0<=ai<=1 else None),
                evidence_formal_rank=row.get('rank'),
                evidence_class=cls,
                evidence_late_count=sum(r<=3 for r in ranks) if ranks else None,
                evidence_late_n=len(ranks), evidence_late_ranks='・'.join(map(str,ranks)),
                evidence_clock=min(clocks) if clocks else None,
                evidence_clock_n=len(clocks))

NEW_COLUMNS = (
    ('evidence_ai_points','独立AI馬券内参考値','number'),
    ('evidence_formal_rank','正式評価順位','rank'),
    ('evidence_class','クラス好走','text'),
    ('evidence_late_count','末脚（上がり3位内）','number'),
    ('evidence_clock','同条件時計（良）','number'),
)

def live_projection(view, schema, cells):
    # Storage/audit data remain untouched. Only live presentation changes.
    hidden = {'research_sabcd','research_sabcd_old','research_sabcd_reason',
              'research_sabcd_score','research_sabcd_sort','research_sabcd_weight_class_score',
              'research_sabcd_weight_class_normalized','research_sabcd_weight_class_reason',
              'unified_trial_points','unified_trial_rank','independent_ai_points'}
    visible = [dict(s) for s in schema if s['key'] not in hidden]
    for s in visible:
        if s['key'] == 'ability':
            s['table_hidden'] = False
            s['label'] = METHODS[0]
    at = next((i+1 for i,s in enumerate(visible) if s['key']=='ability'),len(visible))
    visible[at:at] = [dict(key=k,label=l,type=t) for k,l,t in NEW_COLUMNS[:2]]
    visible.insert(at+2, dict(key=SORT_KEYS[3], label=METHODS[3], type='number'))
    at = next((i for i,s in enumerate(visible) if s['key']=='condition_attention'),len(visible))
    visible[at:at] = [dict(key=k,label=l,type=t) for k,l,t in NEW_COLUMNS[2:]]
    rows = {str(k):dict(v) for k,v in cells.items()}
    for horse in view:
        row = rows[str(horse['no'])]
        row.update(evidence(horse,row))
    from .unified_ai_score import active, displayed_score
    if active(view):
        # Retain factual indices and observed race materials, not alternate
        # model rankings or research candidates. Internal score stays intact;
        # the full-field display rank stays sortable but is not shown under the horse name.
        retired = {"rank","score","reference_score","current_form_rank","current_form_review",
                   "nar_hybrid_score","nar_hybrid_rank","nar_hybrid_reason",
                   "ai_memo","frozen_review","frozen_review_reason",
                   "evidence_ai_points","evidence_formal_rank","evidence_base_mix",
                   "independent_ai_rank","unified_sabcd_rank","unified_sabcd_status"}
        visible = [s for s in visible if s["key"] not in retired
                   and not s["key"].startswith(("research_", "unified_trial_", "independent_ai_", "unified_sabcd_"))]
        from .game_race_ui import ai_evaluation_ranks
        visible.insert(0, dict(key="unified_ai_display_rank",label="AI評価順",type="rank",table_hidden=True))
        for h in view:
            no = str(h["no"])
            rows[no]["withdrawn"] = bool(rows[no].get("withdrawn")) or h.get("withdrawn") is True
            rows[no]["unified_ai_score"] = displayed_score(h, withdrawn=rows[no]["withdrawn"])
            for k in retired:
                if k.startswith("evidence_"):
                    rows[no].pop(k,None)
        ranks = ai_evaluation_ranks({no: row["unified_ai_score"] for no, row in rows.items()})
        for no, row in rows.items():
            row["unified_ai_display_rank"] = ranks.get(no)
        return visible,rows
    for no, score in reference_scores(view, rows).items():
        rows[no][SORT_KEYS[3]] = score
    from .lineup_mark_display import lineup_mark_status, mark_order
    if lineup_mark_status(view, rows) in ("axis", "no_axis"):
        visible.insert(0, dict(key="unified_mark_order", label="予想印順", type="rank", table_hidden=True))
        for h in view:
            no = str(h["no"])
            rows[no]["unified_mark_order"] = mark_order(h, withdrawn=bool(rows[no].get("withdrawn")))
    return visible,rows

def evidence_cell(row,key):
    v = row.get(key)
    if v is None:
        return '<span class="missing-cell">未取得</span>'
    if key == 'evidence_ai_points':
        rank = integer(row.get('independent_ai_rank'))
        return f'<b class="independent-ai-points">{v:.1f}</b><small class="independent-ai-position">({rank}位)</small>' if rank else f'<b class="independent-ai-points">{v:.1f}</b><small>参考値</small>'
    if key == 'evidence_base_mix':
        return f'<b>{v:.1f}</b><small>研究・未校正</small>'
    if key == 'evidence_formal_rank':
        return escape(str(v))+'位'
    if key == 'evidence_late_count':
        return f'<b>{v}/{row["evidence_late_n"]}</b><small>順位 '+escape(row['evidence_late_ranks'])+'</small>'
    if key == 'evidence_clock':
        m,s=divmod(round(v*10),600)
        return f'<b>{m}:{s/10:04.1f}</b><small>{row["evidence_clock_n"]}走確認</small>'
    return escape(str(v))

def evidence_tabs(view, cells):
    if not view:
        return ''
    parts = ['<section class="overview-accordion" style="margin:8px 0;padding:8px"><strong>実績比較</strong>']
    for key,label,_ in NEW_COLUMNS[2:]:
        entries=[]
        for horse in view:
            row=cells[str(horse['no'])]
            entries.append((horse,row))
        entries.sort(key=lambda x:integer(x[0].get('no')) or 999)
        if key == 'evidence_clock':
            entries.sort(key=lambda x:(x[1].get(key) is None,x[1].get(key) or 0))
        elif key == 'evidence_late_count':
            entries.sort(key=lambda x:(x[1].get(key) is None,-(x[1].get(key) or 0),-x[1].get('evidence_late_n',0)))
        parts.append('<details><summary>'+escape(label)+'</summary><ul style="list-style:none;padding:0">')
        for horse,row in entries:
            parts.append('<li style="display:flex;justify-content:space-between;gap:8px;padding:4px"><span>'+escape(str(horse.get('no'))+' '+str(horse.get('name') or ''))+'</span><span>'+evidence_cell(row,key)+'</span></li>')
        parts.append('</ul></details>')
    parts.append('<p class="help">確認済みの近3走。時計は同場・同距離・同馬場種別・良馬場のみ。馬場差・斤量差未補正。欠損は未取得、加点なし。</p></section>')
    return ''.join(parts)


def horse_evidence_html(row, *, score_only=False):
    return ('<section class="detail-course-evidence"><h4>今回の好走根拠比較</h4>'
            + '<dl>' + ''.join('<dt>'+escape(label)+'</dt><dd>'+evidence_cell(row,key)+'</dd>' for key,label,_ in (NEW_COLUMNS[2:] if score_only else NEW_COLUMNS))
            + ('</dl><p class="help">観測済みの実績のみ。</p></section>' if score_only else '</dl><p class="help">観測済みの情報のみ。独立AIは未校正。加点・自動選出は行いません。</p></section>') )
