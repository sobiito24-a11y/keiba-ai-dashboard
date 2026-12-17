"""Read-only comparisons of the current field, before any user filtering."""
from statistics import median
from html import escape
from math import isfinite


def numeric(v):
    return type(v) in (int, float) and isfinite(v)


def compare(cells):
    active = {n:r for n,r in cells.items() if not r.get('withdrawn')}
    stars = sum(numeric(r.get('star')) for r in active.values())
    styles = [str(r.get('style') or '')[:1] for r in active.values()]
    known = sum(x in ('逃','先','差','追') for x in styles)
    front = styles.count('逃')
    lead = styles.count('先')
    summary = (f'同場同距離指数 {stars}/{len(active)}頭 ｜ 脚質判明 {known}/{len(active)}頭'
               f' ｜ 逃げ {front}頭・先行 {lead}頭')
    notes = {}
    for no,row in active.items():
        rivals = [r.get('ability') for n,r in active.items() if n != no]
        ability = row.get('ability')
        labels = []
        if numeric(ability) and rivals and all(map(numeric,rivals)):
            mid = median(rivals)
            delta = round(ability-mid, 2)
            labels.append(('neutral', f'相手中央値 {mid:g}'))
            labels.append(('neutral', f'差 {delta:+g}'))
        else:
            labels.append(('missing','相手差 未取得'))
        rank = row.get('star_rank')
        if not numeric(row.get('star')) or not numeric(rank):
            labels.append(('missing','適性指数不明'))
        elif stars >= 4 and 1 <= rank <= 3:
            labels.append(('good','好材料・同条件指数上位'))
        if numeric(row.get('rest_days')) and row['rest_days'] >= 70:
            labels.append(('watch','要確認・休み明け'))
        if str(row.get('body_range_status') or '').startswith('連対時範囲より'):
            labels.append(('watch','要確認・体重範囲外'))
        if not any(numeric(row.get(k)) for k in ('nar_body_weight','jra_body_weight')):
            labels.append(('missing','当日体重未確認'))
        if not numeric(row.get('corner')):
            labels.append(('missing','4角想定不明'))
        elif front >= 2 and str(row.get('style') or '').startswith('逃'):
            labels.append(('watch','要確認・逃げ複数'))
        notes[no] = '<div class="axis-notes">'+''.join(
            f'<span class="axis-{kind}">{escape(label)}</span>' for kind,label in labels)+'</div>'
    return summary, notes
