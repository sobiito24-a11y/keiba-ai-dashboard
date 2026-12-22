"""JRA/NAR display only. No odds, prediction fields or target-race results."""
import math
import re
from datetime import date
from html import escape

LABELS = ("前走", "2走前", "3走前")
TAGS = "能適先末"
INFO = ("タイム指数の平均と最高", "同じ芝・ダートでの同距離または同場の成績",
        "前方確保と粘り", "上がり3Fの相対順位")
# Render the secondary metric as an icon, distinct from the formal tip text.
RING = ('<i aria-label="二重丸" style="display:inline-block;box-sizing:border-box;'
        'width:11px;height:11px;border:4px double #007569;border-radius:50%;'
        'vertical-align:middle"></i>')
LEGEND = (
    '<details class="runner-strength-key" style="font-size:12px;margin:4px 0">'
    '<summary>馬体重横の4項目　★ 上位10%　' + RING + ' 次の20%　－ 資料不足</summary>'
    '近3走の参考情報。能＝タイム指数、適＝同じ芝・ダートでの同場または同距離の着順、'
    '先＝序盤と4角の位置＋先行粘り（序盤不明時は4角のみ）、末＝上がり順位。'
    '各項目5頭以上で比較し、同点は平均順位。空欄は強調なし。勝率やAI順位は変わりません。</details>'
)


def _day(value):
    try:
        return date.fromisoformat(str(value).strip().split("T")[0].replace("/", "-").replace(".", "-"))
    except ValueError:
        return None


def _num(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(re.sub(r"(頭|位|着|m)$", "", str(value).strip()))
        return n if math.isfinite(n) else None
    except ValueError:
        return None


def _mean(values):
    return sum(values) / len(values) if values else None


def _recent(facts, ctx):
    today = _day(ctx.get("race_date") or ctx.get("date") or ctx.get("開催日"))
    if not today:
        return []
    slots = {}
    for run in facts.get("runs") or []:
        if not isinstance(run, dict) or run.get("label") not in LABELS:
            continue
        when = _day(run.get("date"))
        if not when:
            continue
        if when >= today or run["label"] in slots:
            return []
        slots[run["label"]] = (when, run)
    ordered = [slots[k] for k in LABELS if k in slots]
    if any(a[0] <= b[0] for a, b in zip(ordered, ordered[1:])):
        return []
    return [run for _, run in ordered]


def extract(horse):
    facts = horse.get("explorer_facts") or {}
    now = facts.get("current_condition") or {}
    surface = str(now.get("surface")).replace("ダート", "ダ")
    distance = _num(now.get("distance"))
    venue = now.get("venue")
    times, fit, late, early, hold = [], [], [], [], []
    for run in _recent(facts, horse.get("race_context") or {}):
        t = _num(run.get("time_index"))
        if t is not None:
            times.append(t)
        finish = _num(run.get("finish"))
        if (surface in ("芝", "ダ") and surface == str(run.get("surface")).replace("ダート", "ダ")
                and finish and 1 <= finish <= 18):
            same = distance and distance == _num(run.get("distance"))
            here = venue and venue not in ("未取得", "－", "—", "-") and venue == run.get("venue")
            if same or here:
                value = 1 if finish <= 3 else .25 if finish <= 5 else 0
                fit.append(value * (1 if same and here else .8))
        n = _num(run.get("past_head_count")) or _num(run.get("past_late3f_field"))
        if not n or not 3 <= n <= 18:
            continue
        rank = _num(run.get("past_late3f_rank"))
        if rank and 1 <= rank <= n:
            late.append(1 - (rank - .5) / n)
        seq = str(run.get("passing_order") or "").strip()
        order = []
        if re.fullmatch(r"\d{1,2}(?:[-‐－→\s]+\d{1,2}){1,3}", seq):
            order = [int(i) for i in re.findall(r"\d+", seq)]
        corner = _num(run.get("past_corner4")) or (order[-1] if order else None)
        if corner and 1 <= corner <= n:
            first = order[0] if order and 1 <= order[0] <= n and order[-1] == corner else corner
            early.append(1 - ((first + corner) / 2 - .5) / n)
            if (corner - .5) / n <= .30 and finish and 1 <= finish <= n:
                hold.append(int(finish <= 3))
    stay = (sum(hold) + .5) / (len(hold) + 2)
    return dict(能=(_mean(times) + max(times)) / 2 if times else None,
                適=sum(fit) / (len(fit) + 1) if fit else None,
                先=.55 * _mean(early) + .45 * stay if early else None,
                末=_mean(late), kept=sum(hold), checked=len(hold))


def _mark(value, field):
    if value is None or len(field) < 5:
        return "－"
    q = (sum(x > value for x in field) + .5 * field.count(value)) / len(field)
    return "★" if q < .1 else "◎" if q < .3 else ""


def _badge(row, fields):
    parts = []
    for key, desc in zip(TAGS, INFO):
        mark = _mark(row[key], fields[key])
        if key == "先" and row["checked"]:
            desc += f"（4角前方から3着内 {row['kept']}/{row['checked']}走）"
        title = escape(desc + "・" + {"－": "資料不足", "": "強調なし"}.get(mark, mark))
        color = {"★": "#936100", "◎": "#007569"}.get(mark, "#526579")
        icon = RING if mark == "◎" else mark
        parts.append(
            '<span style="min-width:0;text-align:center;background:#f3f6f8;border-radius:3px;'
            f'font:600 11px/13px sans-serif;color:#425060" title="{title}" aria-label="{title}">{key}'
            f'<b style="display:block;height:14px;font:700 12px/14px sans-serif;color:{color}">{icon}</b></span>')
    return ('<span class="runner-strengths" style="display:grid;grid-template-columns:repeat(4,1fr);'
            'width:min(100%,100px);gap:2px;margin:2px auto">' + "".join(parts) + '</span>')


def badges(view, cells):
    if not view or view[0].get("mode") not in ("jra", "nar"):
        return {}
    rows = {str(h["no"]): extract(h) for h in view
            if not cells.get(str(h.get("no")), {}).get("withdrawn") and not h.get("withdrawn")}
    fields = {k: [r[k] for r in rows.values() if r[k] is not None] for k in TAGS}
    return {no: _badge(r, fields) for no, r in rows.items()}


def beside(value_html, badge_html):
    """Keep the original field and its sort key, sharing one horizontal row."""
    if not badge_html:
        return value_html
    return ('<span class="runner-strengths-pair" style="display:grid;'
            'grid-template-columns:minmax(0,1fr) 68px;gap:4px;align-items:center">'
            '<span style="min-width:0">' + value_html + '</span>' + badge_html + '</span>')
