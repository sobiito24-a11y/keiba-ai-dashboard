"""Frozen five-way score adapter for new Dashboard snapshots.

The model weights/formulas are unchanged. The already shipped closing lookup
is identical to the frozen newspaper lookup after 2026-12-01. Records name
this adapter separately; they are not canonical predict_day.py manifests.
"""
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo
import io
import json
import os
import tempfile
import pandas as pd
import numpy as np
from scipy.special import expit
from .frozen_core import vectors, predict
from .inputs import index_features, expanded_features, ts

P = Path(__file__).parent
spec = json.loads((P / "frozen_spec.json").read_text(encoding="utf-8"))
KEY = "five_way_prestart_v1"
MODELS = ("old", "layered", "blend25", "blend50", "blend75")
INPUT_VERSION = "dashboard_closing_date_input_v2_20261219"
JST = ZoneInfo("Asia/Tokyo")
FROZEN_HASHES = {
    "frozen_core.py": "3a976204e4bcdc0e19b67d922386e869661f9ae8620be65ef180ca3b01ed4097",
    "frozen_spec.json": "b01dd63d70dfc936d079f9db494a1d70ee7fcad238f1571d56daaa18afc4553c",
}

def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()

def file_hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()

def score(g,mode):
 g=g.sort_values('no').copy();sp=spec['models'][mode]; a,c,r,rs,w,*_=vectors(g,sp['method'])
 s,point,A,C,R,*_=predict({'A':a,'C':c,'R':r,'RS':rs,'W':w},np.array(sp['weights']),sp['family'])
 q=A/100*C/50*R/50;n=len(g)
 order=np.lexsort((g.no.to_numpy(),-s));ranks=np.argsort(order)+1
 b,c1,c2,c3=spec['params'][mode]
 z0=b+c1*np.log(np.maximum(q/q.mean(),1e-8))+c2*(1-2*(ranks-1)/(n-1))+c3*np.log(3/max(n-3,1))
 v=g.legacy_place.to_numpy();r0=g.legacy_rank.to_numpy()
 assert (v>=0).all() and (v<=1).all() and v.sum()>0 and sorted(r0)==list(range(1,n+1))
 z1=b+c1*np.log(np.maximum(v/v.mean(),1e-8))+c2*(1-2*(r0-1)/(n-1))+c3*np.log(3/max(n-3,1))
 g['ability_point']=A;g['condition_point']=C;g['race_fit_point']=R;g['layered_q']=q
 g['layered_point']=point;g['layered_rank']=ranks;g['old_z']=z1;g['new_z']=z0
 g['old_point']=np.round(100*expit(z1),1)
 for weight in [.25,.5,.75]:
  # frozen primary 25%; others research comparators only.
  g[f'blend{int(weight*100)}_point']=np.round(100*expit((1-weight)*z0+weight*z1),1)
 for key in ['old','blend25','blend50','blend75']:
  order=np.lexsort((g.no.to_numpy(),-g[f'{key}_point'].to_numpy()))
  g[f'{key}_rank']=np.argsort(order)+1
 return g

def legacy_input(r,g,saved):
 ind=(r.get('mobile_snapshot') or {}).get('independent_ai_v3') or {};x=ind.get('horses') or []
 h=r['horses'];ii={int(z['horse_no']):z for z in x};hh={int(z['horse_no']):z for z in h};n=len(g)
 if len(ii)!=len(x) or len(hh)!=len(h) or set(ii)!=set(hh) or set(ii)!=set(g.no):raise ValueError('roster')
 if any(ii[row.no]['name']!=hh[row.no]['horse_name'] or ii[row.no]['name']!=row.name for row in g.itertuples(index=False)):raise ValueError('name')
 v=[ii[k]['place'] for k in g.no];ranks=[hh[k]['current_evaluation_rank'] for k in g.no]
 if any(type(z) not in (int,float) or not np.isfinite(z) or not 0<=z<=1 for z in v) or sum(v)<=0:raise ValueError('place')
 if sorted(ranks)!=list(range(1,n+1)):raise ValueError('ranks')
 gen=pd.to_datetime(ind.get('generated_at'),utc=True,errors='coerce')
 if pd.isna(gen) or gen.tz_convert('Asia/Tokyo').tz_localize(None)>pd.Timestamp(saved):raise ValueError('ind_time')
 if ind.get('origin')!='new_prediction':raise ValueError('ind_origin')
 g=g.copy();g['legacy_place']=v;g['legacy_rank']=ranks
 return g

def score_fields(race, event):
    """Same adapter/precision and formula as the frozen comparison, no results."""
    field = index_features(race, event, "dashboard")
    post, saved, created = (ts(field[k].iloc[0]) for k in ("post", "saved", "created"))
    if not created <= saved < post or str(post.date()) != str(race["date"])[:10]:
        raise ValueError("invalid_timing")
    results = (race.get("mobile_snapshot") or {}).get("result_file") or {}
    if results.get("results") or any((results.get("payoffs") or {}).values()):
        raise ValueError("current_race_result_present")
    if field.no.duplicated().any() or field.name_norm.duplicated().any():
        raise ValueError("duplicate_runner")
    raw = expanded_features(race, field)
    g = pd.read_csv(io.StringIO(raw.to_csv(index=False)), dtype={"race_id": str}, low_memory=False)
    g = legacy_input(race, g, saved)
    input_sha = sha256(g.sort_values("no").to_csv(index=False).encode()).hexdigest()
    g = score(g, race["race_mode"])
    g.attrs["input_sha256"] = input_sha
    for key in MODELS:
        if (sorted(g[key+"_rank"].tolist()) != list(range(1, len(g)+1))
                or not g[key+"_point"].between(0, 100).all()):
            raise ValueError("invalid_scores")
    return g, created, saved, post

def capture(race):
    """Freeze at actual calculation end, only for new predictions, never replay."""
    start = datetime.now(JST)
    base = dict(race_id=str(race.get("race_id") or ""), date=str(race.get("date") or ""),
                mode=race.get("race_mode"), venue=race.get("venue"), model_version=spec["version"],
                input_version=INPUT_VERSION, kind="dashboard_adapter_prestart", status="unavailable",
                generated_at=start.isoformat(), rows=[])
    try:
        if any(file_hash(P / k) != v for k, v in FROZEN_HASHES.items()):
            raise ValueError("fixed_hash_mismatch")
        # Independent producer has a timezone-aware pre-start timestamp.
        independent = (race.get("mobile_snapshot") or {}).get("independent_ai_v3") or {}
        ind_time = pd.to_datetime(independent.get("generated_at"), utc=True, errors="coerce")
        ind_post = pd.to_datetime((independent.get("input") or {}).get("post_time"), utc=True, errors="coerce")
        if (independent.get("status") != "reference" or independent.get("origin") != "new_prediction"
                or independent.get("model_id") != "independent_ai_v3_20261012_beta1"
                or str(independent.get("race_id")) != base["race_id"]
                or independent.get("mode") != base["mode"]
                or pd.isna(ind_time) or pd.isna(ind_post) or not ind_time <= pd.Timestamp(start) < ind_post):
            raise ValueError("independent_prestart_unverified")
        if any(h.get("known_withdrawn") for h in (independent.get("input") or {}).get("horses", [])):
            raise ValueError("withdrawal")
        # Snapshot creation timestamp is separate from later .keiba export.
        event = {"saved_at": start.isoformat(), "prediction_created_at": race.get("prediction_created_at")}
        g, created, saved, post = score_fields(race, event)
        if ts(ind_post) != post:
            raise ValueError("scheduled_time_mismatch")
        finish = datetime.now(JST)
        if not saved <= ts(finish) < post:
            raise ValueError("finished_after_start")
        # Night-before predictions are genuinely pre-start but not the
        # canonical script's same-day cohort; retain and distinguish.
        same_day = str(finish.date()) == str(post.date())
        rows = []
        for h in g.itertuples(index=False):
            row = dict(no=int(h.no), name=str(h.name))
            for key in MODELS:
                row[key+"_rank"] = int(getattr(h, key+"_rank"))
                row[key+"_point"] = float(getattr(h, key+"_point"))
            rows.append(row)
        base.update(status="ready", rows=rows, generated_at=finish.isoformat(),
                    prediction_created_at=str(created), input_captured_at=start.isoformat(),
                    scheduled=post.tz_localize("Asia/Tokyo").isoformat(), same_day=same_day,
                    source_snapshot_sha256=digest(race),
                    input_sha256=g.attrs["input_sha256"],
                    code_sha256={n:file_hash(P/n) for n in ("frozen_core.py", "frozen_spec.json", "inputs.py", "five_way.py")},
                    closing_sha256="68d19d658563b13ee086abd8e3fd824ffebcefad3177645a583deb5aaa4e63a2")
    except Exception as exc:
        base["reason"] = str(exc)[:240] or type(exc).__name__
    return dict(base, record_sha256=digest(base))

def freeze(race):
    if KEY in race:
        return race
    return dict(race, **{KEY: capture(race)})

def validated(packet):
    try:
        raw=dict(packet)
        checksum=raw.pop("record_sha256")
        if digest(raw)!=checksum or raw.get("status")!="ready" or raw.get("kind")!="dashboard_adapter_prestart":
            return False
        if raw.get("model_version") != spec["version"] or raw.get("input_version") != INPUT_VERSION:
            return False
        if not ts(raw["prediction_created_at"]) <= ts(raw["input_captured_at"]) <= ts(raw["generated_at"]) < ts(raw["scheduled"]):
            return False
        rows=raw["rows"]
        ids=[r["no"] for r in rows]
        if len(ids)<4 or len(set(ids))!=len(ids) or any(not r["name"] for r in rows):
            return False
        return all(sorted(r[k+"_rank"] for r in rows)==list(range(1,len(rows)+1))
                   and all(0<=r[k+"_point"]<=100 for r in rows) for k in MODELS)
    except (KeyError, ValueError, TypeError, AttributeError):
        return False

def persist(packet, directory):
    """Keep first valid same-race record immutably; link fully written temp."""
    if not validated(packet):
        return "unavailable"
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    rid = packet["race_id"]
    if not (len(rid)==12 and rid.isdigit()):
        raise ValueError("race_id")
    # Preserve separate night-before and day-of cohorts; no replacement.
    name = rid + (".json" if packet.get("same_day") else "_previous_day.json")
    target = root / name
    raw = json.dumps(packet, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    fd, temp = tempfile.mkstemp(prefix=".trial-", dir=root)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(temp, target)
        except FileExistsError:
            existing = json.loads(target.read_text(encoding="utf-8"))
            if not validated(existing) or existing.get("race_id") != rid:
                raise ValueError("existing_trial_invalid")
            return "already_saved"
        return "saved"
    finally:
        Path(temp).unlink(missing_ok=True)
