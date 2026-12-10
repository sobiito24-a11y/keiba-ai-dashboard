"""Read-only course research and evidence for the live comparison UI.

Historical comparison through 2026-12-10, 4 methods, same race set.
Never changes the forecast, saved grades, marks, or manual selection.
"""
from collections.abc import Mapping
from datetime import date
from html import escape
import re
import unicodedata

# Race count, wide BOX hits: ability, corner, saved AI, basic composite.
COURSES = {
    '佐賀 ダ 1300': (36, 22, 23, 25, 23),
    '佐賀 ダ 1400': (86, 54, 53, 58, 59),
    '名古屋 ダ 1500': (109, 56, 54, 60, 57),
    '園田 ダ 1230': (32, 20, 16, 21, 22),
    '園田 ダ 1400': (104, 55, 70, 62, 60),
    '大井 ダ 1200': (36, 13, 22, 21, 16),
    '大井 ダ 1600': (36, 19, 13, 21, 21),
    '川崎 ダ 1400': (30, 12, 15, 16, 19),
    '水沢 ダ 1400': (37, 19, 15, 17, 20),
    '盛岡 ダ 1400': (45, 24, 20, 23, 26),
    '笠松 ダ 1400': (57, 36, 33, 35, 34),
    '船橋 ダ 1200': (31, 18, 12, 14, 18),
    '金沢 ダ 1400': (56, 35, 39, 41, 40),
    '金沢 ダ 1500': (61, 34, 32, 37, 40),
    '門別 ダ 1000': (54, 36, 23, 34, 38),
    '門別 ダ 1200': (33, 19, 18, 21, 21),
    '高知 ダ 1300': (37, 23, 22, 27, 31),
    '高知 ダ 1400': (34, 16, 18, 21, 22),
    '高知 ダ 1600': (32, 20, 18, 23, 23),
}
METHODS = ('純能力', '4角想定', '保存済みAI評価', '基本複合（研究）')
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

def best_course(horse):
    key = current_condition(horse)
    if horse.get('mode') != 'nar' or not key:
        return None
    data = COURSES.get(' '.join(map(str, key)))
    if not data or data[0] < 30:
        return None
    n, *hits = data
    # Fixed tie rule: simpler single material first; no future winner guarantee.
    winner = max(range(len(hits)), key=hits.__getitem__)
    return dict(method=METHODS[winner], hits=hits[winner], races=n,
                rate=100*hits[winner]/n)

def course_html(view):
    if not view:
        return ''
    h = view[0]
    key = current_condition(h)
    label = ' '.join(map(str, key))+'m' if key else 'コース未確認'
    best = best_course(h)
    ctx = mapping(h.get('race_context'))
    target = day(ctx.get('race_date') or ctx.get('date') or ctx.get('開催日'))
    prefix = '<section class="overview-accordion" id="course-research-best" style="padding:12px;margin:8px 0"><strong>コース研究｜'+escape(label)+'</strong>'
    if best is None:
        return prefix+'<p class="help">比較30R以上の研究データなし。評価方式は固定しません。</p></section>'
    note = '開催後の研究情報（当時の発走前情報ではありません）。' if not target or target <= CUTOFF else ''
    return (prefix+'<p style="margin:6px 0"><b>'+escape(best['method'])+'</b>　'
            +f'<strong>{best["rate"]:.1f}%</strong> <small>（{best["hits"]}/{best["races"]}R）</small></p>'
            +'<p class="help">過去の3頭ワイドBOX的中率・4方式比較の最高観測値。2026/12/10までの研究。'
            +'同率は単純な方式優先。回収率・今後の精度を保証しません。'+note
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
            now = next((x for k in ('raw_class_text','race_data2','race_name','レース名')
                        if (x:=parse_class(current[0], ctx.get(k)))), None)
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
    ('evidence_ai_points','AI馬券内参考値（未校正）','number'),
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
    at = next((i+1 for i,s in enumerate(visible) if s['key']=='ability'),len(visible))
    visible[at:at] = [dict(key=k,label=l,type=t) for k,l,t in NEW_COLUMNS[:2]]
    at = next((i for i,s in enumerate(visible) if s['key']=='condition_attention'),len(visible))
    visible[at:at] = [dict(key=k,label=l,type=t) for k,l,t in NEW_COLUMNS[2:]]
    rows = {str(k):dict(v) for k,v in cells.items()}
    for horse in view:
        row = rows[str(horse['no'])]
        row.update(evidence(horse,row))
    return visible,rows

def evidence_cell(row,key):
    v = row.get(key)
    if v is None:
        return '<span class="missing-cell">未取得</span>'
    if key == 'evidence_ai_points':
        rank = integer(row.get('independent_ai_rank'))
        return f'<b class="independent-ai-points">{v:.1f}</b><small class="independent-ai-position">({rank}位)</small>' if rank else f'<b class="independent-ai-points">{v:.1f}</b><small>参考値</small>'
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


def horse_evidence_html(row):
    return ('<section class="detail-course-evidence"><h4>今回の好走根拠比較</h4>'
            + '<dl>' + ''.join('<dt>'+escape(label)+'</dt><dd>'+evidence_cell(row,key)+'</dd>' for key,label,_ in NEW_COLUMNS)
            + '</dl><p class="help">観測済みの情報のみ。加点・自動選出は行いません。</p></section>')
