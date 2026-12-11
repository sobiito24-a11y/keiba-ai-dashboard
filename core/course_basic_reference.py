"""Read-only base_mix comparison reference, frozen through 2026-12-10.

Same seven features and rank normalization as the archived run.py study.
Final coefficients refit on the 397 JRA / 2325 NAR eligible races.
This is a newly frozen research reference, not the historical daily model.
No retroactive prediction: dates through the training cutoff are unavailable.
No prediction changes or selection recommendations.
"""
from math import exp, isfinite
from .jockey_positive import identity

COEFFICIENTS = {
    "jra": (-4.502703533, (1.422362404,.786177415,.715499582,1.338595239,.094530192,.758125917,.231089570,0,.170670744,-.083285617,-.353414702,.002282280,-.048187522,.204333717)),
    "nar": (-4.768222960, (2.187936125,1.193286287,.872349679,.773282273,.201014638,1.013430792,.068573583,.623969713,.240242774,.433624944,-.169470374,.089801930,.062869313,.105001320)),
}

def number(x):
    if isinstance(x, bool):
        return None
    try:
        v = float(x)
        return v if isfinite(v) else None
    except (ValueError, TypeError, OverflowError):
        return None

def percentile(values, ascending=True):
    valid = sorted(v for v in values if v is not None)
    n = len(valid)
    if not n:
        return [None] * len(values)
    ranks = {}
    i = 0
    while i < n:
        j = i + 1
        while j < n and valid[j] == valid[i]:
            j += 1
        average = (i + 1 + j) / 2
        ranks[valid[i]] = (average if ascending else n + 1 - average) / n
        i = j
    return [ranks.get(v) for v in values]

def jockey_rate(horse, row):
    rate, n = number(row.get("jockey_place_rate")), number(row.get("jockey_sample_size"))
    if rate is None or n is None:
        ev = horse.get("candidate_evidence") or {}
        audit = (ev.get("audit") or {}).get("jockey") or {}
        jockey = row.get("jockey") or horse.get("jockey")
        if jockey and identity(jockey) == identity(audit.get("current_jockey_name")):
            rate, n = number(audit.get("current_jockey_place_rate")), number(audit.get("current_jockey_sample_size"))
    return rate if n is not None and n >= 20 and rate is not None and 0 <= rate <= 100 else None

def reference_scores(view, rows):
    from .course_evidence_comparison import CUTOFF, day, current_condition, condition, integer
    result = {str(h["no"]): None for h in view}
    if not view:
        return result
    mode = view[0].get("mode")
    if mode not in COEFFICIENTS:
        return result
    features = []
    nos = []
    context = None
    for h in view:
        row = rows[str(h["no"])]
        if row.get("withdrawn"):
            continue
        ctx = h.get("race_context") or {}
        d = day(ctx.get("race_date") or ctx.get("date") or ctx.get("開催日"))
        target = current_condition(h)
        if not d or d <= CUTOFF or not target or h.get("mode") != mode:
            return result
        if context is not None and (d, target) != context:
            return result
        context = (d, target)
        # Keep at most the three dated runs, including unclassified finishes.
        recent = []
        seen = set()
        for run in (h.get("explorer_facts") or {}).get("runs") or ():
            if not isinstance(run, dict):
                continue
            when = day(run.get("date"))
            if not when or when >= d:
                continue
            if when in seen:
                recent = []
                break
            seen.add(when)
            recent.append((when, run))
        recent = [r for _, r in sorted(recent, key=lambda x:x[0], reverse=True)[:3]]
        finishes = [integer(r.get("finish")) for r in recent]
        known = [f for f in finishes if f is not None]
        same = [integer(r.get("finish")) for r in recent if condition(r) == target]
        same = [f for f in same if f is not None]
        ability, corner, distance = number(row.get("ability")), number(row.get("corner")), number(row.get("distance"))
        corner = corner if corner is not None and corner > 0 else None
        features.append([ability, corner, sum(f <= 3 for f in known)/len(known) if known else None,
                         finishes[0] if finishes else None, distance, jockey_rate(h,row),
                         float(any(f <= 3 for f in same)) if same else None])
        nos.append(str(h["no"]))
    # Do not rank an empty, tiny, or partial field by fabricated primary inputs.
    if len(nos) < 4 or any(f[0] is None or f[1] is None for f in features):
        return result
    columns = [percentile([f[i] for f in features], i not in (1,3)) if i < 6
               else [f[i] for f in features] for i in range(7)]
    intercept, coef = COEFFICIENTS[mode]
    for no, values in zip(nos, zip(*columns)):
        x = [v if v is not None else .5 for v in values] + [float(v is None) for v in values]
        logit = intercept + sum(a*b for a,b in zip(coef,x))
        result[no] = 100/(1+exp(-logit))
    return result
