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
        # Distance from the published top-two band, not change from last start.
        for key in ('nar_body_weight', 'jra_body_weight'):
            kg, lo, hi = (row.get(key+suffix) for suffix in ('', '_min', '_max'))
            if not all(map(numeric, (kg, lo, hi))) or lo > hi:
                continue
            n = row.get(key+'_paired_count')
            if n in (0, 1) or (lo == hi and n is None):
                continue
            if max(kg-hi, lo-kg) >= 15:
                labels.append(('watch', f'連対時{"上限" if kg>hi else "下限"}比 {kg-hi if kg>hi else kg-lo:+g}kg'))
                break
        if not any(numeric(row.get(k)) for k in ('nar_body_weight','jra_body_weight')):
            labels.append(('missing','当日体重未確認'))
        if not numeric(row.get('corner')):
            labels.append(('missing','4角想定不明'))
        notes[no] = '<div class="axis-notes">'+''.join(
            f'<span class="axis-{kind}">{escape(label)}</span>' for kind,label in labels)+'</div>'
    return summary, notes
