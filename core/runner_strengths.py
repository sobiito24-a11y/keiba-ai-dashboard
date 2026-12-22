"""Pre-race evidence for the JRA comparison view."""
import math
import re
from datetime import date


LABELS = ("前走", "2走前", "3走前")
TAGS = "能適先末"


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


# Frozen 2026-12-12 JRA flat-race fit. Never fit or calibrate on a displayed race.
WEIGHTS = (-.006912194344640341, .4903945891414239, .423811271470379, .8165458311643201)
KEY = "unified_ai_score_display"


def e_scores(base, features):
    """Return ranking indices, never probabilities. Missing evidence is neutral."""
    if len(base) != len(features) or len(base) < 5:
        return []
    logits = []
    for value in base:
        if type(value) not in (float, int) or not 0 <= value <= 100:
            return []
        p = min(.999, max(.001, value / 100))
        logits.append(-.37382055130595415 + .7321582604607692 * math.log(p / (1-p)))
    used = False
    for tag, weight in zip(TAGS, WEIGHTS):
        values = [_num(f.get(tag)) for f in features]
        field = [v for v in values if v is not None]
        if len(field) < 5:
            continue
        used = True
        for i, v in enumerate(values):
            if v is not None:
                q = (sum(x < v for x in field) + .5 * field.count(v)) / len(field)
                logits[i] += weight * (q - .5)
    return [100 / (1 + math.exp(-z)) for z in logits] if used else []


def apply_e(view):
    """Project the verified base onto a copy of the comparison view only."""
    try:
        if not view or any(h.get("mode") != "jra" or h.get("withdrawn")
                           or h.get("odds") == "取消・除外"
                           or h[KEY]["status"] != "ready" or h.get("e_rank") for h in view):
            return view
        numbers = [int(h["no"]) for h in view]
        if len(set(numbers)) != len(view) or min(numbers) < 1:
            return view
        contexts = [h.get("race_context") or {} for h in view]
        dates = {_day(c.get("race_date") or c.get("date") or c.get("開催日")) for c in contexts}
        if None in dates or len(dates) != 1 or any("障" in str(c.get("surface")) for c in contexts):
            return view
        features = [extract(h) for h in view]
        scores = e_scores([h[KEY]["score"] for h in view], features)
        if not scores:
            return view
        order = sorted(range(len(view)), key=lambda i: (-scores[i], numbers[i]))
        ranks = {i: r for r, i in enumerate(order, 1)}
        full = all(sum(f[t] is not None for f in features) >= 5 for t in TAGS)
        return [dict(h, e_rank=ranks[i], e_full=full,
                     **{KEY: dict(h[KEY], score=scores[i], base_score=h[KEY]["score"])})
                for i, h in enumerate(view)]
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
        return view


def notice(view):
    if not view or view[0].get("mode") != "jra":
        return ""
    leader = next((h for h in view if h.get("e_rank") == 1), None)
    if not leader:
        return '<p class="help">中央E方式は照合・資料不足などで未適用。従来表示を維持しています。</p>'
    detail = "" if leader["e_full"] else "（一部の指標は資料不足のため中立）"
    return (f'<p class="help"><b>中央E方式　本命候補 {int(leader["no"])}番</b>{detail}'
            '　AI評価順に反映。勝率・3着内率・保存予想は従来のままです。</p>')
