"""Read-only comparisons of the current field, before any user filtering."""
from statistics import median
from decimal import Decimal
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
    scores = [r.get('ability') for r in active.values()]
    mid = (median([Decimal(str(x)) for x in scores])
           if scores and all(map(numeric, scores)) else None)
    for no,row in active.items():
        labels = []
        if mid is not None:
            delta = Decimal(str(row['ability'])) - mid
            base = format(mid, '.2f').rstrip('0').rstrip('.')
            signed = format(delta, '+.2f').rstrip('0').rstrip('.') if delta else '±0'
            labels.append(('neutral', f'全頭中央値（{base}）{signed}'))
        else:
            labels.append(('missing','全頭中央値 未取得'))
        rank = row.get('star_rank')
        if not numeric(row.get('star')) or not numeric(rank):
            labels.append(('missing','適性指数不明'))
        elif stars >= 4 and 1 <= rank <= 3:
            labels.append(('good',f'好材料・同条件指数{rank}位'))
        if numeric(row.get('rest_days')) and row['rest_days'] >= 70:
            labels.append(('watch',f"休み明け・{row['rest_days']}日ぶり"))
        if str(row.get('body_range_status') or '').startswith(('上限より','下限より')):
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
