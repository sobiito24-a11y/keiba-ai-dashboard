"""Read-only comparisons of the current field, before any user filtering."""
from statistics import median
from decimal import Decimal
from html import escape
from math import isfinite


def numeric(v):
    return type(v) in (int, float) and isfinite(v)


def class_notes(active):
    """Use the same dated and conflict-checked five starts as the class panel."""
    from .class_index_context import display_parse_class, display_relation, _day

    def higher(a, b):
        return display_relation(a[0], b[0], past_date=a[1], current_date=b[1]) == '上位'

    def best(results):
        # Retain separate evidence when two regions cannot be ordered.
        return [a for a in results if not any(higher(b, a) for b in results)]

    wins, places = {}, {}
    unknown_win = False
    for no, row in active.items():
        wins[no], places[no] = [], []
        for run in row.get('recent_class_results', ()):
            finish = run['finish']
            if finish not in (1, 2, 3):
                continue
            parsed = display_parse_class(run['venue'], run['class_label'])
            if finish == 1 and not parsed:
                unknown_win = True
            if parsed:
                result = (parsed, _day(run['date']), finish)
                (wins if finish == 1 else places)[no].append(result)

    labels = {}
    for no in active:
        notes = []
        rivals = [r for other, results in wins.items() if other != no for r in results]
        victories = best(wins[no])
        if not unknown_win and rivals and any(all(higher(w, r) for r in rivals) for w in victories):
            notes.append(('class-lead', '勝ちクラス最上位'))
        podiums = best([p for p in places[no] if all(higher(p, w) for w in victories)])
        for parsed, _, finish in victories + sorted(podiums, key=lambda r: r[2]):
            label = f"{parsed['venue']} {parsed['raw']} {finish}着"
            if ('result', label) not in notes:
                notes.append(('result', label))
        labels[no] = notes
    return labels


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
    results = class_notes(active)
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
        labels.extend(results[no])
        rank = row.get('star_rank')
        if stars >= 4 and numeric(row.get('star')) and numeric(rank) and 1 <= rank <= 3:
            labels.append(('good', f'★同条件{rank:g}位'))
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
