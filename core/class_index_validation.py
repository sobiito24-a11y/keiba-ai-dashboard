"""Read-only, race-level comparison of frozen baseline and shadow scores.
Scores are 0..1 three-place model outputs, NOT guaranteed calibrated probabilities.
All dates and results must be independently sourced. No training or live scoring.
"""
from collections import defaultdict
from datetime import date
from math import isfinite
from statistics import mean


def _score(value):
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return value if isfinite(value) and 0 <= value <= 1 else None


def _finish(value):
    if isinstance(value, bool):
        return None
    try:
        n = int(value)
        return n if n > 0 and str(n) == str(value).strip() else None
    except (ValueError, TypeError, OverflowError):
        return None


def compare_scores(predictions, results, *, trained_through):
    """Compare complete held-out races only; results keyed by race and horse no.

    predictions: race_id, date, mode, horse_no, baseline, shadow, optional grade.
    results: race_id, horse_no, finish, source (nonempty independently verified URL/id).
    trained_through: last date used for ANY tuning of shadow; must precede test date.
    A missing shadow or result excludes the whole race, not just that horse.
    This does not authenticate sources or train a model; caller must freeze predictions.
    """
    cutoff = date.fromisoformat(trained_through)
    groups, observed = defaultdict(list), {}
    for r in predictions:
        groups[str(r['race_id'])].append(r)
    for r in results:
        k = (str(r['race_id']), str(r['horse_no']))
        if k in observed:
            raise ValueError('duplicate result: '+str(k))
        observed[k] = _finish(r.get('finish')) if r.get('source') else None
    report = {'excluded': defaultdict(int), 'modes': {}}
    by_mode = defaultdict(list)
    for rid, rows in groups.items():
        ids = [str(r['horse_no']) for r in rows]
        if len(set(ids)) != len(ids):
            raise ValueError('duplicate prediction: '+rid)
        dates = {date.fromisoformat(r['date']) for r in rows}
        modes = {r['mode'] for r in rows}
        if len(dates) != 1 or len(modes) != 1 or not modes <= {'jra', 'nar'}:
            raise ValueError('race metadata conflict: '+rid)
        if next(iter(dates)) <= cutoff:
            report['excluded']['not_holdout'] += 1
            continue
        scores = [(_score(r.get('baseline')), _score(r.get('shadow'))) for r in rows]
        finishes = [observed.get((rid, n)) for n in ids]
        if len(rows) < 3 or any(f is None for f in finishes):
            report['excluded']['incomplete_results'] += 1
            continue
        if 1 not in finishes or sum(f <= 3 for f in finishes) < 3:
            report['excluded']['invalid_results'] += 1
            continue
        if any(a is None or b is None for a,b in scores):
            report['excluded']['incomplete_scores'] += 1
            continue
        by_mode[next(iter(modes))].append([
            dict(horse_no=n, baseline=a, shadow=b, finish=f, grade=r.get('grade'))
            for n,(a,b),f,r in zip(ids,scores,finishes,rows)])
    for mode, races in by_mode.items():
        horses = [h for race in races for h in race]
        def summary(hs):
            return dict(n=len(hs), win_rate=mean(h['finish']==1 for h in hs) if hs else None,
                        top2_rate=mean(h['finish']<=2 for h in hs) if hs else None,
                        top3_rate=mean(h['finish']<=3 for h in hs) if hs else None)
        metrics = {}
        for key in ('baseline','shadow'):
            # Deterministic tie rule, shared by both models.
            ordered = [sorted(r, key=lambda h: (-h[key], int(h['horse_no']))) for r in races]
            metrics[key] = dict(brier=mean((h[key]-(h['finish']<=3))**2 for h in horses),
                                top1=summary([r[0] for r in ordered]),
                                top3=summary([h for r in ordered for h in r[:3]]),
                                top5=summary([h for r in ordered for h in r[:5]]))
        changes = defaultdict(list)
        for h in horses:
            delta = h['shadow']-h['baseline']
            direction = 'up' if delta > 1e-9 else 'down' if delta < -1e-9 else 'same'
            # Compare like baseline levels, not just aggregate up/down rates.
            band = min(9,int(h['baseline']*10))
            changes[(h.get('grade') or 'unknown',band,direction)].append(h)
        report['modes'][mode] = dict(races=len(races),horses=len(horses),metrics=metrics,
            changes=[dict(grade=g,baseline_decile=b,direction=d,**summary(hs))
                     for (g,b,d),hs in sorted(changes.items())])
    report['excluded'] = dict(report['excluded'])
    return report
