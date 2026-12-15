"""Single all-horse AI score, versioned and archived; no ticket/mark generation.

Residual logistic model trained on the 457 matched historical races ending
2026-12-13. Inputs are saved formal rank/win and independent win/place only.
Residualization removes the linear overlap within each source; shared original
features across models are not proven independent. Score is an uncalibrated
0-100 reference index, not an actual probability or purchasing recommendation.
"""
from collections.abc import Mapping
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from math import exp, isfinite, log
import json

from .unified_marks_shadow import _index, _prob

KEY = "unified_ai_score_v1"
VIEW_KEY = "unified_ai_score_display"
LEGACY_VERSION = "residual_place_20261213_v1"
VERSION = "neutral_place_rank_20261215_v2"
TRAINED_THROUGH = "2026-12-13"
PARAMS = {
    "jra": dict(races=185, horses=2525,
                formal_residual=(1.0427770341440923, 0.12494526318528282),
                place_residual=(0.503523317737819, 0.07542341055156605),
                coef=(0.18559180462558245, -0.08607848023480309,
                      1.1063448334607013, 2.138574452261315, -0.12085278540863567),
                intercept=0.5529249047782521),
    "nar": dict(races=272, horses=2859,
                formal_residual=(0.6115849845283368, 0.11279758958070732),
                place_residual=(0.6027813502674453, 0.13972095066282952),
                coef=(0.5019613149151925, 0.006263093893163217,
                      0.9247493229919153, 1.3562892386217025, -0.17274553978169047),
                intercept=1.2429518274249325),
}


def _digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _identity(race):
    return dict(race_id=str(race.get("race_id") or ""), mode=race.get("race_mode"),
                date=race.get("date"), prediction_created_at=race.get("prediction_created_at"))


def _number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and isfinite(x)


def _inputs(race):
    mode = race.get("race_mode")
    if mode not in PARAMS:
        raise ValueError("主催区分不明")
    h = _index(race.get("horses") or [])
    ind = _index(((race.get("mobile_snapshot") or {}).get("independent_ai_v3") or {}).get("horses") or [])
    if len(h) < 3 or set(h) != set(ind):
        raise ValueError("独立AIの全頭照合不一致")
    rows = []
    for n in sorted(h):
        horse, other = h[n], ind[n]
        name = horse.get("horse_name")
        if not name or name != other.get("name"):
            raise ValueError("馬名照合不一致")
        rank = horse.get("current_evaluation_rank")
        if not _number(rank) or int(rank) != rank:
            raise ValueError("旧正式順位未取得")
        rows.append(dict(no=n, name=name, formal_rank=int(rank),
                         formal_win=_prob(horse.get(mode+"_win_probability")),
                         independent_win=_prob(other.get("win")),
                         independent_place=_prob(other.get("place"))))
    if sorted(x["formal_rank"] for x in rows) != list(range(1,len(rows)+1)):
        raise ValueError("旧正式順位の全頭照合不一致")
    return rows


def _legacy_score(rows, mode):
    p = PARAMS[mode]
    n = len(rows)
    totals = {k:sum(x[k] for x in rows) for k in
              ("formal_win","independent_win","independent_place")}
    if any(v <= 0 for v in totals.values()):
        raise ValueError("全頭参考値の合計不足")
    out = []
    for row in rows:
        f,w,pl = (log(max(row[k]/totals[k]*n,1e-8)) for k in totals)
        rank = 1-2*(row["formal_rank"]-1)/max(n-1,1)
        a,b = p["formal_residual"]
        c,d = p["place_residual"]
        features = (f,rank-(a*f+b),w,pl-(c*w+d),n)
        z = p["intercept"] + sum(v*coef for v,coef in zip(features,p["coef"]))
        value = 100/(1+exp(-z)) if z>=0 else 100*exp(z)/(1+exp(z))
        out.append(dict(no=row["no"],name=row["name"],score=round(value,1)))
    # Sort the exact displayed score, not invisible extra decimals.
    return sorted(out,key=lambda x:(-x["score"],x["no"]))


def _score(rows, mode):
    """Uncalibrated comparison index; no direct win-probability input.

    Equal weight for formal rank and independent place reference, with
    bounded rank-based spread. Missing inputs remain unavailable upstream.
    This is a heuristic, not a fitted probability model.
    """
    n = len(rows)
    if n < 3:
        raise ValueError("全頭比較不足")
    values = sorted(x["independent_place"] for x in rows)
    out = []
    for row in rows:
        v = row["independent_place"]
        midrank = (sum(x < v for x in values) + (sum(x == v for x in values)-1)/2)
        place = midrank/(n-1)
        formal = 1-(row["formal_rank"]-1)/(n-1)
        score = 50 + 40*((formal+place)/2-0.5)
        out.append(dict(no=row["no"], name=row["name"], score=round(score,1)))
    return sorted(out,key=lambda x:(-x["score"],x["no"]))


def build(race, origin="legacy_recomputed"):
    identity = _identity(race)
    result = dict(identity, version=VERSION, origin=origin,
                  recorded_at=datetime.now(timezone.utc).isoformat(),
                  trained_through=TRAINED_THROUGH, scale="uncalibrated_comparison_index_30_70",
                  status="unavailable", rows=[])
    # Backfilled records, even if generated from a pre-race input, are not
    # prospective performance; training included dates through the cutoff.
    result["prospective_candidate"] = (origin=="new_prediction" and
        isinstance(identity["date"],str) and identity["date"][:10]>TRAINED_THROUGH)
    try:
        inputs = _inputs(race)
        result.update(status="ready", rows=_score(inputs,identity["mode"]),
                      inputs_hash=_digest(inputs), input_records=inputs)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        result["reason"] = str(exc)
        result["prospective_candidate"] = False
    result["record_hash"] = _digest(result)
    return result


def freeze_race(race, origin="legacy_recomputed"):
    if KEY in race:
        return race
    # Never compute retired marks, decisions or research packets during display.
    from .prediction_quality import audit_prices
    out = dict(race, **{KEY:build(race,origin)})
    # Old quality packet is kept as-is. New score metadata has no dependency
    # on a legacy mark calculation; price quality is recorded separately.
    if "unified_ai_score_price_quality_v1" not in out:
        rows = race.get("horses") or []
        if isinstance(rows,list) and all(isinstance(x,Mapping) for x in rows):
            out["unified_ai_score_price_quality_v1"] = audit_prices(rows)
    return out


def freeze_event(event, origin="legacy_recomputed", race_id=None):
    races=[freeze_race(r,origin) if race_id is None or str(r.get("race_id"))==str(race_id) else r
           for r in event["races"]]
    return dict(event,races=races) if any(a is not b for a,b in zip(races,event["races"])) else event


def display_packet(race):
    try:
        p=deepcopy(race[KEY])
        checksum=p.pop("record_hash")
        if (checksum!=_digest(p) or p["version"] not in (VERSION, LEGACY_VERSION)
                or any(p.get(k)!=v for k,v in _identity(race).items())
                or p.get("origin") not in ("new_prediction","legacy_recomputed")
                or not p.get("recorded_at")):
            raise ValueError("保存AI点の照合不一致")
        if p["status"]=="unavailable" and p["rows"]==[]:
            return dict(p,record_hash=checksum)
        h=_index(race["horses"])
        rows=p["rows"]
        if (p["status"]!="ready" or not isinstance(rows,list)
                or len(rows)!=len(h) or {x["no"] for x in rows}!=set(h)
                or any(type(x["no"]) is not int or x["name"]!=h[x["no"]]["horse_name"]
                       or not _number(x["score"]) or not 0<=x["score"]<=100 for x in rows)
                or rows!=sorted(rows,key=lambda x:(-x["score"],x["no"]))):
            raise ValueError("保存AI点の全頭照合不一致")
        return dict(p,record_hash=checksum)
    except (ValueError,TypeError,AttributeError,KeyError,OverflowError):
        return dict(status="unavailable",rows=[],reason="保存AI点の照合不一致・未保存")


def annotate_view(view, packet):
    try:
        names={str(h["no"]):h["name"] for h in view}
        scores={str(x["no"]):x for x in packet["rows"]}
        ready=(packet["status"]=="ready" and len(names)==len(view)==len(scores)==len(packet["rows"])
               and set(names)==set(scores) and all(names[n]==scores[n]["name"] for n in names))
    except (TypeError,KeyError,AttributeError):
        ready,scores=False,{}
    out=[]
    for h in view:
        row=dict(h)
        row.pop("unified_mark_display",None)
        x=scores.get(str(h.get("no"))) if ready else None
        row[VIEW_KEY]=dict(status="ready" if x else "unavailable",score=x["score"] if x else None)
        out.append(row)
    return out


def active(view):
    return bool(view) and all(VIEW_KEY in h for h in view)


def displayed_score(horse, withdrawn=False):
    p=horse.get(VIEW_KEY)
    if withdrawn or horse.get("withdrawn") is True or horse.get("odds")=="取消・除外":
        return None
    if not isinstance(p,Mapping) or p.get("status")!="ready":
        return None
    x=p.get("score")
    return x if _number(x) and 0<=x<=100 else None


def gauge(value, withdrawn=False):
    if withdrawn:
        return '<span class="horse-gauge horse-gauge-missing">取消・除外</span>'
    if not _number(value) or not 0<=value<=100:
        return '<span class="horse-gauge horse-gauge-missing">AI点 未算出</span>'
    return ('<span class="horse-gauge" title="統一AI点・未校正の参考指数（確率ではありません）">'
            '<span class="horse-gauge-value">AI点 '+f'{value:.1f}'+'</span>'
            '<span class="horse-gauge-track" aria-hidden="true">'
            +f'<span class="horse-gauge-fill" style="width:{value:.1f}%"></span></span></span>')
