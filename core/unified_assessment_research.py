"""Research-only single-axis feature extraction and presentation helpers.

No model scoring, rank promotion, UI hookup, wagering logic or archive writes.
Inputs must be pre-race and independently date-verified by the caller.
"""
from datetime import date
from collections.abc import Mapping
from math import isfinite
import re


def _day(x):
    try:
        return date.fromisoformat(str(x)[:10])
    except (TypeError, ValueError):
        return None


def _distance(x):
    m = re.fullmatch(r"([1-9]\d{2,3})(?:m)?", str(x or "").strip())
    return int(m[1]) if m else None


def _surface(x):
    return {"ダ":"ダ", "ダート":"ダ", "芝":"芝", "障":"障", "障害":"障"}.get(str(x))


def _condition(x):
    if not isinstance(x, Mapping):
        return None
    venue = x.get("venue")
    surf = _surface(x.get("surface"))
    dist = _distance(x.get("distance"))
    return (venue, surf, dist) if venue not in (None,"","未取得","不明") and surf and dist else None


def exact_course_history(current, runs, *, race_date):
    """Count exact condition starts/top3 and unresolved slots, not a bonus.

    Every run must carry date_verified=True from a separately checked source.
    Only explicitly verified pre-race records can support the feature.
    """
    target = _condition(current)
    today = _day(race_date)
    slots = list(runs or ())
    if len(slots)>3:
        raise ValueError("expected no more than three run slots")
    if not target or not today:
        return dict(starts=None, top3=None, unknown=3)
    starts = top3 = 0
    unknown = 3-len(slots)
    seen = set()
    for r in slots:
        if not isinstance(r, Mapping):
            unknown += 1
            continue
        d = _day(r.get("date"))
        rid = str(r.get("race_id") or "")
        if not rid or rid in seen or r.get("date_verified") is not True or not d or d>=today:
            unknown += 1
            continue
        seen.add(rid)
        condition = _condition(r)
        if condition is None:
            unknown += 1
            continue
        if condition != target:
            continue
        f = str(r.get("finish") or "").strip()
        if f in ("取消","除外"):
            continue
        m = re.fullmatch(r"([1-9]\d?)(?:着)?",f)
        if m:
            starts += 1
            top3 += int(m[1]) <= 3
        elif f in ("中止","競走中止","失格"):
            starts += 1
        else:
            unknown += 1
    return dict(starts=starts, top3=top3, unknown=unknown)


def score_proximity(scores, *, display_width):
    """Flag neighboring scores within a caller-defined visual width.

    This is only a presentation hint in score points, not a confidence interval,
    equivalence relation, rank change, model prediction or learned threshold.
    """
    if not isfinite(display_width) or display_width < 0:
        raise ValueError("invalid width")
    ordered=[]
    for horse_no, value in scores.items():
        if isinstance(value,bool):
            raise ValueError("invalid score")
        score=float(value)
        if not isfinite(score) or not 0<=score<=100:
            raise ValueError("invalid score")
        ordered.append((horse_no,score))
    ordered.sort(key=lambda x:(-x[1],int(x[0])))
    result=[]
    for i,(horse_no,score) in enumerate(ordered):
        gap = None if i==0 else ordered[i-1][1]-score
        result.append(dict(horse_no=horse_no, score=score, rank=i+1,
                           gap_to_previous=gap,
                           near_previous=gap is not None and gap<=display_width))
    return result
