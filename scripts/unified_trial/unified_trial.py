"""Frozen paper-only research model. Requires independently audited feature rows.
No .keiba feature extraction, live scoring hooks, or wagering logic.
"""
import csv
import hashlib
import json
import math
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from collections import defaultdict

MODEL = Path(__file__).with_name('unified_trial_model.json')
JST = timezone(timedelta(hours=9))


def sigmoid(z):
    return 1 / (1 + math.exp(-max(-700, min(700, z))))


def logit(p):
    p = max(1e-6, min(1-1e-6, p))
    return math.log(p/(1-p))


def num(x):
    if x is None or isinstance(x, bool) or str(x).strip() == '':
        return None
    v = float(x)
    if not math.isfinite(v):
        raise ValueError('non-finite input')
    return v


def timestamp(s):
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError('timezone required')
    return t


def evaluate(rows, model, *, now):
    """Source checks are caller attestations, not independent verification."""
    if model['status'] != 'research_only' or now.tzinfo is None:
        raise ValueError('invalid model or timestamp')
    features, scales = model['feature_names'], model['feature_scales']
    required = {'race_id','date','mode','no','name','p','field_size','captured_at','starts_at','feature_source','baseline_model_id',*features}
    groups = defaultdict(list)
    for r in rows:
        if set(r) != required:
            raise ValueError('input columns must match template exactly; no results or odds')
        if not r['feature_source'].strip() or not r['baseline_model_id'].strip() or not r['name'].strip() or not r['race_id'].strip():
            raise ValueError('missing provenance or identity')
        if r['baseline_model_id'] != 'independent_ai_v3_20261012_beta1':
            raise ValueError('unexpected baseline model')
        m = model['models'][r['mode']]
        day = date.fromisoformat(r['date'])
        if day <= date.fromisoformat(model['frozen_on']) or day <= date.fromisoformat(m['trained_through']):
            raise ValueError('not a future trial race')
        start, cap = timestamp(r['starts_at']), timestamp(r['captured_at'])
        if not cap <= now < start or start.astimezone(JST).date() != day:
            raise ValueError('not a verified pre-race time window')
        if int(r['no'])<1 or int(r['field_size'])<=3:
            raise ValueError('invalid runner or incomplete field')
        p = num(r['p'])
        if p is None or not 0<=p<=1:
            raise ValueError('invalid baseline')
        vals=[num(r[f]) for f in features]
        for f in ('course_top','course_start','history_known'):
            v=vals[features.index(f)]
            if v is None or v!=int(v) or not 0<=v<=3:
                raise ValueError('unverified course history counts')
        if not 0<=vals[1]<=vals[2]<=vals[3]<=3:
            raise ValueError('inconsistent course history counts')
        x=[max(-2,min(2,v/s)) if v is not None else 0 for v,s in zip(vals,scales)]+[int(v is None) for v in vals]
        z=logit(p)+sum(a*b for a,b in zip(x,m['beta']))
        groups[r['race_id']].append((r,z))
    if not groups:
        raise ValueError('no race rows')
    out=[]
    for race, group in groups.items():
        meta={(r['date'],r['mode'],int(r['field_size']),r['starts_at'],r['captured_at'],r['baseline_model_id']) for r,z in group}
        if len(meta)!=1 or len(group)!=int(group[0][0]['field_size']) or len({int(r['no']) for r,z in group})!=len(group):
            raise ValueError('incomplete or conflicting race '+race)
        lo,hi=-40.,40.
        for _ in range(55):
            mid=(lo+hi)/2
            if sum(sigmoid(z+mid) for r,z in group)>3: hi=mid
            else: lo=mid
        for rank,(r,z) in enumerate(sorted(group,key=lambda x:(-x[1],int(x[0]['no']))),1):
            out.append(dict(race_id=race,date=r['date'],mode=r['mode'],no=r['no'],name=r['name'],trial_score=100*sigmoid(z+(lo+hi)/2),trial_rank=rank,model=model['version'],evaluated_at=now.isoformat(),feature_source=r['feature_source'],status='research_only_uncalibrated'))
    return out


def main():
    import sys
    if len(sys.argv)!=3:
        raise SystemExit('Usage: python unified_trial.py audited_features.csv frozen_predictions.csv')
    src,dst=map(Path,sys.argv[1:]); raw=src.read_bytes(); model_raw=MODEL.read_bytes()
    with src.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
    out=evaluate(rows,json.loads(model_raw),now=datetime.now(JST))
    for r in out:
        r.update(input_sha256=hashlib.sha256(raw).hexdigest(),model_sha256=hashlib.sha256(model_raw).hexdigest())
    with dst.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)

if __name__=='__main__': main()
