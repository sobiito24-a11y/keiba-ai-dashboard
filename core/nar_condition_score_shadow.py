"""Research-only NAR score. No win probabilities, odds, ranks or production hooks."""
from math import exp, isfinite, log
from statistics import median
import re

VERSION = 'nar_condition_shadow_20261215_v1'
COEF = (0.055964372659511485, 1.1090953443818976, 0.029152485275341467,
        -0.0057532619679118, -0.0013858222662388876, 0.6212632225509755,
        1.9381094776346373)
INTERCEPT = -0.02204412327312677
TRAINED_THROUGH = '2026-11-18'


def _num(x):
    try:
        y = float(str(x).replace(',', ''))
        return y if isfinite(y) else None
    except (ValueError, TypeError):
        return None


def _finish(x):
    m = re.fullmatch(r'(\d+)着?', str(x))
    return int(m[1]) if m else None


def _relative(x, mid):
    return x - mid if x is not None and mid is not None else 0.0


def _form(runs):
    # Fixed research prior; missing experience contributes zero, not a loss.
    return sum(float(_finish(v['finish']) <= 3) - .3 for v in runs) / (len(runs) + 3)


def score_race(race):
    if race.get('race_mode') != 'nar':
        raise ValueError('NAR research only')
    date = race['date']
    if not race.get('prediction_created_at') or race['prediction_created_at'][:10] > date:
        raise ValueError('invalid prediction date')
    horses = race['horses']
    mobile = race['mobile_snapshot']['horses']
    h = {str(x['horse_no']): x for x in horses}
    m = {str(x['horse_no']): x for x in mobile}
    n = len(h)
    if n < 4 or len(h) != len(horses) or len(m) != len(mobile) or set(h) != set(m):
        raise ValueError('runner identity mismatch')
    if any(h[k]['horse_name'] != m[k]['horse_name'] for k in h):
        raise ValueError('runner name mismatch')
    raw = []
    distance = _num(race['distance'])
    for k, x in h.items():
        y = m[k]
        ix = y.get('indices') or {}
        recent = _num(ix.get('recent3_average'))
        past = [v for v in y.get('recent_races', []) if v.get('date') and v['date'][:10] < date]
        ds = [v for v in past if distance is not None and _num(re.sub(r'm$', '', str(v.get('distance')))) == distance
              and v.get('surface') == race.get('surface') and _finish(v.get('finish')) is not None]
        same = [v for v in ds if v.get('venue') == race.get('venue')]
        raw.append((k, _num(x.get('ability_value')), recent, _num(ix.get('course_index')),
                    _num(ix.get('distance_index')), _form(same), _form(ds)))
    def mid(i):
        values = [v[i] for v in raw if v[i] is not None]
        return median(values) if values else None
    am, rm = mid(1), mid(2)
    if am is None:
        raise ValueError('all abilities missing')
    result = []
    for k, a, recent, course, dist, same_form, dist_form in raw:
        features = (_relative(a, am), log(3 / max(n - 3, 1)), _relative(recent, rm),
                    _relative(course, recent), _relative(dist, recent), same_form, dist_form)
        z = INTERCEPT + sum(x * c for x, c in zip(features, COEF))
        score = 100 / (1 + exp(-z)) if z >= 0 else 100 * exp(z) / (1 + exp(z))
        result.append(dict(no=int(k), name=h[k]['horse_name'], score=score, features=features))
    return sorted(result, key=lambda x: (-x['score'], x['no']))
